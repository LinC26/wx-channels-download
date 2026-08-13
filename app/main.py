"""FastAPI 服务入口。

启动：
    python -m app.main
或
    uvicorn app.main:app --host 0.0.0.0 --port 8000
"""
from __future__ import annotations

import itertools
from urllib.parse import quote

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse

from . import config
from .config import get_cookies
from .downloader import batch_download, download_video, stream_video
from .parser import ParsedVideo, extract_share_url, fetch_video
from .schemas import (
    BatchDownloadRequest,
    BatchDownloadResponse,
    DownloadItem,
    DownloadRequest,
    ParseRequest,
    ParseResponse,
)

app = FastAPI(
    title=config.APP_NAME,
    version=config.VERSION,
    description="微信视频号无水印下载服务：解析 + 下载 + 批量，基于腾讯元宝解析接口。",
)

_COOKIE_CYCLE: itertools.cycle | None = None


def _next_cookie() -> str | None:
    global _COOKIE_CYCLE
    if _COOKIE_CYCLE is None:
        cookies = get_cookies()
        if not cookies:
            return None
        _COOKIE_CYCLE = itertools.cycle(cookies)
    return next(_COOKIE_CYCLE)


@app.get("/")
def index():
    return {"service": config.APP_NAME, "version": config.VERSION, "status": "ok"}


@app.get("/health")
def health():
    return {"status": "ok", "cookie_configured": bool(get_cookies())}


@app.post("/parse", response_model=ParseResponse)
async def parse(req: ParseRequest):
    try:
        share_url = extract_share_url(req.url)
    except ValueError as e:
        return ParseResponse(success=False, message=str(e))
    cookie = _next_cookie()
    if not cookie:
        return ParseResponse(success=False, message="服务端未配置 SPH_COOKIE")
    try:
        video = await fetch_video(share_url, cookie)
    except Exception as e:  # noqa: BLE001
        return ParseResponse(success=False, message=f"解析失败：{e}")
    return ParseResponse(success=True, message="ok", data=video.public_info())


@app.post("/download")
async def download(req: DownloadRequest):
    try:
        share_url = extract_share_url(req.url)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    cookie = _next_cookie()
    if not cookie:
        raise HTTPException(status_code=503, detail="服务端未配置 SPH_COOKIE")
    try:
        video = await fetch_video(share_url, cookie)
        path = await download_video(video)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"下载失败：{e}")
    return FileResponse(path, media_type="video/mp4", filename=path.name)


@app.post("/download/stream")
async def download_stream(req: DownloadRequest):
    try:
        share_url = extract_share_url(req.url)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    cookie = _next_cookie()
    if not cookie:
        raise HTTPException(status_code=503, detail="服务端未配置 SPH_COOKIE")
    try:
        video = await fetch_video(share_url, cookie)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"解析失败：{e}")

    filename = f"{video.title or 'video'}.{video.ext}"
    cd = f"attachment; filename*=UTF-8''{quote(filename)}"
    return StreamingResponse(
        stream_video(video),
        media_type="video/mp4",
        headers={"Content-Disposition": cd},
    )


@app.post("/download/batch", response_model=BatchDownloadResponse)
async def download_batch(req: BatchDownloadRequest):
    cookies = get_cookies()
    if not cookies:
        return BatchDownloadResponse(
            success=False, message="服务端未配置 SPH_COOKIE", items=[]
        )

    cookie_cycle = itertools.cycle(cookies)
    parsed: list[ParsedVideo] = []
    items: list[DownloadItem] = []

    for url in req.urls:
        try:
            share_url = extract_share_url(url)
        except ValueError as e:
            items.append(DownloadItem(url=url, success=False, message=str(e)))
            continue
        try:
            video = await fetch_video(share_url, next(cookie_cycle))
            parsed.append(video)
        except Exception as e:  # noqa: BLE001
            items.append(DownloadItem(url=url, success=False, message=f"解析失败：{e}"))

    if parsed:
        results = await batch_download(parsed, progress=True)
        for v, path, err in results:
            if err:
                items.append(
                    DownloadItem(url=v.source_url, success=False, message=f"下载失败：{err}")
                )
            else:
                items.append(
                    DownloadItem(url=v.source_url, success=True, message="ok", file_path=str(path))
                )

    ok = all(i.success for i in items) if items else False
    return BatchDownloadResponse(success=ok, message="done", items=items)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=config.PORT, reload=False)

"""下载器：断点续传、进度条、异步并发、流式转发。

视频 CDN 会校验 Referer / UA，下载时必须携带解析得到的防盗链 header。
"""
from __future__ import annotations

import asyncio
from pathlib import Path
from typing import AsyncIterator

import httpx
from tqdm import tqdm

from .config import DOWNLOAD_DIR, MAX_CONCURRENCY
from .parser import ParsedVideo, UA

_CHUNK = 1024 * 128  # 128 KB
_TIMEOUT = httpx.Timeout(connect=20.0, read=None, write=None, pool=None)


def _safe_filename(title: str, ext: str) -> str:
    safe = "".join(c for c in title if c not in r'\/:*?"<>|')
    safe = safe.strip()[:80] or "video"
    return f"{safe}.{ext}"


def _download_headers(video: ParsedVideo, extra: dict | None = None) -> dict:
    headers = dict(video.headers or {})
    headers.setdefault("User-Agent", UA)
    if extra:
        headers.update(extra)
    return headers


async def download_video(
    video: ParsedVideo,
    save_dir: Path = DOWNLOAD_DIR,
    progress: bool = True,
) -> Path:
    """下载单个视频到磁盘，支持断点续传，返回保存路径。"""
    save_dir.mkdir(parents=True, exist_ok=True)
    filename = _safe_filename(video.title, video.ext)
    target = save_dir / filename
    part = target.with_suffix(".part")

    resume_pos = part.stat().st_size if part.exists() else 0
    headers = _download_headers(video)
    if resume_pos:
        headers["Range"] = f"bytes={resume_pos}-"

    async with httpx.AsyncClient(timeout=_TIMEOUT, follow_redirects=True) as client:
        async with client.stream("GET", video.video_url, headers=headers) as resp:
            if resp.status_code == 416:
                # 服务器不支持续传，从头重新下载
                part.unlink(missing_ok=True)
                return await download_video(video, save_dir, progress)

            if resp.status_code not in (200, 206):
                resp.raise_for_status()

            if resp.status_code == 200 and resume_pos:
                # 服务器忽略 Range，覆盖重下
                resume_pos = 0

            total = int(resp.headers.get("content-length", "0"))
            if resp.status_code == 206:
                total += resume_pos

            mode = "ab" if resume_pos else "wb"
            with open(part, mode) as f:
                with tqdm(
                    total=total or None,
                    initial=resume_pos,
                    unit="B",
                    unit_scale=True,
                    unit_divisor=1024,
                    desc=filename,
                    disable=not progress,
                ) as bar:
                    async for chunk in resp.aiter_bytes(chunk_size=_CHUNK):
                        f.write(chunk)
                        bar.update(len(chunk))

    part.replace(target)
    return target


async def stream_video(video: ParsedVideo) -> AsyncIterator[bytes]:
    """流式转发视频字节（边下边传，不落盘），用于 API 直出。"""
    headers = _download_headers(video)
    async with httpx.AsyncClient(timeout=_TIMEOUT, follow_redirects=True) as client:
        async with client.stream("GET", video.video_url, headers=headers) as resp:
            resp.raise_for_status()
            async for chunk in resp.aiter_bytes(chunk_size=_CHUNK):
                yield chunk


async def batch_download(
    videos: list[ParsedVideo],
    save_dir: Path = DOWNLOAD_DIR,
    progress: bool = True,
) -> list[tuple[ParsedVideo, Path | None, str | None]]:
    """批量下载，异步并发，返回 (视频, 路径, 错误) 三元组列表。

    并发下显示整体完成进度条（避免单任务 tqdm 交错乱序）。
    """
    sem = asyncio.Semaphore(MAX_CONCURRENCY)
    bar = tqdm(
        total=len(videos),
        desc="批量下载",
        unit="个",
        disable=not progress or not videos,
    )

    async def _one(v: ParsedVideo):
        async with sem:
            try:
                path = await download_video(v, save_dir, progress=False)
                result: tuple[ParsedVideo, Path | None, str | None] = (v, path, None)
            except Exception as e:  # noqa: BLE001
                result = (v, None, str(e))
            bar.update(1)
            return result

    results = list(await asyncio.gather(*(_one(v) for v in videos)))
    bar.close()
    return results

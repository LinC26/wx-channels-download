"""微信视频号解析器（腾讯元宝两步解析方案）。

流程：
  1. POST yuanbao.tencent.com 的 get_parse_result -> wx_export_id + playable_url
  2. POST channels.weixin.qq.com 的 get_feed_info -> videoUrl / coverUrl / author

需要有效元宝登录 Cookie（见 .env 的 SPH_COOKIE），否则第一步会被拒绝。

解析思路参考开源项目 xingchen-video-download 与 wx_channels_download，
本模块为独立实现，仅供技术交流与学习。
"""
from __future__ import annotations

import json
import random
import re
import time
from dataclasses import dataclass, field
from urllib.parse import parse_qs, urlparse

import httpx

from .schemas import VideoInfo

PARSE_URL = "https://yuanbao.tencent.com/api/weixin/get_parse_result"
FEED_INFO_URL = "https://channels.weixin.qq.com/finder-preview/api/feed/get_feed_info"

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)

PARSE_HEADERS = {
    "accept": "application/json, text/plain, */*",
    "accept-language": "zh-CN,zh;q=0.9,en;q=0.8",
    "content-type": "application/json",
    "origin": "https://yuanbao.tencent.com",
    "referer": "https://yuanbao.tencent.com/",
    "user-agent": UA,
    "sec-fetch-dest": "empty",
    "sec-fetch-mode": "cors",
    "sec-fetch-site": "same-origin",
    "x-language": "zh-CN",
    "x-platform": "web",
    "x-source": "web",
    "x-requested-with": "XMLHttpRequest",
}

FEED_HEADERS = {
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    "Connection": "keep-alive",
    "Content-Type": "application/json",
    "Origin": "https://channels.weixin.qq.com",
    "Sec-Fetch-Dest": "empty",
    "Sec-Fetch-Mode": "cors",
    "Sec-Fetch-Site": "same-origin",
    "User-Agent": UA,
}

_SHARE_URL_RE = re.compile(r"https?://weixin\.qq\.com/sph/[A-Za-z0-9]+")


def extract_share_url(text: str) -> str:
    """从分享文案中提取视频号链接；输入本身是链接则直接返回。"""
    m = _SHARE_URL_RE.search(text)
    if m:
        return m.group(0)
    stripped = text.strip()
    if stripped.startswith("http://") or stripped.startswith("https://"):
        return stripped
    raise ValueError("未在输入中找到有效的视频号分享链接（weixin.qq.com/sph/...）")


def _https(url: str) -> str:
    if url and url.startswith("http://"):
        return "https://" + url[len("http://"):]
    return url


def _gen_rid() -> str:
    ts = format(int(time.time()), "x")
    rand = "".join(random.choice("0123456789abcdef") for _ in range(8))
    return f"{ts}-{rand}"


def _clean_video_url(video_url: str) -> str:
    """仅保留 encfilekey 与 token 参数，规避其余签名参数过期导致 403。"""
    if not video_url:
        return ""
    u = urlparse(video_url)
    q = parse_qs(u.query)
    filekey = q.get("encfilekey", [""])[0]
    token = q.get("token", [""])[0]
    if filekey and token:
        return f"{u.scheme}://{u.netloc}{u.path}?encfilekey={filekey}&token={token}"
    return video_url


def _extract_token_eid(playable_url: str) -> tuple[str, str]:
    u = urlparse(playable_url)
    q = parse_qs(u.query)
    return q.get("token", [""])[0], q.get("eid", [""])[0]


@dataclass
class ParsedVideo:
    """解析结果（含服务端下载所需防盗链 header，不对外暴露）。"""

    title: str
    author: str
    author_avatar: str
    cover_url: str
    video_url: str
    source_url: str = ""
    ext: str = "mp4"
    headers: dict = field(default_factory=dict)

    def public_info(self) -> VideoInfo:
        return VideoInfo(
            title=self.title,
            author=self.author,
            author_avatar=self.author_avatar,
            cover_url=self.cover_url,
            video_url=self.video_url,
            ext=self.ext,
        )


async def _parse_share_url(
    client: httpx.AsyncClient, share_url: str, cookie: str
) -> dict:
    payload = json.dumps({"type": "video_channel_url", "url": share_url, "scene": 1})
    headers = {**PARSE_HEADERS, "cookie": cookie}
    r = await client.post(PARSE_URL, content=payload, headers=headers, timeout=20)
    r.raise_for_status()
    data = r.json()
    if not data.get("data") or not data["data"].get("wx_export_id"):
        raise ValueError("元宝接口未返回 wx_export_id，Cookie 可能已失效或链接无效")
    return data["data"]


async def _get_feed_info(
    client: httpx.AsyncClient, export_id: str, token: str
) -> dict:
    rid = _gen_rid()
    payload = json.dumps({"baseReq": {"generalToken": token}, "exportId": export_id})
    api = f"{FEED_INFO_URL}?_rid={rid}"
    referer = (
        "https://channels.weixin.qq.com/finder-preview/pages/feed"
        f"?token={token}&eid={export_id}"
    )
    headers = {**FEED_HEADERS, "Referer": referer}
    r = await client.post(api, content=payload, headers=headers, timeout=20)
    r.raise_for_status()
    return r.json()


async def fetch_video(share_url: str, cookie: str) -> ParsedVideo:
    """解析视频号分享链接，返回可下载的视频信息。"""
    if not cookie:
        raise ValueError("未配置 SPH_COOKIE，请在 .env 中设置元宝登录 Cookie")

    async with httpx.AsyncClient(http2=False, follow_redirects=True) as client:
        parse_data = await _parse_share_url(client, share_url, cookie)
        token, export_id = _extract_token_eid(parse_data.get("playable_url", ""))
        if not token or not export_id:
            raise ValueError("解析结果缺少 token / eid，元宝接口返回异常")
        feed = await _get_feed_info(client, export_id, token)

    fd = feed.get("data", {}).get("feedInfo", {})
    ad = feed.get("data", {}).get("authorInfo", {})

    raw_url = (
        fd.get("videoUrl", "")
        or (fd.get("h265VideoInfo") or {}).get("videoUrl", "")
        or (fd.get("h264VideoInfo") or {}).get("videoUrl", "")
    )
    video_url = _clean_video_url(raw_url)
    if not video_url:
        raise ValueError("未能从视频号接口提取到视频地址")

    return ParsedVideo(
        title=fd.get("description", "") or parse_data.get("desc", "") or "微信视频号视频",
        author=ad.get("nickname", "") or parse_data.get("author", ""),
        author_avatar=_https(ad.get("headImgUrl", "") or parse_data.get("author_icon", "")),
        cover_url=_https(fd.get("coverUrl", "") or parse_data.get("cover_url", "")),
        video_url=video_url,
        source_url=share_url,
        ext="mp4",
        headers={
            "User-Agent": UA,
            "Referer": "https://channels.weixin.qq.com/",
        },
    )

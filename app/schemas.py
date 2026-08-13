"""API 请求 / 响应模型。"""
from __future__ import annotations

from pydantic import BaseModel, Field


class ParseRequest(BaseModel):
    url: str = Field(..., description="视频号分享链接，或包含链接的分享文案")


class VideoInfo(BaseModel):
    """对外暴露的视频信息（不含防盗链请求头）。"""

    title: str
    author: str
    author_avatar: str
    cover_url: str
    video_url: str
    ext: str = "mp4"


class ParseResponse(BaseModel):
    success: bool
    message: str
    data: VideoInfo | None = None


class DownloadRequest(BaseModel):
    url: str = Field(..., description="视频号分享链接")
    quality: str = "default"


class BatchDownloadRequest(BaseModel):
    urls: list[str] = Field(..., description="视频号链接列表")


class DownloadItem(BaseModel):
    url: str
    success: bool
    message: str
    file_path: str | None = None


class BatchDownloadResponse(BaseModel):
    success: bool
    message: str
    items: list[DownloadItem] = Field(default_factory=list)

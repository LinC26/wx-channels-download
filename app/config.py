"""配置加载：从环境变量 / .env 读取运行参数。

核心凭据 SPH_COOKIE 只从环境变量读取，不落盘到代码或日志。
"""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

# 加载项目根目录下的 .env
BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

APP_NAME = "wx-channels-download"
VERSION = "1.0.0"

DOWNLOAD_DIR = Path(os.getenv("DOWNLOAD_DIR", "downloads"))
if not DOWNLOAD_DIR.is_absolute():
    DOWNLOAD_DIR = BASE_DIR / DOWNLOAD_DIR

MAX_CONCURRENCY = int(os.getenv("MAX_CONCURRENCY", "3"))
PORT = int(os.getenv("PORT", "8000"))


def get_cookies() -> list[str]:
    """返回元宝登录 Cookie 列表（英文逗号分隔，支持多账号轮换）。"""
    raw = os.getenv("SPH_COOKIE", "")
    cookies = [c.strip() for c in raw.split(",") if c.strip()]
    return cookies


def has_cookie() -> bool:
    return bool(get_cookies())

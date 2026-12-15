"""百链索 (bailiansuo)：B 站合集 CC 字幕下载器。

一个把「B 站合集 -> 全部视频 -> 全部分 P 字幕」自动抓取、整理、归档的
命令行工具。仅依赖 Python 标准库。
"""
from __future__ import annotations

__version__ = "0.1.0"
__author__ = "CodeOfMe"
__license__ = "GPL-3.0-or-later"

from .net import HttpClient, BiliError
from .series import Video, Page, Subtitle, list_series_videos, fetch_video_pages
from .subtitles import (
    WbiSigner,
    fetch_subtitles,
    download_subtitle_json,
    json_to_srt,
    json_to_text,
    json_to_ass,
)
from .library import LibraryWriter, safe_name

__all__ = [
    "__version__",
    "HttpClient",
    "BiliError",
    "Video",
    "Page",
    "Subtitle",
    "list_series_videos",
    "fetch_video_pages",
    "WbiSigner",
    "fetch_subtitles",
    "download_subtitle_json",
    "json_to_srt",
    "json_to_text",
    "json_to_ass",
    "LibraryWriter",
    "safe_name",
]
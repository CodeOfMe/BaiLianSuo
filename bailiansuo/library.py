"""输出目录整理：把下载到的字幕按「视频/分 P」组织成清晰的目录树，
并生成索引与无字幕清单。

目录约定::

    <output>/
      00-索引.md
      _无字幕清单.md
      01-<视频标题>/
        P01-<分P标题>.<lang>.srt
        P01-<分P标题>.<lang>.txt   (可选)
      02-<视频标题>/
        ...
"""
from __future__ import annotations

import os
import re
import unicodedata
from typing import List

from .series import Video


def safe_name(name: str, maxlen: int = 80) -> str:
    """把标题转成文件系统安全的名字（保留中文，剔除非法字符，限长）。"""
    name = unicodedata.normalize("NFC", name)
    name = re.sub(r'[/\\:*?"<>|\n\r\t]', " ", name)
    name = re.sub(r"\s+", " ", name).strip(" .")
    if len(name) > maxlen:
        name = name[:maxlen].rstrip()
    return name or "untitled"


class LibraryWriter:
    """负责把枚举 + 下载结果写成目录树与索引。"""

    def __init__(self, base_dir: str, lib_name: str = "未命名合集") -> None:
        self.base_dir = base_dir
        self.lib_name = lib_name
        self.index_rows: List[str] = []
        self.missing_rows: List[str] = []
        self.total_pages = 0
        self.total_subs = 0

    def ensure_dir(self) -> None:
        os.makedirs(self.base_dir, exist_ok=True)

    def video_folder(self, idx: int, title: str) -> str:
        folder = os.path.join(self.base_dir, safe_name(f"{idx:02d}-{title}"))
        os.makedirs(folder, exist_ok=True)
        return folder

    def add_index_row(self, idx: int, title: str, bvid: str, n_pages: int, n_subs: int) -> None:
        link = f"[{title}](https://www.bilibili.com/video/{bvid})"
        self.index_rows.append(f"| {idx} | {link} | {n_pages} | {n_subs} |")

    def add_missing(self, title: str, bvid: str, page: int, part: str) -> None:
        self.missing_rows.append(
            f"- [{title}](https://www.bilibili.com/video/{bvid}/?p={page}) P{page} {part}"
        )

    def write_index(self, source_url: str, up_name: str = "") -> str:
        path = os.path.join(self.base_dir, "00-索引.md")
        lines = [
            f"# {self.lib_name} · CC 字幕索引",
            "",
            f"- 来源: {source_url}",
        ]
        if up_name:
            lines.append(f"- UP 主: {up_name}")
        lines += [
            f"- 视频数: {len(self.index_rows)}",
            f"- 分 P 总数: {self.total_pages}",
            f"- 已下载字幕: {self.total_subs}",
            f"- 无字幕分 P: {self.total_pages - self.total_subs}（见 _无字幕清单.md）",
            "",
            "| # | 视频 | 分 P 数 | 已下载字幕 |",
            "|---|---|---|---|",
        ]
        lines += self.index_rows
        lines += [
            "",
            "> 字幕由「百链索」(bailiansuo) 下载。ai-zh 等为 B 站 AI 生成字幕，",
            "> 可能存在识别误差；官方上传字幕更准确。",
            "",
        ]
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        return path

    def write_missing(self) -> str:
        path = os.path.join(self.base_dir, "_无字幕清单.md")
        lines = ["# 无 CC 字幕的分 P 清单", ""]
        if self.missing_rows:
            lines += self.missing_rows
        else:
            lines.append("（全部分 P 都有字幕）")
        lines.append("")
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        return path
"""合集（series / season）枚举：把一个 B 站合集展开成有序的视频列表。

B 站的合集接口行为有几个坑，本模块逐一规避：

1. ``seasons_archives_list`` 对部分合集返回 -400，不可靠，弃用。
2. ``seasons_series_list`` 单页最多回 6 个视频（与 page_size 无关），
   因此必须按 ``meta.total`` 翻页拼接，直到凑齐全部。
3. 部分合集的实际视频数与 ``meta.total`` 不一致（UP 主增删过视频），
   所以以「翻到没有新视频为止」为准，并对 total 做交叉校验与告警。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from .net import HttpClient, build_query

SERIES_LIST_API = "https://api.bilibili.com/x/polymer/web-space/seasons_series_list"
VIEW_API = "https://api.bilibili.com/x/web-interface/view"


@dataclass
class Video:
    """合集中的一个视频（可能含多个分 P）。"""

    bvid: str
    title: str
    aid: Optional[int] = None
    pubdate: Optional[int] = None
    # 运行期填充：该视频的分 P 列表与字幕信息
    pages: List["Page"] = field(default_factory=list)


@dataclass
class Page:
    """视频的一个分 P。"""

    page: int
    cid: int
    part: str
    duration: int = 0
    # 该分 P 可用的字幕轨道
    subtitles: List["Subtitle"] = field(default_factory=list)


@dataclass
class Subtitle:
    """一条 CC / AI 字幕轨道。"""

    lan: str
    lan_doc: str
    url: str


def parse_series_url(url: str) -> "tuple[int, int]":
    """从合集 URL 中解析出 (mid, series_id)。

    支持形如::

        https://space.bilibili.com/<mid>/lists/<series_id>?type=series
        https://space.bilibili.com/<mid>/lists/<series_id>?type=season
    """
    import re

    m = re.search(r"space\.bilibili\.com/(\d+)/lists/(\d+)", url)
    if not m:
        raise ValueError(f"无法从 URL 解析合集 ID: {url}")
    return int(m.group(1)), int(m.group(2))


def _fetch_series_page(client: HttpClient, mid: int, series_id: int, page_num: int):
    """拉取一页 seasons_series_list，返回匹配 series_id 的 (meta, archives)。"""
    query = build_query(
        {
            "mid": mid,
            "series_id": series_id,
            "page_num": page_num,
            "page_size": 20,
        }
    )
    referer = f"https://space.bilibili.com/{mid}/lists/{series_id}?type=series"
    data = client.get_api(f"{SERIES_LIST_API}?{query}", referer=referer)
    series_list = (
        data.get("data", {}).get("items_lists", {}).get("series_list", []) or []
    )
    for s in series_list:
        meta = s.get("meta", {})
        if str(meta.get("series_id")) == str(series_id):
            return meta, s.get("archives", []) or []
    return None, []


def list_series_videos(
    client: HttpClient, mid: int, series_id: int, verbose: bool = False
) -> List[Video]:
    """枚举合集下的全部视频，保持合集原始顺序。

    seasons_series_list 每页至多回 6 条，因此循环翻页直至取满 total 或
    连续多页无新增。
    """
    videos: List[Video] = []
    seen = set()
    meta = None
    page_num = 1
    empty_streak = 0
    while True:
        page_meta, archives = _fetch_series_page(client, mid, series_id, page_num)
        if page_meta is not None and meta is None:
            meta = page_meta
        added = 0
        for a in archives:
            bvid = a.get("bvid")
            if not bvid or bvid in seen:
                continue
            seen.add(bvid)
            videos.append(
                Video(
                    bvid=bvid,
                    title=a.get("title", ""),
                    aid=a.get("aid"),
                    pubdate=a.get("pubdate"),
                )
            )
            added += 1
        total = (meta or {}).get("total")
        if verbose:
            print(f"  第 {page_num} 页: 新增 {added} 个视频")
        if added == 0:
            empty_streak += 1
            # 连续 2 页无新增即认为取完（防止 total 不准导致死循环）
            if empty_streak >= 2:
                break
        else:
            empty_streak = 0
        if total is not None and len(videos) >= total:
            break
        if not archives:
            break
        page_num += 1
        if page_num > 100:  # 安全上限
            break

    if meta is not None:
        total = meta.get("total")
        if total is not None and total != len(videos):
            if verbose:
                print(
                    f"  [提示] 合集标称 {total} 个视频，实际枚举到 {len(videos)} 个"
                    f"（可能有视频已失效或被移除）"
                )
    return videos


def fetch_video_pages(client: HttpClient, video: Video, verbose: bool = False) -> None:
    """用 view 接口拉取一个视频的全部分 P（含 cid），填充 video.pages。"""
    referer = f"https://www.bilibili.com/video/{video.bvid}"
    data = client.get_api(f"{VIEW_API}?bvid={video.bvid}", referer=referer)
    d = data.get("data", {})
    video.aid = d.get("aid", video.aid)
    video.pages = []
    for p in d.get("pages", []) or []:
        video.pages.append(
            Page(
                page=p.get("page", 0),
                cid=p.get("cid", 0),
                part=p.get("part", ""),
                duration=p.get("duration", 0),
            )
        )
    if verbose:
        print(f"  {video.bvid}: {len(video.pages)} 个分 P")
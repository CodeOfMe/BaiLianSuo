"""字幕探测与下载。

B 站字幕分两类：

- 官方上传字幕（``lan`` 如 ``zh-CN``、``en-US`` 等）。
- AI 生成字幕（``lan`` 以 ``ai-`` 开头，如 ``ai-zh``）。

两者都挂在 ``player/wbi/v2`` 接口的 ``data.subtitle.subtitles`` 下，但该接口
需要 **WBI 签名**（``w_rid``）才会在未登录时返回完整字幕列表；不带签名或
未登录时往往返回空数组。本模块实现 WBI 签名，并支持可选 Cookie 以解锁
完整 AI 字幕。

字幕正文是一个 JSON（``body`` 数组，每项含 ``from``/``to``/``content``），
本模块提供转换为 SRT / ASS / 纯文本的能力。
"""
from __future__ import annotations

import hashlib
import time
import urllib.parse
from typing import List, Optional

from .net import HttpClient, BiliError, build_query
from .series import Page, Subtitle, Video

PLAYER_WBI_V2 = "https://api.bilibili.com/x/player/wbi/v2"
NAV_API = "https://api.bilibili.com/x/web-interface/nav"

# WBI 混淆表（长期稳定）
MIXIN_KEY_ENC_TAB = [
    46, 47, 18, 2, 53, 8, 23, 32, 15, 50, 10, 31, 58, 3, 45, 35, 27, 43, 5,
    49, 33, 9, 42, 19, 29, 28, 14, 39, 12, 38, 41, 13, 37, 48, 7, 16, 24,
    40, 61, 26, 31, 60, 20, 22, 52, 21, 30, 44, 11, 59, 56, 62, 51, 36,
    34, 6, 55, 25, 17, 1, 57, 54, 7, 36,
]


def _mixin_key(raw: str) -> str:
    return "".join(raw[i] for i in MIXIN_KEY_ENC_TAB if i < len(raw))[:32]


class WbiSigner:
    """按需拉取并缓存 WBI 签名密钥。"""

    def __init__(self, client: HttpClient) -> None:
        self._client = client
        self._key: Optional[str] = None

    def _ensure_key(self) -> str:
        if self._key:
            return self._key
        data = self._client.get_api(NAV_API, referer="https://www.bilibili.com/")
        img = data["data"]["wbi_img"]["img_url"].rsplit("/", 1)[1].split(".")[0]
        sub = data["data"]["wbi_img"]["sub_url"].rsplit("/", 1)[1].split(".")[0]
        self._key = _mixin_key(img + sub)
        return self._key

    def sign(self, params: dict) -> str:
        """给参数字典加 ``wts`` 与 ``w_rid``，返回完整 query string。"""
        key = self._ensure_key()
        p = dict(params)
        p["wts"] = int(time.time())
        q = urllib.parse.urlencode(sorted(p.items()))
        p["w_rid"] = hashlib.md5((q + key).encode()).hexdigest()
        return urllib.parse.urlencode(p)


def fetch_subtitles(
    client: HttpClient,
    video: Video,
    page: Page,
    signer: WbiSigner,
    cookie_jct: Optional[str] = None,
) -> List[Subtitle]:
    """查询一个分 P 可用的字幕轨道（就地写入 page.subtitles 并返回）。"""
    referer = f"https://www.bilibili.com/video/{video.bvid}/?p={page.page}"
    params = {"aid": video.aid, "cid": page.cid, "bvid": video.bvid}
    if cookie_jct:
        params["csrf"] = cookie_jct
    query = signer.sign(params)
    data = client.get_api(f"{PLAYER_WBI_V2}?{query}", referer=referer)
    subs: List[Subtitle] = []
    block = (data.get("data") or {}).get("subtitle") or {}
    for s in block.get("subtitles") or []:
        url = s.get("subtitle_url") or ""
        if url.startswith("//"):
            url = "https:" + url
        subs.append(
            Subtitle(
                lan=s.get("lan", ""),
                lan_doc=s.get("lan_doc", "") or s.get("lan_doc", ""),
                url=url,
            )
        )
    page.subtitles = subs
    return subs


def download_subtitle_json(client: HttpClient, sub: Subtitle) -> dict:
    """下载字幕正文 JSON。AI 字幕直链通常无需登录，但带 Referer 更稳。"""
    return client.get_json(sub.url, referer="https://www.bilibili.com/")


def _fmt_ts(seconds: float) -> str:
    """秒 -> SRT 时间戳 HH:MM:SS,mmm"""
    if seconds < 0:
        seconds = 0.0
    ms = int(round(seconds * 1000))
    h, ms = divmod(ms, 3600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def json_to_srt(body: list) -> str:
    """把字幕 JSON 的 body 数组转成 SRT 文本。"""
    lines: List[str] = []
    idx = 1
    for item in body:
        content = (item.get("content") or "").strip()
        if not content:
            continue
        start = float(item.get("from", 0.0))
        end = float(item.get("to", start))
        lines.append(str(idx))
        lines.append(f"{_fmt_ts(start)} --> {_fmt_ts(end)}")
        lines.append(content)
        lines.append("")
        idx += 1
    return "\n".join(lines) + ("\n" if lines else "")


def json_to_text(body: list) -> str:
    """把字幕 JSON 转成纯文本（每句一行，便于检索/喂给 LLM）。"""
    out: List[str] = []
    for item in body:
        content = (item.get("content") or "").strip()
        if content:
            out.append(content)
    return "\n".join(out) + ("\n" if out else "")


def json_to_ass(body: list, title: str = "百链索") -> str:
    """把字幕 JSON 转成 ASS 字幕（可被主流播放器直接加载）。"""
    header = "\n".join(
        [
            "[Script Info]",
            f"Title: {title}",
            "ScriptType: v4.00+",
            "WrapStyle: 0",
            "PlayResX: 1280",
            "PlayResY: 720",
            "",
            "[V4+ Styles]",
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
            "Style: Default,Microsoft YaHei,48,&H00FFFFFF,&H000000FF,&H00000000,&H80000000,0,0,0,0,100,100,0,0,1,2,0,2,10,10,30,1",
            "",
            "[Events]",
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        ]
    )
    events: List[str] = []
    for item in body:
        content = (item.get("content") or "").strip()
        if not content:
            continue
        start = _ass_ts(float(item.get("from", 0.0)))
        end = _ass_ts(float(item.get("to", 0.0)))
        text = content.replace("\n", "\\N")
        events.append(f"Dialogue: 0,{start},{end},Default,,0,0,0,,{text}")
    return header + "\n" + "\n".join(events) + "\n"


def _ass_ts(seconds: float) -> str:
    """秒 -> ASS 时间戳 H:MM:SS.cc"""
    if seconds < 0:
        seconds = 0.0
    cs = int(round(seconds * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"
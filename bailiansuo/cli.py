"""百链索命令行入口。

把「B 站合集 URL -> 枚举视频 -> 探测字幕 -> 下载 -> 整理归档」串成一条
可复现的流水线。

用法示例::

    # 下载一个合集的全部 CC 字幕（SRT），输出到 ./字幕库
    bailiansuo "https://space.bilibili.com/305597775/lists/1844582?type=series" -o ./字幕库

    # 同时导出纯文本（便于检索 / 喂给 LLM）
    bailiansuo <url> -o ./字幕库 --formats srt txt

    # 带登录 Cookie 以解锁完整 AI 字幕
    bailiansuo <url> -o ./字幕库 --cookie "SESSDATA=xxx; bili_jct=yyy"

    # 只看不下载（dry-run），先统计哪些分 P 有字幕
    bailiansuo <url> --dry-run
"""
from __future__ import annotations

import argparse
import os
import sys
from typing import List, Optional

from . import __version__
from .net import HttpClient, BiliError
from .series import list_series_videos, fetch_video_pages, parse_series_url
from .subtitles import (
    WbiSigner,
    fetch_subtitles,
    download_subtitle_json,
    json_to_srt,
    json_to_text,
    json_to_ass,
)
from .library import LibraryWriter, safe_name

FORMATS = ("srt", "ass", "txt")


def _extract_cookie_jct(cookie: Optional[str]) -> Optional[str]:
    """从 cookie 串里挑出 bili_jct（csrf），用于字幕接口。"""
    if not cookie:
        return None
    for part in cookie.split(";"):
        part = part.strip()
        if part.startswith("bili_jct="):
            return part.split("=", 1)[1]
    return None


def _load_cookie(args) -> Optional[str]:
    if args.cookie:
        return args.cookie
    if args.cookie_file:
        with open(args.cookie_file, "r", encoding="utf-8") as f:
            return f.read().strip()
    if args.cookie_from_browser:
        return _cookie_from_browser(args.cookie_from_browser)
    return None


def _cookie_from_browser(browser: str) -> Optional[str]:
    """尽力从本地浏览器读取 B 站 cookie（不引第三方库，读常见路径）。"""
    home = os.path.expanduser("~")
    candidates = {
        "chrome": "~/Library/Application Support/Google/Chrome/Default/Cookies",
        "safari": "~/Library/Cookies/Cookies.binarycookies",
    }
    # 浏览器 cookie 多为二进制，这里仅提示用户改用 --cookie
    sys.stderr.write(
        f"[提示] 从浏览器自动读取 cookie 较复杂，建议直接用 --cookie 或 --cookie-file。\n"
    )
    return None


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="bailiansuo",
        description="百链索：B 站合集 CC 字幕批量下载与归档工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    p.add_argument("url", help="B 站合集 URL（space.bilibili.com/<mid>/lists/<id>）")
    p.add_argument(
        "-o", "--output", default="./bilibili-subtitles",
        help="输出目录（默认 ./bilibili-subtitles）",
    )
    p.add_argument(
        "--name", default=None,
        help="字幕库名称（默认用合集名或合集 ID）",
    )
    p.add_argument(
        "--formats", default="srt",
        help=f"导出格式，可多选，逗号分隔，可选: {','.join(FORMATS)}（默认 srt）",
    )
    p.add_argument(
        "--langs", default=None,
        help="只下载指定语言的字幕，逗号分隔（如 ai-zh,zh-CN）。默认下载全部可用字幕。",
    )
    p.add_argument(
        "--cookie", default=None, help="B 站 cookie 字符串（解锁完整 AI 字幕）",
    )
    p.add_argument("--cookie-file", default=None, help="包含 cookie 的文件路径")
    p.add_argument(
        "--cookie-from-browser", default=None, choices=["chrome", "safari"],
        help="尝试从指定浏览器读取 cookie",
    )
    p.add_argument(
        "--dry-run", action="store_true",
        help="只探测字幕、不下载，打印每个分 P 的可用字幕",
    )
    p.add_argument(
        "--overwrite", action="store_true", help="已存在的字幕文件也重新下载覆盖",
    )
    p.add_argument(
        "--delay", type=float, default=0.3,
        help="相邻请求的最小间隔秒数（默认 0.3，防风控）",
    )
    p.add_argument("--retries", type=int, default=5, help="单请求重试次数（默认 5）")
    p.add_argument("--timeout", type=float, default=15.0, help="单请求超时秒数")
    p.add_argument("-v", "--verbose", action="store_true", help="打印详细过程")
    p.add_argument("--version", action="version", version=f"bailiansuo {__version__}")
    return p


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)

    formats = [f.strip().lower() for f in args.formats.split(",") if f.strip()]
    for f in formats:
        if f not in FORMATS:
            sys.stderr.write(f"[错误] 未知格式: {f}（可选 {','.join(FORMATS)}）\n")
            return 2
    langs = None
    if args.langs:
        langs = [x.strip() for x in args.langs.split(",") if x.strip()]

    try:
        mid, series_id = parse_series_url(args.url)
    except ValueError as e:
        sys.stderr.write(f"[错误] {e}\n")
        return 2

    cookie = _load_cookie(args)
    cookie_jct = _extract_cookie_jct(cookie)
    client = HttpClient(
        cookie=cookie,
        timeout=args.timeout,
        retries=args.retries,
        min_interval=args.delay,
    )
    signer = WbiSigner(client)

    sys.stderr.write(f"[1/4] 枚举合集 (mid={mid}, series_id={series_id}) ...\n")
    try:
        videos = list_series_videos(client, mid, series_id, verbose=args.verbose)
    except BiliError as e:
        sys.stderr.write(f"[错误] 枚举合集失败: {e}\n")
        return 1
    if not videos:
        sys.stderr.write("[错误] 合集下没有视频\n")
        return 1
    sys.stderr.write(f"      共 {len(videos)} 个视频\n")

    lib_name = args.name or f"合集{series_id}"
    writer = LibraryWriter(args.output, lib_name=lib_name)
    writer.ensure_dir()

    if args.dry_run:
        sys.stderr.write("[2/4] dry-run：探测字幕 ...\n")
        for i, video in enumerate(videos, 1):
            fetch_video_pages(client, video, verbose=args.verbose)
            for page in video.pages:
                try:
                    subs = fetch_subtitles(client, video, page, signer, cookie_jct)
                except BiliError as e:
                    sys.stderr.write(f"  {video.bvid} P{page.page}: 探测失败 {e}\n")
                    continue
                lan_list = ",".join(s.lan for s in subs) or "（无）"
                mark = "OK " if subs else "-- "
                sys.stderr.write(f"  {mark}{video.bvid} P{page.page} [{lan_list}] {page.part}\n")
        sys.stderr.write("[完成] dry-run 结束\n")
        return 0

    sys.stderr.write("[2/4] 拉取分 P 与字幕元信息 ...\n")
    sys.stderr.write("[3/4] 下载字幕 ...\n")
    for i, video in enumerate(videos, 1):
        try:
            fetch_video_pages(client, video, verbose=args.verbose)
        except BiliError as e:
            sys.stderr.write(f"  [跳过] {video.bvid} 拉取分 P 失败: {e}\n")
            continue
        folder = writer.video_folder(i, video.title)
        video_sub_count = 0
        for page in video.pages:
            try:
                subs = fetch_subtitles(client, video, page, signer, cookie_jct)
            except BiliError as e:
                sys.stderr.write(f"  [跳过] {video.bvid} P{page.page}: {e}\n")
                continue
            # 语言过滤
            if langs:
                subs = [s for s in subs if s.lan in langs]
            writer.total_pages += 1
            if not subs:
                writer.add_missing(video.title, video.bvid, page.page, page.part)
                continue
            base = f"P{page.page:02d}-{safe_name(page.part, 60)}"
            for sub in subs:
                try:
                    data = download_subtitle_json(client, sub)
                except BiliError as e:
                    sys.stderr.write(f"  [失败] {video.bvid} P{page.page} {sub.lan}: {e}\n")
                    continue
                body = data.get("body", []) if isinstance(data, dict) else []
                wrote = False
                for ext in formats:
                    out_path = os.path.join(folder, f"{base}.{sub.lan}.{ext}")
                    if os.path.exists(out_path) and not args.overwrite:
                        wrote = True
                        continue
                    _write_variant(out_path, ext, body, video.title, page)
                    wrote = True
                    if args.verbose:
                        sys.stderr.write(f"  [已存] {out_path}\n")
                if wrote:
                    video_sub_count += 1
                    writer.total_subs += 1
        writer.add_index_row(i, video.title, video.bvid, len(video.pages), video_sub_count)
        sys.stderr.write(
            f"  [{i}/{len(videos)}] {video.title} -> {video_sub_count} 个字幕\n"
        )

    sys.stderr.write("[4/4] 生成索引 ...\n")
    idx = writer.write_index(args.url)
    miss = writer.write_missing()
    sys.stderr.write(
        f"[完成] 共 {writer.total_pages} 个分 P，下载 {writer.total_subs} 个字幕\n"
    )
    sys.stderr.write(f"  索引: {idx}\n  清单: {miss}\n")
    return 0


def _write_variant(path: str, ext: str, body: list, title: str, page) -> None:
    if ext == "srt":
        content = json_to_srt(body)
    elif ext == "ass":
        content = json_to_ass(body, title=f"{title} P{page.page}")
    elif ext == "txt":
        content = json_to_text(body)
    else:
        content = json_to_srt(body)
        ext = "srt"
        path = os.path.splitext(path)[0] + ".srt"
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)


if __name__ == "__main__":
    raise SystemExit(main())
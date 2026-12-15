"""网络层：带重试、限速与代理支持的 HTTP 客户端。

百链索只依赖标准库，避免安装体积。所有对 B 站的请求都经过本模块，
统一处理 UA、Referer、Cookie、退避重试与 SSL 抖动。
"""
from __future__ import annotations

import gzip
import json
import random
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, Optional

DEFAULT_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


class BiliError(RuntimeError):
    """B 站接口返回业务错误（code != 0）或网络彻底失败。"""


class HttpClient:
    """极简 HTTP 客户端：GET + JSON 解析 + 退避重试。

    - 自动附加浏览器 UA 与 Referer，降低被风控概率。
    - 对 SSL 抖动 / 5xx / 429 做指数退避重试。
    - 支持传入 Cookie 字符串（登录态可解锁 AI 字幕等）。
    """

    def __init__(
        self,
        cookie: Optional[str] = None,
        timeout: float = 15.0,
        retries: int = 5,
        backoff: float = 1.0,
        min_interval: float = 0.0,
        ua: str = DEFAULT_UA,
    ) -> None:
        self.cookie = cookie
        self.timeout = timeout
        self.retries = max(1, retries)
        self.backoff = backoff
        self.min_interval = min_interval
        self.ua = ua
        self._last = 0.0

    def _throttle(self) -> None:
        if self.min_interval > 0:
            wait = self.min_interval - (time.monotonic() - self._last)
            if wait > 0:
                time.sleep(wait)
        self._last = time.monotonic()

    def _headers(self, referer: str) -> Dict[str, str]:
        h = {
            "User-Agent": self.ua,
            "Referer": referer,
            "Accept": "application/json, text/plain, */*",
            "Accept-Encoding": "gzip",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        }
        if self.cookie:
            h["Cookie"] = self.cookie
        return h

    def get_bytes(self, url: str, referer: str = "https://www.bilibili.com/") -> bytes:
        """GET 一个 URL，返回解压后的字节。带重试。"""
        last_exc: Optional[Exception] = None
        for attempt in range(self.retries):
            self._throttle()
            req = urllib.request.Request(url, headers=self._headers(referer))
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    raw = resp.read()
                    if resp.headers.get("Content-Encoding") == "gzip" or raw[:2] == b"\x1f\x8b":
                        try:
                            raw = gzip.decompress(raw)
                        except OSError:
                            pass
                    return raw
            except (urllib.error.URLError, ConnectionError, OSError) as exc:
                last_exc = exc
                sleep = self.backoff * (2 ** attempt) + random.uniform(0, 0.5)
                time.sleep(min(sleep, 30.0))
        raise BiliError(f"请求失败（已重试 {self.retries} 次）: {url}\n{last_exc}")

    def get_json(self, url: str, referer: str = "https://www.bilibili.com/") -> Any:
        """GET 一个返回 JSON 的 URL，解析为 Python 对象。"""
        raw = self.get_bytes(url, referer)
        try:
            return json.loads(raw.decode("utf-8", "replace"))
        except json.JSONDecodeError as exc:
            raise BiliError(f"响应不是合法 JSON: {url}\n{exc}") from exc

    def get_api(
        self,
        url: str,
        referer: str = "https://www.bilibili.com/",
        expect_ok: bool = True,
    ) -> Any:
        """GET B 站 API 并校验 code==0。expect_ok=False 时原样返回。"""
        data = self.get_json(url, referer)
        if expect_ok and isinstance(data, dict):
            code = data.get("code")
            if code != 0:
                raise BiliError(
                    f"B 站接口返回错误 code={code} message={data.get('message')} url={url}"
                )
        return data


def build_query(params: Dict[str, Any]) -> str:
    """构造 URL query string（跳过 None 值）。"""
    clean = {k: v for k, v in params.items() if v is not None}
    return urllib.parse.urlencode(clean)
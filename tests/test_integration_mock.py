"""集成测试：用本地 HTTP mock 验证百链索完整流水线（不依赖外网）。

覆盖：合集枚举 -> 分 P 拉取 -> 字幕探测 -> 下载 -> 多格式导出 -> 目录整理。
含「部分分 P 无字幕」「标题含非法字符」等边界情况。
"""
from __future__ import annotations

import http.server
import json
import os
import shutil
import socketserver
import sys
import tempfile
import threading
import unittest
from urllib.parse import parse_qs

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

PORT = 8765
BASE = f"http://127.0.0.1:{PORT}"

VIDEOS = {
    "BV1TEST001": {
        "aid": 1,
        "title": "测试视频一",
        "pages": [
            {"page": 1, "cid": 101, "part": "第一课", "duration": 60},
            {"page": 2, "cid": 102, "part": "第二课", "duration": 60},
        ],
    },
    "BV1TEST002": {
        "aid": 2,
        "title": "测试视频二/含:非法字符",
        "pages": [
            {"page": 1, "cid": 201, "part": "导论", "duration": 30},
        ],
    },
}
# (bvid, cid) -> lan 或 None（无字幕）
SUBMAP = {
    ("BV1TEST001", 101): "ai-zh",
    ("BV1TEST001", 102): None,
    ("BV1TEST002", 201): "ai-zh",
}
SUB_BODY = [
    {"from": 0.0, "to": 1.0, "content": "你好"},
    {"from": 1.0, "to": 2.0, "content": "世界"},
]


class _Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, obj):
        data = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = self.path.split("?")[0]
        q = self.path.split("?")[1] if "?" in self.path else ""
        params = parse_qs(q)
        if path == "/nav":
            self._send(
                {
                    "code": 0,
                    "data": {
                        "wbi_img": {
                            "img_url": "https://x/7cd084941338484aaeb10b01b67e87d3.jpg",
                            "sub_url": "https://y/4932cbd016ea42cd90a49cf02c300edf.jpg",
                        }
                    },
                }
            )
        elif path == "/series":
            self._send(
                {
                    "code": 0,
                    "data": {
                        "items_lists": {
                            "series_list": [
                                {
                                    "meta": {"series_id": 1844582, "total": 2},
                                    "archives": [
                                        {"bvid": "BV1TEST001", "title": "测试视频一", "aid": 1, "pubdate": 0},
                                        {"bvid": "BV1TEST002", "title": "测试视频二/含:非法字符", "aid": 2, "pubdate": 0},
                                    ],
                                }
                            ]
                        }
                    },
                }
            )
        elif path == "/view":
            bv = params.get("bvid", [None])[0]
            v = VIDEOS.get(bv)
            if not v:
                self._send({"code": -404, "message": "nf"})
            else:
                self._send({"code": 0, "data": {"aid": v["aid"], "title": v["title"], "pages": v["pages"]}})
        elif path == "/player":
            cid = int(params.get("cid", [0])[0])
            bv = params.get("bvid", [None])[0]
            lan = SUBMAP.get((bv, cid))
            subs = []
            if lan:
                subs = [{"lan": lan, "lan_doc": "中文", "subtitle_url": f"{BASE}/sub?cid={cid}"}]
            self._send({"code": 0, "data": {"subtitle": {"subtitles": subs}}})
        elif path == "/sub":
            self._send({"body": SUB_BODY})
        else:
            self._send({"code": -404})


class TestIntegrationMock(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        socketserver.TCPServer.allow_reuse_address = True
        cls.httpd = socketserver.TCPServer(("127.0.0.1", PORT), _Handler)
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

        from bailiansuo import series, subtitles

        # 记录原值以便 tearDown 恢复
        cls._orig = {
            "series.SERIES_LIST_API": series.SERIES_LIST_API,
            "series.VIEW_API": series.VIEW_API,
            "subtitles.PLAYER_WBI_V2": subtitles.PLAYER_WBI_V2,
            "subtitles.NAV_API": subtitles.NAV_API,
        }
        series.SERIES_LIST_API = f"{BASE}/series"
        series.VIEW_API = f"{BASE}/view"
        subtitles.PLAYER_WBI_V2 = f"{BASE}/player"
        subtitles.NAV_API = f"{BASE}/nav"

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        from bailiansuo import series, subtitles

        series.SERIES_LIST_API = cls._orig["series.SERIES_LIST_API"]
        series.VIEW_API = cls._orig["series.VIEW_API"]
        subtitles.PLAYER_WBI_V2 = cls._orig["subtitles.PLAYER_WBI_V2"]
        subtitles.NAV_API = cls._orig["subtitles.NAV_API"]

    def test_full_pipeline(self):
        from bailiansuo.cli import main as cli_main

        outdir = tempfile.mkdtemp(prefix="bls_test_")
        self.addCleanup(shutil.rmtree, outdir, ignore_errors=True)
        url = "https://space.bilibili.com/305597775/lists/1844582?type=series"
        rc = cli_main([url, "-o", outdir, "--delay", "0", "--formats", "srt,txt"])
        self.assertEqual(rc, 0)

        srt = txt = 0
        for _, _, files in os.walk(outdir):
            for f in files:
                if f.endswith(".srt"):
                    srt += 1
                elif f.endswith(".txt"):
                    txt += 1
        # 3 个分 P 中 2 个有字幕，每个导出 srt+txt
        self.assertEqual(srt, 2)
        self.assertEqual(txt, 2)
        self.assertTrue(os.path.exists(os.path.join(outdir, "00-索引.md")))
        self.assertTrue(os.path.exists(os.path.join(outdir, "_无字幕清单.md")))

        # 无字幕的分 P 应出现在清单里
        with open(os.path.join(outdir, "_无字幕清单.md"), encoding="utf-8") as f:
            missing = f.read()
        self.assertIn("第二课", missing)

        # 非法字符标题被安全化（不含 / 和 :）
        folders = [d for d in os.listdir(outdir) if os.path.isdir(os.path.join(outdir, d))]
        for name in folders:
            self.assertNotIn("/", name)
            self.assertNotIn(":", name)


if __name__ == "__main__":
    unittest.main()
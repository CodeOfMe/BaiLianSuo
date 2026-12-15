"""百链索单元测试（仅用标准库 unittest，无需额外依赖）。"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from bailiansuo.series import parse_series_url
from bailiansuo.library import safe_name, LibraryWriter
from bailiansuo.subtitles import (
    json_to_srt,
    json_to_text,
    json_to_ass,
    _fmt_ts,
    _ass_ts,
    _mixin_key,
)


class TestParseSeriesUrl(unittest.TestCase):
    def test_series(self):
        mid, sid = parse_series_url(
            "https://space.bilibili.com/305597775/lists/1844582?type=series"
        )
        self.assertEqual(mid, 305597775)
        self.assertEqual(sid, 1844582)

    def test_season(self):
        mid, sid = parse_series_url(
            "https://space.bilibili.com/123/lists/456?type=season"
        )
        self.assertEqual((mid, sid), (123, 456))

    def test_invalid(self):
        with self.assertRaises(ValueError):
            parse_series_url("https://www.bilibili.com/video/BV1xx")


class TestSafeName(unittest.TestCase):
    def test_strips_illegal(self):
        self.assertEqual(safe_name('a/b\\c:d*e?"<>|f'), "a b c d e f")

    def test_truncates(self):
        self.assertEqual(len(safe_name("x" * 200, maxlen=50)), 50)

    def test_keeps_chinese(self):
        self.assertIn("中文", safe_name("中文标题"))

    def test_empty_fallback(self):
        self.assertEqual(safe_name("///"), "untitled")


class TestTimestamps(unittest.TestCase):
    def test_srt_ts(self):
        self.assertEqual(_fmt_ts(0), "00:00:00,000")
        self.assertEqual(_fmt_ts(1.5), "00:00:01,500")
        self.assertEqual(_fmt_ts(3661.25), "01:01:01,250")
        self.assertEqual(_fmt_ts(-1), "00:00:00,000")

    def test_ass_ts(self):
        self.assertEqual(_ass_ts(0), "0:00:00.00")
        self.assertEqual(_ass_ts(61.5), "0:01:01.50")
        self.assertEqual(_ass_ts(3661.25), "1:01:01.25")


class TestSubtitleConversion(unittest.TestCase):
    def _body(self):
        return [
            {"from": 0.0, "to": 1.0, "content": "第一句"},
            {"from": 1.0, "to": 2.5, "content": "第二句"},
            {"from": 2.5, "to": 3.0, "content": "   "},  # 空白应跳过
        ]

    def test_srt(self):
        srt = json_to_srt(self._body())
        self.assertIn("1\n00:00:00,000 --> 00:00:01,000\n第一句", srt)
        self.assertNotIn("   \n", srt)  # 空白句被跳过
        # 编号连续
        self.assertNotIn("3\n", srt.split("第二句")[1] if "第二句" in srt else "")

    def test_text(self):
        txt = json_to_text(self._body())
        self.assertEqual(txt, "第一句\n第二句\n")

    def test_ass(self):
        ass = json_to_ass(self._body(), title="测试")
        self.assertIn("[Script Info]", ass)
        self.assertIn("Dialogue: 0,0:00:00.00,0:00:01.00,Default,,0,0,0,,第一句", ass)


class TestWbiKey(unittest.TestCase):
    def test_mixin_key_length(self):
        raw = "7cd084941338484aaeb10b01b67e87d3" * 2
        key = _mixin_key(raw)
        self.assertEqual(len(key), 32)


class TestLibraryWriter(unittest.TestCase):
    def test_write_index_and_missing(self):
        with tempfile.TemporaryDirectory() as d:
            w = LibraryWriter(d, lib_name="测试库")
            w.ensure_dir()
            w.total_pages = 2
            w.total_subs = 1
            w.add_index_row(1, "视频A", "BV114514", 2, 1)
            w.add_missing("视频A", "BV114514", 2, "分P2")
            idx = w.write_index("https://space.bilibili.com/1/lists/2", up_name="UP")
            miss = w.write_missing()
            self.assertTrue(os.path.exists(idx))
            self.assertTrue(os.path.exists(miss))
            with open(idx, encoding="utf-8") as f:
                content = f.read()
            self.assertIn("测试库", content)
            self.assertIn("视频A", content)


if __name__ == "__main__":
    unittest.main()
# 百链索 BaiLianSuo

> B 站合集 CC 字幕批量下载与归档工具。**仅依赖 Python 标准库**，无需安装任何第三方包。

「百链索」把一条流水线走通：**合集 URL → 枚举全部视频 → 探测每个分 P 的字幕 → 下载 → 整理成带索引的目录树**。适合把整门 B 站课程的字幕一次性抓下来做阅读、检索、翻译或喂给大模型。

## 特性

- **整合集抓取**：给一个合集（series/season）链接，自动翻出全部视频，保持原始顺序。
- **分 P 级字幕**：逐分 P 探测可用字幕（官方 CC + AI 字幕），有则下、无则记入清单。
- **多格式导出**：`srt`（带时间轴，播放器可直接加载）、`ass`、`txt`（纯文本，便于检索/喂 LLM）。
- **结构化归档**：自动生成 `00-索引.md`（视频清单 + 字幕统计）与 `_无字幕清单.md`。
- **抗风控**：内置 WBI 签名、浏览器 UA/Referer、指数退避重试、请求限速。
- **零依赖**：只用 Python 标准库（`urllib`/`json`/`hashlib` 等），`pip` 安装后即用。

## 安装

```bash
# 方式一：pip 安装（推荐）
pip install git+https://github.com/CodeOfMe/BaiLianSuo.git

# 方式二：免安装，直接跑源码
git clone https://github.com/CodeOfMe/BaiLianSuo.git
cd BaiLianSuo
python3 -m bailiansuo --help
```

## 快速开始

```bash
# 1. 先 dry-run，看看哪些分 P 有字幕（不下载）
bailiansuo "https://space.bilibili.com/305597775/lists/1844582?type=series" --dry-run

# 2. 下载全部 CC 字幕为 SRT
bailiansuo "https://space.bilibili.com/305597775/lists/1844582?type=series" -o ./字幕库

# 3. 同时导出纯文本（便于检索）
bailiansuo "<合集URL>" -o ./字幕库 --formats srt txt

# 4. 只下中文 AI 字幕
bailiansuo "<合集URL>" -o ./字幕库 --langs ai-zh
```

> **关于 AI 字幕**：B 站的部分 AI 字幕需要登录态才可见。若 `--dry-run` 显示某视频无字幕，
> 但浏览器里能看到，请加 `--cookie`（见下）。

## 登录 Cookie（解锁完整 AI 字幕）

部分合集的 AI 字幕接口需要登录。浏览器登录 B 站后，从开发者工具复制 Cookie，
至少包含 `SESSDATA` 与 `bili_jct`：

```bash
bailiansuo "<合集URL>" -o ./字幕库 --cookie "SESSDATA=xxx; bili_jct=yyy"
# 或写入文件
echo "SESSDATA=xxx; bili_jct=yyy" > bili.cookie
bailiansuo "<合集URL>" -o ./字幕库 --cookie-file bili.cookie
```

## 命令行参数

| 参数 | 说明 |
|---|---|
| `url` | B 站合集 URL（`space.bilibili.com/<mid>/lists/<id>`） |
| `-o, --output` | 输出目录（默认 `./bilibili-subtitles`） |
| `--name` | 字幕库名称（用于索引标题） |
| `--formats` | 导出格式，逗号分隔：`srt` / `ass` / `txt`（默认 `srt`） |
| `--langs` | 只下指定语言，逗号分隔（如 `ai-zh,zh-CN`） |
| `--cookie` / `--cookie-file` | 提供登录 Cookie |
| `--dry-run` | 只探测字幕不下载 |
| `--overwrite` | 覆盖已存在的字幕文件 |
| `--delay` | 请求最小间隔秒数（默认 `0.3`） |
| `--retries` / `--timeout` | 重试次数 / 超时秒数 |
| `-v, --verbose` | 打印详细过程 |

## 输出结构

```
字幕库/
├── 00-索引.md            # 视频清单 + 字幕统计（含原视频链接）
├── _无字幕清单.md         # 没有 CC 字幕的分 P
├── 01-<视频标题>/
│   ├── P01-<分P标题>.ai-zh.srt
│   └── P02-<分P标题>.ai-zh.srt
└── 02-<视频标题>/
    └── ...
```

## 作为库使用

```python
from bailiansuo import HttpClient, WbiSigner, list_series_videos, fetch_video_pages, fetch_subtitles
from bailiansuo.series import parse_series_url

client = HttpClient(cookie="SESSDATA=...; bili_jct=...")
signer = WbiSigner(client)
mid, sid = parse_series_url("https://space.bilibili.com/305597775/lists/1844582?type=series")
for video in list_series_videos(client, mid, sid):
    fetch_video_pages(client, video)
    for page in video.pages:
        subs = fetch_subtitles(client, video, page, signer)
        print(video.bvid, page.page, [s.lan for s in subs])
```

## 运行测试

```bash
python3 -m unittest discover -s tests -v
```

## 常见问题

- **`--dry-run` 显示无字幕，但网页能看？** 加 `--cookie`（AI 字幕需登录态）。
- **合集视频数和页面标称不符？** B 站合集接口的 `total` 有时含已失效视频，百链索以实际枚举为准并在 verbose 模式下提示。
- **请求被限流（大量重试/超时）？** 增大 `--delay`（如 `--delay 1`）。

## 许可

[GPL-3.0-or-later](LICENSE) © CodeOfMe
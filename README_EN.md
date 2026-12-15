# BaiLianSuo 百链索

[中文](README.md) | English

> Batch downloader and archiver for Bilibili collection CC subtitles. **Stdlib only** — no third-party packages required.

BaiLianSuo runs one pipeline end to end: **collection URL → enumerate every video → probe subtitles per part → download → organize into an indexed directory tree**. Handy for pulling an entire Bilibili course's subtitles for reading, search, translation, or feeding into an LLM.

## Features

- **Whole-collection scraping**: point it at a series/season URL and it walks every video in order.
- **Per-part subtitles**: probes available tracks (official CC + AI) for each part; downloads what exists, logs the rest.
- **Multiple formats**: `srt` (timed, player-ready), `ass`, `txt` (plain text for search/LLM).
- **Structured archive**: auto-generates `00-index.md` (video list + subtitle stats) and `_missing.md`.
- **Anti-throttling**: built-in WBI signing, browser UA/Referer, exponential backoff, request throttling.
- **Zero dependencies**: Python standard library only.

## Install

```bash
# Option 1: pip (recommended)
pip install git+https://github.com/CodeOfMe/BaiLianSuo.git

# Option 2: run from source, no install
git clone https://github.com/CodeOfMe/BaiLianSuo.git
cd BaiLianSuo
python3 -m bailiansuo --help
```

## Quick start

```bash
# 1. Dry-run: see which parts have subtitles (no download)
bailiansuo "https://space.bilibili.com/305597775/lists/1844582?type=series" --dry-run

# 2. Download all CC subtitles as SRT
bailiansuo "https://space.bilibili.com/305597775/lists/1844582?type=series" -o ./subs

# 3. Also export plain text
bailiansuo "<collection-url>" -o ./subs --formats srt txt

# 4. Only Chinese AI subtitles
bailiansuo "<collection-url>" -o ./subs --langs ai-zh
```

> **On AI subtitles**: some Bilibili AI subtitles require a logged-in session.
> If `--dry-run` shows "no subtitle" but the web player shows one, pass `--cookie`.

## Login cookie (unlock full AI subtitles)

```bash
bailiansuo "<collection-url>" -o ./subs --cookie "SESSDATA=xxx; bili_jct=yyy"
# or from a file
echo "SESSDATA=xxx; bili_jct=yyy" > bili.cookie
bailiansuo "<collection-url>" -o ./subs --cookie-file bili.cookie
```

## CLI options

| Option | Description |
|---|---|
| `url` | Bilibili collection URL (`space.bilibili.com/<mid>/lists/<id>`) |
| `-o, --output` | Output directory (default `./bilibili-subtitles`) |
| `--name` | Library name (used as index title) |
| `--formats` | Comma-separated: `srt` / `ass` / `txt` (default `srt`) |
| `--langs` | Only these languages, comma-separated (e.g. `ai-zh,zh-CN`) |
| `--cookie` / `--cookie-file` | Provide login cookie |
| `--dry-run` | Probe only, no download |
| `--overwrite` | Re-download existing files |
| `--delay` | Min seconds between requests (default `0.3`) |
| `--retries` / `--timeout` | Retry count / timeout seconds |
| `-v, --verbose` | Verbose output |

## Output layout

```
subs/
├── 00-index.md           # video list + subtitle stats (with source links)
├── _missing.md           # parts without CC subtitles
├── 01-<video-title>/
│   ├── P01-<part-title>.ai-zh.srt
│   └── P02-<part-title>.ai-zh.srt
└── 02-<video-title>/
    └── ...
```

## Run tests

```bash
python3 -m unittest discover -s tests -v
```

## License

[GPL-3.0-or-later](LICENSE) © CodeOfMe
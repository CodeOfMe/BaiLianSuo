#!/usr/bin/env python3
"""百链索使用示例：下载一个 B 站合集的全部 CC 字幕。

直接运行::

    python3 examples/download_collection.py "https://space.bilibili.com/305597775/lists/1844582?type=series" -o ./output

等价于命令行::

    bailiansuo "<url>" -o ./output
"""
import os
import sys

# 让脚本在仓库内免安装运行
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from bailiansuo.cli import main

if __name__ == "__main__":
    if len(sys.argv) == 1:
        print(__doc__)
        print('请提供合集 URL，例如:')
        print('  python3 examples/download_collection.py '
              '"https://space.bilibili.com/305597775/lists/1844582?type=series" -o ./output')
        raise SystemExit(0)
    raise SystemExit(main())
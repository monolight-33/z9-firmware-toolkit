#!/usr/bin/env python3
"""Command-line builder for Z9 firmware (stable FINAL39_CLEAN).

Usage:
    python build.py Z_9_0532.bin [--out out/Z_9_0532.bin]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from z9patch import MODE, MODES, OFFICIAL_SHA256, PatchError, build


def main() -> int:
    ap = argparse.ArgumentParser(description="Z9 Firmware Toolkit (CLI) - FINAL39_CLEAN stable")
    ap.add_argument("official", nargs="?", help="官方 Z9 C5.32 固件 Z_9_0532.bin；省略时自动使用 official/Z_9_0532.bin")
    ap.add_argument("--mode", choices=sorted(MODES), default=MODE, help="版本（本工具只提供 final39）")
    ap.add_argument("--out", default=str(Path("out") / "Z_9_0532.bin"), help="输出文件")
    ap.add_argument("--list", action="store_true", help="列出可用版本")
    args = ap.parse_args()

    if args.list:
        for key, info in MODES.items():
            print(f"{key:12s} {info['label']}")
            print(f"             {info['description']}")
        return 0
    if not args.official:
        bundled = Path(__file__).resolve().parent / "official" / "Z_9_0532.bin"
        if bundled.is_file():
            args.official = str(bundled)
            print(f" - 自动使用 official/Z_9_0532.bin: {bundled}")
        else:
            ap.error("需要提供官方 Z_9_0532.bin 路径（或把官方固件放到 official/Z_9_0532.bin）")

    try:
        result = build(args.official, args.mode, args.out, progress=lambda m: print(" -", m))
    except PatchError as e:
        print(f"错误: {e}", file=sys.stderr)
        return 1

    print()
    print("生成并校验成功")
    print(f"  版本:     {MODES[args.mode]['label']}")
    print(f"  输出:     {result['output']}")
    print(f"  大小:     {result['output_size']} B")
    print(f"  SHA-256:  {result['output_sha256']}")
    print()
    print("刷机提示: 把输出的 Z_9_0532.bin 放到存储卡根目录再刷；")
    print("          官方固件参考 SHA-256:", OFFICIAL_SHA256)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

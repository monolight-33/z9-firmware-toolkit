#!/usr/bin/env python3
"""Z9 firmware patch format and applier.

A patch stores ONLY the bytes that differ from the official Nikon Z9 C5.32
firmware (no original firmware bytes).  The builder checks the SHA-256 of the
user-supplied official firmware before applying the patch and verifies the
output SHA-256 afterwards.
"""
from __future__ import annotations

import gzip
import hashlib
import os
import struct
from pathlib import Path

MAGIC = b"Z9PATCH1"
OFFICIAL_SIZE = 101_846_611
OFFICIAL_SHA256 = "2f13e75d38cd5b65da5b1f21a7828bc8a65ab17dc4c1b435b040ee62d2ed1d81"
PATCH_DIR = Path(__file__).resolve().parent / "patches"

MODES = {
    "final34": {
        "label": "真机验证版 FINAL34（VFT 不卡）",
        "patch": "final34.patch.gz",
        "output_size": 101_846_611,
        "output_sha256": "59463712dcce5193681f4a6867113cb34b3c7597a170455bc682bc58bb320e38",
        "description": "最后真机上机版本：进入 Video file type 页不卡；LT/Proxy 高亮仍回 HQ，ProRes 录制未修",
    },
    "final27_af": {
        "label": "真机验证版 FINAL27_AF（AF/Log/预拍）",
        "patch": "final27_af.patch.gz",
        "output_size": 101_846_611,
        "output_sha256": "03477ccb88578b73d84e57a7cf1658db3f22ae885578c2e4795786aaa532a1e1",
        "description": "真机验证最充分：五类 AF 5/5、Log 三档、C15/C30 RAW 预拍；新视频格式会回滚",
    },
    "stable": {
        "label": "离线候选 FINAL35（未真机反馈）",
        "patch": "final35_stable.patch.gz",
        "output_size": 101_846_611,
        "output_sha256": "d4db760c7bb625fadbe06952b614380f720d4049b3b57b96ce0309d9f1a275d3",
        "output_eg_sha256": "9cfbd759cccdb1fa5a0505790c04bf89e3afaca8c17f48032e96645700c3eeb4",
        "description": "FINAL34 + LT/Proxy 当前行高亮修复 + H.265 五档；仅 qemu 回归，未真机",
    },
    "experimental": {
        "label": "实验版 FINAL38（未真机验证）",
        "patch": "final38_experimental.patch.gz",
        "output_size": 101_846_611,
        "output_sha256": "0b90858664207ca70aa23c05fccf75d30dbc7855bf2018044cac7c6d760d753c",
        "output_eg_sha256": "aa6a8afb02e258486d5ea550c9f75478a15f030a3344a223280d5b3f1decfe80",
        "description": "FINAL35 + HN35 缓冲满续拍 + HN48 Detection 60/s（门控）；实验性，有风险",
    },
}


class PatchError(Exception):
    pass


def sha256_file(path: os.PathLike | str, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


def read_patch(path: os.PathLike | str) -> list[tuple[int, bytes]]:
    """Read a .patch.gz and return [(offset, new_bytes), ...]."""
    raw = gzip.decompress(Path(path).read_bytes())
    if raw[:8] != MAGIC:
        raise PatchError("补丁文件格式不正确（magic 不匹配）")
    if len(raw) < 12:
        raise PatchError("补丁文件被截断")
    count = struct.unpack_from("<I", raw, 8)[0]
    pos = 12
    runs: list[tuple[int, bytes]] = []
    last_end = -1
    for _ in range(count):
        if pos + 12 > len(raw):
            raise PatchError("补丁文件被截断（run 头）")
        offset, length = struct.unpack_from("<QI", raw, pos)
        pos += 12
        if pos + length > len(raw):
            raise PatchError("补丁文件被截断（run 数据）")
        if offset + length > OFFICIAL_SIZE:
            raise PatchError("补丁偏移超出固件长度")
        if offset < last_end:
            raise PatchError("补丁区间重叠")
        last_end = offset + length
        runs.append((offset, raw[pos : pos + length]))
        pos += length
    if pos != len(raw):
        raise PatchError("补丁文件含有多余数据")
    return runs


def apply_patch(base: bytes, runs: list[tuple[int, bytes]]) -> bytes:
    if len(base) != OFFICIAL_SIZE:
        raise PatchError(f"官方固件大小不符：{len(base)} != {OFFICIAL_SIZE}")
    out = bytearray(base)
    for offset, data in runs:
        out[offset : offset + len(data)] = data
    return bytes(out)


def validate_official(path: os.PathLike | str) -> tuple[int, str]:
    p = Path(path)
    if not p.is_file():
        raise PatchError("找不到官方固件文件")
    size = p.stat().st_size
    if size != OFFICIAL_SIZE:
        raise PatchError(
            f"文件大小不符：需要官方 Z_9_0532.bin（C5.32，{OFFICIAL_SIZE} 字节），"
            f"当前 {size} 字节"
        )
    digest = sha256_file(p)
    if digest != OFFICIAL_SHA256:
        raise PatchError(
            "SHA-256 不匹配：这不是官方 Z9 C5.32 固件（Z_9_0532.bin），或文件已损坏/被修改。"
        )
    return size, digest


def build(
    official_path: os.PathLike | str,
    mode: str,
    out_path: os.PathLike | str,
    progress=None,
) -> dict:
    if mode not in MODES:
        raise PatchError(f"未知版本：{mode}")
    info = MODES[mode]
    patch_path = PATCH_DIR / info["patch"]
    if not patch_path.is_file():
        raise PatchError(f"缺少补丁文件：{patch_path}")

    def step(msg: str):
        if progress:
            progress(msg)

    step("校验官方固件 SHA-256 ...")
    size, base_digest = validate_official(official_path)

    step("读取差异补丁 ...")
    runs = read_patch(patch_path)
    if progress:
        progress(f"应用补丁（{len(runs)} 个差异区间）...")
    base = Path(official_path).read_bytes()
    data = apply_patch(base, runs)

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, out)

    step("校验输出 SHA-256 ...")
    if out.stat().st_size != info["output_size"]:
        out.unlink(missing_ok=True)
        raise PatchError("输出大小校验失败")
    out_digest = sha256_file(out)
    if out_digest != info["output_sha256"]:
        out.unlink(missing_ok=True)
        raise PatchError("输出 SHA-256 校验失败（补丁或环境异常）")

    return {
        "mode": mode,
        "output": str(out),
        "output_size": out.stat().st_size,
        "output_sha256": out_digest,
        "base_sha256": base_digest,
        "base_size": size,
    }

#!/usr/bin/env python3
"""Unit-execute the H.265 tier stub (S_RATE @0x40B70100) against a payload image.

Proves: format gate (0x06000F06==3), tier clamp (0x06000F0E 1..5 -> 0..4),
tier table selection (0x40B72000 + k*0x800), 36-byte row copy and the tail
call into stock memcpy with the scaled row as source.
"""
import os, struct, sys
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm64_const import (UC_ARM64_REG_PC, UC_ARM64_REG_SP, UC_ARM64_REG_LR,
                                 UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_X2,
                                 UC_ARM64_REG_X8, UC_ARM64_REG_X9, UC_ARM64_REG_X29, UC_ARM64_REG_W0)

EG = open(os.environ.get("EG", "/root/fw/f19.eg.bin"), "rb").read()
BASE = 0x40160000
STUB = 0x40B70100
GET, MEMCPY = 0x403E74A8, 0x4127F880
RET = 0x400FF000
DST = 0xA0020000


def run(fmt, tier, row):
    uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    uc.mem_map(0x40000000, 0x06000000)
    uc.mem_map(0xA0000000, 0x00100000)
    uc.mem_write(BASE, EG)
    uc.mem_write(DST, b"\x00" * 0x40)
    uc.reg_write(UC_ARM64_REG_SP, 0x400FE000)
    uc.reg_write(UC_ARM64_REG_X29, 0x400FE000)
    uc.reg_write(UC_ARM64_REG_LR, RET)
    uc.reg_write(UC_ARM64_REG_X0, DST)
    uc.reg_write(UC_ARM64_REG_X9, row)
    seen = {}

    def hook(uc, addr, size, _):
        if addr == GET:
            w0 = uc.reg_read(UC_ARM64_REG_W0) & 0xFFFFFFFF
            val = fmt if w0 == 0x06000F06 else (tier if w0 == 0x06000F0E else 0)
            uc.reg_write(UC_ARM64_REG_W0, val)
            uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_LR))
        elif addr == MEMCPY:
            seen["x0"] = uc.reg_read(UC_ARM64_REG_X0)
            seen["x1"] = uc.reg_read(UC_ARM64_REG_X1)
            seen["x2"] = uc.reg_read(UC_ARM64_REG_X2)
            uc.reg_write(UC_ARM64_REG_PC, RET)

    uc.hook_add(UC_HOOK_CODE, hook)
    uc.emu_start(STUB, RET, count=400)
    return seen


def bps(addr):
    b = EG[addr - BASE + 0x1C: addr - BASE + 0x20]
    return struct.unpack("<I", b)[0]


ok = bad = 0


def check(cond, msg):
    global ok, bad
    if cond:
        ok += 1
    else:
        bad += 1
        print("FAIL", msg)


stock0 = bps(0x41EDC924)
print("stock row0 bps", stock0)
for tier in (1, 2, 3, 4, 5):
    s = run(3, tier, 0)
    want = 0x40B72000 + (tier - 1) * 0x800
    check(s.get("x1") == want, "tier %d src %s want %#x" % (tier, s.get("x1"), want))
    check(s.get("x2") == 36, "tier %d len %s" % (tier, s.get("x2")))
    check(s.get("x0") == DST, "tier %d dst %s" % (tier, s.get("x0")))
    got = bps(want)
    ratio = got / stock0
    want_ratio = (1.0, 0.6, 0.45, 0.30, 0.20)[tier - 1]
    check(abs(ratio - want_ratio) < 0.005,
          "tier %d ratio %.4f want %.2f" % (tier, ratio, want_ratio))
    print("  tier %d -> table %#x row0 bps %d (%.3f x stock)" % (tier, want, got, ratio))

for tier, label in ((0, "below range"), (6, "above range")):
    s = run(3, tier, 0)
    check(s.get("x1") == 0x40B72000, "tier %r must clamp to base, got %s" % (label, s.get("x1")))

s = run(1, 3, 0)
check(s.get("x1") == 0x40B72000, "format!=3 must use stock-scale table, got %s" % s.get("x1"))

s = run(3, 2, 7)
check(s.get("x1") == 0x40B72000 + 0x800 + 7 * 36, "row offset, got %s" % s.get("x1"))
print("checks", ok, "fail", bad)
sys.exit(1 if bad else 0)

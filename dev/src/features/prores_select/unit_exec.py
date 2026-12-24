#!/usr/bin/env python3
"""Unit-execute the ProRes stubs from the shipped FINAL18 payload (unicorn)."""
import struct
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm64_const import *

import os
EG = open(os.environ.get('EG','/root/fw/f19.eg.bin'), 'rb').read()
BASE = 0x40160000
CAVE = 0x40B38000
CAVE_LEN = 0x0C00
GETTER = 0x410DB64C
FOURCC_SRC = 0x40CE5BE0
RET_ADDR = 0x400FF000
STACK = 0x400FE000

def mem(uc, addr, size):
    return uc.mem_read(addr, size)

def run(pc, regs, mems, grade_value):
    uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    uc.mem_map(0x40000000, 0x06000000)
    uc.mem_map(0xA0000000, 0x00100000)
    uc.mem_write(BASE, EG)   # full payload image: stubs branch into stock code
    for addr, blob in mems:
        uc.mem_write(addr, blob)
    uc.reg_write(UC_ARM64_REG_SP, STACK)
    uc.reg_write(UC_ARM64_REG_X29, STACK)
    uc.reg_write(UC_ARM64_REG_LR, RET_ADDR)
    for reg, val in regs.items():
        uc.reg_write(reg, val)
    def hook_code(uc, address, size, _):
        if address == GETTER:
            uc.reg_write(UC_ARM64_REG_W0, grade_value + 1)
            uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_LR))
        elif address == FOURCC_SRC:
            x0 = uc.reg_read(UC_ARM64_REG_X0)
            uc.mem_write(x0, b'\x00' * 0x60)
            uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_LR))
    uc.hook_add(UC_HOOK_CODE, hook_code)
    uc.emu_start(pc, RET_ADDR, count=400)
    return uc

print('== S_GRADE (setting value -> grade)')
for g in range(4):
    uc = run(CAVE, {}, [], g)
    got = uc.reg_read(UC_ARM64_REG_W0)
    print('  setting=%d -> grade=%d %s' % (g + 1, got, 'OK' if got == g else 'MISMATCH'))

print('== S_FOURCC (grade -> fourcc at +4)')
for g, want in enumerate((b'apch', b'apcn', b'apcs', b'apco')):
    buf = 0xA0010000
    uc = run(CAVE + 0x40, {UC_ARM64_REG_X0: buf}, [(buf, b'\xAA' * 0x80)], g)
    got = bytes(mem(uc, buf + 4, 4))
    print('  grade=%d fourcc=%r %s' % (g, got, 'OK' if got == want else 'MISMATCH want %r' % want))

print('== S_RATE (grade -> size*num/220 at [x20,#0x10])')
for g, num in enumerate((220, 147, 102, 45)):
    buf, size = 0xA0020000, 0x1000          # x19 = record struct, x8 = frame bytes
    uc = run(CAVE + 0x100, {UC_ARM64_REG_X19: buf, UC_ARM64_REG_X8: size}, [(buf, b'\x00' * 0x20)], g)
    got = struct.unpack('<Q', bytes(mem(uc, buf + 0x10, 8)))[0]
    want = size * num // 220
    print('  grade=%d rate=%d %s' % (g, got, 'OK' if got == want else 'MISMATCH want %d' % want))

print('== S_PARSE (fourcc -> accepted?)')
for fourcc, want in ((b'apch', 1), (b'apcn', 1), (b'apcs', 1), (b'apco', 1), (b'hvc1', 0), (b'avc1', 0)):
    val = struct.unpack('>I', fourcc)[0]   # stub compares big-endian packed fourcc
    uc = run(CAVE + 0x180, {UC_ARM64_REG_W0: val}, [], 0)
    got = uc.reg_read(UC_ARM64_REG_W0)
    print('  %r -> %d %s' % (fourcc, got, 'OK' if got == want else 'MISMATCH want %d' % want))

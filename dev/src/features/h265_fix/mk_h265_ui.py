#!/usr/bin/env python3
"""VFT entry-cursor hook: highlight the selected H.265 tier row (0x30C5..0x30C8)."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import asm64
GET = 0x403E74A8
S_ENTRY = 0x40B70200
Hook1 = 0x40564628
Hook2 = 0x4056462C
NOP = bytes.fromhex("1f2003d5")
src = """
    stp x29, x30, [sp, #-32]!
    mov x29, sp
    mov w0, #0xf06
    movk w0, #0x600, lsl #16
    bl GET
    str w0, [sp, #16]
    cmp w0, #3
    b.ne .Lstock
    mov w0, #0xf0e
    movk w0, #0x600, lsl #16
    bl GET
    cbz w0, .Lstock
    cmp w0, #5
    b.hi .Lstock
    movz w20, #0x30c3
    add w20, w20, w0
    b .Ldone
.Lstock:
    ldr w8, [sp, #16]
    sub w9, w8, #1
    cmp w9, #5
    b.hi .Ldefault
    movz x10, #0xe510
    movk x10, #0x41ff, lsl #16
    ldr w20, [x10, w9, sxtw #2]
    b .Ldone
.Ldefault:
    mov w20, #0x30b8
.Ldone:
    ldp x29, x30, [sp], #32
    ret
"""
code = asm64.assemble(src, org=S_ENTRY, defs={"GET": GET})[0]
code += NOP * ((-len(code)) % 4)
patches = [
    dict(eg_offset="0x%x" % (Hook1 - 0x40160000), new=asm64.branch(Hook1, S_ENTRY, "bl").hex(), name="VFT entry cursor -> S_ENTRY"),
    dict(eg_offset="0x%x" % (Hook2 - 0x40160000), new=asm64.branch(Hook2, 0x40564654, "b").hex(), name="skip stock VFT item mapping"),
    dict(eg_offset="0x%x" % (S_ENTRY - 0x40160000), new=code.hex(), name="S_ENTRY %d B" % len(code)),
]
out = os.path.join(HERE, "features", "h265_ui_tier.json")
json.dump(dict(name="h265_ui_tier", patch=patches), open(out, "w"), indent=1)
print("wrote", out, [len(bytes.fromhex(p['new'])) for p in patches])
#!/usr/bin/env python3
"""mk_lt7p -- prores_lt7 with the log state preserved in the high bits of setting 0x06000F0D.

grade lives in bits 0..2 (0..4); bits 4..5 hold the log selector (see mk_logtone_persist.py).
"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, "/mnt/d/z9proj/nikon-fw/port/h265_fix")
import asm64
SRC = os.path.join(HERE, "features", "prores_lt6.json")
SET, GET = 0x403E74AC, 0x403E74A8
SETTING = 0x06000F0D
FORMAT_SETTING = 0x06000F06
SLOTS = {"0x9d8280": (0x40B38280, 0), "0x9d8300": (0x40B38300, 1),
         "0x9d8380": (0x40B38380, 2), "0x9d8400": (0x40B38400, 3)}
NOP = bytes.fromhex("1f2003d5")

def grade():
    src = "    stp x29, x30, [sp, #-16]!\n    mov x29, sp\n" + asm64.abs("w0", SETTING) \
        + "\n    bl GET\n    and w0, w0, #7\n    sub w0, w0, #1\n    cmp w0, #3\n    csel w0, wzr, w0, hi\n" \
        + "    ldp x29, x30, [sp], #16\n    ret\n"
    return asm64.assemble(src, org=0x40B38000, defs={"GET": GET})[0]

def label():
    src = """
    stp x29, x30, [sp, #-16]!
    mov x29, sp
    ldr w1, [x8, #4]
    cmp w1, #0x736
    b.eq .Lprores
    cmp w1, #0x7dc
    b.eq .Lh265
    b .Ldone
.Lprores:
    bl S_GRADE
    cbz w0, .Ldone
    mov w1, #0xcac
    cmp w0, #1
    b.eq .Ldone
    mov w1, #0xc86
    cmp w0, #2
    b.eq .Ldone
    mov w1, #0xc87
    b .Ldone
.Lh265:
    mov w0, #0xf0e
    movk w0, #0x600, lsl #16
    bl GET
    sub w9, w0, #1
    cmp w9, #5
    b.hs .Ldone
    add w1, w0, #0xc87
.Ldone:
    ldp x29, x30, [sp], #16
    ret
"""
    return asm64.assemble(src, org=0x40B38200, defs={"GET": GET, "S_GRADE": 0x40B38000})[0]

def option(org, value):
    src = """
    stp x29, x30, [sp, #-16]!
    mov x29, sp
    mov w0, #0xf0d
    movk w0, #0x600, lsl #16
    bl GET
    bic w0, w0, #7
    orr w1, w0, #%d
    mov w0, #0xf0d
    movk w0, #0x600, lsl #16
    bl SET
    mov w0, #0xf06
    movk w0, #0x600, lsl #16
    mov w1, #4
    bl SET
    mov w0, #0x164
    bl CLOSE1
    movz x0, #0xb078
    movk x0, #0x403e, lsl #16
    mov w1, #3
    mov w2, #7
    bl CLOSE2
    mov w0, #0x1388
    bl CLOSE3
    ldp x29, x30, [sp], #16
    b TAIL
""" % value
    return asm64.assemble(src, org=org, defs={"SET": SET, "GET": GET,
        "CLOSE1": 0x403CE8D4, "CLOSE2": 0x403EB0DC, "CLOSE3": 0x403E3400,
        "TAIL": 0x403CFA70})[0]

def probe(org, value):
    src = """
    stp x29, x30, [sp, #-16]!
    mov x29, sp
    mov w0, #0xf0d
    movk w0, #0x600, lsl #16
    bl GET
    bic w0, w0, #7
    orr w1, w0, #%d
    mov w0, #0xf0d
    movk w0, #0x600, lsl #16
    bl SET
    mov w0, #0xf06
    movk w0, #0x600, lsl #16
    mov w1, #4
    bl SET
    mov w0, #0xf06
    movk w0, #0x600, lsl #16
    bl GET
    movz x16, #0xd300
    movk x16, #0xa0ff, lsl #16
    str w0, [x16]
    ldp x29, x30, [sp], #16
    ret
""" % value
    return asm64.assemble(src, org=org, defs={"SET": SET, "GET": GET})[0]

def pad(code, size):
    if len(code) > size:
        raise SystemExit("stub %d B > slot %d B" % (len(code), size))
    return code + NOP * ((size - len(code)) // 4)

def build(dst, probe_k=None):
    d = json.load(open(SRC))
    out, changed = [], 0
    for p in d["patch"]:
        off = p["eg_offset"]
        if off == "0x9d8000":
            code, label_name = pad(grade(), 64), "S_GRADE"
        elif off == "0x9d8200":
            code, label_name = pad(label(), 128), "S_LABEL"
        elif off in SLOTS:
            org, k = SLOTS[off]
            blob = probe(org, k + 1) if probe_k == k else option(org, k + 1)
            code, label_name = pad(blob, max(128, len(bytes.fromhex(p["new"])))), "S_MENU%d" % k
        else:
            out.append(p)
            continue
        changed += 1
        out.append(dict(p, new=code.hex(), name="%s %d B" % (label_name, len(code))))
    json.dump(dict(d, patch=out, name="prores_lt7p"), open(dst, "w"), indent=1)
    print("wrote %s (%d stubs rewritten)" % (dst, changed))

build(os.path.join(HERE, "features", os.environ.get("OUT1", "prores_lt7p.json")))
build(os.path.join(HERE, "features", os.environ.get("OUT2", "prores_lt7p_probe.json")), probe_k=2)

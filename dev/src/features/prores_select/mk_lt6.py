#!/usr/bin/env python3
"""mk_lt5 -- single authoritative generator for the ProRes grade feature.

Inputs : port/prores_select/features/prores_lt2.json (delivered baseline)
Outputs: prores_lt5.json (production), prores_lt5_probe.json (LT stub reads the
         setting back and publishes it at 0xA0FFFD300 for qmenu --probe).
"""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, "/mnt/d/z9proj/nikon-fw/port/h265_fix")
import asm64

SRC = os.path.join(HERE, "features", "prores_lt2.json")
SET, GET = 0x403E74AC, 0x403E74A8
SETTING = int(os.environ.get("PR_SETTING", "0x06000F0D"), 16)
SLOTS = {"0x9d8280": (0x40B38280, 0), "0x9d8300": (0x40B38300, 1),
         "0x9d8380": (0x40B38380, 2), "0x9d8400": (0x40B38400, 3)}
NOP = bytes.fromhex("1f2003d5")


def grade():
    src = "    stp x29, x30, [sp, #-16]!\n    mov x29, sp\n" + asm64.abs("w0", SETTING) \
        + "\n    bl GET\n    sub w0, w0, #1\n    cmp w0, #3\n    csel w0, wzr, w0, hi\n" \
        + "    ldp x29, x30, [sp], #16\n    ret\n"
    return asm64.assemble(src, org=0x40B38000, defs={"GET": GET})[0]


def option(org, value):
    src = asm64.abs("w0", SETTING) + "\n    mov w1, #%d\n    b SET\n" % value
    return asm64.assemble(src, org=org, defs={"SET": SET})[0]


def probe(org, value):
    src = "    stp x29, x30, [sp, #-16]!\n    mov x29, sp\n" + asm64.abs("w0", SETTING) \
        + "\n    mov w1, #%d\n    bl SET\n" % value + asm64.abs("w0", SETTING) \
        + "\n    bl GET\n" + asm64.abs("x16", 0xA0FFFD300) + "\n    str w0, [x16]\n" \
        + "    ldp x29, x30, [sp], #16\n    ret\n"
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
            code, label = pad(grade(), 64), "S_GRADE"
        elif off in SLOTS:
            org, k = SLOTS[off]
            blob = probe(org, k + 1) if probe_k == k else option(org, k + 1)
            code, label = pad(blob, len(bytes.fromhex(p["new"]))), "S_MENU%d" % k
        else:
            out.append(p)
            continue
        changed += 1
        out.append(dict(p, new=code.hex(), name="%s %d B" % (label, len(code))))
    json.dump(dict(d, patch=out), open(dst, "w"), indent=1)
    print("wrote %s (%d stubs rewritten)" % (dst, changed))


build(os.path.join(HERE, "features", os.environ.get("OUT1","prores_lt6.json")))
build(os.path.join(HERE, "features", os.environ.get("OUT2","prores_lt6_probe.json")), probe_k=2)

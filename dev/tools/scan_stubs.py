#!/usr/bin/env python3
"""scan_stubs -- flag cave stubs that call out without saving x30, or that end
without a terminal transfer (ret / b / br).  These are the two patterns that
hang the camera at runtime (they never showed up in the emulator because they
only run on the record path)."""
import json, os, re, subprocess, sys

FEATS = [
 "port/og_slots/features/og_slots_labels.json", "port/og_extra/features/og_dyn_hdr.json",
 "port/og_slots/features/og_slots.json", "port/og_slots/features/og_slots_hdr7.json",
 "port/og_slots/features/og_slots_menu.json", "port/h265_fix/features/h265_fix_v5.json",
 "port/logtone/features/log_tone.json", "port/prores_select/features/prores_lt4.json",
]
BASE = 0x40160000
ROOT = "/mnt/d/z9proj/nikon-fw"

def dis(code, va):
    open("/tmp/s.bin", "wb").write(code)
    out = subprocess.run(["aarch64-linux-gnu-objdump", "-D", "-b", "binary", "-m", "aarch64",
                          "--adjust-vma=%d" % va, "/tmp/s.bin"], capture_output=True, text=True).stdout
    insns = []
    for line in out.splitlines():
        m = re.match(r"\s*([0-9a-f]+):\s+[0-9a-f ]+\t(\S+)(.*)$", line)
        if m:
            insns.append((int(m.group(1), 16), m.group(2), m.group(3).strip()))
    return insns

bad = 0
for f in FEATS:
    d = json.load(open(os.path.join(ROOT, f)))
    for p in d["patch"]:
        code = bytes.fromhex(p["new"])
        if len(code) < 8:
            continue
        ins = dis(code, BASE + int(p["eg_offset"], 16))
        bls = [i for i in ins if i[1] in ("bl", "blr")]
        stp = [i for i in ins if i[1] == "stp" and "x29, x30" in i[2]]
        ldp = [i for i in ins if i[1] == "ldp" and "x29, x30" in i[2]]
        if bls and not (stp and ldp):
            print("NO-FRAME-BL  %s %s len=%d  %s" % (f.split('/')[-1], p["eg_offset"], len(code), p.get("name")))
            bad += 1
        last = ins[-1][1] if ins else "?"
        if last not in ("ret", "b", "br", "brk", "udf", "nop"):
            print("NO-TERMINAL  %s %s last=%s %s" % (f.split('/')[-1], p["eg_offset"], last, p.get("name")))
            bad += 1
print("flagged", bad)

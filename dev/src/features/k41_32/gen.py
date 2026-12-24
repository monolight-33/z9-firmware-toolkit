#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""k41_32: 4.1K video frame-size 3:2 variant (4128x2322 -> 4128x2752), conversion route.

Reads port/k41_32/_work/base_eg.bin (eg payload of port/base/v3.bin, sha256 d6920dff...)
and emits a feature JSON with absolute eg offsets.  Every patch asserts the stock bytes.
"""
import json, os, re, struct, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "port"))
import z9strings as zs

BASE = 0x40160000
EG = open(os.path.join(HERE, "_work", "base_eg.bin"), "rb").read()

FINE   = 0x41F901C0          # N-RAW quality High   (42x24 table rows 0..20)
BASIC  = 0x41F903B8          # N-RAW quality Normal (rows 0..20)
PRORES = 0x41F90058          # ProRes RAW HQ (15 rows; aliases rows 9..23 of 0x41F8FF80)
NH_OLD, NH_NEW = 2330, 2760  # aligned 2330 = 2322+8  ->  2760 = 2752+8
NW = 4140                    # 4128+12

def u16(va): return struct.unpack_from("<H", EG, va - BASE)[0]
def u32(va): return struct.unpack_from("<I", EG, va - BASE)[0]
def u64(va): return struct.unpack_from("<Q", EG, va - BASE)[0]

def bps_up(bps):
    """bps*2760/2330 rounded UP to whole Mbps (rule inherited from opengate_3254/nraw41k32)."""
    return ((bps * NH_NEW + NH_OLD * 10**6 - 1) // (NH_OLD * 10**6)) * 10**6

patches = []
def add(va, newbytes, name, why):
    old = EG[va - BASE: va - BASE + len(newbytes)]
    assert old != newbytes, name
    patches.append({"eg_offset": "0x%X" % (va - BASE), "old": old.hex(),
                    "new": newbytes.hex(), "va": "0x%X" % va,
                    "name": name, "why": why})

def conv_row(segname, base, row, rate_name):
    va = base + 24 * row
    w, h, num, den = u16(va), u16(va + 2), u32(va + 4), u32(va + 8)
    bps = u64(va + 0x10)
    assert (w, h, den) == (NW, NH_OLD, den) and den in (1000, 1001), (segname, row, w, h, num, den)
    add(va + 2, struct.pack("<H", NH_NEW),
        "%s row %02d (%s): height 2330->2760" % (segname, row, rate_name),
        "row h is copied into the record by 0x40D2315C (ldrh at 0x40D232EC -> str d0 at 0x40D23328, rec+0x14); "
        "4140x2760 = 4128x2752 nominal +12/+8 alignment, exactly 3:2")
    nb = bps_up(bps)
    assert nb > bps
    add(va + 0x10, struct.pack("<Q", nb),
        "%s row %02d (%s): bps %d->%d" % (segname, row, rate_name, bps, nb),
        "bits/px preserved: bps*2760/2330 rounded up to whole Mbps")

RATES7 = ["120p", "100p", "60p", "50p", "30p", "25p", "24p"]
RATES5 = ["60p", "50p", "30p", "25p", "24p"]
for i in range(7):
    conv_row("N-RAW Fine",   FINE,   5 + i, RATES7[i])
for i in range(7):
    conv_row("N-RAW Normal", BASIC,  5 + i, RATES7[i])
for i in range(5):
    conv_row("ProRes RAW HQ", PRORES, i,     RATES5[i])

# ---------- labels: ids 2097..2103 (frame-size rows) + 2682 (extended-shutter help) ----------
s = zs.Z9Strings(EG)
assert s.pristine and s.n_ids == 3204
SEP = "\\s\\u00A0\\u202F.,'\\u2019"
Hpat = re.compile(r"2[%s]?3[%s]?2[%s]?2" % (SEP, SEP, SEP))

def digits_idxs(sub):
    return [i for i, ch in enumerate(sub) if ch.isdigit()]

def sub_height(txt, allow_missing=False):
    ms = list(Hpat.finditer(txt))
    if not ms and allow_missing:
        return None
    assert len(ms) == 1, (len(ms), txt.encode("unicode_escape")[:200])
    m = ms[0]
    d = digits_idxs(m.group(0))
    assert len(d) == 4, m.group(0)
    chars = list(m.group(0))
    chars[d[1]] = "7"      # 3 -> 7
    chars[d[2]] = "5"      # 2 -> 5
    new = "".join(chars)
    assert new != m.group(0)
    return m.start(), new

def pat_label(sid, why, allow_missing=False):
    n = 0
    for L in range(29):
        txt = s.get(sid, L)
        assert txt, (sid, L)
        got = sub_height(txt, allow_missing)
        if got is None:
            continue
        start, new = got
        va = s.blobs[L] + s.t[L][sid] + 2 * start
        b = new.encode("utf-16-le")
        add(va, b, "label id %d lang %d: %r" % (sid, L, new.encode("unicode_escape").decode()),
            why)
        n += 1
    return n

nlab = 0
for sid in range(2097, 2104):
    nlab += pat_label(sid, "frame-size page row label '[FX] 4128x2322; NNp' -> 4128x2752 "
                           "(length preserving in-place edit, no pool table/offset moves; "
                           "separator style of each language kept)")
nhelp = pat_label(2682, "extended-shutter help text lists the frame sizes that do not offer it; "
                        "keeps the list truthful after the 3:2 conversion (length preserving)",
                  allow_missing=True)

out = os.path.join(HERE, "features")
os.makedirs(out, exist_ok=True)
feat = {"name": "k41_32",
        "note": "video 4.1K (4128x2322, 16:9) -> 3:2 (4128x2752): N-RAW Fine+Normal 14 rows, "
                "ProRes RAW HQ 5 rows, frame-size labels 2097..2103, help 2682. "
                "CONVERSION of the existing 4.1K rows (4.1K 16:9 is given up), not a new row.",
        "uses_ids": {"labels": [2097, 2098, 2099, 2100, 2101, 2102, 2103, 2682]},
        "patch": patches}
p = os.path.join(out, "k41_32.json")
json.dump(feat, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("patches:", len(patches), " labels:", nlab, " help:", nhelp, "->", p)
for x in patches[:3] + patches[28:30]:
    print(" ", x["eg_offset"], x["name"], x["old"], "->", x["new"])

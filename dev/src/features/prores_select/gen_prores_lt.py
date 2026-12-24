#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generate port/prores_select/features/prores_lt.json (pure ASCII).

Design (Z9 5.32 / v3 base): a self-built ProRes grade sub-page reached from the
stock "ProRes 422 HQ (MOV)" row of the Video file type page, plus four encoder
side hooks that turn a 1-byte grade into fourcc/name/bitrate.

  menu side
    row object 0x4304F5D0  rec 0x298/0x29D/0x2B1/0x2C0  -> target state 909
    state 909 +0x50 (VA 0x44D66EE0)                      -> sub-page record
    sub-page 0x40B38500 (layout 0x40B38600, rows 0x40B38800, ptrs 0x40B38900)
    4 option rows: labels 3243/3244/3206/3207, items 0x30B6/0x2FF2/0x30B7/0x30B8
    option items 0x40B38A00..: 0x298/0x29D/0x2C0 -> S_MENU0..3

  encoder side (hooks)
    0x40CF00C8  bl memcpy          -> bl S_FOURCC   (fourcc + encoder name)
    0x40D207E4  str x8,[x19,#0x10] -> bl S_RATE     (bitrate * NUM/220)
    0x40CEB6D8  cmp w0,w8 ('apch') -> bl S_PARSE    (accept apch/apcn/apcs/apco)
    0x40CEB6DC  b.ne reject        -> cbz w0,reject
    0x405642B8  ldr w1,[x8,#4]     -> bl S_LABEL    (setting summary text)

  stub/data page 0x40B38000 (free cave gap 0x40B30718..0x40B40000)
"""

import json, os, struct, sys

from keystone import Ks, KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
OUT = os.path.join(HERE, "features", "prores_lt.json")

BASE = 0x40160000
PAGE = 0x40B38000

S_GRADE  = PAGE + 0x000
S_FOURCC = PAGE + 0x040
S_RATE   = PAGE + 0x100
S_PARSE  = PAGE + 0x180
S_LABEL  = PAGE + 0x200
S_MENU   = [PAGE + 0x280, PAGE + 0x300, PAGE + 0x380, PAGE + 0x400]
GRADE_BYTE = PAGE + 0x480
FOURCC_TAB = PAGE + 0x500
NUMTAB     = PAGE + 0x5C0
PAGE_REC   = PAGE + 0x600
LAYOUT     = PAGE + 0x700
ROWS       = PAGE + 0x900
PTRS       = PAGE + 0xA00
OPT        = [PAGE + 0xB00, PAGE + 0xD00, PAGE + 0xF00, PAGE + 0x1100]

# stock addresses
ROW_OBJ   = 0x4304F5D0      # item object of stock row 3 "ProRes 422 HQ 10-bit (MOV)"
STATE909  = 0x44D66EE0      # state 909 +0x50 slot
HOOK_FOURCC = 0x40CF00C8
HOOK_RATE   = 0x40D207E4
HOOK_PARSE_CMP = 0x40CEB6D8
HOOK_PARSE_BNE = 0x40CEB6DC
HOOK_LABEL  = 0x405642B8
REJECT      = 0x40CEB7C0
MEMCPY      = 0x40CE5BE0
SETTER      = 0x403E74AC
CLOSE1      = 0x403CE8D4
CLOSE2      = 0x403EB0DC
CLOSE3      = 0x403E3400
CLOSE_TAIL  = 0x403CFA70

STOCK_TEMPLATE = 0x41F8E64A  # sample entry template, fourcc at +4, name len at +0x32
VIEW_GRADE_F = os.path.join(ROOT, "port", "features", "prores_grade_f.json")

_ks = Ks(KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN)
_md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)


def asm(src, addr):
    enc, cnt = _ks.asm(src, addr)
    if enc is None:
        raise SystemExit("keystone failed at 0x%08x:\n%s" % (addr, src))
    return bytes(enc)


def dis1(buf, addr):
    out = list(_md.disasm(buf, addr))
    return out[0] if out else None


def load_eg():
    """eg payload of port/base/v3.bin (precapture RAW base)."""
    sys.path.insert(0, os.path.join(ROOT, "tool"))
    import decrypt_firmware as fw
    key = fw.load_key(os.path.join(ROOT, "nikon_key.json"))
    raw = open(os.path.join(ROOT, "port", "base", "v3.bin"), "rb").read()
    plain = fw.decrypt(raw, *key)
    body = plain[0x20:]
    mods = fw.validate_firmware(memoryview(plain)[fw.HDR:])
    for m in mods:
        name = m[0]
        if not isinstance(name, str):
            name = name.decode("ascii", "replace").rstrip("\x00")
        if name.startswith("eg"):
            return body[m[1]:m[1] + m[2] - 2], m[1], m[2]
    raise SystemExit("no eg module")


def rd(eg, va, n):
    return eg[va - BASE:va - BASE + n]


STUBS = []


def stub(name, va, src):
    b = asm(src, va)
    STUBS.append((name, va, b))
    return b


def build_stubs():
    # S_GRADE: w0 = grade byte clamped to [0,3]
    stub("S_GRADE", S_GRADE, """
        movz x9, #0x8480
        movk x9, #0x40b3, lsl #16
        ldrb w0, [x9]
        cmp  w0, #3
        b.hi L1
        ret
    L1: mov  w0, #0
        ret
    """)

    # S_FOURCC: replicas of the sample entry builder tail (memcpy + fourcc/name)
    stub("S_FOURCC", S_FOURCC, """
        stp  x29, x30, [sp, #-0x20]!
        mov  x29, sp
        stp  x19, x20, [sp, #0x10]
        mov  x19, x0
        bl   0x%08x
        bl   0x%08x
        mov  w1, #0x28
        movz x2, #0x8500
        movk x2, #0x40b3, lsl #16
        lsl  w11, w0, #3
        add  w11, w11, w0, lsl #5
        add  x2, x2, w11, uxtw
        ldr  w3, [x2]
        str  w3, [x19, #4]
        ldrb w3, [x2, #4]
        strb w3, [x19, #0x32]
        ldp  x4, x5, [x2, #8]
        stur x4, [x19, #0x33]
        stur x5, [x19, #0x3b]
        ldr  x6, [x2, #0x18]
        stur x6, [x19, #0x43]
        ldp  x19, x20, [sp, #0x10]
        ldp  x29, x30, [sp], #0x20
        ret
    """ % (MEMCPY, S_GRADE))

    # S_RATE: x8 = bps, x19 = out; bps = bps * NUMTAB[grade] / 220
    stub("S_RATE", S_RATE, """
        stp  x29, x30, [sp, #-0x20]!
        mov  x29, sp
        stp  x19, x20, [sp, #0x10]
        mov  x20, x19
        mov  x19, x8
        bl   0x%08x
        movz x2, #0x85c0
        movk x2, #0x40b3, lsl #16
        ldr  w2, [x2, w0, uxtw #2]
        mul  x19, x19, x2
        mov  w3, #220
        udiv x19, x19, x3
        str  x19, [x20, #0x10]
        ldp  x19, x20, [sp, #0x10]
        ldp  x29, x30, [sp], #0x20
        ret
    """ % S_GRADE)

    # S_PARSE: w0 = fourcc word -> 1 if apch/apcn/apcs/apco
    stub("S_PARSE", S_PARSE, """
        mov  w1, #0x6300
        movk w1, #0x6170, lsl #16
        and  w2, w0, #0xffffff00
        cmp  w2, w1
        b.ne L1
        and  w0, w0, #0xff
        cmp  w0, #0x68
        b.eq L2
        cmp  w0, #0x6e
        b.eq L2
        cmp  w0, #0x73
        b.eq L2
        cmp  w0, #0x6f
        b.eq L2
    L1: mov  w0, #0
        ret
    L2: mov  w0, #1
        ret
    """)

    # S_LABEL: w1 = label id; value 4 (ProRes 422 HQ) -> grade specific text
    stub("S_LABEL", S_LABEL, """
        stp  x29, x30, [sp, #-0x10]!
        mov  x29, sp
        cmp  w1, #0x736
        b.ne L9
        bl   0x%08x
        cbz  w0, L9
        mov  w1, #0xcac
        cmp  w0, #1
        b.eq L9
        mov  w1, #0xc86
        cmp  w0, #2
        b.eq L9
        mov  w1, #0xc87
    L9: ldp  x29, x30, [sp], #0x10
        ret
    """ % S_GRADE)

    # S_MENU0..3: grade = g, setting value 4 (ProRes 422 HQ mode), close+refresh
    for g in range(4):
        stub("S_MENU%d" % g, S_MENU[g], """
            mov  w2, #%d
            movz x3, #0x8480
            movk x3, #0x40b3, lsl #16
            strb w2, [x3]
            stp  x29, x30, [sp, #-0x10]!
            mov  x29, sp
            mov  w0, #0xf06
            movk w0, #0x600, lsl #16
            mov  w1, #4
            bl   0x%08x
            mov  w0, #0x164
            bl   0x%08x
            movz x0, #0xb078
            movk x0, #0x403e, lsl #16
            mov  w1, #3
            mov  w2, #7
            bl   0x%08x
            mov  w0, #0x1388
            bl   0x%08x
            ldp  x29, x30, [sp], #0x10
            b    0x%08x
        """ % (g, SETTER, CLOSE1, CLOSE2, CLOSE3, CLOSE_TAIL))


def build_data():
    data = {}
    # grade byte
    data[GRADE_BYTE] = b"\x00"

    # fourcc / encoder-name table, 4 x 0x28
    tab = b""
    for fourcc, name in ((b"apch", b"Apple ProRes 422 HQ"), (b"apcn", b"Apple ProRes 422"),
                         (b"apcs", b"Apple ProRes 422 LT"), (b"apco", b"Apple ProRes 422 Proxy")):
        assert len(name) <= 24, name
        tab += fourcc + struct.pack("<I", len(name)) + name.ljust(32, b"\x00")
    assert len(tab) == 4 * 0x28
    data[FOURCC_TAB] = tab
    data[NUMTAB] = struct.pack("<4I", 220, 147, 102, 45)

    # clone page record / layout / rows / option items from prores_grade_f (proven
    # to open+render in the emulator), remapped onto this page and handler.
    gf = json.load(open(VIEW_GRADE_F))
    blob = {}
    for p in gf["patch"]:
        va = BASE + int(p["eg_offset"], 16)
        blob[va] = bytes.fromhex(p["new"])

    rec = bytearray(blob[0x40B40500])
    remap = {0x40B40600: LAYOUT, 0x40B40800: ROWS, 0x40B40900: PTRS}
    for off in range(0, len(rec), 8):
        v = struct.unpack("<Q", rec[off:off + 8])[0]
        if v in remap:
            rec[off:off + 8] = struct.pack("<Q", remap[v])
    data[PAGE_REC] = bytes(rec)

    lay = blob[0x40B40600]
    assert not [1 for off in range(0, len(lay), 8)
                if struct.unpack("<Q", lay[off:off + 8])[0] in (0x40B40600, 0x40B40800, 0x40B40900)]
    data[LAYOUT] = lay

    rows = bytearray(blob[0x40B40800])
    labels = [0xCAB, 0xCAC, 0xC86, 0xC87]
    items = [0x30B6, 0x2FF2, 0x30B7, 0x30B8]
    for i in range(4):
        struct.pack_into("<I", rows, i * 0x2C + 0x00, labels[i])
        struct.pack_into("<I", rows, i * 0x2C + 0x18, items[i])
    data[ROWS] = bytes(rows)
    data[PTRS] = struct.pack("<4Q", *OPT)

    for g in range(4):
        item = bytearray(blob[0x40B41400 + 0x200 * g])
        hit = 0
        for off in range(0, len(item), 8):
            if struct.unpack("<Q", item[off:off + 8])[0] in (0x40A001C0, 0x40A00200, 0x40A00240, 0x40A00280):
                item[off:off + 8] = struct.pack("<Q", S_MENU[g])
                hit += 1
        assert hit == 3, (g, hit)
        data[OPT[g]] = bytes(item)
    return data


def build_code():
    code = {}
    code[HOOK_FOURCC] = asm("bl 0x%08x" % S_FOURCC, HOOK_FOURCC)
    code[HOOK_RATE] = asm("bl 0x%08x" % S_RATE, HOOK_RATE)
    code[HOOK_PARSE_CMP] = asm("bl 0x%08x" % S_PARSE, HOOK_PARSE_CMP)
    code[HOOK_PARSE_BNE] = asm("cbz w0, 0x%08x" % REJECT, HOOK_PARSE_BNE)
    code[HOOK_LABEL] = asm("bl 0x%08x" % S_LABEL, HOOK_LABEL)
    # stock row object: enter sub-page (state 909) instead of the stock target
    code[ROW_OBJ + 0xB8] = struct.pack("<Q", 0x38D)
    code[ROW_OBJ + 0xC8] = struct.pack("<Q", 0x403B20C0)
    code[ROW_OBJ + 0xD8] = struct.pack("<Q", 0x38D)
    code[ROW_OBJ + 0x138] = struct.pack("<Q", 0x38D)
    code[ROW_OBJ + 0x168] = struct.pack("<Q", 0x403B20C0)
    code[ROW_OBJ + 0x178] = struct.pack("<Q", 0x38D)
    code[STATE909] = struct.pack("<Q", PAGE_REC)
    return code


def verify_stock(eg):
    exp = {}
    exp[HOOK_FOURCC] = asm("bl 0x%08x" % MEMCPY, HOOK_FOURCC)
    exp[HOOK_RATE] = asm("str x8, [x19, #0x10]", HOOK_RATE)
    exp[HOOK_PARSE_CMP] = asm("cmp w0, w8", HOOK_PARSE_CMP)
    exp[HOOK_PARSE_BNE] = asm("b.ne 0x%08x" % REJECT, HOOK_PARSE_BNE)
    exp[HOOK_LABEL] = asm("ldr w1, [x8, #4]", HOOK_LABEL)
    exp[ROW_OBJ + 0xB8] = struct.pack("<Q", 0xEC)
    exp[ROW_OBJ + 0xC8] = struct.pack("<Q", 0x40564F24)
    exp[ROW_OBJ + 0xD8] = struct.pack("<Q", 0x6B9)
    exp[ROW_OBJ + 0x138] = struct.pack("<Q", 0xEC)
    exp[ROW_OBJ + 0x168] = struct.pack("<Q", 0x40564F24)
    exp[ROW_OBJ + 0x178] = struct.pack("<Q", 0x6B9)
    exp[STATE909] = struct.pack("<Q", 0x0000000A028C61B0)
    for va, b in sorted(exp.items()):
        cur = rd(eg, va, len(b))
        if cur != b:
            raise SystemExit("stock mismatch at 0x%08x: %s != %s" % (va, cur.hex(), b.hex()))
    # the whole stub page must be cold zeros
    gap = rd(eg, PAGE, 0x1300)
    if any(gap):
        raise SystemExit("stub page 0x%08x is not free cave" % PAGE)
    tpl = rd(eg, STOCK_TEMPLATE, 0x56)
    assert tpl[4:8] == b"apch", tpl[4:8]


def main():
    eg, off, ln = load_eg()
    verify_stock(eg)
    build_stubs()
    data = build_data()
    code = build_code()

    patch = []
    for name, va, b in STUBS:
        patch.append((va, b, name))
    for va, b in data.items():
        patch.append((va, b, "data 0x%08x" % va))
    for va, b in code.items():
        patch.append((va, b, "code/hook 0x%08x" % va))
    patch.sort(key=lambda t: t[0])

    out = []
    for va, b, name in patch:
        assert b, name
        out.append({"eg_offset": "0x%x" % (va - BASE), "new": b.hex(), "name": name})

    # no overlap / no dup
    seen = set()
    for va, b, name in patch:
        for i in range(len(b)):
            assert (va + i) not in seen, "overlap at 0x%08x (%s)" % (va + i, name)
            seen.add(va + i)

    doc = {
        "name": "prores_lt",
        "note": ("ProRes 422 LT / Proxy selectable from the stock ProRes 422 HQ row: "
                 "self-built 4-grade sub-page (state 909) writes a 1-byte grade and the stock "
                 "setting value 4; encoder hooks swap fourcc (apch/apcn/apcs/apco), encoder "
                 "name, and bitrate (x NUM/220) by grade. Needs v3_strings_append for the "
                 "string ids. Replaces prores_grade_f / video_file_type_13f_lockdown."),
        "patch": out,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", newline="\n") as f:
        json.dump(doc, f, indent=1)
        f.write("\n")
    body = open(OUT, "rb").read()
    assert all(c < 128 for c in body), "json not pure ASCII"
    print("wrote %s (%d patches, %d bytes)" % (OUT, len(out), len(body)))


if __name__ == "__main__":
    main()
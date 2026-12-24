#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""mk_og_slots.py -- Open Gate 16:9 + 3:2 parallel slots (N-RAW record tables).

Builds feature JSONs (ASCII only):
  features/og_slots.json       core: table relocation to cave, 5-class indexer,
                               class-4 arms (Fine r21..r23 / Basic r45..r47),
                               height->class hook, base retargets.
  features/og_slots_hdr7.json  optional: frame-header dispatcher accepts size
                               index 7 (routes to og_dyn_hdr's 8.3K stub).
  features/og_slots_menu.json  optional: frame-size page gets 3 extra rows
                               (size index 7) via the opengate_s1 mechanism.

Every instruction that lands in a cave stub, and every site patch, is written
here as GNU-as aarch64 assembly text and turned into bytes by asmcave.py
(clang --target=aarch64-linux-gnu, then aarch64-linux-gnu-ld -Ttext=<VA> at the
real VA).  No branch immediate is ever computed by hand: relative branches
inside a stub use local labels resolved by ld, branches to stock code use
--defsym symbols resolved by ld, and ld fails loudly when a target does not fit
the encoded range.

Usage:
  python3 port/og_slots/mk_og_slots.py [--base port/base/v3.bin]
                                      [--outdir port/og_slots/features]
                                      [--menu] [--no-core]
"""
import argparse, hashlib, json, os, struct, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
BASE_VA = 0x40160000

sys.path.insert(0, HERE)
import asmcave                                   # clang + ld + objcopy, see asmcave.py


def asm_at(va, src, defs=None, what=""):
    """Assemble src as if linked at VA; return the bytes (always word aligned)."""
    code = asmcave.assemble(src, va, defs or {}, label=what or ("0x%X" % va))
    if len(code.bytes) % 4:
        raise SystemExit("%s: %d B is not word aligned" % (what or hex(va), len(code.bytes)))
    return code.bytes


def cur(eg, va, n):
    return eg[eg_off(va):eg_off(va) + n]


def stock(eg, va, src):
    """Assert that the stock instruction text assembles to the base bytes at va."""
    got = asm_at(va, src, what="stock@0x%X" % va)
    old = cur(eg, va, len(got))
    if got != old:
        raise SystemExit("stock@0x%X: %r -> %s, base holds %s"
                         % (va, src, got.hex(), old.hex()))
    return old


# ---- stock table geometry (disassembly-confirmed) --------------------------
FINE_VA   = 0x41F901C0
BASIC_VA  = 0x41F903B8
ROW_SZ    = 0x18
STOCK_N   = 21          # rows per half
NEW_N     = 24          # rows per half after expansion
NFPS      = 5           # fps index count of the 8.3K class (60/50/30/25/24)
# new 3:2 rows: source row index (stock 16:9 row) + overrides
NEW_ROWS  = [
    # (src_row, h, bps)
    (2, 5512, 4145 * 10**6),   # 30p   (num/den 30000/1001)
    (3, 5512, 3458 * 10**6),   # 25p
    (4, 5512, 3328 * 10**6),   # 24p
]
NEW_ROWS_BASIC_MBPS = (2095, 1752, 1681)

# ---- cave ------------------------------------------------------------------
CAVE      = 0x40AF0000
A_ROWS    = CAVE + 0x0000          # 48 * 24 = 0x480
A_JT_FINE = CAVE + 0x0500          # 5 * 8
A_JT_BAS  = CAVE + 0x0540          # 5 * 8
A_ARM_F   = CAVE + 0x0580          # 5 insns
A_ARM_B   = CAVE + 0x05A0          # 5 insns
A_HSTUB   = CAVE + 0x0600          # height -> class 4
# menu cave
M_ROWS    = CAVE + 0x2000          # 83 * 44
M_PTRS    = CAVE + 0x3000          # 83 * 8
M_PAGEREC = CAVE + 0x3400          # 0x50
M_PARAMS  = CAVE + 0x3500          # 83 * 24

# ---- stock code sites ------------------------------------------------------
IDX       = 0x40D208A4
IDX_GUARD_F = 0x40D208B8   # cmp w9,#3 ; b.hi  (C==0 Fine)
IDX_GUARD_B = 0x40D208EC   # cmp w9,#3 ; b.hi  (C==1 Basic)
IDX_TBL_F = 0x40D208C0     # mov x10,#0xff60 + movk #0x41f8
IDX_TBL_B = 0x40D208F4     # mov x10,#0xff40 + movk #0x41f8
IDX_TAIL  = 0x40D2096C     # str w8,[x1] ; ret
ARM_ZERO  = 0x40D2091C     # mov w8,wzr ; b tail
STOCK_ARM_F = (0x40D208DC, 0x40D20924, 0x40D2092C, 0x40D20938)
STOCK_ARM_B = (0x40D20910, 0x40D20940, 0x40D2094C, 0x40D20960)
# Basic arms shift by +3 rows:  +0x13->0x16 @0x40D20914, +0x1a->0x1d @0x40D20940,
#                                 +0x1f->0x22 @0x40D20950, +0x26->0x29 @0x40D20960
# (site, stock instruction text, replacement text): the text is the source of truth.
BAS_SHIFT = ((0x40D20914, "add w8, w8, #0x13", "add w8, w8, #0x16"),
             (0x40D20940, "add w9, w8, #0x1a", "add w9, w8, #0x1d"),
             (0x40D20950, "add w8, w8, #0x1f", "add w8, w8, #0x22"),
             (0x40D20960, "add w9, w8, #0x26", "add w9, w8, #0x29"))
_READER_LO = ("movz x10, #0x1c0", "movz x10, #0x0")
_READER_HI = ("movk x10, #0x41f9, lsl #16", "movk x10, #0x40af, lsl #16")
READER_BASE = ((0x40D20798,) + _READER_LO, (0x40D207A0,) + _READER_HI)
SIB_BASE    = ((0x40D209C4,) + _READER_LO, (0x40D209CC,) + _READER_HI)
H_CLASS_SITE = 0x406CC19C  # b.eq 0x406cc1d0
H_CLASS_SET4 = 0x406CC278  # stock class-4 arm entry: str w9,[sp,#16]
# height -> class-4 hooks; stock code at the two sites is
#   0x406CC1A4  cmp w9,#0x911  ; b.le 0x406CC204   (falls through to 0x406CC1AC)
#   0x406CC1E4  cmp w10,#0x86f ; b.gt 0x406CC234   (falls through to 0x406CC1EC)
HOOK_SITES = (
    dict(tag="A", site=0x406CC1A4, stub=A_HSTUB + 0x000, hreg=9, sreg=11,
         stock="cmp w9, #0x911", cc="le", taken=0x406CC204, fall=0x406CC1AC),
    dict(tag="B", site=0x406CC1E4, stub=A_HSTUB + 0x100, hreg=10, sreg=11,
         stock="cmp w10, #0x86f", cc="gt", taken=0x406CC234, fall=0x406CC1EC),
)
H_ACCEPT = [5512]      # heights that mean "8.3K 3:2"; --h-og adds 5504
HDR_CMP      = 0x406CFDD8  # cmp w9,#4  (sub w9,w9,#2 already applied before)
HDR_SLOT5    = 0x434830A8  # dispatch slot 5
DYN_HDR_STUB = 0x40AE0700  # port/og_extra stub (must be in the package)
# menu
PAGE_REC_VA  = 0x44D1CEC0
PAGE_CELL_VA = 0x44D572E0
PG_ROWS_VA   = 0x4301C3A4
PG_PTRS_VA   = 0x4301D168
PG_PARAM_VA  = 0x41FFBEB8
PG_NREC      = 0x40567EC0  # mov x21,#0xbeb8 + movk #0x41ff
PG_NCNT      = 0x40567ED0  # mov w1,#0x50
PG_ROW_SZ    = 44
PG_PARAM_SZ  = 24
PG_ROWS_NEW  = 83
MENU_LABELS  = (3263, 3264, 3265)   # og_slots_labels.json (3:2 titles)
MENU_KEYS    = (0x30C0, 0x30C1, 0x30C2)
MENU_SIZE    = 7


# ---------------------------------------------------------------- base load
def load_eg(base):
    sys.path.insert(0, os.path.join(ROOT, "tool"))
    import decrypt_firmware as fw
    key = os.path.join(ROOT, "nikon_key.json")
    raw = open(base, "rb").read()
    plain = fw.decrypt(raw, *fw.load_key(key))
    body = plain[fw.HDR:]
    mods = fw.validate_firmware(memoryview(body))
    eg = [m for m in mods if m[0].startswith("eg")][0]
    return bytes(body[eg[1]:eg[1] + eg[2] - 2])


def eg_off(va):
    return va - BASE_VA


# ---------------------------------------------------------------- rows
def parse_row(buf, va):
    w, h, num, den, res, bps = struct.unpack_from("<HHIIIQ", buf, eg_off(va))
    return [w, h, num, den, res, bps]


def pack_row(r):
    return struct.pack("<HHIIIQ", *r)


def stock_rows(eg, apply_feature=None):
    fine = [parse_row(eg, FINE_VA + i * ROW_SZ) for i in range(STOCK_N)]
    bas = [parse_row(eg, BASIC_VA + i * ROW_SZ) for i in range(STOCK_N)]
    if apply_feature:
        d = json.load(open(apply_feature, encoding="utf-8"))
        tab = eg_off(FINE_VA), eg_off(BASIC_VA) + STOCK_N * ROW_SZ
        for p in d.get("patch", d.get("patches", [])):
            o = int(p["eg_offset"], 16)
            old = bytes.fromhex(p["old"]) if p.get("old") else None
            if old is not None and len(old) != len(bytes.fromhex(p["new"])):
                continue
            for base_va, rows in ((FINE_VA, fine), (BASIC_VA, bas)):
                start, end = eg_off(base_va), eg_off(base_va) + STOCK_N * ROW_SZ
                if start <= o < end:
                    blob = bytearray(b"".join(pack_row(r) for r in rows))
                    i = o - start
                    blob[i:i + len(bytes.fromhex(p["new"]))] = bytes.fromhex(p["new"])
                    for k in range(STOCK_N):
                        rows[k] = list(struct.unpack_from("<HHIIIQ", blob, k * ROW_SZ))
    return fine, bas


def build_rows(eg, apply_feature=None):
    """-> (fine[24], basic[24]) : r00..r20 stock, r21..r23 = 3:2 30/25/24."""
    fine, bas = stock_rows(eg, apply_feature)
    f2 = fine[:]
    b2 = bas[:]
    for i, (src, h, bps) in enumerate(NEW_ROWS):
        r = list(fine[src])
        r[1] = h
        r[5] = bps
        f2.append(r)
        r = list(bas[src])
        r[1] = h
        r[5] = NEW_ROWS_BASIC_MBPS[i] * 10**6
        b2.append(r)
    assert len(f2) == NEW_N and len(b2) == NEW_N
    return f2, b2


# ---------------------------------------------------------------- core feature
def mk_core(eg, apply_feature):
    fine, bas = build_rows(eg, apply_feature)
    patches = []

    def add(va, new, old=None, name="", why=""):
        if old is None:
            old = cur(eg, va, len(new))
        assert len(new) == len(old) or len(new) == 0, (name, len(new), len(old))
        if bytes(new) == bytes(old):
            raise SystemExit("no-op patch: " + name)
        p = {"name": name, "eg_offset": hex(eg_off(va)), "va": hex(va),
             "old": bytes(old).hex(), "new": bytes(new).hex(), "why": why}
        patches.append(p)

    # 1) relocated tables
    blob = b"".join(pack_row(r) for r in fine + bas)
    assert len(blob) == 2 * NEW_N * ROW_SZ == 0x480
    patches.append({"name": "cave_rows_48", "eg_offset": hex(eg_off(A_ROWS)),
                    "va": hex(A_ROWS), "old": "", "new": blob.hex(),
                    "why": "Fine r00..r23 then Basic r00..r23 (24 rows each, 0x18 B/row); "
                           "8.3K 16:9 rows untouched, r21..r23 / r45..r47 = 3:2 30/25/24 h=5512"})
    # 2) jump tables (5 entries per class table)
    jt_f = struct.pack("<5Q", *(list(STOCK_ARM_F) + [A_ARM_F]))
    jt_b = struct.pack("<5Q", *(list(STOCK_ARM_B) + [A_ARM_B]))
    patches.append({"name": "cave_jt_fine", "eg_offset": hex(eg_off(A_JT_FINE)),
                    "va": hex(A_JT_FINE), "old": "", "new": jt_f.hex(),
                    "why": "area0 (Fine) class jump table: 0..3 stock arms, 4 -> cave arm"})
    patches.append({"name": "cave_jt_basic", "eg_offset": hex(eg_off(A_JT_BAS)),
                    "va": hex(A_JT_BAS), "old": "", "new": jt_b.hex(),
                    "why": "area1 (Basic) class jump table: 0..3 stock arms, 4 -> cave arm"})

    # 3) class-4 arms:  w9 = fps-4 ; rows = base + w9 for fps 4..6 else 0
    for va, base_row, tag in ((A_ARM_F, 21, "fine"), (A_ARM_B, 45, "basic")):
        src = "\n".join((
            "sub   w9, w8, #4",
            "cmp   w9, #3",
            "add   w8, w9, #%d" % base_row,
            "csel  w8, w8, wzr, lo",
            "b     indexer_tail",
        ))
        arm = asm_at(va, src, {"indexer_tail": IDX_TAIL}, what="cave_arm_" + tag)
        assert len(arm) == 20, (tag, len(arm))
        patches.append({"name": "cave_arm_%s" % tag,
                        "eg_offset": hex(eg_off(va)), "va": hex(va), "old": "",
                        "new": arm.hex(),
                        "why": "class 4 (8.3K 3:2): row = %d + (fps-4) for fps idx 4/5/6 "
                               "(30/25/24p), 0 otherwise; tail = stock str w8,[x1];ret" % base_row})

    # 4) record height -> size class 4.  Two hook sites cover both branches of the
    #    stock size-code dispatch; each stub tests the height and otherwise replays
    #    the stock instruction plus its branch.
    for h in HOOK_SITES:
        site, stub = h["site"], h["stub"]
        lines = ["ldrh  w%d, [x20, #0xa6]" % h["hreg"]]
        for hv in H_ACCEPT:
            lines += ["movz  w%d, #%d" % (h["sreg"], hv),
                      "cmp   w%d, w%d" % (h["hreg"], h["sreg"]),
                      "b.eq  set4"]
        lines += [h["stock"],
                  "b.%s replay_taken" % h["cc"],
                  "b     replay_fall",
                  "replay_taken:",
                  "b     replay_taken_addr",
                  "set4:",
                  "movz  w9, #4",
                  "b     class_store"]
        blob = asm_at(stub, "\n".join(lines),
                      {"replay_fall": h["fall"], "replay_taken_addr": h["taken"],
                       "class_store": H_CLASS_SET4},
                      what="cave_h_class4_%x" % site)
        patches.append({"name": "cave_h_class4_%x" % site, "eg_offset": hex(eg_off(stub)),
                        "va": hex(stub), "old": "", "new": blob.hex(),
                        "why": "record height in {%s} -> size class 4 (8.3K 3:2); every other "
                               "height replays the stock instruction and branch at 0x%08X"
                               % (", ".join(str(x) for x in H_ACCEPT), site)})
        add(site, asm_at(site, "b hook_stub", {"hook_stub": stub}, what="hook_%x" % site),
            name="hook_h_class_%x" % site,
            why="-> cave height test (b range > b.eq range, so the site becomes a b)")

    # 5) indexer: 5 classes
    add(IDX_GUARD_F, asm_at(IDX_GUARD_F, "cmp w9, #4", what="guard_fine"),
        old=stock(eg, IDX_GUARD_F, "cmp w9, #3"),
        name="guard_fine_5class", why="accept size class 4 on the Fine path (was cmp #3)")
    add(IDX_GUARD_B, asm_at(IDX_GUARD_B, "cmp w9, #4", what="guard_basic"),
        old=stock(eg, IDX_GUARD_B, "cmp w9, #3"),
        name="guard_basic_5class", why="accept size class 4 on the Basic path (was cmp #3)")
    add(IDX_TBL_F, asm_at(IDX_TBL_F, asmcave.abs_text("x10", A_JT_FINE), what="jt_base_fine"),
        old=stock(eg, IDX_TBL_F, "movz x10, #0xff60\nmovk x10, #0x41f8, lsl #16"),
        name="jt_base_fine", why="jump table 0x41F8FF60 -> cave 0x%08X" % A_JT_FINE)
    add(IDX_TBL_B, asm_at(IDX_TBL_B, asmcave.abs_text("x10", A_JT_BAS), what="jt_base_basic"),
        old=stock(eg, IDX_TBL_B, "movz x10, #0xff40\nmovk x10, #0x41f8, lsl #16"),
        name="jt_base_basic", why="jump table 0x41F8FF40 -> cave 0x%08X" % A_JT_BAS)

    # 6) row table base retarget (reader type2 + sibling)
    for site, old_src, new_src in READER_BASE:
        add(site, asm_at(site, new_src, what="reader_base_%x" % site),
            old=stock(eg, site, old_src),
            name="reader_base_%x" % site, why="type2 record table base -> cave 0x%08X" % A_ROWS)
    for site, old_src, new_src in SIB_BASE:
        add(site, asm_at(site, new_src, what="sibling_base_%x" % site),
            old=stock(eg, site, old_src),
            name="sibling_base_%x" % site, why="sibling type2 table base -> cave 0x%08X" % A_ROWS)

    # 7) Basic arms shift by +3 rows
    for site, old_src, new_src in BAS_SHIFT:
        add(site, asm_at(site, new_src, what="basic_shift_%x" % site),
            old=stock(eg, site, old_src),
            name="basic_shift_%x" % site, why="Basic rows move 21..41 -> 24..44 (+3)")
    return {"name": "og_slots", "uses_ids": [], "patch": patches,
            "note": "Open Gate parallel slots: N-RAW Fine/Basic record tables relocated to "
                    "cave 0x%08X with 24 rows each (r00..r20 stock 16:9 8.3K..3.8K, "
                    "r21..r23 / r45..r47 = 8.3K 3:2 30/25/24p h=5512 bps 4145/3458/3328 "
                    "and 2095/1752/1681 Mbps). Indexer 0x40D208A4 accepts size class 4; "
                    "record height 5512/5504 -> class 4 via cave hook at 0x406CC19C. "
                    "Stock 16:9 rows are byte-identical, so 8.3K 16:9 stays selectable."
                    % A_ROWS}


def mk_hdr7(eg):
    patches = [
        {"name": "hdr_sizeidx_7", "eg_offset": hex(eg_off(HDR_CMP)), "va": hex(HDR_CMP),
         "old": stock(eg, HDR_CMP, "cmp w9, #4").hex(),
         "new": asm_at(HDR_CMP, "cmp w9, #5", what="hdr_sizeidx_7").hex(),
         "why": "frame-header dispatcher: allow size index 7 (was cmp w9,#4 after sub #2)"},
        {"name": "hdr_dispatch_slot5", "eg_offset": hex(eg_off(HDR_SLOT5)), "va": hex(HDR_SLOT5),
         "old": eg[eg_off(HDR_SLOT5):eg_off(HDR_SLOT5) + 8].hex(),
         "new": struct.pack("<Q", DYN_HDR_STUB).hex(),
         "why": "size index 7 -> same stub as the 8.3K slot (port/og_extra og_dyn_hdr, "
                "height-driven 4644/5504 header). Requires og_dyn_hdr in the package."},
    ]
    return {"name": "og_slots_hdr7", "uses_ids": [], "patch": patches,
            "note": "companion of og_slots: lets the N-RAW frame-header dispatcher "
                    "0x406CFDE0 accept size index 7 and route it to the og_dyn_hdr stub "
                    "0x40AE0700. Requires port/og_extra/features/og_dyn_hdr.json."}


# ---------------------------------------------------------------- menu feature
def mk_menu(eg):
    rows = bytearray(eg[eg_off(PG_ROWS_VA):eg_off(PG_ROWS_VA) + 80 * PG_ROW_SZ])
    ptrs = bytearray(eg[eg_off(PG_PTRS_VA):eg_off(PG_PTRS_VA) + 80 * 8])
    params = bytearray(eg[eg_off(PG_PARAM_VA):eg_off(PG_PARAM_VA) + 80 * PG_PARAM_SZ])
    pager = bytearray(eg[eg_off(PAGE_REC_VA):eg_off(PAGE_REC_VA) + 0x50])

    def key_of(idx):
        return struct.unpack_from("<I", rows, idx * PG_ROW_SZ + 24)[0]

    # Rows 53/54/55 are the stock 8.3K 30p/25p/24p 16:9 entries.  fs_og_patchonly
    # (a BUILD_RULES prerequisite of this port) repoints their title ids at
    # 3237..3239 = '[FX] 8256x5504; NNp' -- the text of the old opengate_3254
    # 3:2 build.  Since this port ships real 3:2 slots instead, restore the
    # stock 16:9 titles (0x82E/0x82F/0x830 = '[FX] 8256x4644  NNp'); that
    # prerequisite's in-place row writes then become dead (our page record
    # points the menu at these cave rows).
    for i in range(3):
        struct.pack_into("<I", rows, (53 + i) * PG_ROW_SZ, 0x82E + i)

    for i in range(3):
        src = 53 + i
        row = bytearray(rows[src * PG_ROW_SZ:(src + 1) * PG_ROW_SZ])
        struct.pack_into("<I", row, 0, MENU_LABELS[i])          # f0 label id
        struct.pack_into("<I", row, 24, MENU_KEYS[i])           # f6 param key
        rows += row
        ptrs += ptrs[src * 8:(src + 1) * 8]                     # share source item block
        k = key_of(src)
        hit = None
        for j in range(80):
            if struct.unpack_from("<I", params, j * PG_PARAM_SZ)[0] == k:
                hit = j
                break
        if hit is None:
            raise SystemExit("param key %#x not found" % k)
        par = bytearray(params[hit * PG_PARAM_SZ:(hit + 1) * PG_PARAM_SZ])
        struct.pack_into("<I", par, 0, MENU_KEYS[i])
        struct.pack_into("<I", par, 4, MENU_SIZE)               # size class 7
        params += par
    assert len(rows) == PG_ROWS_NEW * PG_ROW_SZ
    assert len(params) == PG_ROWS_NEW * PG_PARAM_SZ
    assert len(ptrs) == PG_ROWS_NEW * 8
    struct.pack_into("<Q", pager, 0x10, M_ROWS)
    struct.pack_into("<Q", pager, 0x18, M_PTRS)
    struct.pack_into("<H", pager, 0x20, PG_ROWS_NEW)

    patches = [
        {"name": "cave_menu_rows_83", "eg_offset": hex(eg_off(M_ROWS)), "va": hex(M_ROWS),
         "old": "", "new": rows.hex(),
         "why": "80 stock frame-size rows (rows 53/54/55 titles restored to the stock "
                "8256x4644 ids) + 3 Open Gate 3:2 rows (f0 3263/3264/3265, "
                "f6 0x30c0/0x30c1/0x30c2), cloned from rows 53/54/55"},
        {"name": "cave_menu_ptrs_83", "eg_offset": hex(eg_off(M_PTRS)), "va": hex(M_PTRS),
         "old": "", "new": ptrs.hex(),
         "why": "item pointer table, new rows reuse the source rows' item blocks"},
        {"name": "cave_menu_pagerec", "eg_offset": hex(eg_off(M_PAGEREC)), "va": hex(M_PAGEREC),
         "old": "", "new": pager.hex(),
         "why": "page record clone: +0x10 rows, +0x18 ptrs, +0x20 count 83"},
        {"name": "cave_menu_params_83", "eg_offset": hex(eg_off(M_PARAMS)), "va": hex(M_PARAMS),
         "old": "", "new": params.hex(),
         "why": "param table 83 x 0x18 ({key, size, fps, C, D, f5}); new keys point at "
                "size class 7"},
        {"name": "page237_cell", "eg_offset": hex(eg_off(PAGE_CELL_VA)), "va": hex(PAGE_CELL_VA),
         "old": eg[eg_off(PAGE_CELL_VA):eg_off(PAGE_CELL_VA) + 8].hex(),
         "new": struct.pack("<Q", M_PAGEREC).hex(),
         "why": "state 237 (frame size page) object -> cave page record"},
        {"name": "param_base", "eg_offset": hex(eg_off(PG_NREC)), "va": hex(PG_NREC),
         "old": stock(eg, PG_NREC, "movz x21, #0xbeb8\nmovk x21, #0x41ff, lsl #16").hex(),
         "new": asm_at(PG_NREC, asmcave.abs_text("x21", M_PARAMS), what="param_base").hex(),
         "why": "param table base 0x41FFBEB8 -> cave 0x%08X" % M_PARAMS},
        {"name": "param_count", "eg_offset": hex(eg_off(PG_NCNT)), "va": hex(PG_NCNT),
         "old": stock(eg, PG_NCNT, "movz w1, #0x50").hex(),
         "new": asm_at(PG_NCNT, "movz w1, #%d" % PG_ROWS_NEW, what="param_count").hex(),
         "why": "row-count gate 0x50 -> 0x53"},
    ]
    return {"name": "og_slots_menu", "uses_ids": list(MENU_LABELS), "patch": patches,
            "note": "frame-size page gets 3 extra rows for the 3:2 Open Gate slots "
                    "(opengate_s1 mechanism: rows/item ptrs/page record/param table in cave, "
                    "state-237 cell + param base/count immediates retargeted). Labels are the "
                    "string ids 3263/3264/3265 appended by og_slots_labels.json ('[FX] 8256x5504  "
                    "30p/25p/24p' = recorded 3:2 geometry). NOTE: appended rows of this page were not focusable on "
                    "hardware before (see REPORT, unverified for this build)."}


def dump(obj, path):
    txt = json.dumps(obj, indent=1, ensure_ascii=True) + "\n"
    txt.encode("ascii")
    with open(path, "w", newline="\n") as f:
        f.write(txt)
    print("wrote %-44s %7d B  %2d patches  sha256 %s"
          % (path, len(txt), len(obj["patch"]),
             hashlib.sha256(txt.encode()).hexdigest()[:16]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default=os.path.join(ROOT, "port/base/v3.bin"))
    ap.add_argument("--outdir", default=os.path.join(HERE, "features"))
    ap.add_argument("--nraw41k32", default=os.path.join(
        ROOT, "port/nraw41k32/features/nraw41k32.json"))
    ap.add_argument("--menu", action="store_true")
    ap.add_argument("--no-core", action="store_true")
    a = ap.parse_args()
    eg = load_eg(a.base)
    print("eg payload %d B sha256 %s" % (len(eg), hashlib.sha256(eg).hexdigest()))
    os.makedirs(a.outdir, exist_ok=True)
    src = a.nraw41k32 if os.path.exists(a.nraw41k32) else None
    print("row source feature:", src)
    if not a.no_core:
        dump(mk_core(eg, src), os.path.join(a.outdir, "og_slots.json"))
        dump(mk_hdr7(eg), os.path.join(a.outdir, "og_slots_hdr7.json"))
    if a.menu:
        dump(mk_menu(eg), os.path.join(a.outdir, "og_slots_menu.json"))


if __name__ == "__main__":
    main()

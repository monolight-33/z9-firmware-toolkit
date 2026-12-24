#!/usr/bin/env python3
"""Generate port/h265_fix/features/h265_fix.json -- fix H.265 100/60/45/30/20% rows.

Z9 "video file type" page.  Stock behaviour of the submit handler 0x40564F24:
  key = row-record field f6 -> bounded linear search in the item->format table
  0x41FFC7D4 (count 10) -> on miss value 2 (H.265 8-bit) is written silently.
The five extra rows added by video_file_type_13e used keys 0x30C4..0x30C8 whose
table entries carried values 9..13: values outside 1..6 are not a real format,
so the page reverted to the previous format after OK.

This feature (a) copies the table to the cave, extends it to 17 entries and maps
all five new rows to value 3 (stock "H.265 10-bit MOV"), (b) records the chosen
tier 1..5 in the otherwise unused setting 0x06000F0E through a RAM-safe bridge on
the submit path, and (c) hooks the bitrate selector 0x402F2174 so that the memcpy
source row comes from one of five pre-scaled copies of the stock 45x36 bitrate
table (bps at +0x1C), 100/60/45/30/20 %.

Nothing here writes to a payload address at runtime: the code only calls the
settings setter/getter 0x403E74AC / 0x403E74A8.

CODE GENERATION RULE (this rewrite)
  No aarch64 instruction word of the cave stubs is computed by hand any more.
  Every b / bl / b.cond / mov / ldr / stp of the two cave stubs and of the two
  site hooks is produced by clang --target=aarch64-linux-gnu + ld (asm64.py),
  which resolves every branch immediate against the real VA of site and target.
  The previous hand-encoded S_RATE was blamed for a "bl pointing 260 MB away";
  re-deriving that word with the toolchain shows it was sign-extended correctly
  (0x97E1DCE4 at 0x40B70118 really is bl 0x403E74A8).  What did break S_RATE is
  that the site is a tail b, so x30 holds the caller's lr and every getter call
  destroyed it -- the real memcpy then returned into the middle of the stub.

Two semantic repairs that the assembly rewrite makes explicit (both keep the
documented design, see FIX_ASSEMBLER.md section 3):
  * S_SUB replaces ldr w2,[x8,#0x18] at 0x40564F80 and returns to 0x40564F84,
    so it must perform that load itself -- otherwise the stock key lookup runs
    with a stale w2 and every row falls back to value 2.
  * S_RATE saves/restores x29/x30 around its two getter calls (tail-entered).

usage:  python3 port/h265_fix/mk_h265_fix.py [--eg <eg_payload.bin>] [--out <json>] [--asm]
"""
import argparse, hashlib, json, os, struct, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import asm64

BASE = 0x40160000                      # VA = BASE + eg_offset

# ---------------------------------------------------------------- stock VAs
STOCK_ROWS      = 0x4301BC98           # 10 stock row records, 44 B each
STOCK_PTRS      = 0x4301BE50           # 10 u64 item-blob pointers
PAGE_REC        = 0x44D1CE30           # rows ptr, ptrs ptr, u16 count, u16 0x4C
ITEMVAL_TAB     = 0x41FFC7D4           # u32 key, u32 value  (count 10 in stock)
LABEL_TAB       = 0x41FFBE88           # u32 value, u32 label (count 6 in stock)
RATE_TAB        = 0x41EDC924           # 45 rows x 36 B, bps at +0x1C
BLOB_REUSE      = 0x4304F5D0           # stock item blob used by all 5 tier rows

SITE_ITEMVAL_BASE = 0x40564F44         # movz/movk x21 -> 0x41FFC7D4
SITE_ITEMVAL_CNT  = 0x40564F60         # mov w1,#0xa
SITE_SUB_KEY      = 0x40564F80         # ldr w2,[x8,#0x18]  (hook returns to +4)
SITE_LABEL_BASE   = 0x4056428C
SITE_LABEL_CNT    = 0x4056429C
SITE_RATE         = 0x402F2174         # b 0x4127F880
MEMCPY            = 0x4127F880
SETTER            = 0x403E74AC
GETTER            = 0x403E74A8
BACK              = SITE_SUB_KEY + 4   # 0x40564F84, first stock insn after the hook

SET_FORMAT = 0x06000F06
SET_TIER   = 0x06000F0E

# ---------------------------------------------------------------- cave (VA)
CODE_VA    = 0x40B70000                # S_SUB at +0x000, S_RATE at +0x100
S_SUB_VA   = CODE_VA + 0x000
S_RATE_VA  = CODE_VA + 0x100
ITEMVAL_CAVE = 0x40B71000
LABEL_CAVE   = 0x40B71100
ROWS_CAVE    = 0x40B71200
PTRS_CAVE    = 0x40B71500
RATE_CAVE    = 0x40B72000
RATE_STRIDE  = 0x800

CAVE_LO, CAVE_HI = CODE_VA, RATE_CAVE + 5 * RATE_STRIDE

# ---------------------------------------------------------------- layout data
N_STOCK_ROWS = 10
# (f0 language string id, f6 item id, value for the item->value table,
#  stock row index the record is cloned from, f1 help-string override or None,
#  f5 dispatch override)
NEW_ROWS = [
    (0x0C86, 0x30CA, 7, 2, 0x0A4A, 0x0000),   # ProRes 422 LT    (inherited from 13e)
    (0x0C87, 0x30CB, 8, 3, None,   0x0000),   # ProRes 422 Proxy (inherited from 13e)
    (0x0C88, 0x30C4, 3, 5, None,   0xFFFF),   # H.265 100 %
    (0x0C89, 0x30C5, 3, 5, None,   0xFFFF),   # H.265 60 %
    (0x0C8A, 0x30C6, 3, 5, None,   0xFFFF),   # H.265 45 %
    (0x0C8B, 0x30C7, 3, 5, None,   0xFFFF),   # H.265 30 %
    (0x0C8C, 0x30C8, 3, 5, None,   0xFFFF),   # H.265 20 %
]
# the two ProRes rows are inserted after stock row 3 (as in video_file_type_13e)
INSERT_AFTER = 3
TIER_ROW_TMPL = 5                          # stock row 5 = 0x7dc/0xa4a H.265 10-bit
N_ROWS = N_STOCK_ROWS + len(NEW_ROWS)   # 17
TIER_KEYS = [0x30C4, 0x30C5, 0x30C6, 0x30C7, 0x30C8]
TIER_PCT  = [100, 60, 45, 30, 20]
STOCK_HEVC10_KEYS = [0x2FF3, 0x30B7]    # rows whose value is 3 -> tier back to 100 %

# ---------------------------------------------------------------- probes
# DDR probe words the lead reads back from a guest.  Everything in
# 0xA0FFFD300..0xA0FFFD3FF is plain DDR (the log line already writes
# 0xA0FFFD300); an 8 digit 0xA0FFD310 would land in the IO window and
# strict-fault the moment the guest reads it.
RATE_PROBE = 0xA0FFFD310   # S_RATE mirrors the tier index it finally selects (0..4)
SUB_PROBE = 0xA0FFFD314    # S_SUB mirrors the value it is about to hand to the setter

VARIANTS = {                       # variant -> (feature name, rate probe, sub probe)
    "fix": ("h265_fix", None, None),
    "probe": ("h265_fix_probe", RATE_PROBE, None),
    "probe2": ("h265_fix_probe2", RATE_PROBE, SUB_PROBE),
}

def abs_addr_src(reg, va):
    """movz/movk source loading a 64-bit VA (returns text + instruction count)."""
    assert 0 <= va < (1 << 48), hex(va)
    chunks = [(va >> (16 * i)) & 0xFFFF for i in range(4)]
    lines = ["        movz    %s, #0x%04X" % (reg, chunks[0])]
    for i in range(1, 4):
        if chunks[i]:
            lines.append("        movk    %s, #0x%04X, lsl #%d" % (reg, chunks[i], 16 * i))
    return "\n".join(lines) + "\n", 1 + sum(1 for c in chunks[1:] if c)

def probe_store_src(vreg, addr):
    """str vreg, [x16] with x16 loaded from addr; empty when there is no probe."""
    if addr is None:
        return "", 0
    src, n = abs_addr_src("x16", addr)
    return src + "        str     %s, [x16]\n" % vreg, n + 1

# ---------------------------------------------------------------- immediates
# Only non-branch words are ever built here (count patch); every control-flow
# instruction comes from the assembler (asm64.py).
def movz(rd, imm, sf=1):
    return (0xD2800000 if sf else 0x52800000) | ((imm & 0xFFFF) << 5) | rd
def movk(rd, imm, hw, sf=1):
    return (0xF2800000 if sf else 0x72800000) | (hw << 21) | ((imm & 0xFFFF) << 5) | rd

def mov_imm_src(reg, va):
    """movz/movk source lines loading a 32-bit VA into a w/x register."""
    assert 0 <= va < (1 << 32), hex(va)
    return "        movz %s, #0x%X\n        movk %s, #0x%X, lsl #16" % (
        reg, va & 0xFFFF, reg, (va >> 16) & 0xFFFF)

# ---------------------------------------------------------------- stub sources
def stub_sub_src(probe=None):
    """S_SUB text + instruction count.  probe = DDR word the value is mirrored to."""
    store, n_store = probe_store_src("w1", probe)
    src = """
        ldr     w2, [x8, #0x18]          /* the instruction this hook replaces */
        movz    w10, #0x%04x             /* first tier key 0x30c4 */
        sub     w10, w2, w10
        cmp     w10, #%d
        b.lo    .Ltier
        movz    w11, #0x%04x             /* stock H.265 10-bit row -> tier 100%% */
        cmp     w2, w11
        b.eq    .Lone
        movz    w11, #0x%04x
        cmp     w2, w11
        b.eq    .Lone
        b       BACK
.Ltier:
        add     w10, w10, #1
        b       .Lwrite
.Lone:
        mov     w10, #1
.Lwrite:
        stp     x22, x30, [sp, #-0x10]!
        stp     w1, w2, [sp, #-0x10]!
        mov     w1, w10
%s        /* probe: the tier 1..5 this hook submits */
%s
        bl      SETTER
        ldp     w1, w2, [sp], #0x10
        ldp     x22, x30, [sp], #0x10
        b       BACK
""" % (TIER_KEYS[0], len(TIER_KEYS), STOCK_HEVC10_KEYS[0], STOCK_HEVC10_KEYS[1],
       store, mov_imm_src("w0", SET_TIER))
    return src, 24 + n_store

N_SUB_INS = 24      # base word count, no probe

def stub_rate_src(probe=None):
    """S_RATE text + instruction count.  probe = DDR word the table index goes to."""
    store, n_store = probe_store_src("w0", probe)
    src = """
        stp     x19, x20, [sp, #-0x30]!
        stp     x21, x22, [sp, #0x10]
        stp     x29, x30, [sp, #0x20]    /* tail entered: x30 is the caller lr */
        mov     x19, x0
        mov     x20, x9
%s
        bl      GETTER
        cmp     w0, #3                   /* 3 = H.265 10-bit MOV */
        b.ne    .Lzero
%s
        bl      GETTER
        sub     w0, w0, #1
        cmp     w0, #%d
        b.lo    .Lgo
.Lzero:
        mov     w0, #0
.Lgo:
%s        /* probe: the table index actually used (0..4) */
%s
        lsl     w0, w0, #11
        add     x8, x8, w0, uxtw
        mov     w9, #0x24
        madd    x1, x20, x9, x8
        mov     x0, x19
        mov     w2, #0x24
        ldp     x21, x22, [sp, #0x10]
        ldp     x29, x30, [sp, #0x20]
        ldp     x19, x20, [sp], #0x30
        b       MEMCPY
""" % (mov_imm_src("w0", SET_FORMAT), mov_imm_src("w0", SET_TIER), len(TIER_PCT),
       store, mov_imm_src("x8", RATE_CAVE))
    return src, 29 + n_store

N_RATE_INS = 29     # base word count, no probe

DEFS = {"SETTER": SETTER, "GETTER": GETTER, "MEMCPY": MEMCPY, "BACK": BACK}


def build_sub_bridge(probe=None):
    """S_SUB: hook at 0x40564F80 (ldr w2,[x8,#0x18]), returns to 0x40564F84.

    Live at the site: x8 = pointer to the selected row record, x21 = item->value
    table, w19 = 0x06000F06, w20 = current format value.  The tier 1..5 of the
    five new keys is written to 0x06000F0E first; the stock H.265 10-bit rows
    reset it to 1; every other key is a pass through.  w1 (count) and w2 (key)
    are carried across the setter call on the stack.

    probe: when set, the value handed to the setter (w1) is mirrored to that DDR
    word right before the call, so a guest can tell "the submit path was not
    reached" (word untouched) from "it was reached with value N".
    """
    src, n = stub_sub_src(probe)
    code, syms = asm64.assemble(src, org=S_SUB_VA,
                                defs={k: DEFS[k] for k in ("SETTER", "BACK")},
                                label="S_SUB", n_insn=n)
    return code


def build_rate_hook(probe=None):
    """S_RATE: hook at 0x402F2174 (b 0x4127f880), tail-jumps into the real memcpy.

    Live: x0 = destination, x9 = bitrate table row index, x30 = caller's lr
    (the site is a tail b).  Tier 1..5 -> one of five pre-scaled copies of the
    stock table; anything else (or a non-H.265-10-bit format) -> tier 0, a byte
    exact copy of stock.

    probe: when set, the final table index (0..4) is mirrored to that DDR word
    just before the table is selected.
    """
    src, n = stub_rate_src(probe)
    code, syms = asm64.assemble(src, org=S_RATE_VA,
                                defs={k: DEFS[k] for k in ("GETTER", "MEMCPY")},
                                label="S_RATE", n_insn=n)
    return code


def site_branch(site_va, target_va):
    """The 4-byte b that replaces a stock instruction, encoded by the linker."""
    return asm64.branch(site_va, target_va)


def mov_imm_patch(site_va, reg, value):
    """A movz/movk immediate patch, also built by the assembler (2 words)."""
    code, _ = asm64.assemble(mov_imm_src(reg, value), org=site_va,
                             label="imm@0x%x" % site_va, n_insn=2)
    return code


# ---------------------------------------------------------------- branch audit
def branch_targets(code, va):
    """Decode every b / bl / b.cond in a blob -> [(site_va, kind, target_va)]."""
    out = []
    for i in range(0, len(code) - 3, 4):
        w = struct.unpack_from("<I", code, i)[0]
        if (w & 0x7C000000) == 0x14000000:                 # B / BL
            imm = w & 0x3FFFFFF
            if imm & 0x2000000:
                imm -= 0x4000000
            out.append((va + i, "bl" if w & 0x80000000 else "b", va + i + imm * 4))
        elif (w & 0xFF000010) == 0x54000000:               # B.cond
            imm = (w >> 5) & 0x7FFFF
            if imm & 0x40000:
                imm -= 0x80000
            out.append((va + i, "b.cond", va + i + imm * 4))
    return out


def audit(code, va, allowed):
    """Every branch must land inside [va, va+len) or on one of the allowed VAs."""
    bad = []
    for site, kind, tgt in branch_targets(code, va):
        if not (va <= tgt < va + len(code)) and tgt not in allowed:
            bad.append((hex(site), kind, hex(tgt)))
    return bad


# ---------------------------------------------------------------- stock reader
def load_eg(path):
    if path:
        return open(path, "rb").read()
    sys.path.insert(0, os.path.join(ROOT, "tool"))
    import decrypt_firmware as fw
    key = fw.load_key(os.path.join(ROOT, "nikon_key.json"))
    raw = open(os.path.join(ROOT, "port", "base", "v3.bin"), "rb").read()
    plain = fw.decrypt(raw, *key)
    body = plain[0x20:]
    mods = fw.validate_firmware(memoryview(body))
    eg = [m for m in mods if m[0].startswith("eg")][0]
    return bytes(body[eg[1]:eg[1] + eg[2] - 2])

class Img:
    def __init__(self, eg):
        self.eg = eg
    def get(self, va, n):
        off = va - BASE
        assert 0 <= off and off + n <= len(self.eg), (hex(va), n)
        return self.eg[off:off + n]
    def u32(self, va): return struct.unpack("<I", self.get(va, 4))[0]
    def all_zero(self, va, n): return self.get(va, n).count(0) == n

# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--eg", default=None)
    ap.add_argument("--out", default=None, help="default: features/<variant name>.json")
    ap.add_argument("--variant", default="fix", choices=sorted(VARIANTS),
                    help="fix = shipped hook; probe/probe2 add the DDR probe words")
    ap.add_argument("--asm", action="store_true", help="print both stubs as objdump sees them")
    a = ap.parse_args()
    feat_name, rate_probe, sub_probe = VARIANTS[a.variant]
    if a.out is None:
        a.out = os.path.join(HERE, "features", feat_name + ".json")
    img = Img(load_eg(a.eg))
    print("eg payload sha256", hashlib.sha256(img.eg).hexdigest())
    print("variant %s -> %s (rate probe %s, sub probe %s)"
          % (a.variant, feat_name, rate_probe and "0x%X" % rate_probe,
             sub_probe and "0x%X" % sub_probe))

    # ---- stock data -------------------------------------------------------
    rows = bytearray()
    for i in range(N_STOCK_ROWS):
        rows += img.get(STOCK_ROWS + i * 44, 44)
    ptrs = img.get(STOCK_PTRS, N_STOCK_ROWS * 8)
    itv = [struct.unpack_from("<II", img.get(ITEMVAL_TAB + i * 8, 8)) for i in range(10)]
    lab = [struct.unpack_from("<II", img.get(LABEL_TAB + i * 8, 8)) for i in range(6)]
    rate = img.get(RATE_TAB, 45 * 36)

    # ---- sanity on the stock image ---------------------------------------
    assert itv[0] == (0x307F, 6) and itv[3] == (0x30B7, 3), itv
    assert dict(itv)[0x30B7] == 3 and dict(itv)[0x30B6] == 4
    assert lab[1] == (3, 0x07DC), lab
    assert img.u32(SITE_ITEMVAL_CNT) == 0x52800141, hex(img.u32(SITE_ITEMVAL_CNT))  # mov w1,#0xa
    assert img.u32(SITE_SUB_KEY) == 0xB9401902, hex(img.u32(SITE_SUB_KEY))          # ldr w2,[x8,#0x18]
    assert img.u32(SITE_RATE) == 0x143E35C3, hex(img.u32(SITE_RATE))                # b 0x4127f880
    assert img.u32(SITE_LABEL_CNT) == 0x321F07E1, hex(img.u32(SITE_LABEL_CNT))      # orr w1,wzr,#6
    assert img.u32(SITE_ITEMVAL_BASE) == 0xD2828FA1 or img.u32(SITE_ITEMVAL_BASE) >> 5 & 0xFFFF == 0xC7D4, hex(img.u32(SITE_ITEMVAL_BASE))
    assert img.get(PAGE_REC, 18)[0:8] == struct.pack("<Q", STOCK_ROWS)
    assert img.get(PAGE_REC + 8, 8) == struct.pack("<Q", STOCK_PTRS)
    assert struct.unpack_from("<HH", img.get(PAGE_REC + 16, 4)) == (10, 0x4C)
    assert img.all_zero(CAVE_LO, CAVE_HI - CAVE_LO), "cave window is not zero in v3"

    # ---- new rows --------------------------------------------------------
    def newrow(f0, f6, tmpl_idx, f1, f5):
        r = bytearray(img.get(STOCK_ROWS + tmpl_idx * 44, 44))
        struct.pack_into("<I", r, 0x00, f0)
        if f1 is not None:
            struct.pack_into("<I", r, 0x04, f1)
        struct.pack_into("<I", r, 0x14, f5)
        struct.pack_into("<I", r, 0x18, f6)
        return bytes(r)

    out = bytearray()
    pout = bytearray()
    for i in range(N_STOCK_ROWS):
        if i == INSERT_AFTER + 1:
            for f0, f6, _v, ti, f1, f5 in NEW_ROWS[:2]:
                out += newrow(f0, f6, ti, f1, f5)
                pout += struct.pack("<Q", BLOB_REUSE)
        out += img.get(STOCK_ROWS + i * 44, 44)
        pout += ptrs[i * 8:(i + 1) * 8]
    rows = bytes(out)
    for f0, f6, _v, ti, f1, f5 in NEW_ROWS[2:]:
        rows += newrow(f0, f6, ti, f1, f5)
        pout += struct.pack("<Q", BLOB_REUSE)
    ptrs = bytes(pout)
    assert len(rows) == N_ROWS * 44, len(rows)
    assert len(ptrs) == N_ROWS * 8, len(ptrs)

    itv = list(itv) + [(f6, val) for _f0, f6, val, _ti, _f1, _f5 in NEW_ROWS]
    assert len(itv) == N_ROWS
    itemval = b"".join(struct.pack("<II", k, v) for k, v in itv)

    lab = list(lab) + [(val, f0) for f0, _f6, val, _ti, _f1, _f5 in NEW_ROWS if val > 6]
    label = b"".join(struct.pack("<II", v, l) for v, l in lab)

    # ---- five pre-scaled rate tables ------------------------------------
    tabs = bytearray()
    for pct in TIER_PCT:
        t = bytearray(rate)
        for i in range(45):
            bps = struct.unpack_from("<I", t, i * 36 + 0x1C)[0]
            struct.pack_into("<I", t, i * 36 + 0x1C, (bps * pct + 50) // 100)
        assert len(t) <= RATE_STRIDE
        tabs += bytes(t) + b"\x00" * (RATE_STRIDE - len(t))
    assert len(tabs) == 5 * RATE_STRIDE

    # ---- cave code: assembled + linked, never hand-encoded --------------
    sub = build_sub_bridge(sub_probe)
    rate_hook = build_rate_hook(rate_probe)
    assert len(sub) <= S_RATE_VA - S_SUB_VA, (
        "S_SUB (%d B) must fit below S_RATE 0x%08x" % (len(sub), S_RATE_VA))
    code = bytearray(b"\x00" * (S_RATE_VA - S_SUB_VA))
    code[0:len(sub)] = sub
    code[0x100:0x100 + len(rate_hook)] = rate_hook
    assert len(code) == 0x100 + len(rate_hook)
    code = bytes(code)

    for name, blob, va, allowed in (("S_SUB", sub, S_SUB_VA, {SETTER, BACK}),
                                    ("S_RATE", rate_hook, S_RATE_VA, {GETTER, MEMCPY})):
        bad = audit(blob, va, allowed)
        assert not bad, "%s branches outside cave/known targets: %s" % (name, bad)

    # ---- patches ---------------------------------------------------------
    patches = []
    def P(va, blob, name):
        patches.append({"eg_offset": hex(va - BASE), "new": blob.hex(), "name": name})
    P(CODE_VA, code, "cave code: submit bridge S_SUB + bitrate hook S_RATE (assembler generated)")
    P(ITEMVAL_CAVE, itemval, "item->format table, 17 entries (new rows -> 3 = H.265 10-bit)")
    P(LABEL_CAVE, label, "value->label table, 8 entries (values 7/8 = ProRes LT/Proxy)")
    P(ROWS_CAVE, rows, "17 row records (10 stock + 2 ProRes + 5 H.265 tiers)")
    P(PTRS_CAVE, ptrs, "17 item blob pointers")
    P(RATE_CAVE, bytes(tabs), "5 pre-scaled bitrate tables (100/60/45/30/20 %), 45x36 B each")
    P(PAGE_REC, struct.pack("<QQHH", ROWS_CAVE, PTRS_CAVE, N_ROWS, 0x4C), "page record: rows/ptrs -> cave, count 10 -> 17")
    P(SITE_ITEMVAL_BASE, mov_imm_patch(SITE_ITEMVAL_BASE, "x21", ITEMVAL_CAVE),
      "code: item->value table base -> cave (assembler)")
    P(SITE_ITEMVAL_CNT, struct.pack("<I", movz(1, N_ROWS, sf=0)), "code: item->value count 10 -> 17")
    P(SITE_SUB_KEY, site_branch(SITE_SUB_KEY, S_SUB_VA),
      "code: 0x40564f80 ldr -> b S_SUB (linker encoded)")
    P(SITE_LABEL_BASE, mov_imm_patch(SITE_LABEL_BASE, "x26", LABEL_CAVE),
      "code: value->label base -> cave (assembler)")
    P(SITE_LABEL_CNT, struct.pack("<I", movz(1, len(lab), sf=0)), "code: value->label count 6 -> 8")
    P(SITE_RATE, site_branch(SITE_RATE, S_RATE_VA),
      "code: 0x402f2174 b memcpy -> b S_RATE (linker encoded)")

    # the two site branches are one instruction each and must land on the stubs
    for site, tgt in ((SITE_SUB_KEY, S_SUB_VA), (SITE_RATE, S_RATE_VA)):
        word = next(p for p in patches if int(p["eg_offset"], 16) == site - BASE)["new"]
        t = branch_targets(bytes.fromhex(word), site)
        assert t == [(site, "b", tgt)], (hex(site), t)

    doc = {"name": feat_name, "patch": patches}
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    txt = json.dumps(doc, indent=1)
    assert all(ord(c) < 128 for c in txt), "feature json must be ASCII"
    open(a.out, "w").write(txt + "\n")
    print("wrote", a.out, len(txt), "bytes,", len(patches), "patches")
    print("rows", N_ROWS, "itemval", len(itv), "labels", len(lab), "cave 0x%08x..0x%08x" % (CAVE_LO, CAVE_HI))
    print("S_SUB %d B / %d insn @ 0x%08x ; S_RATE %d B / %d insn @ 0x%08x"
          % (len(sub), len(sub) // 4, S_SUB_VA, len(rate_hook), len(rate_hook) // 4, S_RATE_VA))
    if a.asm:
        print("\n--- S_SUB ---\n" + asm64.disasm(sub, S_SUB_VA))
        print("--- S_RATE ---\n" + asm64.disasm(rate_hook, S_RATE_VA))

if __name__ == "__main__":
    main()

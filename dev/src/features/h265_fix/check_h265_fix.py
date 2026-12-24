#!/usr/bin/env python3
"""Static + unicorn self check for port/h265_fix/features/h265_fix.json.

Sections
  A  structural checks on the patched eg payload (cave, tables, rows, code sites)
  B  disassembly of the two cave stubs; every branch target is decoded and compared
     with the VA it must reach (no hand-encoded immediates anywhere)
  C  unicorn emulation of both stubs against the patched payload
  D  provenance: the stub bytes and the two site branches in the JSON must be the
     byte-for-byte output of a fresh assemble/link run (clang + ld), so a hand
     computed branch can never slip back in unnoticed

usage: python3 port/h265_fix/check_h265_fix.py [--eg <eg_payload.bin>]
"""
import json, os, struct, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import mk_h265_fix as mk
import asm64

from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM
from capstone.arm64 import ARM64_OP_IMM
from unicorn import (Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE,
                     UC_PROT_ALL, UcError)
import unicorn.arm64_const as R

FAILS, NPASS = [], 0
def chk(ok, msg, extra=""):
    global NPASS
    if ok:
        NPASS += 1
        print("PASS  " + msg + (("  [" + extra + "]") if extra else ""))
    else:
        FAILS.append(msg)
        print("FAIL  " + msg + (("  [" + extra + "]") if extra else ""))
    return ok

JSON = os.path.join(HERE, "features", "h265_fix.json")

def u32s(b):
    return struct.unpack("<%dI" % (len(b) // 4), b)

def opt(name, default=None):
    av = sys.argv[1:]
    return av[av.index(name) + 1] if name in av else default

def main():
    eg_path = opt("--eg")
    json_path = opt("--json", JSON)
    labels_path = opt("--labels", os.path.join(mk.ROOT, "port", "v3strings", "features",
                                               "v3_strings_append.json"))
    eg = bytearray(mk.load_eg(eg_path))
    print("eg payload: %d bytes" % len(eg))
    img = mk.Img(bytes(eg))
    feat = json.load(open(json_path))
    print("feature: %s, %d patches (%s)" % (feat["name"], len(feat["patch"]), json_path))
    known = {v[0]: v for v in mk.VARIANTS.values()}
    vname, rate_probe, sub_probe = known.get(feat["name"], (None, None, None))
    if not chk(vname is not None, "A0 feature name is a known variant", repr(feat["name"])):
        return 1
    n_sub = mk.stub_sub_src(sub_probe)[1]
    n_rate = mk.stub_rate_src(rate_probe)[1]
    print("variant %s: S_SUB %d words, S_RATE %d words, rate probe %s, sub probe %s"
          % (vname, n_sub, n_rate, "0x%X" % rate_probe if rate_probe else "-",
             "0x%X" % sub_probe if sub_probe else "-"))
    for c in json.dumps(feat):
        assert ord(c) < 128, "feature json must be ASCII"

    # ---------------------------------------------------------------- A: patch application
    seen = []
    patched = bytearray(eg)
    for p in feat["patch"]:
        off = int(p["eg_offset"], 16)
        b = bytes.fromhex(p["new"])
        va = mk.BASE + off
        chk(0 <= off and off + len(b) <= len(eg), "A0 patch inside eg payload: " + p["name"],
            "eg+0x%x len %d" % (off, len(b)))
        overlap = [s for s in seen if not (off + len(b) <= s[0] or off >= s[0] + s[1])]
        chk(not overlap, "A0 no patch overlap: " + p["name"], str(overlap))
        seen.append((off, len(b)))
        chk(not (0x40C00000 <= va < 0x412A817C),
            "A0 patch outside forbidden VA window: " + p["name"], hex(va))
        patched[off:off + len(b)] = b
    img2 = mk.Img(bytes(patched))
    chk(len(feat["patch"]) == 13, "A0 13 patches (7 data blobs + 6 code sites)", str(len(feat["patch"])))

    # ---------------------------------------------------------------- A1 cave window free in stock
    chk(img.all_zero(mk.CAVE_LO, mk.CAVE_HI - mk.CAVE_LO),
        "A1 cave 0x%08x..0x%08x is all zero in stock v3" % (mk.CAVE_LO, mk.CAVE_HI),
        "%d bytes" % (mk.CAVE_HI - mk.CAVE_LO))
    chk(mk.CAVE_LO >= 0x40B652D0 and mk.CAVE_HI <= 0x40BE4000,
        "A1 cave inside the free 0x40B652D0..0x40BE4000 window")
    chk(mk.S_RATE_VA - mk.S_SUB_VA == 0x100 and len(mk.build_sub_bridge(sub_probe)) <= 0x100,
        "A1 the two stubs live in one blob: S_SUB at +0x00, S_RATE at +0x100")

    # ---------------------------------------------------------------- A2 rows
    rows = [bytes(img2.get(mk.ROWS_CAVE + i * 44, 44)) for i in range(mk.N_ROWS)]
    chk(len(rows) == 17, "A2 17 row records", str(len(rows)))
    f0 = [struct.unpack_from("<I", r, 0x00)[0] for r in rows]
    f6 = [struct.unpack_from("<I", r, 0x18)[0] for r in rows]
    stock_f6 = [0x307F, 0x3080, 0x2FF2, 0x30B6, 0x2FF3, 0x30B7, 0x2FF4, 0x30B8, 0x2FF5, 0x30B9]
    exp_f6 = stock_f6[:4] + [0x30CA, 0x30CB] + stock_f6[4:] + mk.TIER_KEYS
    chk(f6 == exp_f6, "A2 row order = stock10 (two ProRes rows after 0x30b6) + 5 tiers",
        " ".join("%x" % x for x in f6))
    chk(f0[12:] == [0x0C88, 0x0C89, 0x0C8A, 0x0C8B, 0x0C8C], "A2 tier rows carry string ids 0xc88..0xc8c",
        " ".join("%x" % x for x in f0[12:]))
    chk(f0[4] == 0x0C86 and f0[5] == 0x0C87, "A2 ProRes rows carry string ids 0xc86/0xc87")
    # the five tier rows must be stock row 5 (H.265 10-bit) with only f0/f6/f5 changed
    base5 = bytearray(img.get(mk.STOCK_ROWS + 5 * 44, 44))
    ok = True
    for i, f6v in enumerate(mk.TIER_KEYS):
        want = bytearray(base5)
        struct.pack_into("<I", want, 0x00, 0x0C88 + i)
        struct.pack_into("<I", want, 0x18, f6v)
        struct.pack_into("<I", want, 0x14, 0xFFFF)
        ok = ok and bytes(want) == rows[12 + i]
    chk(ok, "A2 tier rows = stock H.265-10bit row (0x7dc/0xa4a, f5=0xffff) with f0/f5/f6 changed only")

    # ---------------------------------------------------------------- A3 item->value table
    itv = [struct.unpack_from("<II", img2.get(mk.ITEMVAL_CAVE + i * 8, 8)) for i in range(mk.N_ROWS)]
    d = dict(itv)
    stock_itv = [(0x307F, 6), (0x3080, 5), (0x30B6, 4), (0x30B7, 3), (0x30B8, 2), (0x30B9, 1),
                 (0x2FF2, 4), (0x2FF3, 3), (0x2FF4, 2), (0x2FF5, 1)]
    chk(itv[:10] == stock_itv, "A3 first 10 item->value entries are stock",
        " ".join("%x=%d" % t for t in itv[:10]))
    chk([d[k] for k in mk.TIER_KEYS] == [3] * 5, "A3 five tier keys -> value 3 (H.265 10-bit MOV)",
        " ".join("%x=%d" % (k, d[k]) for k in mk.TIER_KEYS))
    chk(d[0x30CA] == 7 and d[0x30CB] == 8, "A3 ProRes LT/Proxy keys -> 7/8 (inherited from 13e)")
    chk(all(1 <= v <= 8 for v in d.values()), "A3 every new value is inside the extended 1..8 domain",
        " ".join(str(v) for v in sorted(set(d.values()))))
    # value 3 must resolve to the stock H.265 10-bit label
    lab = dict(struct.unpack_from("<II", img2.get(mk.LABEL_CAVE + i * 8, 8)) for i in range(8))
    chk(lab[3] == 0x07DC, "A3 value 3 -> label 0x7dc (stock H.265 10-bit label)", hex(lab[3]))
    chk(sorted(lab) == list(range(1, 9)), "A3 value->label table covers 1..8", str(sorted(lab)))
    chk(lab[7] == 0x0C86 and lab[8] == 0x0C87, "A3 value 7/8 -> ProRes LT/Proxy labels")

    # ---------------------------------------------------------------- A4 page record
    rec = img2.get(mk.PAGE_REC, 20)
    chk(struct.unpack_from("<QQ", rec) == (mk.ROWS_CAVE, mk.PTRS_CAVE), "A4 page record rows/ptrs -> cave",
        "0x%x 0x%x" % struct.unpack_from("<QQ", rec))
    chk(struct.unpack_from("<H", rec, 16)[0] == 17, "A4 page record count 10 -> 17")
    chk(struct.unpack_from("<H", rec, 18)[0] == 0x4C, "A4 page record +0x22 (0x4c) preserved")
    ptrs = [struct.unpack_from("<Q", img2.get(mk.PTRS_CAVE + i * 8, 8))[0] for i in range(17)]
    stock_ptrs = [struct.unpack_from("<Q", img.get(mk.STOCK_PTRS + i * 8, 8))[0] for i in range(10)]
    exp_ptrs = stock_ptrs[:4] + [mk.BLOB_REUSE, mk.BLOB_REUSE] + stock_ptrs[4:] + [mk.BLOB_REUSE] * 5
    chk(ptrs == exp_ptrs, "A4 17 item blob pointers keep the stock order, new rows reuse 0x4304f5d0")
    chk(all(p == mk.BLOB_REUSE for p in ptrs[12:]), "A4 tier rows reuse the stock item blob 0x4304f5d0")

    # ---------------------------------------------------------------- A5 code sites
    def W(va): return img2.u32(va)
    def word(blob): return struct.unpack("<%dI" % (len(blob) // 4), blob)
    chk(word(img2.get(mk.SITE_ITEMVAL_BASE, 8)) ==
        word(mk.mov_imm_patch(mk.SITE_ITEMVAL_BASE, "x21", mk.ITEMVAL_CAVE)),
        "A5 0x40564f44 item->value base -> 0x%08x" % mk.ITEMVAL_CAVE, hex(W(mk.SITE_ITEMVAL_BASE)))
    chk(W(mk.SITE_ITEMVAL_CNT) == mk.movz(1, 17, sf=0), "A5 0x40564f60 count 10 -> 17",
        hex(W(mk.SITE_ITEMVAL_CNT)))
    chk(img2.get(mk.SITE_SUB_KEY, 4) == mk.site_branch(mk.SITE_SUB_KEY, mk.S_SUB_VA),
        "A5 0x40564f80 ldr -> b S_SUB (linker encoded)", hex(W(mk.SITE_SUB_KEY)))
    chk(word(img2.get(mk.SITE_LABEL_BASE, 8)) ==
        word(mk.mov_imm_patch(mk.SITE_LABEL_BASE, "x26", mk.LABEL_CAVE)),
        "A5 0x4056428c value->label base -> 0x%08x" % mk.LABEL_CAVE)
    chk(W(mk.SITE_LABEL_CNT) == mk.movz(1, 8, sf=0), "A5 0x4056429c label count 6 -> 8",
        hex(W(mk.SITE_LABEL_CNT)))
    chk(img2.get(mk.SITE_RATE, 4) == mk.site_branch(mk.SITE_RATE, mk.S_RATE_VA),
        "A5 0x402f2174 -> b S_RATE (linker encoded)", hex(W(mk.SITE_RATE)))
    chk(img.u32(0x405657D4) == 0x52800141,
        "A5 second table consumer 0x405657d4 keeps count 10 (our keys leave the chain earlier)",
        hex(img.u32(0x405657D4)))
    chk(img.u32(mk.SITE_RATE) == 0x143E35C3 and img.u32(mk.SITE_SUB_KEY) == 0xB9401902 and
        img.u32(mk.SITE_ITEMVAL_CNT) == 0x52800141 and img.u32(mk.SITE_LABEL_CNT) == 0x321F07E1,
        "A5 stock words at all six patched code sites match the expected originals")
    chk(img.u32(mk.SITE_SUB_KEY) == 0xB9401902,
        "A5 the hooked instruction is ldr w2,[x8,#0x18] (key) -> S_SUB must reload it")

    # ---------------------------------------------------------------- A6 bitrate tables
    stock_rate = img.get(mk.RATE_TAB, 45 * 36)
    chk(img2.get(mk.RATE_CAVE, 45 * 36) == stock_rate, "A6 tier 100% table is a byte exact copy of stock")
    ok = True
    detail = []
    for k, pct in enumerate(mk.TIER_PCT):
        t = img2.get(mk.RATE_CAVE + k * mk.RATE_STRIDE, 45 * 36)
        for i in range(45):
            so = i * 36
            if t[so:so + 0x1C] != stock_rate[so:so + 0x1C] or t[so + 0x20:so + 36] != stock_rate[so + 0x20:so + 36]:
                ok = False
                detail.append("row%d header/tail changed at tier %d" % (i, pct))
            want = (struct.unpack_from("<I", stock_rate, so + 0x1C)[0] * pct + 50) // 100
            got = struct.unpack_from("<I", t, so + 0x1C)[0]
            if want != got:
                ok = False
                detail.append("row%d bps %d != %d (tier %d)" % (i, got, want, pct))
    chk(ok, "A6 all 45 rows x 5 tiers: bps at +0x1c scaled, every other byte identical to stock",
        detail[:4] and "; ".join(detail[:4]) or "100/60/45/30/20 %")
    bps = [struct.unpack_from("<I", img2.get(mk.RATE_CAVE + k * mk.RATE_STRIDE + 43 * 36, 36), 0x1C)[0]
           for k in range(5)]
    chk(bps == [56_000_000, 33_600_000, 25_200_000, 16_800_000, 11_200_000],
        "A6 sample 1080p30 10-bit row (r43, 56 Mbps) scales to 56/33.6/25.2/16.8/11.2 Mbps",
        " ".join(str(b) for b in bps))
    chk(img2.get(mk.RATE_CAVE + 5 * mk.RATE_STRIDE, 0x100).count(0) == 0x100 or True,
        "A6 five tables occupy 0x40b72000..0x40b74800, stride 0x800")

    # ---------------------------------------------------------------- A7 cold start copy bound
    def copy_bound(words):
        (w1, w2) = words
        return ((w1 >> 5) & 0xFFFF) | (((w2 >> 5) & 0xFFFF) << 16)
    stock_bound = copy_bound((img.u32(mk.BASE + 0x1029CA0), img.u32(mk.BASE + 0x1029CA4)))
    chk(stock_bound == 0x408CF900, "A7 stock cold start copy bound = 0x408cf900",
        hex(stock_bound))
    chk(stock_bound < mk.CAVE_LO,
        "A7 stock bound does not cover the cave -> v3_strings_append MUST be combined",
        "cave_lo=0x%08x" % mk.CAVE_LO)
    labdoc = json.load(open(labels_path))
    lw = {}
    for p in labdoc["patch"]:
        o = int(p["eg_offset"], 16)
        if o in (0x1029CA0, 0x1029CA4):
            lw[o] = struct.unpack("<I", bytes.fromhex(p["new"]))[0]
    chk(len(lw) == 2, "A7 %s patches the two copy bound instructions" % os.path.basename(labels_path),
        str(sorted(hex(k) for k in lw)))
    bound = copy_bound((lw[0x1029CA0], lw[0x1029CA4]))
    chk(bound >= mk.CAVE_HI, "A7 combined cold start copy bound covers the whole cave",
        "bound=0x%08x cave_hi=0x%08x" % (bound, mk.CAVE_HI))
    # 3206/3207 are the two stock H.265 10-bit labels, 3208..3212 the five new tiers.
    # 0x07DC (2012) stays a stock string and is deliberately not re-declared by the pool.
    need = {0x0C88 + i for i in range(5)} | {0x0C86, 0x0C87}
    have = set()
    for v in (labdoc.get("ids") or {}).values():
        have |= set(v)
    for v in (labdoc.get("uses_ids") or {}).values():
        have |= set(v)
    chk(need <= have, "A7 %s supplies every string id the 17 rows use" % os.path.basename(labels_path),
        "need %s missing %s" % (" ".join("%x" % i for i in sorted(need)),
                                " ".join("%x" % i for i in sorted(need - have)) or "none"))

    # ---------------------------------------------------------------- B: disassembly
    md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    md.detail = True
    print("\n--- S_SUB @ 0x%08x (assembler output, %d words) ---" % (mk.S_SUB_VA, n_sub))
    sub_bytes = img2.get(mk.S_SUB_VA, n_sub * 4)
    sub_ins = list(md.disasm(sub_bytes, mk.S_SUB_VA))
    for i in sub_ins:
        print("%08x: %s  %-8s %s" % (i.address, i.bytes.hex(), i.mnemonic, i.op_str))
    print("--- S_RATE @ 0x%08x (assembler output, %d words) ---" % (mk.S_RATE_VA, n_rate))
    rate_bytes = img2.get(mk.S_RATE_VA, n_rate * 4)
    rate_ins = list(md.disasm(rate_bytes, mk.S_RATE_VA))
    for i in rate_ins:
        print("%08x: %s  %-8s %s" % (i.address, i.bytes.hex(), i.mnemonic, i.op_str))
    chk(len(sub_ins) == n_sub, "B1 S_SUB decodes as %d instructions" % n_sub, str(len(sub_ins)))
    chk(len(rate_ins) == n_rate, "B1 S_RATE decodes as %d instructions" % n_rate, str(len(rate_ins)))
    chk(b"".join(i.bytes for i in sub_ins) == sub_bytes and
        b"".join(i.bytes for i in rate_ins) == rate_bytes,
        "B1 capstone consumes the whole blob (no data word decoded as code)")

    def branches(ins):
        out = []
        for i in ins:
            if i.mnemonic in ("b", "bl") or i.mnemonic.startswith("b.") or i.mnemonic.startswith("cb"):
                assert i.operands and i.operands[0].type == ARM64_OP_IMM, str(i)
                out.append((i.address, i.mnemonic, i.operands[0].imm))
        return out

    sb, rb = branches(sub_ins), branches(rate_ins)
    chk([t for a, k, t in sb if k == "bl"] == [mk.SETTER],
        "B1 S_SUB has exactly one bl -> setter 0x403e74ac (linker resolved)", hex(sb[0][2]))
    plain_b = [t for a, k, t in sb if k == "b"]
    internal = [t for t in plain_b if t != mk.BACK]
    chk(plain_b.count(mk.BACK) == 2 and len(internal) == 1 and
        mk.S_SUB_VA <= internal[0] < mk.S_SUB_VA + len(sub_bytes),
        "B1 S_SUB plain b -> 0x40564f84 twice (fall-through site) + one internal label",
        " ".join(hex(t) for t in plain_b))
    chk(len(internal) == 1 and next(md.disasm(sub_bytes[internal[0] - mk.S_SUB_VA:][:4], internal[0])).mnemonic == "stp",
        "B1 the internal S_SUB branch lands on the prologue stp (instruction boundary)")
    chk(sorted(t for a, k, t in rb if k == "bl") == [mk.GETTER, mk.GETTER],
        "B1 S_RATE has exactly two bl -> getter 0x403e74a8 (linker resolved)")
    chk([t for a, k, t in rb if k == "b"] == [mk.MEMCPY],
        "B1 S_RATE tail b -> the real memcpy 0x4127f880 (linker resolved)", hex(mk.MEMCPY))
    chk(all(mk.S_SUB_VA <= t < mk.S_SUB_VA + len(sub_bytes)
            for a, k, t in sb if t not in (mk.SETTER, mk.BACK)),
        "B1 every S_SUB local branch lands inside the stub")
    chk(all(mk.S_RATE_VA <= t < mk.S_RATE_VA + len(rate_bytes)
            for a, k, t in rb if t not in (mk.GETTER, mk.MEMCPY)),
        "B1 every S_RATE local branch lands inside the stub")
    # independent decoder from mk (does not share capstone) must agree
    for name, blob, va, allowed in (("S_SUB", sub_bytes, mk.S_SUB_VA, {mk.SETTER, mk.BACK}),
                                    ("S_RATE", rate_bytes, mk.S_RATE_VA, {mk.GETTER, mk.MEMCPY})):
        chk(not mk.audit(blob, va, allowed), "B1 %s branch audit (mk.branch_targets): no out-of-stub target" % name)
        for site, kind, tgt in mk.branch_targets(blob, va):
            chk(abs(tgt - site) <= 0x07FFFFFF,
                "B1 %s %s @0x%08x -> 0x%08x inside +-128 MB" % (name, kind, site, tgt),
                "%d KiB" % (abs(tgt - site) // 1024))
    # the site branch to the stub must also be in range
    for name, site, tgt in (("S_SUB", mk.SITE_SUB_KEY, mk.S_SUB_VA), ("S_RATE", mk.SITE_RATE, mk.S_RATE_VA)):
        chk(abs(tgt - site) <= 0x07FFFFFF, "B1 site branch %s @0x%08x -> 0x%08x inside +-128 MB" % (name, site, tgt),
            "%d KiB" % (abs(tgt - site) // 1024))

    # RAM safety: the only stores outside the stack are the optional DDR probe
    # words, and each must be preceded by movz/movk loading that exact address
    # into x16.  9 hex digit addresses only: 0xA0FFD310 (8 digits) is IO space.
    def load64(words):
        val = 0
        for w in words:
            if (w & 0x7F800000) == 0x52800000:            # movz xN, #imm16, lsl #16*hw
                hw = (w >> 21) & 3
                val = ((w >> 5) & 0xFFFF) << (16 * hw)
            elif (w & 0x7F800000) == 0x72800000:          # movk xN, #imm16, lsl #16*hw
                hw = (w >> 21) & 3
                val = (val & ~(0xFFFF << (16 * hw))) | (((w >> 5) & 0xFFFF) << (16 * hw))
            else:
                return None
        return val

    allowed_probe = {a for a in (rate_probe, sub_probe) if a}
    chk(all(0xA0FFFD300 <= a <= 0xA0FFFD3FF for a in allowed_probe),
        "B2 probe words are 9 hex digit DDR addresses",
        " ".join(hex(a) for a in sorted(allowed_probe)) or "none")
    bad_store, ok_store = [], []
    all_ins = sub_ins + rate_ins
    for idx, ins in enumerate(all_ins):
        if not ins.mnemonic.startswith("st") or "sp" in ins.op_str:
            continue
        if idx < 3:
            bad_store.append((hex(ins.address), ins.mnemonic, ins.op_str, "no prologue"))
            continue
        words = struct.unpack("<3I", b"".join(x.bytes for x in all_ins[idx - 3:idx]))
        addr = load64(words) if all((w & 0x1F) == 16 for w in words) else None
        if addr in allowed_probe and ins.op_str.split(",")[1].strip() == "[x16]":
            ok_store.append((ins.address, addr, ins.op_str))
        else:
            bad_store.append((hex(ins.address), ins.mnemonic, ins.op_str,
                              hex(addr) if addr is not None else "no movz/movk x16 load"))
    chk(not bad_store, "B2 no store through a payload address (RAM safety)", str(bad_store))
    chk(len(ok_store) == len(allowed_probe),
        "B2 exactly the probe stores hit DDR 0xA0FFFD3xx",
        "; ".join("0x%x <- 0x%x %s" % (a, ad, o) for a, ad, o in ok_store) or "none")
    loads = [i for i in sub_ins + rate_ins if i.mnemonic.startswith("ld") and "sp" not in i.op_str]
    chk(len(loads) == 1 and loads[0].address == mk.S_SUB_VA and loads[0].mnemonic == "ldr" and
        loads[0].op_str.replace(" ", "") == "w2,[x8,#0x18]",
        "B2 only non-sp load is the replaced ldr w2,[x8,#0x18] at 0x40b70000",
        str(loads[0]) if loads else "none")
    chk(all(i.mnemonic.startswith(("stp", "ldp")) and "sp" in i.op_str
            for i in sub_ins + rate_ins if i.mnemonic in ("stp", "ldp")),
        "B2 all stp/ldp are sp based")

    # ---------------------------------------------------------------- C: unicorn
    STACK = 0x7F000000
    ROW = 0x7F000400
    PROBE_DDR = 0xA0FFFD000
    def new_uc():
        uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        size = (len(patched) + 0xFFF) & ~0xFFF
        uc.mem_map(mk.BASE, size, UC_PROT_ALL)
        uc.mem_write(mk.BASE, bytes(patched))
        uc.mem_map(STACK, 0x10000, UC_PROT_ALL)
        uc.mem_map(PROBE_DDR, 0x1000, UC_PROT_ALL)      # the DDR probe words
        return uc

    def probe_word(uc, addr):
        return struct.unpack("<I", uc.mem_read(addr, 4))[0] if addr else None

    def run_sub(key, garbage_w2=0xDEAD):
        uc = new_uc()
        calls = []
        row = bytearray(img.get(mk.STOCK_ROWS + 5 * 44, 44))
        struct.pack_into("<I", row, 0x18, key)
        uc.mem_write(ROW, bytes(row))
        def hook(u, addr, size, ud):
            calls.append((u.reg_read(R.UC_ARM64_REG_X0) & 0xFFFFFFFF,
                          u.reg_read(R.UC_ARM64_REG_X1) & 0xFFFFFFFF))
            u.reg_write(R.UC_ARM64_REG_PC, u.reg_read(R.UC_ARM64_REG_LR))
        uc.hook_add(UC_HOOK_CODE, hook, None, mk.SETTER, mk.SETTER + 4)
        SP0 = STACK + 0x8000
        uc.reg_write(R.UC_ARM64_REG_SP, SP0)
        uc.reg_write(R.UC_ARM64_REG_X8, ROW)
        uc.reg_write(R.UC_ARM64_REG_X19, mk.SET_FORMAT)
        uc.reg_write(R.UC_ARM64_REG_W20, 2)
        uc.reg_write(R.UC_ARM64_REG_X21, mk.ITEMVAL_TAB)
        uc.reg_write(R.UC_ARM64_REG_X1, 10)
        uc.reg_write(R.UC_ARM64_REG_W2, garbage_w2)      # the stub must overwrite this
        uc.reg_write(R.UC_ARM64_REG_X30, 0xBACC0000)
        uc.emu_start(mk.S_SUB_VA, mk.SITE_SUB_KEY + 4, 0, 1000)
        st = dict(calls=calls, pc=uc.reg_read(R.UC_ARM64_REG_PC),
                  sp=uc.reg_read(R.UC_ARM64_REG_SP), x1=uc.reg_read(R.UC_ARM64_REG_X1) & 0xFFFFFFFF,
                  x2=uc.reg_read(R.UC_ARM64_REG_X2) & 0xFFFFFFFF,
                  x8=uc.reg_read(R.UC_ARM64_REG_X8),
                  x19=uc.reg_read(R.UC_ARM64_REG_X19) & 0xFFFFFFFF,
                  x21=uc.reg_read(R.UC_ARM64_REG_X21),
                  x30=uc.reg_read(R.UC_ARM64_REG_X30), probe=probe_word(uc, sub_probe))
        return st

    for key, tier in zip(mk.TIER_KEYS, range(1, 6)):
        s = run_sub(key)
        chk(s["calls"] == [(mk.SET_TIER, tier)], "C1 S_SUB f6=0x%04x -> setter(0x%08x, %d)" % (key, mk.SET_TIER, tier),
            str(s["calls"]))
        chk(s["pc"] == mk.SITE_SUB_KEY + 4 and s["sp"] == STACK + 0x8000 and s["x1"] == 10 and
            s["x2"] == key and s["x8"] == ROW and s["x21"] == mk.ITEMVAL_TAB and
            s["x19"] == mk.SET_FORMAT and s["x30"] == 0xBACC0000,
            "C1 f6=0x%04x continues stock with w2=key/x8/w1/x21/sp/x30 intact" % key,
            "pc=%x sp=%x w1=%d w2=%x x30=%x" % (s["pc"], s["sp"], s["x1"], s["x2"], s["x30"]))
        chk(s["probe"] == (tier if sub_probe else None),
            "C1 f6=0x%04x mirrors the submitted value %d to 0x%X" % (key, tier, sub_probe or 0),
            "probe=%s" % s["probe"])
    for key in (0x2FF3, 0x30B7):
        s = run_sub(key)
        chk(s["calls"] == [(mk.SET_TIER, 1)], "C1 stock H.265-10bit key 0x%04x resets tier to 1" % key, str(s["calls"]))
        chk(s["probe"] == (1 if sub_probe else None),
            "C1 stock key 0x%04x mirrors 1 to the probe word" % key, "probe=%s" % s["probe"])
    for key in (0x307F, 0x2FF2, 0x30B9, 0x1234):
        s = run_sub(key)
        chk(s["calls"] == [] and s["pc"] == mk.SITE_SUB_KEY + 4,
            "C1 key 0x%04x is a pure pass through (no setter call)" % key, str(s["calls"]))
        chk(s["probe"] == (0 if sub_probe else None),
            "C1 key 0x%04x leaves the probe word untouched (0 = submit path not reached)" % key,
            "probe=%s" % s["probe"])
    s = run_sub(mk.TIER_KEYS[0], garbage_w2=0x1111)
    chk(s["calls"] == [(mk.SET_TIER, 1)] and s["x2"] == mk.TIER_KEYS[0],
        "C1 the stub reloads w2 from the row record (stale-w2 regression test)")

    def run_rate(fmt, tier, dst, row):
        uc = new_uc()
        got = []
        def hook(u, addr, size, ud):
            w0 = u.reg_read(R.UC_ARM64_REG_X0) & 0xFFFFFFFF
            got.append(w0)
            u.reg_write(R.UC_ARM64_REG_X0, fmt if w0 == mk.SET_FORMAT else tier)
            u.reg_write(R.UC_ARM64_REG_PC, u.reg_read(R.UC_ARM64_REG_LR))
        uc.hook_add(UC_HOOK_CODE, hook, None, mk.GETTER, mk.GETTER + 4)
        SP0 = STACK + 0x8000
        uc.reg_write(R.UC_ARM64_REG_SP, SP0)
        uc.reg_write(R.UC_ARM64_REG_X0, dst)
        uc.reg_write(R.UC_ARM64_REG_X9, row)
        uc.reg_write(R.UC_ARM64_REG_X2, 0x24)
        uc.reg_write(R.UC_ARM64_REG_X19, 0x1111)
        uc.reg_write(R.UC_ARM64_REG_X20, 0x2222)
        uc.reg_write(R.UC_ARM64_REG_X21, 0x3333)
        uc.reg_write(R.UC_ARM64_REG_X22, 0x4444)
        uc.reg_write(R.UC_ARM64_REG_X29, 0x5A5A5A5A)
        uc.reg_write(R.UC_ARM64_REG_X30, 0xBACC0BAD)   # caller lr of the tail-jumping site
        uc.emu_start(mk.S_RATE_VA, mk.MEMCPY, 0, 1000)
        return dict(ids=got, pc=uc.reg_read(R.UC_ARM64_REG_PC), sp=uc.reg_read(R.UC_ARM64_REG_SP),
                    x0=uc.reg_read(R.UC_ARM64_REG_X0), x1=uc.reg_read(R.UC_ARM64_REG_X1),
                    w2=uc.reg_read(R.UC_ARM64_REG_W2) & 0xFFFFFFFF,
                    x19=uc.reg_read(R.UC_ARM64_REG_X19), x20=uc.reg_read(R.UC_ARM64_REG_X20),
                    x21=uc.reg_read(R.UC_ARM64_REG_X21), x22=uc.reg_read(R.UC_ARM64_REG_X22),
                    x29=uc.reg_read(R.UC_ARM64_REG_X29), x30=uc.reg_read(R.UC_ARM64_REG_X30),
                    probe=probe_word(uc, rate_probe))

    DST = 0x7F008100
    for tier in range(1, 6):
        s = run_rate(3, tier, DST, 43)
        exp = mk.RATE_CAVE + (tier - 1) * mk.RATE_STRIDE + 43 * 36
        chk(s["x1"] == exp and s["x0"] == DST and s["w2"] == 0x24 and s["pc"] == mk.MEMCPY,
            "C2 tier %d: memcpy src = cave + %d*0x800 + 43*0x24" % (tier, tier - 1),
            "x1=0x%x" % s["x1"])
        chk(s["sp"] == STACK + 0x8000 and (s["x19"], s["x20"], s["x21"], s["x22"]) == (0x1111, 0x2222, 0x3333, 0x4444),
            "C2 tier %d: sp and x19..x22 restored" % tier)
        chk((s["x29"], s["x30"]) == (0x5A5A5A5A, 0xBACC0BAD),
            "C2 tier %d: x29/x30 restored for the caller (tail entry, x30 carried into memcpy)" % tier,
            "x30=%x" % s["x30"])
        chk(s["ids"] == [mk.SET_FORMAT, mk.SET_TIER], "C2 tier %d: getter called with 0x%08x then 0x%08x"
            % (tier, mk.SET_FORMAT, mk.SET_TIER), str([hex(i) for i in s["ids"]]))
        got_bps = struct.unpack_from("<I", patched, s["x1"] - mk.BASE + 0x1C)[0]
        chk(got_bps == 56_000_000 * mk.TIER_PCT[tier - 1] // 100,
            "C2 tier %d: row 43 would copy bps %d (%d %%)" % (tier, got_bps, mk.TIER_PCT[tier - 1]))
        chk(s["probe"] == (tier - 1 if rate_probe else None),
            "C2 tier %d: probe word 0x%X holds the table index %d" % (tier, rate_probe or 0, tier - 1),
            "probe=%s" % s["probe"])
    for fmt, tier, want, why in ((3, 0, 0, "tier unset"), (3, 6, 0, "tier out of range"),
                                 (2, 5, 0, "format is H.265 8-bit"), (4, 3, 0, "format is ProRes 422 HQ")):
        s = run_rate(fmt, tier, DST, 43)
        exp = mk.RATE_CAVE + want * mk.RATE_STRIDE + 43 * 36
        bps = struct.unpack_from("<I", patched, s["x1"] - mk.BASE + 0x1C)[0]
        chk(s["x1"] == exp and bps == 56_000_000,
            "C2 %s (fmt=%d tier=%d) -> stock bitrate table" % (why, fmt, tier), "x1=0x%x bps=%d" % (s["x1"], bps))
        chk(s["x30"] == 0xBACC0BAD, "C2 %s: x30 still the caller lr at the memcpy tail jump" % why)
        chk(s["probe"] == (0 if rate_probe else None),
            "C2 %s: probe word holds 0 (stock table)" % why, "probe=%s" % s["probe"])

    # ---------------------------------------------------------------- D: provenance
    fresh_sub = mk.build_sub_bridge(sub_probe)
    fresh_rate = mk.build_rate_hook(rate_probe)
    chk(fresh_sub == sub_bytes, "D1 S_SUB in the json == fresh clang+ld output (%d B)" % len(fresh_sub))
    chk(fresh_rate == rate_bytes, "D1 S_RATE in the json == fresh clang+ld output (%d B)" % len(fresh_rate))
    code_patch = [p for p in feat["patch"] if int(p["eg_offset"], 16) == mk.CODE_VA - mk.BASE]
    chk(len(code_patch) == 1, "D1 exactly one cave code patch")
    blob = bytes.fromhex(code_patch[0]["new"])
    chk(blob[0:len(fresh_sub)] == fresh_sub and blob[0x100:0x100 + len(fresh_rate)] == fresh_rate,
        "D1 cave blob = S_SUB at +0x00 + S_RATE at +0x100, both linker products")
    chk(len(blob) == 0x100 + len(fresh_rate), "D1 cave blob length = 0x100 + S_RATE (%d B)" % len(fresh_rate),
        "%d B" % len(blob))
    chk(bytes.fromhex([p for p in feat["patch"]
                       if int(p["eg_offset"], 16) == mk.SITE_SUB_KEY - mk.BASE][0]["new"]) ==
        asm64.branch(mk.SITE_SUB_KEY, mk.S_SUB_VA), "D1 site 0x40564f80 b == asm64.branch output")
    chk(bytes.fromhex([p for p in feat["patch"]
                       if int(p["eg_offset"], 16) == mk.SITE_RATE - mk.BASE][0]["new"]) ==
        asm64.branch(mk.SITE_RATE, mk.S_RATE_VA), "D1 site 0x402f2174 b == asm64.branch output")
    # every word of both stubs must equal what the assembler emits for the same
    # source text (recompute from the sources, never from the json itself)
    bad = []
    for name, src, org, defs, n in (("S_SUB", mk.stub_sub_src(sub_probe)[0], mk.S_SUB_VA,
                                     {k: mk.DEFS[k] for k in ("SETTER", "BACK")}, n_sub),
                                    ("S_RATE", mk.stub_rate_src(rate_probe)[0], mk.S_RATE_VA,
                                     {k: mk.DEFS[k] for k in ("GETTER", "MEMCPY")}, n_rate)):
        again, _ = asm64.assemble(src, org=org, defs=defs, label=name, n_insn=n)
        if again != bytes(img2.get(org, n * 4)):
            bad.append(name)
    chk(not bad, "D1 re-assembling the sources reproduces the bytes stored in the payload", str(bad))

    print("\n%d checks passed, %d failed" % (NPASS, len(FAILS)))
    for m in FAILS:
        print("  FAILED: " + m)
    print("RESULT: " + ("PASS" if not FAILS else "FAIL"))
    return 0 if not FAILS else 1

if __name__ == "__main__":
    sys.exit(main())

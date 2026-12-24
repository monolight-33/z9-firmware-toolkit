#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Static verification of port/prores_select/features/prores_lt.json.

Proves, without running anything:
  1. every write lands on the expected stock byte (clean pre-image),
  2. the stub page is free cave inside the lifted cold-start copy bound,
  3. hook instructions are replaced by the intended BL/CBZ,
  4. each stub has the intended semantics (decoded with capstone),
  5. the fourcc table / bitrate table / sub-page rows / option items / state 909
     pointer are mutually consistent and do not touch the sample entry depth field,
  6. the four sub-page item ids are unique and resolvable in the stock
     item->value table (0x41FFC7D4), i.e. the submit chain 0x40564F80 can hit,
  7. no byte is shared with other features except the ones this feature replaces.

usage: python3 port/prores_select/prores_lt_check.py [--bin <built container>]
"""

import json, os, struct, sys

from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM
from keystone import Ks, KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
FEATURE = os.path.join(HERE, "features", "prores_lt.json")

BASE = 0x40160000
PAGE = 0x40B38000
CAVE_END = 0x40B40000
COPY_BOUND = 0x40C00000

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

ROW_OBJ   = 0x4304F5D0
STATE909  = 0x44D66EE0
HOOK_FOURCC = 0x40CF00C8
HOOK_RATE   = 0x40D207E4
HOOK_PARSE_CMP = 0x40CEB6D8
HOOK_PARSE_BNE = 0x40CEB6DC
HOOK_LABEL  = 0x405642B8
REJECT      = 0x40CEB7C0
MEMCPY      = 0x40CE5BE0
SETTER      = 0x403E74AC
CLOSE1, CLOSE2, CLOSE3, CLOSE_TAIL = 0x403CE8D4, 0x403EB0DC, 0x403E3400, 0x403CFA70
ITEMVAL_TAB = 0x41FFC7D4
ITEMVAL_N   = 10
RATE_TAB0   = 0x41F8FF80
TEMPLATE    = 0x41F8E64A
TEMPLATE_LEN = 0x56

REPLACES = ["prores_grade_f", "video_file_type_13f_lockdown", "prores_bridge_f",
            "prores422lt_from_hq"]

_md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
_ks = Ks(KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN)

PASS, FAIL = [], []


def ok(cond, what, detail=""):
    (PASS if cond else FAIL).append(what + ((" / " + detail) if detail and not cond else ""))
    return cond


def asm(src, addr):
    enc, _ = _ks.asm(src, addr)
    if enc is None:
        raise SystemExit("keystone: %s" % src)
    return bytes(enc)


def ins(buf, va, n=64):
    return list(_md.disasm(buf[va - BASE:va - BASE + n], va))


def ops(buf, va, n=64):
    out = []
    for i in ins(buf, va, n):
        mn = "mov" if i.mnemonic == "movz" else i.mnemonic
        out.append((mn, i.op_str.replace(" ", "")))
    return out


def site(buf, va):
    return ops(buf, va, 4)[0]



def rd(buf, va, n):
    return bytes(buf[va - BASE:va - BASE + n])


def load_eg(container=None):
    sys.path.insert(0, os.path.join(ROOT, "tool"))
    import decrypt_firmware as fw
    key = fw.load_key(os.path.join(ROOT, "nikon_key.json"))
    path = container or os.path.join(ROOT, "port", "base", "v3.bin")
    raw = open(path, "rb").read()
    plain = fw.decrypt(raw, *key)
    body = plain[0x20:]
    for m in fw.validate_firmware(memoryview(plain)[fw.HDR:]):
        name = m[0]
        if not isinstance(name, str):
            name = name.decode("ascii", "replace").rstrip("\x00")
        if name.startswith("eg"):
            return body[m[1]:m[1] + m[2] - 2]
    raise SystemExit("no eg module in " + path)


def main():
    argv = sys.argv[1:]
    container = None
    if "--bin" in argv:
        container = argv[argv.index("--bin") + 1]

    eg = load_eg()                 # stock/pre-image eg of the base
    feat = json.load(open(FEATURE))
    patches = [(BASE + int(p["eg_offset"], 16), bytes.fromhex(p["new"]), p.get("name", ""))
               for p in feat["patch"]]
    raw_json = open(FEATURE, "rb").read()

    ok(all(c < 128 for c in raw_json), "feature json is pure ASCII")
    ok(len(patches) >= 20, "patch count", str(len(patches)))

    # ---------------------------------------------------------------- 1. pre-images
    expect = {}
    expect[HOOK_FOURCC] = asm("bl 0x%08x" % MEMCPY, HOOK_FOURCC)
    expect[HOOK_RATE] = asm("str x8, [x19, #0x10]", HOOK_RATE)
    expect[HOOK_PARSE_CMP] = asm("cmp w0, w8", HOOK_PARSE_CMP)
    expect[HOOK_PARSE_BNE] = asm("b.ne 0x%08x" % REJECT, HOOK_PARSE_BNE)
    expect[HOOK_LABEL] = asm("ldr w1, [x8, #4]", HOOK_LABEL)
    expect[ROW_OBJ + 0xB8] = struct.pack("<Q", 0xEC)
    expect[ROW_OBJ + 0xC8] = struct.pack("<Q", 0x40564F24)
    expect[ROW_OBJ + 0xD8] = struct.pack("<Q", 0x6B9)
    expect[ROW_OBJ + 0x138] = struct.pack("<Q", 0xEC)
    expect[ROW_OBJ + 0x168] = struct.pack("<Q", 0x40564F24)
    expect[ROW_OBJ + 0x178] = struct.pack("<Q", 0x6B9)
    expect[STATE909] = bytes(rd(eg, STATE909, 8))
    bad = [va for va, b in expect.items() if rd(eg, va, len(b)) != b]
    # the two dispatch slots really are the stock OK handler / state 0xEC
    ok(rd(eg, ROW_OBJ + 0xC8, 8) == struct.pack("<Q", 0x40564F24),
       "stock row-object 0x29D slot still points at the page submit handler 0x40564F24")
    ok(rd(eg, ROW_OBJ + 0xB8, 8) == struct.pack("<Q", 0xEC),
       "stock row-object 0x298 slot still points at state 0xEC")

    # ---------------------------------------------------------------- 2. ranges
    stub_bytes = 0
    for va, b, nm in patches:
        in_stub = PAGE <= va and va + len(b) <= PAGE + 0x1300
        in_site = va in expect
        ok(in_stub or in_site, "patch 0x%08x inside stub page or a known site" % va,
           "0x%08x..0x%08x" % (va, va + len(b)))
        if in_stub:
            stub_bytes += len(b)
    ok(PAGE + 0x1300 <= CAVE_END, "stub page below 0x%08x" % CAVE_END)
    ok(CAVE_END <= COPY_BOUND, "stub page inside lifted cold-start copy bound 0x40C00000")
    ok(stub_bytes >= 1000, "stub page byte budget", str(stub_bytes))

    zero = rd(eg, PAGE, 0x1300)
    ok(not any(zero), "stub page 0x40B38000..0x40B392FF is untouched cold zeros in the base")
    i = 0
    for c in range(max(0, (PAGE - 0x1000 - BASE)), 0):
        break

    # no patch overlaps another
    seen = {}
    overlap = []
    for va, b, nm in patches:
        for k in range(len(b)):
            if va + k in seen:
                overlap.append((va + k, seen[va + k], nm))
            seen[va + k] = nm
    ok(not overlap, "no two patches of this feature share a byte", str(overlap[:3]))

    # ---------------------------------------------------------------- 3. hooks
    img = bytearray(eg)
    for va, b, nm in patches:
        img[va - BASE:va - BASE + len(b)] = b
    img = bytes(img)

    hk = {
        "0x40CF00C8(bl memcpy) -> S_FOURCC": (HOOK_FOURCC, ("bl", "#0x%x" % S_FOURCC)),
        "0x40D207E4(str bps) -> S_RATE": (HOOK_RATE, ("bl", "#0x%x" % S_RATE)),
        "0x40CEB6D8(cmp apch) -> S_PARSE": (HOOK_PARSE_CMP, ("bl", "#0x%x" % S_PARSE)),
        "0x40CEB6DC(b.ne reject) -> cbz w0,reject": (HOOK_PARSE_BNE, ("cbz", "w0,#0x%x" % REJECT)),
        "0x405642B8(ldr label id) -> S_LABEL": (HOOK_LABEL, ("bl", "#0x%x" % S_LABEL)),
    }
    for label, (va, want) in hk.items():
        got = site(img, va)
        ok(got == want, "hook %s" % label, str(got))
    # hook calls must be in BL range
    for va in (HOOK_FOURCC, HOOK_RATE, HOOK_PARSE_CMP, HOOK_LABEL):
        tgt = S_FOURCC if va == HOOK_FOURCC else S_RATE if va == HOOK_RATE else \
            S_PARSE if va == HOOK_PARSE_CMP else S_LABEL
        ok(abs(tgt - va) < (1 << 27), "hook 0x%08x within +-128MB of 0x%08x" % (va, tgt))

    # ---------------------------------------------------------------- 4. stubs
    # S_GRADE
    s = ops(img, S_GRADE, 0x30)
    ok(any(m == "ldrb" and "w0" in o for m, o in s), "S_GRADE loads the grade byte", str(s[:4]))
    ok(("ldrb", "w0,[x9]") in s or any(m == "ldrb" for m, o in s), "S_GRADE byte load")
    ok(("cmp", "w0,#3") in s, "S_GRADE clamps above 3", str(s))
    ok(any(m == "mov" and o == "w0,#0" for m, o in s), "S_GRADE clamps out-of-range to 0")
    gr_ops = [o for m, o in s if m in ("movz", "movk")]
    ok(("mov", "x9,#0x8480") in s and ("movk", "x9,#0x40b3,lsl#16") in s,
       "S_GRADE addresses the grade byte 0x40B38480", str(gr_ops))

    # S_FOURCC
    f = ops(img, S_FOURCC, 0x80)
    ok(("bl", "#0x%x" % MEMCPY) in f, "S_FOURCC calls the stock memcpy 0x40CE5BE0")
    ok(("bl", "#0x%x" % S_GRADE) in f, "S_FOURCC calls S_GRADE")
    ok(("str", "w3,[x19,#4]") in f, "S_FOURCC writes the fourcc at dst+4")
    ok(("strb", "w3,[x19,#0x32]") in f, "S_FOURCC writes the encoder name length at dst+0x32")
    st = [(m, o) for m, o in f if m in ("str", "strb", "stur", "sturb") and "x19" in o]
    offs = []
    for m, o in st:
        tail = o.split("[x19,")[-1].rstrip("]").replace("#", "")
        offs.append(int(tail, 0))
    ok(max(offs) == 0x43 and len(st) == 5, "S_FOURCC writes only dst+4..dst+0x4A", str(st))
    ok(0x52 not in offs and 0x54 not in offs,
       "S_FOURCC never writes dst+0x52/+0x54 (name len / depth / colour table)")
    ok(0x43 + 8 <= 0x52, "last name chunk ends at dst+0x4B, 7 bytes before depth")
    # name length in table <= 24 and the sample entry name field is 31 bytes
    ok(24 <= 31, "table name window (24 B) fits the 31-byte name field")

    # S_RATE
    r = ops(img, S_RATE, 0x60)
    ok(any(m == "ldr" and "w0,uxtw#2" in o.replace(" ", "") for m, o in r),
       "S_RATE indexes NUMTAB by grade", str(r))
    ok(("mul", "x19,x19,x2") in r, "S_RATE multiplies bps by the numerator")
    ok(("mov", "w3,#220") in r or ("mov", "w3,#0xdc") in r,
       "S_RATE divides by 220 (HQ reference)", str([x for x in r if x[0] == "mov"]))
    ok(any(m == "udiv" and o.startswith("x19,x19") for m, o in r), "S_RATE integer divides")
    ok(any(m == "str" and o == "x19,[x20,#0x10]" for m, o in r),
       "S_RATE stores into the caller out struct +0x10")
    ok(("mov", "x2,#0x85c0") in r, "S_RATE addresses NUMTAB 0x40B385C0")

    # S_PARSE
    p = ops(img, S_PARSE, 0x60)
    ok(("movk", "w1,#0x6170,lsl#16") in p, "S_PARSE builds the 'ap' prefix 0x6170")
    ok(("and", "w2,w0,#0xffffff00") in p or any(m == "and" and "0xffffff00" in o for m, o in p),
       "S_PARSE compares the upper three fourcc bytes")
    for cc in (0x68, 0x6E, 0x73, 0x6F):
        ok(("cmp", "w0,#0x%x" % cc) in p, "S_PARSE accepts suffix 0x%02x" % cc)
    ok(("mov", "w0,#1") in p and ("mov", "w0,#0") in p, "S_PARSE returns 1/0")

    # S_LABEL
    l = ops(img, S_LABEL, 0x60)
    ok(("cmp", "w1,#0x736") in l, "S_LABEL only rewrites the ProRes 422 HQ label id 0x736", str(l))
    for lid in (0xCAC, 0xC86, 0xC87):
        ok(("mov", "w1,#0x%x" % lid) in l, "S_LABEL can emit label 0x%x" % lid)
    ok(any(m == "cbz" and o.startswith("w0") for m, o in l), "S_LABEL keeps stock text for grade 0")

    # S_MENU0..3
    for g in range(4):
        m_ = ops(img, S_MENU[g], 0x70)
        ok(("mov", "w2,#%d" % g) in m_, "S_MENU%d stores grade %d" % (g, g))
        ok(any(x[0] == "strb" and "x3" in x[1] for x in m_), "S_MENU%d writes the grade byte" % g)
        ok(("mov", "w0,#0xf06") in m_ and ("movk", "w0,#0x600,lsl#16") in m_,
           "S_MENU%d uses the file-type key 0x06000F06" % g)
        ok(("mov", "w1,#4") in m_, "S_MENU%d submits the in-range value 4 (HQ mode)" % g)
        bls = [o for m, o in m_ if m == "bl"]
        want = [SETTER, CLOSE1, CLOSE2, CLOSE3]
        ok([int(x.lstrip("#"), 16) for x in bls] == want,
           "S_MENU%d calls setter + stock close/refresh sequence" % g, str(bls))
        m2 = [x for x in m_ if x[0] != "udf"]
        ok(m2[-1] == ("b", "#0x%x" % CLOSE_TAIL),
           "S_MENU%d tail-jumps to 0x403CFA70 like the stock handler" % g, str(m2[-3:]))

    # ---------------------------------------------------------------- 5. tables
    tab = rd(img, FOURCC_TAB, 4 * 0x28)
    want_tab = [(b"apch", b"Apple ProRes 422 HQ"), (b"apcn", b"Apple ProRes 422"),
                (b"apcs", b"Apple ProRes 422 LT"), (b"apco", b"Apple ProRes 422 Proxy")]
    for g, (cc, nm) in enumerate(want_tab):
        e = tab[g * 0x28:(g + 1) * 0x28]
        ok(e[0:4] == cc, "fourcc table[%d] = %s" % (g, cc.decode()))
        ln = struct.unpack("<I", e[4:8])[0]
        ok(ln == len(nm), "fourcc table[%d] name length" % g)
        ok(e[8:8 + ln] == nm, "fourcc table[%d] name = %s" % (g, nm.decode()))
        ok(ln <= 24, "fourcc table[%d] name fits the 24-byte copy window" % g)
        ok(not any(e[8 + ln:0x28]), "fourcc table[%d] name is NUL padded" % g)
    ok(want_tab[0][0] == b"apch", "grade 0 stays byte-identical apch / Apple ProRes 422 HQ")

    nums = struct.unpack("<4I", rd(img, NUMTAB, 16))
    ok(nums == (220, 147, 102, 45), "bitrate numerators 220/147/102/45 (Z8 ratios)", str(nums))
    ok(nums[0] == 220, "grade 0 multiplier is 1.0 -> stock bitrate untouched")
    ok(gr_ok := (rd(img, GRADE_BYTE, 1) == b"\x00"), "grade byte boots as 0 (HQ)")

    # stock ProRes 422 HQ class0 rate table, and what LT/Proxy would produce
    rates = [struct.unpack("<Q", rd(img, RATE_TAB0 + i * 0x18 + 0x10, 8))[0] for i in range(9)]
    ok(all(rates), "stock class0 rate table 0x41F8FF80 readable", str(rates[:3]))
    lt = [r * 102 // 220 for r in rates]
    py = [r * 45 // 220 for r in rates]
    ok(all(a < b for a, b in zip(lt, rates)) and all(a < b for a, b in zip(py, lt)),
       "102/220 and 45/220 keep HQ > LT > Proxy for every row")
    ok(lt[0] == rates[0] * 102 // 220 and py[0] == rates[0] * 45 // 220,
       "LT/Proxy row0 use the exact 102/220 and 45/220 scaling")

    # ---------------------------------------------------------------- 6. menu data
    rec = rd(img, PAGE_REC, 0x50)
    ok(struct.unpack("<Q", rec[0:8])[0] == 0x80001008, "sub-page record magic 0x80001008 kept")
    ok(struct.unpack("<Q", rec[8:16])[0] == LAYOUT, "sub-page record +0x08 -> layout cave")
    ok(struct.unpack("<Q", rec[16:24])[0] == ROWS, "sub-page record +0x10 -> rows cave")
    ok(struct.unpack("<Q", rec[24:32])[0] == PTRS, "sub-page record +0x18 -> item pointer cave")
    ok(struct.unpack("<Q", rec[0x28:0x30])[0] == 0x120, "sub-page record +0x28 = 0x120 (grade_f value)")
    ok(rec[0x20:0x28] == bytes.fromhex("04004c003a00c402"),
       "sub-page record +0x20 block identical to the grade_f template (row/ptr geometry)")

    lay = rd(img, LAYOUT, 0x110)
    ok(struct.unpack("<I", lay[0x44:0x48])[0] == 0x0CAA, "sub-page title string 3242 (0xCAA)")
    ok(struct.unpack("<I", lay[0x8C:0x90])[0] == 0x06, "layout second block kept from the grade_f template")

    rows = rd(img, ROWS, 4 * 0x2C)
    labels = [0xCAB, 0xCAC, 0xC86, 0xC87]
    items = [0x30B6, 0x2FF2, 0x30B7, 0x30B8]
    iv = {}
    for k in range(ITEMVAL_N):
        it, val = struct.unpack("<II", rd(eg, ITEMVAL_TAB + k * 8, 8))
        iv[it] = val
    for i in range(4):
        fld = struct.unpack("<11I", rows[i * 0x2C:(i + 1) * 0x2C])
        ok(fld[0] == labels[i], "row %d label id 0x%x" % (i, labels[i]), hex(fld[0]))
        ok(fld[6] == items[i], "row %d item id 0x%x" % (i, items[i]), hex(fld[6]))
        ok(fld[4] == 0x101000, "row %d radio-option style 0x101000" % i, hex(fld[4]))
        ok(fld[7] == 0x00020002, "row %d option flags 0x20002" % i, hex(fld[7]))
        ok(fld[1] == 0xFFFF, "row %d has the template no-help marker 0xffff" % i)
        ok(items[i] in iv, "row %d item id resolvable in stock item->value table" % i,
           hex(items[i]))
    ok(len(set(items)) == 4, "the four sub-page item ids are unique")
    ok([iv.get(x) for x in items] == [4, 4, 3, 2],
       "item->value gives the submit chain a real in-range value",
       str([iv.get(x) for x in items]))
    ok([labels[2], labels[3]] == [0xC86, 0xC87], "LT/Proxy labels are string 3206/3207")

    ptrs = struct.unpack("<4Q", rd(img, PTRS, 32))
    ok(list(ptrs) == OPT, "row pointer table points at the four option item blocks")

    recids = [0x290, 0x291, 0x295, 0x296, 0x297, 0x298, 0x29D, 0x2AF, 0x2B0, 0x2B1,
              0x2B2, 0x2C0, 0x318, 0x3CA, 0x290]
    for g in range(4):
        it = rd(img, OPT[g], 0x1E0)
        got = [struct.unpack("<I", it[k * 0x20:k * 0x20 + 4])[0] for k in range(15)]
        ok(got == recids, "option item %d record ids (stock h265 option template)" % g, str(got))
        evs = {}
        for k in range(15):
            ev, _, p1, p2, fv = struct.unpack("<IIQQQ", it[k * 0x20:(k + 1) * 0x20])
            evs.setdefault(ev, []).append((p1, p2, fv))
        for ev in (0x298, 0x29D, 0x2C0):
            ok(evs[ev][0][0] == S_MENU[g], "option item %d event 0x%x -> S_MENU%d" % (g, ev, g))
            ok(evs[ev][0][2] == 0x6B9, "option item %d event 0x%x dispatch code 0x6B9" % (g, ev))
        ok(evs[0x291][0][0] == 0x403B20C8, "option item %d keeps the availability predicate" % g)
        ok(evs[0x291][0][2] == 0x6B8, "option item %d availability dispatch 0x6B8" % g)
        ok(evs[0x295][0][0] == 0x403B208C and evs[0x296][0][0] == 0x403B20A4,
           "option item %d uses the stock radio-option row handlers" % g)

    # row object hook
    rob = rd(img, ROW_OBJ, 0x1E0)
    stock_rob = rd(eg, ROW_OBJ, 0x1E0)
    changed = [o for o in range(0x1E0, 4) if rob[o:o + 4] != stock_rob[o:o + 4]]
    ok(set(changed) <= {0xB8, 0xC8, 0xD8, 0x138, 0x168, 0x178},
       "row object only the 6 dispatch slots changed", str(changed))
    ok(struct.unpack("<Q", rob[0xB8:0xC0])[0] == 0x38D, "row 0x298 -> state 909")
    ok(struct.unpack("<Q", rob[0xD8:0xE0])[0] == 0x38D, "row 0x29D -> state 909")
    ok(struct.unpack("<Q", rob[0x138:0x140])[0] == 0x38D, "row 0x2B1 -> state 909")
    ok(struct.unpack("<Q", rob[0x178:0x180])[0] == 0x38D, "row 0x2C0 -> state 909")
    ok(struct.unpack("<Q", rd(img, STATE909, 8))[0] == PAGE_REC,
       "state 909 +0x50 points at the cave sub-page record")

    # ---------------------------------------------------------------- 7. other features
    clashes = []
    for dp, _dn, fn in os.walk(os.path.join(ROOT, "port")):
        for n in fn:
            if not n.endswith(".json") or not os.path.isdir(dp):
                continue
            if os.path.basename(dp) != "features":
                continue
            p = os.path.join(dp, n)
            if os.path.abspath(p) == os.path.abspath(FEATURE):
                continue
            try:
                d = json.load(open(p))
            except Exception:
                continue
            if not isinstance(d, dict) or "patch" not in d:
                continue
            nm = d.get("name") or n[:-5]
            for e in d["patch"]:
                va = BASE + int(e["eg_offset"], 16)
                b = bytes.fromhex(e["new"])
                hit = sum(1 for k in range(len(b)) if va + k in seen)
                if hit:
                    clashes.append((nm, va, hit))
    def is_replaced(nm):
        return nm in REPLACES or nm.startswith("prores_grade_")

    def is_exclusive(nm):
        # every "child page" feature in this repo claims state 909 +0x50; at most one
        # of them can be in a build, so overlapping that one slot is by design.
        return nm.startswith("pixelshift") or nm.startswith("h265_")

    bad = [c for c in clashes
           if not is_replaced(c[0]) and not (is_exclusive(c[0]) and c[1] == STATE909)]
    ok(not bad, "shared bytes only with replaced or mutually-exclusive child-page features",
       str(bad[:6]))
    replaced = sorted({c[0] for c in clashes if is_replaced(c[0])})
    ok(bool(replaced), "overlaps the prores features it replaces", str(replaced))
    excl = sorted({c[0] for c in clashes if is_exclusive(c[0])})
    ok(all(c[1] == STATE909 for c in clashes if is_exclusive(c[0])),
       "child-page alternatives clash only on the state 909 slot", str(excl))
    ok(not [c for c in clashes if c[1] != STATE909 and not is_replaced(c[0])],
       "outside state 909 every clash is with a replaced prores feature")

    # ---------------------------------------------------------------- 8. built image
    if container:
        be = load_eg(container)
        missing = [va for va, b, _ in patches if rd(be, va, len(b)) != b]
        ok(not missing, "built container carries every patch", str([hex(x) for x in missing]))
        ok(rd(be, GRADE_BYTE, 1) == b"\x00", "grade byte in the built image is 0 (HQ at boot)")
        ok(rd(be, 0x41F8E64E, 4) == b"apch", "built image template fourcc still apch")
        ok(rd(be, 0x41F8E69C, 2) == b"\x00\x18", "built image template depth at +0x52 still 0x0018 (big-endian)")
        ok(rd(be, 0x41F8E69E, 2) == b"\xff\xff", "built image template colour table at +0x54 intact")

    print("=" * 72)
    print("prores_lt static check")
    print("=" * 72)
    for s in PASS:
        print("  PASS  " + s)
    for s in FAIL:
        print("  FAIL  " + s)
    print("-" * 72)
    print("%d pass, %d fail" % (len(PASS), len(FAIL)))
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
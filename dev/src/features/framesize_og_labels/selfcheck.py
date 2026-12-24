
#!/usr/bin/env python3
"""selfcheck.py - independent static verification of the gated container.

  python port/framesize_og_labels/selfcheck.py [container.bin]

Checks (no emulator involved):
 1. decrypt the container, extract the eg payload, diff it byte-by-byte against
    the stock 5.31 eg payload (_eg531.bin)
 2. every changed byte must fall in a whitelisted region - nothing else touched
 3. rows 53/54/55 f0 == 3236/3237/3238, the other 40 bytes of those rows stock
 4. rows 51/52 (60p/50p) untouched
 5. new pool ids 3236..3238 decode to the new text in ALL 29 languages
 6. stock ids 0x82C..0x830 still decode to their stock texts (nothing rewritten)
 7. exactly one u32 reference to 0x82E disappeared (rows[53].f0 we retargeted)
 8. opengate_3254's N-RAW heights are 5512 in the same container (coexistence)
"""
import struct, sys, pathlib, hashlib
HERE = pathlib.Path(__file__).resolve().parent
PORT = HERE.parent
ROOT = PORT.parent
sys.path.insert(0, str(ROOT / "tool"))
import decrypt_firmware as fw

BASE = 0x40160000
TABDIR, BLOBDIR, TAB0, STRIDE, NL = 0x42752600, 0x42DF4AC0, 0x426F79BC, 0x3214, 29
ROWS_VA, ROW_STRIDE = 0x4301C3A4, 44
NEW = [(53, 0x082E, 3237, "[FX] 8256\u00d75504;   30p"),
       (54, 0x082F, 3238, "[FX] 8256\u00d75504;   25p"),
       (55, 0x0830, 3239, "[FX] 8256\u00d75504;   24p")]
# ids of the canonical chain neighbours (STRING_IDS.md): built by the same pool run
CHAIN = {3234: "HEIF", 3235: "HEIF (SDR)", 3236: "Load WAV from card"}
STOCK_TXT = {0x082C: "[FX] 8256\u00d74644;   60p", 0x082D: "[FX] 8256\u00d74644;   50p",
             0x082E: "[FX] 8256\u00d74644;   30p", 0x082F: "[FX] 8256\u00d74644;   25p",
             0x0830: "[FX] 8256\u00d74644;   24p"}
NRAW = (0x1E301F0, 0x1E30208, 0x1E30220, 0x1E303E8, 0x1E30400, 0x1E30418)
STAMPS = (0x14A4A8C, 0x4D2049F, 0x4E08780)      # eg-relative, from gate.py [S]

def eg_payload(bin_path):
    raw = pathlib.Path(bin_path).read_bytes()
    t1, t2, t3 = fw.load_key(str(ROOT / "nikon_key.json"))
    body = fw.decrypt(raw, t1, t2, t3)[0x20:]
    for name, start, length in fw.validate_firmware(memoryview(body)):
        nm = name.decode("ascii", "replace") if isinstance(name, bytes) else str(name)
        if nm.startswith("eg"):
            return bytes(body[start:start + length - 2]), nm, length
    raise SystemExit("eg module not found")

class Pool:
    def __init__(self, e):
        self.e = e
        self.tabs = [struct.unpack_from("<Q", e, TABDIR - BASE + 8 * i)[0] for i in range(NL)]
        self.blobs = [struct.unpack_from("<Q", e, BLOBDIR - BASE + 8 * i)[0] for i in range(NL)]
    def raw(self, L, sid):
        t, b = self.tabs[L], self.blobs[L]
        a = struct.unpack_from("<i", self.e, t - BASE + 4 * sid)[0]
        z = struct.unpack_from("<i", self.e, t - BASE + 4 * (sid + 1))[0]
        return self.e[b - BASE + a: b - BASE + z]
    def text(self, L, sid):
        return self.raw(L, sid).decode("utf-16-le", "replace")

ok = True
def chk(cond, msg):
    global ok
    if not msg:
        return
    print(("  PASS  " if cond else "  FAIL  ") + msg)
    ok = ok and bool(cond)

def main():
    cont = sys.argv[1] if len(sys.argv) > 1 else str(PORT / "out_gate" / "Z_9_0532_fs_og_labels.bin")
    new_eg, nm, length = eg_payload(cont)
    stock_eg = (PORT / "_eg531.bin").read_bytes()
    print("container %s\n  module %r  payload %d B  sha256 %s"
          % (cont, nm, len(new_eg), hashlib.sha256(new_eg).hexdigest()))
    chk(len(new_eg) == len(stock_eg), "eg payload size unchanged (%d B)" % len(new_eg))

    tabs0 = struct.unpack_from("<Q", new_eg, TABDIR - BASE)[0]
    tabs1 = struct.unpack_from("<Q", new_eg, TABDIR - BASE + 8)[0]
    stride = tabs1 - tabs0                     # bytes per language table
    text_end = 0x434320B8 + 0x380
    allowed = [("string-pool tabdir", TABDIR, TABDIR + 8 * NL),
               ("string-pool tables", tabs0, tabs0 + NL * stride),
               ("string-pool text", 0x434320B8, text_end)]
    for row, _sid, _nid, _t in NEW:
        va = ROWS_VA + ROW_STRIDE * row
        allowed.append(("row %d .f0" % row, va, va + 4))
    for off in NRAW:
        allowed.append(("N-RAW record %#x" % off, BASE + off, BASE + off + 24))
    for off in STAMPS:
        allowed.append(("version stamp %#x" % off, BASE + off - 6, BASE + off + 18))
    # build_all.py always lifts the cold-start copy bound to 0x40C00000 (COPY_BOUND.md)
    allowed.append(("cold-start copy bound (COPY_BOUND)", BASE + 0x1029CA0, BASE + 0x1029CA8))

    diffs = [i for i in range(len(stock_eg)) if new_eg[i] != stock_eg[i]]
    ranges = []
    for i in diffs:
        va = BASE + i
        if ranges and va == ranges[-1][1]:
            ranges[-1][1] = va + 1
        else:
            ranges.append([va, va + 1])
    def covered(a, b):
        for n, lo, hi in allowed:
            if a >= lo and b <= hi:
                return n
        return None
    unex = [(a, b) for a, b in ranges if covered(a, b) is None]
    chk(struct.unpack_from("<II", new_eg, 0x1029CA0) == (0xD2800008, 0xF2A81808),
        "copy bound now 0x40C00000 (movz #0 / movk #0x40c0,lsl16)")
    print("  changed bytes %d in %d ranges" % (len(diffs), len(ranges)))
    for a, b in ranges:
        print("    %#010x..%#010x  %4d B  %s" % (a, b, b - a, covered(a, b) or "*** UNEXPLAINED ***"))
    chk(not unex, "every changed byte lies inside the expected regions -> %s" % ("clean" if not unex else unex))

    for row, _sid, nid, ntxt in NEW:
        off = ROWS_VA + ROW_STRIDE * row - BASE
        got = struct.unpack_from("<I", new_eg, off)[0]
        chk(got == nid, "rows[%d].f0 = %d -> %s" % (row, got, ntxt))
        chk(new_eg[off + 4: off + ROW_STRIDE] == stock_eg[off + 4: off + ROW_STRIDE],
            "rows[%d] .f1..f10 byte-identical to stock" % row)
    for row, sid in ((51, 0x082C), (52, 0x082D)):
        off = ROWS_VA + ROW_STRIDE * row - BASE
        chk(struct.unpack_from("<I", new_eg, off)[0] == sid, "rows[%d].f0 still %#06x (60p/50p)" % (row, sid))

    p_new, p_stock = Pool(new_eg), Pool(stock_eg)
    chk(p_new.tabs[0] != TAB0 and p_new.tabs[0] == 0x40900000,
        "tabdir relocated to the cave (tabs[0]=%#x, stock %#x)" % (p_new.tabs[0], TAB0))
    bad = [(L, nid, p_new.text(L, nid)) for L in range(NL) for _r, _s, nid, t in NEW if p_new.text(L, nid) != t]
    chk(not bad, "ids 3237..3239 decode to the new text in all %d languages" % NL + ("" if not bad else " bad=%r" % bad[:3]))
    badc = [(L, sid, p_new.text(L, sid)) for L in range(NL) for sid, want in CHAIN.items()
            if p_new.text(L, sid) != want]
    chk(not badc, "chain neighbours 3234..3236 still HEIF / HEIF (SDR) / Load WAV from card" + ("" if not badc else " bad=%r" % badc[:3]))
    for sid, stxt in sorted(STOCK_TXT.items()):
        chk(p_new.raw(1, sid) == p_stock.raw(1, sid), "stock id %#06x still %r (rewritten? no)" % (sid, stxt))

    # census outside the new pool: the pool's own offset tables contain int32
    # values that can coincide with a string id, so they must be excluded.
    keep = [(0, tabs0 - BASE),
            (tabs0 + NL * stride - BASE, 0x434320B8 - BASE),
            (text_end - BASE, len(new_eg))]
    def census(e, pat):
        n = 0
        for lo, hi in keep:
            n += e[lo:hi].count(pat)
        return n
    pat82e = struct.pack("<I", 0x082E)
    for sid in (0x082C, 0x082D, 0x082E, 0x082F, 0x0830):
        pat = struct.pack("<I", sid)
        print("  info  u32 %#06x refs (pool excluded): stock %d -> new %d"
              % (sid, census(stock_eg, pat), census(new_eg, pat)))
    for sid in (0x082E, 0x082F, 0x0830):
        pat = struct.pack("<I", sid)
        chk(census(new_eg, pat) == census(stock_eg, pat) - 1,
            "exactly one reference to %#06x retargeted" % sid)
    # 3236/3237/3238 are plain small integers; their raw u32 census is meaningless
    # (0xCA4 etc. appear as data all over the image).  What matters is proven
    # above: rows[53..55].f0 point at them and no *other* row changed.

    for off in NRAW:
        w, h, n, d, res, bps = struct.unpack_from("<HHIIIQ", new_eg, off)
        chk(h == 5512, "N-RAW %#x %dx%d  n=%d res=%d %d Mbps" % (off, w, h, n, res, bps // 1000000))
    chk(new_eg.count(b"Ver.05.32.00") == 3, "version string 'Ver.05.32.00' x3")

    print("\nSELFCHECK: %s" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1

if __name__ == "__main__":
    sys.exit(main())
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""audit_asm.py -- disassemble every stub of the deployed og_slots package.

Reads a *built container*, re-extracts the eg payload, verifies every feature
patch is present byte for byte, then disassembles each code patch with
aarch64-linux-gnu-objdump at its real VA, resolves every b / bl / b.cond /
cbz / cbnz target, and compares it with the target that was intended.

Failures:
  * a patch whose 'new' bytes are not in the container
  * a branch target outside the eg payload window [0x40160000, +len)
  * a branch target inside [0x40000000, 0x40160000)
  * a branch target that is not the intended one (ld computed something else)

Usage:
  python3 port/og_slots/audit_asm.py [--build port/out_gate/og_slots_fix.bin]
"""
import argparse, json, os, re, struct, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tool"))
import asmcave
import decrypt_firmware as fw
import mk_og_slots as G

BASE_VA = G.BASE_VA
FEATS = ("og_slots_labels.json", "og_slots.json", "og_slots_hdr7.json",
         "og_slots_menu.json")
BRANCH_MN = ("b", "bl", "cbz", "cbnz", "tbz", "tbnz")
COND = {("b." + c) for c in ("eq", "ne", "hs", "cs", "lo", "cc", "mi", "pl", "vs",
                             "vc", "hi", "ls", "ge", "lt", "gt", "le", "al")}

fails = []
n_br = 0
lines_out = []


def bad(msg):
    fails.append(msg)
    print("FAIL  " + msg)


def emit(s):
    print(s)
    lines_out.append(s)


def load_eg(container):
    key = fw.load_key(os.path.join(ROOT, "nikon_key.json"))
    raw = open(container, "rb").read()
    plain = fw.decrypt(raw, *key)
    body = plain[fw.HDR:]
    mods = fw.validate_firmware(memoryview(body))
    eg = [m for m in mods if m[0].startswith("eg")][0]
    return bytes(body[eg[1]:eg[1] + eg[2] - 2])


def target_of(ops):
    m = re.match(r"\s*(?:0x)?([0-9a-f]+)\b", ops)
    return int(m.group(1), 16) if m else None


def audit_blob(eg, va, blob, tag, expect):
    """Disassemble blob at va; check every branch target against expect."""
    global n_br
    dis = asmcave.disasm_binary(blob, va)
    ins = asmcave.parse_disasm(dis)
    if len(ins) * 4 != len(blob):
        bad("%s: parsed %d insns for %d B" % (tag, len(ins), len(blob)))
    got = []
    for iva, hexw, mn, ops in ins:
        is_br = mn in BRANCH_MN or mn in COND
        tgt = target_of(ops) if is_br else None
        if is_br:
            n_br += 1
            if tgt is None:
                bad("%s: cannot resolve target at 0x%X (%r)" % (tag, iva, ops))
            else:
                lo, hi = BASE_VA, BASE_VA + len(eg)
                if 0x40000000 <= tgt < 0x40160000:
                    bad("%s: 0x%X -> 0x%X inside [0x40000000,0x40160000)"
                        % (tag, iva, tgt))
                elif not (lo <= tgt < hi):
                    bad("%s: 0x%X -> 0x%X outside payload [0x%X,0x%X)"
                        % (tag, iva, tgt, lo, hi))
                elif tgt % 4:
                    bad("%s: 0x%X -> 0x%X not word aligned" % (tag, iva, tgt))
                got.append(tgt)
                emit("        branch 0x%08X -> 0x%08X" % (iva, tgt))
    if expect is not None and got != expect:
        bad("%s: targets %s != expected %s"
            % (tag, ["0x%X" % t for t in got], ["0x%X" % t for t in expect]))
    return len(ins), len(got)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", default=os.path.join(ROOT, "port/out_gate/og_slots_fix.bin"))
    ap.add_argument("--out", default=os.path.join(HERE, "out/asm_audit.txt"))
    a = ap.parse_args()
    eg = load_eg(a.build)
    emit("container %s" % a.build)
    emit("eg payload %d B, VA window [0x%X, 0x%X)" % (len(eg), BASE_VA,
                                                     BASE_VA + len(eg)))

    for fn in FEATS:
        p = os.path.join(HERE, "features", fn)
        d = json.load(open(p, encoding="utf-8"))
        n_ok = 0
        for pt in d["patch"]:
            new = bytes.fromhex(pt["new"])
            if not new:
                continue
            off = int(pt["eg_offset"], 16)
            if eg[off:off + len(new)] != new:
                bad("%s: %s bytes differ at eg+0x%X" % (fn, pt["name"], off))
            else:
                n_ok += 1
        emit("PASS  %-26s %2d patches present byte-for-byte" % (fn, n_ok))

    feat = {fn: json.load(open(os.path.join(HERE, "features", fn), encoding="utf-8"))
            for fn in ("og_slots.json", "og_slots_hdr7.json")}
    plan = []      # (name, va, blob, expected branch targets)

    for pt in feat["og_slots.json"]["patch"]:
        nm, va = pt["name"], int(pt["va"], 16)
        if nm.startswith("cave_arm_"):
            plan.append((nm, va, bytes.fromhex(pt["new"]), [G.IDX_TAIL]))
        elif nm.startswith("cave_h_class4_"):
            h = [x for x in G.HOOK_SITES if x["stub"] == va][0]
            plan.append((nm, va, bytes.fromhex(pt["new"]),
                         [va + 0x20, va + 0x1c, h["fall"], h["taken"], G.H_CLASS_SET4]))
        elif nm.startswith("hook_h_class_"):
            plan.append((nm, va, bytes.fromhex(pt["new"]),
                         [x["stub"] for x in G.HOOK_SITES if x["site"] == va]))
        elif nm in ("guard_fine_5class", "guard_basic_5class"):
            plan.append((nm, va, bytes.fromhex(pt["new"]), []))
        elif nm.startswith(("jt_base_", "reader_base_", "sibling_base_", "basic_shift_")):
            plan.append((nm, va, bytes.fromhex(pt["new"]), []))
    for pt in feat["og_slots_hdr7.json"]["patch"]:
        if pt["name"] == "hdr_sizeidx_7":
            plan.append((pt["name"], int(pt["va"], 16), bytes.fromhex(pt["new"]), []))

    total_ins = 0
    for nm, va, blob, exp in plan:
        emit("")
        emit("%-26s 0x%08X  %d B  (eg+0x%X)" % (nm, va, len(blob), va - BASE_VA))
        dis = asmcave.disasm_binary(blob, va)
        n, nb = audit_blob(eg, va, blob, nm, exp)
        total_ins += n
        for iva, hexw, mn, ops in asmcave.parse_disasm(dis):
            emit("  0x%08X  %s  %-8s %s" % (iva, hexw, mn, ops))
        emit("      %d insns, %d branch(es)" % (n, nb))

    # ---- N-RAW record table read-back (what the indexer will actually read)
    emit("")
    emit("N-RAW record tables read back from the built container:")
    def row(va):
        o = va - BASE_VA
        return struct.unpack_from("<HHIIIQ", eg, o)
    for tag, tbl, first in (("Fine", G.A_ROWS, 21), ("Basic", G.A_ROWS, 45)):
        for i in range(first, first + 3):
            w, h, nu, de, res, bps = row(tbl + i * G.ROW_SZ)
            emit("  %-5s r%02d  VA 0x%08X  %dx%d  %d/%d  %d Mbps"
                 % (tag, i, tbl + i * G.ROW_SZ, w, h, nu, de, bps // 10**6))
    for i in range(2, 5):
        w, h, nu, de, res, bps = row(G.FINE_VA + i * G.ROW_SZ)
        emit("  stock Fine r%02d  VA 0x%08X  %dx%d  %d/%d  %d Mbps (16:9 kept)"
             % (i, G.FINE_VA + i * G.ROW_SZ, w, h, nu, de, bps // 10**6))

    emit("")
    emit("%d insns / %d branches audited, %d failures" % (total_ins, n_br, len(fails)))
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, "w", newline="\n") as f:
        f.write("\n".join(lines_out) + "\n")
    print("wrote " + a.out)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())

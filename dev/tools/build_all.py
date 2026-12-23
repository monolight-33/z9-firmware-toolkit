#!/usr/bin/env python3
"""Merge several feature patch lists onto a Z9 5.32 base image.

Usage:
  python build_all.py --list
  python build_all.py --base ../out/Z_9_0532_official_patched.bin \
                     --features pc_curve_patch_A2.json str_patch.json \
                     --out ../out/Z_9_0532_merged.bin [--dry-run] [--report rep.json]

A patch list is JSON: {"name": "...", "patch": [{"eg_offset": "0x...", "new": "<hex>", "name": "..."}]}
Offsets are relative to the START of the eg module payload (VA = 0x40160000 + eg_offset).

Guarantees / checks:
  * cold-start copy bound is lifted to 0x40C00000 (see COPY_BOUND.md) unless --no-copybound
  * overlapping writes with DIFFERENT bytes are a hard error (feature conflict)
  * writes into the forbidden window 0x40C00000..0x412A817C are a hard error
  * every write is classified by cave region and reported
  * base words are recorded (old -> new) in the report for auditability
"""
import argparse, hashlib, json, os, struct, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tool"))
import decrypt_firmware as fw
import repack_firmware as rp

EG_VA = 0x40160000
FORBID = (0x40C00000, 0x412A817C)          # second cold-start buffer, see COPY_BOUND.md
CAVES = [("anamorphic",     0x408D0000, 0x408D2FFF),
         ("log_colour",     0x408E0000, 0x408EFFFC),
         ("string_pool",    0x40900000, 0x409DFFFC),
         ("h265",           0x409E0000, 0x409E3FFC),
         ("card_wav",       0x409E4000, 0x409E4FFF),
         ("card_wav_picker",0x409E5000, 0x409EAFFC),
         ("string_text",    0x434320B8, 0x4347A778),
         ("precapture_v2", 0x409F0000, 0x409F84ED),
         ("pixelshift",    0x40A00000, 0x40A5FFFF),
         ("reserved",      0x40A60000, 0x40A7FFFC),
         ("opengate",      0x40A80000, 0x40AFFFFC),
         ("pc_curve",      0x40B00000, 0x40B20404),
         ("battery",       0x40B40000, 0x40B7FFFC),
         ("video",         0x40B80000, 0x40BFFFFC),
         ("h265_stars",    0x40BE4000, 0x40BE7FFC)]
# 5.31 actual pair (VA 0x41189CA8/0x41189CAC): movz x8,#0x24C8 + movk x8,#0x408C,lsl16 => end 0x408C24C8.
# 0x1029CA0/0x1029CA4 hold LIVE code in 5.31 (cbnz / b) -- never overwrite them.
COPYBOUND = ((0x1029CA8, 0xD2849908, 0xD2800008), (0x1029CAC, 0xF2A81188, 0xF2A81808))
COPYBOUND_DONE = (0xD2800008, 0xF2A81808)


def region_of(va):
    for name, lo, hi in CAVES:
        if lo <= va <= hi:
            return name
    if FORBID[0] <= va <= FORBID[1]:
        return "FORBIDDEN"
    return "stock"


def load_eg(path):
    key = fw.load_key(os.path.join(ROOT, "nikon_key.json"))
    k8 = rp.load_sig(os.path.join(ROOT, "sig_z9.json"))
    raw = open(path, "rb").read()
    plain = fw.decrypt(raw, *key)
    mods = fw.validate_firmware(memoryview(plain)[fw.HDR:])
    eg = [m for m in mods if m[0].startswith("eg")][0]
    body = bytearray(plain[fw.HDR:])
    return dict(raw=raw, plain=plain, mods=mods, body=body, key=key, k8=k8,
                eg_start=eg[1], eg_len=eg[2], name=eg[0], src=path)


def read_list(path):
    d = json.load(open(path))
    if isinstance(d, list):
        d = {"name": os.path.splitext(os.path.basename(path))[0], "patch": d}
    return d["name"], d["patch"]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--base")
    ap.add_argument("--out")
    ap.add_argument("--features", nargs="*", default=[])
    ap.add_argument("--no-copybound", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--report")
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args(argv)

    if a.list:
        print("cave allocation:")
        for n, lo, hi in CAVES:
            print("  %-14s 0x%08X..0x%08X  %7d B" % (n, lo, hi, hi - lo + 1))
        print("  forbidden      0x%08X..0x%08X" % FORBID)
        print("copy bound sites: " + ", ".join("eg+0x%06X" % s[0] for s in COPYBOUND))
        return 0

    if not a.base or not a.out:
        ap.error("--base and --out are required (or use --list)")

    img = load_eg(a.base)
    body = img["body"]
    eg0, eg_start = img["eg_start"], img["eg_start"]
    pay_off = eg_start          # body offset of eg payload start
    eg_len = img["eg_len"] - 2  # payload length without trailing CRC16

    report = dict(base=a.base, base_sha256=hashlib.sha256(img["raw"]).hexdigest(),
                  eg_module=img["name"], eg_payload_len=eg_len,
                  copybound=None, features=[], writes=[], conflicts=[], regions={})

    written = {}   # VA -> (byte, feature)

    def write(off, data, feature, label):
        va = EG_VA + off
        if off < 0 or off + len(data) > eg_len:
            raise SystemExit("out of ge payload: eg+0x%06X + %d > %d" % (off, len(data), eg_len))
        old = bytes(body[pay_off + off: pay_off + off + len(data)])
        in_forbid = not (va + len(data) - 1 < FORBID[0] or va > FORBID[1])
        if in_forbid and not any(old):
            raise SystemExit("injecting into forbidden window: eg+0x%06X VA 0x%08X (%s/%s)"
                             " -- cold-start copy stops at 0x40C00000, see COPY_BOUND.md"
                             % (off, va, feature, label))
        if in_forbid:
            report["forbidden_but_stock"] = report.get("forbidden_but_stock", 0) + 1
        for i, b in enumerate(data):
            v = va + i
            if v in written and written[v][0] != b:
                report["conflicts"].append(dict(va=v, a=written[v][1], b=feature))
                raise SystemExit("conflict at VA 0x%08X: %s wants 0x%02X, %s wants 0x%02X"
                                 % (v, written[v][1], written[v][0], feature, b))
            written[v] = (b, feature)
        changed = sum(1 for i in range(len(data)) if old[i] != data[i])
        body[pay_off + off: pay_off + off + len(data)] = data
        reg = region_of(va)
        if in_forbid:
            reg = "stock"
        report["regions"][reg] = report["regions"].get(reg, 0) + len(data)
        report["writes"].append(dict(feature=feature, label=label, eg_offset=off, va=va,
                                     size=len(data), changed=changed, region=reg,
                                     old=old.hex(), new=data.hex()))
        return changed

    # 1) copy bound
    w0 = struct.unpack_from("<I", body, pay_off + COPYBOUND[0][0])[0]
    w1 = struct.unpack_from("<I", body, pay_off + COPYBOUND[1][0])[0]
    if a.no_copybound:
        report["copybound"] = "disabled"
        print("copy bound: left as-is (0x%08X 0x%08X)" % (w0, w1))
    elif (w0, w1) == COPYBOUND_DONE:
        report["copybound"] = "already"
        print("copy bound: already 0x40C00000")
    else:
        want = (COPYBOUND[0][1], COPYBOUND[1][1])
        if (w0, w1) != want:
            report["copybound"] = "skipped-mismatch"
            print("copy bound: SKIP, expected %08X/%08X found %08X/%08X"
                  % (want[0], want[1], w0, w1))
        else:
            for off, _want, new in COPYBOUND:
                write(off, struct.pack("<I", new), "copybound", "cold-start copy bound -> 0x40C00000")
            report["copybound"] = dict(before=[w0, w1], after=list(COPYBOUND_DONE))
            print("copy bound: 0x%08X/0x%08X -> 0x40C00000" % (w0, w1))

    # 2) features
    for fp in a.features:
        name, entries = read_list(fp)
        tot = 0
        for e in entries:
            off = int(e["eg_offset"], 16) if isinstance(e["eg_offset"], str) else int(e["eg_offset"])
            data = bytes.fromhex(e["new"])
            tot += write(off, data, name, e.get("name", ""))
        report["features"].append(dict(file=fp, name=name, entries=len(entries), changed_bytes=tot))
        print("feature %-22s %3d entries  %7d bytes changed" % (name, len(entries), tot))

    total = sum(r["changed"] for r in report["writes"])
    print("total writes %d, bytes changed vs base %d" % (len(report["writes"]), total))
    print("regions: " + ", ".join("%s=%d" % kv for kv in sorted(report["regions"].items())))

    if a.dry_run:
        print("dry run, nothing written")
        if a.report:
            json.dump(report, open(a.report, "w"), indent=1)
        return 0

    digest = rp.reseal(body, img["mods"], img["k8"])
    out = digest + img["plain"][20:fw.HDR] + bytes(body)
    cipher = fw.decrypt(out, *img["key"])
    open(a.out, "wb").write(cipher)
    eg = bytes(body[eg_start:eg_start + eg_len])
    egp = a.out[:-4] + ".eg.bin" if a.out.endswith(".bin") else a.out + ".eg.bin"
    open(egp, "wb").write(eg)
    report["out"] = a.out
    report["out_sha256"] = hashlib.sha256(cipher).hexdigest()
    report["out_bytes"] = len(cipher)
    report["eg_payload_sha256"] = hashlib.sha256(eg).hexdigest()
    print("wrote", a.out, len(cipher), report["out_sha256"])
    print("eg payload", len(eg), report["eg_payload_sha256"])
    if a.report:
        json.dump(report, open(a.report, "w"), indent=1)
        print("report ->", a.report)
    return 0


if __name__ == "__main__":
    sys.exit(main())

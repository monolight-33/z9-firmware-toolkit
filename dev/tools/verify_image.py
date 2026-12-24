#!/usr/bin/env python3
"""Structural audit for a repacked Nikon Z9 C5.32 image.

Usage:
  python3 dev/tools/verify_image.py --image out/Z_9_0532.bin
  python3 dev/tools/verify_image.py --image out/Z_9_0532.bin \
      --payload build/precapture.bin --report build/apply_report.json

Always checks:
  1. container integrity (module CRCs, package CRC) via decrypt_firmware
  2. header SHA-1 against the Z9 signature key (sig_z9.json)
  3. version labels: 3 x Ver.05.32.00 and eg/li module names _053200.bi
Optional (when --payload / --report are given):
  4. payload block at eg+--cave-off (default 0x890000) equals --payload
  5. every applied branch in --report (port/verify_image.py format) resolves
     inside the payload window or into --payload-window

This tool never writes a firmware image and contains no Nikon firmware code.
"""
import argparse, json, os, struct, sys

HERE = os.path.dirname(os.path.abspath(__file__))
DEV = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import decrypt_firmware as fw
import repack_firmware as rp

CAVE = 0x890000
VERSION_STRING = b"Ver.05.32.00"


def eg_module(plain):
    mods = fw.validate_firmware(memoryview(plain)[fw.HDR:])
    for name, start, length in mods:
        if name.startswith("eg"):
            return name, start, length, mods
    raise SystemExit("no eg module")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", required=True)
    ap.add_argument("--key", default=os.path.join(DEV, "nikon_key.json"))
    ap.add_argument("--sig", default=os.path.join(DEV, "sig_z9.json"))
    ap.add_argument("--payload", help="expected payload block (optional)")
    ap.add_argument("--report", help="apply_report.json from port pipeline (optional)")
    ap.add_argument("--cave-off", default=hex(CAVE), metavar="EG_OFF")
    ap.add_argument("--payload-window", metavar="LO:HI")
    ap.add_argument("--allow-target", action="append", default=[], metavar="EG_OFF")
    ap.add_argument("--no-payload-compare", action="store_true")
    ap.add_argument("--extra-branch", action="append", default=[], metavar="EG_OFF")
    a = ap.parse_args()

    key = fw.load_key(a.key)
    k8 = rp.load_sig(a.sig)
    raw = open(a.image, "rb").read()
    plain = fw.decrypt(raw, *key)
    body = plain[fw.HDR:]
    problems = []
    name, start, length, mods = eg_module(plain)
    print("image        %s" % a.image)
    print("modules      %s" % ", ".join(m[0] for m in mods))
    if rp.sign(plain[fw.HDR:], k8) != plain[:20]:
        problems.append("header SHA-1 does not match the K8 signature")
    else:
        print("signature    ok (%s)" % plain[:20].hex())

    cave = int(a.cave_off, 16)
    win = None
    if a.payload_window:
        lo_s, _, hi_s = a.payload_window.partition(":")
        win = (int(lo_s, 16), int(hi_s, 16))
    allowed = set(int(x, 0) for x in a.allow_target)

    pay = open(a.payload, "rb").read() if a.payload else None
    payload_len = len(pay) if pay else 0

    def in_payload(tgt):
        if pay is not None and cave <= tgt < cave + payload_len:
            return True
        if tgt in allowed:
            return True
        return bool(win) and win[0] <= tgt < win[1]

    if pay is not None:
        got = body[start + cave: start + cave + len(pay)]
        if a.no_payload_compare:
            print("payload      compare skipped (--no-payload-compare)")
        elif got != pay:
            bad = sum(1 for x, y in zip(got, pay) if x != y)
            problems.append("payload block differs from %s in %d byte(s)" % (a.payload, bad))
        else:
            print("payload      ok, %d bytes at eg+0x%x" % (len(pay), cave))
    else:
        print("payload      not checked (no --payload)")

    hooks = resolved = imm = 0
    if a.report and os.path.exists(a.report):
        report = json.load(open(a.report))
        for z8_s, z9_s, kind in report["applied"]:
            z9 = int(z9_s, 16)
            off = start + z9
            word = struct.unpack("<I", body[off:off + 4])[0]
            if kind in ("bl", "b"):
                hooks += 1
                imm26 = word & 0x3FFFFFF
                if imm26 & 0x2000000:
                    imm26 -= 0x4000000
                tgt = z9 + imm26 * 4
                if in_payload(tgt):
                    resolved += 1
                else:
                    problems.append("branch at eg+0x%x targets eg+0x%x, outside the payload" % (z9, tgt))
            else:
                imm += 1
        print("patches      %d applied (%d branch, %d immediate); %d branches land in payload"
              % (len(report["applied"]), hooks, imm, resolved))
    elif a.report:
        print("patches      report not found: %s" % a.report)

    for spec in a.extra_branch:
        z9 = int(spec, 0)
        word = struct.unpack("<I", body[start + z9:start + z9 + 4])[0]
        if word & 0x7C000000 not in (0x14000000, 0x94000000):
            problems.append("extra site eg+0x%x is not a B/BL (%#x)" % (z9, word))
            continue
        imm26 = word & 0x3FFFFFF
        if imm26 & 0x2000000:
            imm26 -= 0x4000000
        tgt = z9 + imm26 * 4
        if not in_payload(tgt):
            problems.append("extra branch at eg+0x%x targets eg+0x%x, outside the payload" % (z9, tgt))

    names = [m[0] for m in mods]
    if not all(n.endswith("053200.bi") for n in names if "_053" in n):
        problems.append("module names are not all 053200: %s" % names)
    count = body.count(VERSION_STRING)
    print("version      %d x %s" % (count, VERSION_STRING.decode()))
    if count != 3:
        problems.append("expected 3 version strings, found %d" % count)

    if problems:
        print("\nFAIL")
        for p in problems:
            print("  - " + p)
        return 1
    print("\nOK: container, signature, version labels verified.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

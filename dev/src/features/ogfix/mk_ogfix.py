#!/usr/bin/env python3
"""Rebuild / check the FINAL40_OGTEST Open Gate menu fix features.

Reads dev/features/final35/05_og_slots_menu.json, rewrites the three 3:2
parameter records (indices 80..82) to format=6 (N-RAW) and size=7, and emits:

  dev/features/final40_ogtest/05_og_slots_menu.json
  dev/features/final40_ogtest/15_og_scan.json

Usage:
  python3 mk_ogfix.py --check     # verify checked-in files match the transformation
  python3 mk_ogfix.py             # rewrite the two files
"""
import argparse, json, os, struct

HERE = os.path.dirname(os.path.abspath(__file__))
DEV = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
SRC = os.path.join(DEV, 'features', 'final35', '05_og_slots_menu.json')
OUTDIR = os.path.join(DEV, 'features', 'final40_ogtest')

SCAN_PATCH = [
    {"eg_offset": "0x40a94c", "new": "08a086d2", "name": "sum_size_base_lo"},
    {"eg_offset": "0x40a954", "new": "e815a8f2", "name": "sum_size_base_hi"},
    {"eg_offset": "0x40a980", "new": "550a8092", "name": "sum_size_count53"},
    {"eg_offset": "0x4042c0", "new": "1aa086d2", "name": "vft_sum_base_lo"},
    {"eg_offset": "0x4042c4", "new": "fa15a8f2", "name": "vft_sum_base_hi"},
    {"eg_offset": "0x4043a8", "new": "ff621ff1", "name": "vft_sum_bound7d8"},
]


def fix_params(hexstr):
    b = bytearray.fromhex(hexstr)
    assert len(b) == 83 * 24, len(b)
    for idx in (80, 81, 82):
        struct.pack_into('<I', b, idx * 24 + 4, 6)   # format = N-RAW
        struct.pack_into('<I', b, idx * 24 + 12, 7)  # size = 3:2 flag
    return bytes(b).hex()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--check', action='store_true')
    a = ap.parse_args()
    d = json.load(open(SRC, encoding='utf-8'))
    for e in d['patch']:
        if e.get('name') == 'cave_menu_params_83':
            e['new'] = fix_params(e['new'])
            e.pop('why', None)
            break
    else:
        raise SystemExit('cave_menu_params_83 not found')
    scan = {"name": "og_scan", "patch": SCAN_PATCH}
    out05 = os.path.join(OUTDIR, '05_og_slots_menu.json')
    out15 = os.path.join(OUTDIR, '15_og_scan.json')
    if a.check:
        got05 = json.load(open(out05, encoding='utf-8'))
        got15 = json.load(open(out15, encoding='utf-8'))
        assert [(e['name'], e['eg_offset'], e['new']) for e in d['patch']] == \
               [(e['name'], e['eg_offset'], e['new']) for e in got05['patch']], '05 mismatch'
        assert scan == got15, '15 mismatch'
        print('OK: final40_ogtest feature files match the transformation')
        return
    os.makedirs(OUTDIR, exist_ok=True)
    json.dump(d, open(out05, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    json.dump(scan, open(out15, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print('wrote', out05, out15)


if __name__ == '__main__':
    main()

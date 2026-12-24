#!/usr/bin/env python3
"""Build reproducible development variants from an official Z9 C5.32 image.

The script applies dev/patches/base_v3.patch.gz to the official image, then runs
dev/tools/gate.py with the ordered feature set for the chosen variant.

Usage:
  python build_dev.py Z_9_0532.bin --out out/Z_9_0532.bin
"""
import argparse, glob, hashlib, os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
DEV = os.path.dirname(HERE)
PATCH = os.path.join(DEV, 'patches', 'base_v3.patch.gz')
FEATURES = os.path.join(DEV, 'features')

VARIANTS = {
    'final35': ['final35/*.json'],
    # FINAL40_OGTEST = FINAL35 features with the Open Gate menu fix (05 override
    # + 15_og_scan). Experimental; not part of the stable release.
    'final40_ogtest': [
        'final35/0[1-4]_*.json',
        'final40_ogtest/05_*.json',
        'final35/0[6-9]_*.json',
        'final35/1[0-4]_*.json',
        'final40_ogtest/15_*.json',
    ],
}
EXPECT = {
    'final35': 'd4db760c7bb625fadbe06952b614380f720d4049b3b57b96ce0309d9f1a275d3',
    'final40_ogtest': '9598a1830ff14d1bc65b02946e9fb0f7203c98ef3ce7fe68f0b7ca91bf5b27f6',
}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('official')
    ap.add_argument('--variant', choices=sorted(VARIANTS), default='final35')
    ap.add_argument('--out', required=True)
    ap.add_argument('--no-verify', action='store_true')
    a = ap.parse_args()
    sys.path.insert(0, HERE)
    import apply_patch as apmod
    base = open(a.official, 'rb').read()
    if len(base) != apmod.OFFICIAL_SIZE or apmod.sha256_bytes(base) != apmod.OFFICIAL_SHA256:
        sys.exit('error: not official Nikon Z9 C5.32 (size/SHA-256 mismatch)')
    base_v3 = apmod.apply_runs(base, apmod.read_runs(PATCH))
    tmp = os.path.join(tempfile.gettempdir(), 'Z_9_0532_base_v3.bin')
    open(tmp, 'wb').write(base_v3)
    feats = []
    for pat in VARIANTS[a.variant]:
        feats += sorted(glob.glob(os.path.join(FEATURES, pat)))
    os.makedirs(os.path.dirname(os.path.abspath(a.out)) or '.', exist_ok=True)
    cmd = [sys.executable, os.path.join(HERE, 'gate.py'), '--base', tmp, '--out', a.out] + feats
    print('>>>', ' '.join(cmd))
    rc = subprocess.call(cmd)
    if rc != 0:
        sys.exit(rc)
    got = hashlib.sha256(open(a.out, 'rb').read()).hexdigest()
    print('variant=%s output_sha256=%s' % (a.variant, got))
    if not a.no_verify and got != EXPECT[a.variant]:
        sys.exit('error: output hash does not match published %s hash %s' % (a.variant, EXPECT[a.variant]))

if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""Build reproducible development variants from an official Z9 C5.32 image.

The script applies dev/patches/base_v3.patch.gz to the official image, then runs
dev/tools/gate.py with the ordered feature set for the chosen variant.

Usage:
  python build_dev.py Z_9_0532.bin --variant final35 --out out/Z_9_0532.bin
  python build_dev.py Z_9_0532.bin --variant final38 --out out/Z_9_0532.bin
"""
import argparse, glob, hashlib, os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
DEV = os.path.dirname(HERE)
PATCH = os.path.join(DEV, 'patches', 'base_v3.patch.gz')
FEATURES = os.path.join(DEV, 'features')

VARIANTS = {
    'final35': ['final35/*.json'],
    'final36': ['final35/*.json', 'experimental/hn35_buffer_full.json'],
    'final37': ['final35/*.json', 'experimental/hn35_buffer_full.json', 'experimental/hn48_det60.json'],
    'final38': ['final35/*.json', 'experimental/hn35_buffer_full.json', 'experimental/hn48_det60_gated.json'],
}
EXPECT = {
    'final35': 'd4db760c7bb625fadbe06952b614380f720d4049b3b57b96ce0309d9f1a275d3',
    'final36': '0f3f9854738b79fd88a1ae96e07117e351ac1cc4ae3fb94a0df327f8b424c84b',
    'final37': 'b5d134acec226cffc7f6484ef1912ec686a250c1deb1d7bf0b09c8ae447af07f',
    'final38': '0b90858664207ca70aa23c05fccf75d30dbc7855bf2018044cac7c6d760d753c',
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

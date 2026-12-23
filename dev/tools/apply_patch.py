#!/usr/bin/env python3
"""Apply a Z9PATCH1 gzip patch to an official Z9 C5.32 image.

Usage:
  python apply_patch.py Z_9_0532.bin base_v3.patch.gz base_v3.bin [--expect-sha256 HEX]

Patch format (gzip): b'Z9PATCH1' + u32 count + count x (u64 offset, u32 length, length bytes).
"""
import argparse, gzip, hashlib, struct, sys

OFFICIAL_SIZE = 101846611
OFFICIAL_SHA256 = '2f13e75d38cd5b65da5b1f21a7828bc8a65ab17dc4c1b435b040ee62d2ed1d81'

def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()

def read_runs(path):
    raw = gzip.open(path, 'rb').read()
    if raw[:8] != b'Z9PATCH1':
        raise ValueError('bad patch magic')
    n, = struct.unpack_from('<I', raw, 8)
    off = 12
    runs = []
    end = 0
    for _ in range(n):
        if off + 12 > len(raw):
            raise ValueError('truncated patch')
        pos, ln = struct.unpack_from('<QI', raw, off); off += 12
        if pos < end or pos + ln > OFFICIAL_SIZE:
            raise ValueError('bad or overlapping run')
        if off + ln > len(raw):
            raise ValueError('truncated patch payload')
        runs.append((pos, raw[off:off + ln])); off += ln; end = pos + ln
    if off != len(raw):
        raise ValueError('trailing bytes in patch')
    return runs

def apply_runs(base, runs):
    out = bytearray(base)
    for pos, data in runs:
        out[pos:pos + len(data)] = data
    return bytes(out)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('official')
    ap.add_argument('patch')
    ap.add_argument('out')
    ap.add_argument('--expect-sha256', default=None)
    ap.add_argument('--skip-official-check', action='store_true')
    a = ap.parse_args()
    base = open(a.official, 'rb').read()
    if not a.skip_official_check:
        if len(base) != OFFICIAL_SIZE or sha256_bytes(base) != OFFICIAL_SHA256:
            sys.exit('error: not official Nikon Z9 C5.32 (size/SHA-256 mismatch)')
    runs = read_runs(a.patch)
    data = apply_runs(base, runs)
    got = sha256_bytes(data)
    open(a.out, 'wb').write(data)
    print('runs=%d bytes=%d size=%d' % (len(runs), sum(len(d) for _, d in runs), len(data)))
    print('sha256=' + got)
    if a.expect_sha256 and got != a.expect_sha256.lower():
        sys.exit('error: output SHA-256 mismatch (expected %s)' % a.expect_sha256)

if __name__ == '__main__':
    main()

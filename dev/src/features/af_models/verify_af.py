#!/usr/bin/env python3
"""Independent audit of Z_9_0532_af.bin against FINAL24 and PCNNP specs."""
import sys, struct, hashlib
from pathlib import Path
ROOT = Path('/mnt/d/z9proj/nikon-fw')
sys.path.insert(0, str(ROOT / 'tool'))
import decrypt_firmware as fw
k = fw.load_key(str(ROOT / 'nikon_key.json'))
NEW = ROOT / 'port/af_models/Z_9_0532_af.bin'
OLD = Path('/mnt/d/Z9_firmware/02_已发布/FINAL24/Z_9_0532.bin')
SRC = Path('/mnt/d/z9proj/expeed7/optimized_models/ipu')
def load(p):
    raw = Path(p).read_bytes(); plain = fw.decrypt(raw, *k); body = plain[0x20:]; mods = fw.parse_table(body)
    eg = [m for m in mods if m[0].startswith('eg')][0]; e = bytes(body[eg[1]:eg[1] + eg[2] - 2])
    return raw, body, mods, e
models = [
    ('700', 0x4110000, 0xF0, 1300972, '448b99b1d227bad73e07b46685d3df30282aec9a1c189587de15c78dbb9ada1b', '719f4b12c3f30d520fb08948566447e43459542eb729e36129f2a32f49bc9061', 'PCNNP700.BIN'),
    ('740', 0x42D0000, 0xB0, 1165636, '389c45dbc25b2bb129dbf40afde74b7a39916e9883daed6f0a54a892aeee89f2', '89c0bd9daf6a9dbbc51547b908f8c7aecd91c09c3271626bf817a9f037e8f286', 'PCNNP740.BIN'),
    ('744', 0x43F0000, 0xB0, 1543726, '5f380e8579fa7c36bf962ad3c6ab1666aaaea5a7dd4f3f935e14754a8607eb07', 'b29bb376d3e93c76f5dea2af9b1917122628eb950225b1d54f41c1504f29cfa8', 'PCNNP744_V4.BIN'),
    ('750', 0x4570000, 0xB0, 1130110, '2ca1da3d55754cb28b5834d352f336b0a3ab28fe1023d43263d8fbb6be39b4e6', 'aabf107a4917744c5fe6fa87ca6db3ca602e2df6decbc589052a10be12c3c14e', 'PCNNP750_CAL.BIN'),
    ('754', 0x4690000, 0xB0, 1540550, 'd22684025b36eb43626b2cce08b8cb07e34c19cafb792575d5a398fd4b4dcfae', 'cf5ff57d979fd3b377e1b15ed9473df993f207f02b26fc2770cc9a67dec90d3f', 'PCNNP754.BIN'),
]
rn, bn, mn, en = load(NEW); ro, bo, mo, eo = load(OLD)
assert len(en) == len(eo) == 81823629 and len(bn) == len(bo)
allowed = set()
for key, off, hdr, blen, hsha, bsha, fn in models:
    h = bytes(en[off:off + hdr]); body = bytes(en[off + hdr:off + hdr + blen])
    src = (SRC / fn).read_bytes()
    assert hashlib.sha256(h).hexdigest() == hsha, (key, 'header sha')
    assert hashlib.sha256(body).hexdigest() == bsha, (key, 'body sha')
    assert body == src[0x40:], (key, 'source mismatch')
    assert h == bytes(eo[off:off + hdr]), (key, 'header changed')
    assert struct.unpack_from('<Q', en, off + 0x18)[0] == hdr, (key, 'header len')
    assert struct.unpack_from('<Q', en, off + 0x20)[0] == blen, (key, 'body len')
    allowed.update(range(off + hdr, off + hdr + blen))
    print(key, 'OK', hsha[:16], bsha[:16], blen)
diffs = [i for i in range(len(en)) if en[i] != eo[i]]
outside = [i for i in diffs if i not in allowed]
assert not outside, outside[:10]
print('eg diff bytes', len(diffs), 'outside model bodies', len(outside))
for n1, s1, l1 in mo:
    if n1.startswith('eg'): continue
    n2 = [m for m in mn if m[0] == n1][0]
    assert bo[s1:s1 + l1] == bn[n2[1]:n2[1] + n2[2]], n1
    print('module', n1, 'identical')
print('ALL CHECKS PASS')
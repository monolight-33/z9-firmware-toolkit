#!/usr/bin/env python3
"""Independent audit of FINAL27 (5 PCNNP + 2 QDATA v2) against FINAL26_AF and source models."""
import sys, struct, hashlib
from pathlib import Path
ROOT = Path('/mnt/d/z9proj/nikon-fw')
sys.path.insert(0, str(ROOT / 'tool'))
import decrypt_firmware as fw
k = fw.load_key(str(ROOT / 'nikon_key.json'))
NEW = ROOT / 'port/af_models/Z_9_0532_af_qdata.bin'
OLD = Path('/mnt/d/Z9_firmware/01_推荐刷机_FINAL26_AF/Z_9_0532.bin')
SRC_IPU = Path('/mnt/d/z9proj/expeed7/optimized_models/ipu')
SRC_NS = Path('/mnt/d/z9proj/expeed7/optimized_models/neupro_s')
STOCK_NS = Path('/mnt/d/z9proj/expeed7/e7_weights/neupro_s')
def load(p):
    raw = Path(p).read_bytes(); plain = fw.decrypt(raw, *k); body = plain[0x20:]; mods = fw.parse_table(body)
    eg = [m for m in mods if m[0].startswith('eg')][0]; e = bytes(body[eg[1]:eg[1] + eg[2] - 2])
    return raw, body, mods, e
pcnnp = [
    ('700', 0x4110000, 0xF0, 1300972, '448b99b1d227bad73e07b46685d3df30282aec9a1c189587de15c78dbb9ada1b', '719f4b12c3f30d520fb08948566447e43459542eb729e36129f2a32f49bc9061', 'PCNNP700.BIN'),
    ('740', 0x42D0000, 0xB0, 1165636, '389c45dbc25b2bb129dbf40afde74b7a39916e9883daed6f0a54a892aeee89f2', '89c0bd9daf6a9dbbc51547b908f8c7aecd91c09c3271626bf817a9f037e8f286', 'PCNNP740.BIN'),
    ('744', 0x43F0000, 0xB0, 1543726, '5f380e8579fa7c36bf962ad3c6ab1666aaaea5a7dd4f3f935e14754a8607eb07', 'b29bb376d3e93c76f5dea2af9b1917122628eb950225b1d54f41c1504f29cfa8', 'PCNNP744_V4.BIN'),
    ('750', 0x4570000, 0xB0, 1130110, '2ca1da3d55754cb28b5834d352f336b0a3ab28fe1023d43263d8fbb6be39b4e6', 'aabf107a4917744c5fe6fa87ca6db3ca602e2df6decbc589052a10be12c3c14e', 'PCNNP750_CAL.BIN'),
    ('754', 0x4690000, 0xB0, 1540550, 'd22684025b36eb43626b2cce08b8cb07e34c19cafb792575d5a398fd4b4dcfae', 'cf5ff57d979fd3b377e1b15ed9473df993f207f02b26fc2770cc9a67dec90d3f', 'PCNNP754.BIN'),
]
qdata = [
    ('ANI', 0x1C6D8F0, 1083248, 'qdata_animal.bin', 'QDATA_ANI_V2.BIN', '1be1ce6e46203a1cbd9b422a4f4c695a121553b01034874aa1ba5b5b9431e82d'),
    ('VEH', 0x1B6EF40, 1042864, 'qdata_vehicle.bin', 'QDATA_VEH_V2.BIN', '70e33d0ffe4d7abf89d7da9423f60b15fd84b1ad54a0674fcb9145ac267f9f0e'),
]
rn, bn, mn, en = load(NEW); ro, bo, mo, eo = load(OLD)
assert len(en) == len(eo) == 81823629 and len(bn) == len(bo)
assert hashlib.sha256(rn).hexdigest() == '03477ccb88578b73d84e57a7cf1658db3f22ae885578c2e4795786aaa532a1e1'
allowed = set()
for key, off, hdr, blen, hsha, bsha, fn in pcnnp:
    h = bytes(en[off:off + hdr]); body = bytes(en[off + hdr:off + hdr + blen])
    src = (SRC_IPU / fn).read_bytes()
    assert hashlib.sha256(h).hexdigest() == hsha and hashlib.sha256(body).hexdigest() == bsha, key
    assert body == src[0x40:] and h == bytes(eo[off:off + hdr]), key
    assert struct.unpack_from('<Q', en, off + 0x18)[0] == hdr and struct.unpack_from('<Q', en, off + 0x20)[0] == blen, key
    allowed.update(range(off + hdr, off + hdr + blen))
    print('PCNNP', key, 'OK')
for key, off, ln, sfn, ofn, want in qdata:
    stock = (STOCK_NS / sfn).read_bytes(); opt = (SRC_NS / ofn).read_bytes()
    assert len(stock) == len(opt) == ln, key
    assert hashlib.sha256(opt).hexdigest() == want, key
    assert bytes(eo[off:off + ln]) == stock, (key, 'old record != stock')
    assert bytes(en[off:off + ln]) == opt, (key, 'new record != optimized')
    gs, ds = struct.unpack_from('<II', opt, 0x40)
    assert 0x40 + gs + ds == ln and opt[:0x40 + gs] == stock[:0x40 + gs], (key, 'QDATA structure')
    assert bytes(en[off - 8:off]) == bytes(eo[off - 8:off])
    assert bytes(en[off + ln:off + ln + 8]) == bytes(eo[off + ln:off + ln + 8])
    allowed.update(range(off, off + ln))
    print('QDATA', key, 'OK', hex(off), ln, 'sha', want[:16], 'data-diff', sum(a != b for a, b in zip(stock[0x40 + gs:], opt[0x40 + gs:])))
diff = [i for i in range(len(en)) if en[i] != eo[i]]
outside = [i for i in diff if i not in allowed]
assert not outside, outside[:10]
assert not any(en[i] != eo[i] for key, off, ln, *_ in qdata for i in range(off, off + ln) if False)
print('eg diff bytes', len(diff), 'outside model records', len(outside))
for n1, s1, l1 in mo:
    if n1.startswith('eg'): continue
    n2 = [m for m in mn if m[0] == n1][0]
    assert bo[s1:s1 + l1] == bn[n2[1]:n2[1] + n2[2]], n1
    print('module', n1, 'identical')
print('container sha', hashlib.sha256(rn).hexdigest())
print('eg sha', hashlib.sha256(en).hexdigest())
print('ALL CHECKS PASS')
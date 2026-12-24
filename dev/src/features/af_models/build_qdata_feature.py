#!/usr/bin/env python3
"""Generate qdata_models.json from expeed7 optimized NeuPro-S Auto-mode detectors."""
import json, hashlib, struct, sys
from pathlib import Path
ROOT = Path('/mnt/d/z9proj/nikon-fw')
sys.path.insert(0, str(ROOT / 'tool'))
import decrypt_firmware as fw
STOCK_DIR = Path('/mnt/d/z9proj/expeed7/e7_weights/neupro_s')
OPT_DIR = Path('/mnt/d/z9proj/expeed7/optimized_models/neupro_s')
# (name, record eg offset, stock file, optimized file, expected optimized sha256)
MODELS = [
    ('QDATA Animal v2', 0x1C6D8F0, 'qdata_animal.bin', 'QDATA_ANI_V2.BIN', '1be1ce6e46203a1cbd9b422a4f4c695a121553b01034874aa1ba5b5b9431e82d'),
    ('QDATA Vehicle v2', 0x1B6EF40, 'qdata_vehicle.bin', 'QDATA_VEH_V2.BIN', '70e33d0ffe4d7abf89d7da9423f60b15fd84b1ad54a0674fcb9145ac267f9f0e'),
]
# load base eg for stock-record proof
raw = (ROOT / 'port/base/v3.bin').read_bytes()
key = fw.load_key(str(ROOT / 'nikon_key.json'))
plain = fw.decrypt(raw, *key)
body = plain[0x20:]
eg = None
for nm, s, l in fw.parse_table(body):
    if nm.startswith('eg'):
        eg = bytes(body[s:s + l - 2]); break
assert eg is not None
patch = []
for name, off, stock_fn, opt_fn, want_sha in MODELS:
    stock = (STOCK_DIR / stock_fn).read_bytes()
    opt = (OPT_DIR / opt_fn).read_bytes()
    assert eg[off:off + len(stock)] == stock, (name, 'stock record mismatch')
    assert len(opt) == len(stock), (name, 'length differs')
    assert opt[:0x40] == stock[:0x40], (name, 'QDATA header differs')
    gs, ds = struct.unpack_from('<II', opt, 0x40)
    assert 0x40 + gs + ds == len(opt), (name, 'QDATA section sizes')
    assert opt[:0x40 + gs] == stock[:0x40 + gs], (name, 'graph/topology differs')
    assert hashlib.sha256(opt).hexdigest() == want_sha, (name, 'optimized sha mismatch')
    patch.append({'eg_offset': '0x%X' % off, 'new': opt.hex(), 'name': name})
    print(name, 'eg+0x%X' % off, len(opt), 'stock=opt header+graph, data diffs', sum(a != b for a, b in zip(stock[0x40 + gs:], opt[0x40 + gs:])), 'sha', want_sha[:16])
out = ROOT / 'port/af_models/features/qdata_models.json'
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps({'name': 'qdata_models', 'patch': patch}, separators=(',', ':')), encoding='utf-8')
print('wrote', out, out.stat().st_size, 'bytes,', len(patch), 'patches')
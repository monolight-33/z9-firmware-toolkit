#!/usr/bin/env python3
"""Generate af_models.json from expeed7 optimized PCNNP models."""
import json, hashlib
from pathlib import Path
ROOT = Path('/mnt/d/z9proj/nikon-fw')
MODELS_DIR = Path('/mnt/d/z9proj/expeed7/optimized_models/ipu')
MODELS = {
    '700': ('PCNNP700.BIN', 0x4110000 + 0xF0, 1300972, '719f4b12c3f30d520fb08948566447e43459542eb729e36129f2a32f49bc9061'),
    '740': ('PCNNP740.BIN', 0x42D0000 + 0xB0, 1165636, '89c0bd9daf6a9dbbc51547b908f8c7aecd91c09c3271626bf817a9f037e8f286'),
    '744': ('PCNNP744_V4.BIN', 0x43F0000 + 0xB0, 1543726, 'b29bb376d3e93c76f5dea2af9b1917122628eb950225b1d54f41c1504f29cfa8'),
    '750': ('PCNNP750_CAL.BIN', 0x4570000 + 0xB0, 1130110, 'aabf107a4917744c5fe6fa87ca6db3ca602e2df6decbc589052a10be12c3c14e'),
    '754': ('PCNNP754.BIN', 0x4690000 + 0xB0, 1540550, 'cf5ff57d979fd3b377e1b15ed9473df993f207f02b26fc2770cc9a67dec90d3f'),
}
patch = []
for key, (fn, off, blen, bsha) in MODELS.items():
    data = (MODELS_DIR / fn).read_bytes()
    assert data[:4] == b'Z8M1' and len(data) == blen + 0x40, key
    body = data[0x40:]
    assert hashlib.sha256(body).hexdigest() == bsha, key
    patch.append({'eg_offset': '0x%X' % off, 'new': body.hex(), 'name': 'PCNNP%s body' % key})
out = ROOT / 'port/af_models/features/af_models.json'
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps({'name': 'af_models', 'patch': patch}, separators=(',', ':')), encoding='utf-8')
print('wrote', out, out.stat().st_size, 'bytes,', len(patch), 'patches')
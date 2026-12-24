
#!/usr/bin/env python3
"""build_feature.py - emit port/framesize_og_labels/features/fs_og_labels.json

Repoints the three 8.3K frame-size rows (30p/25p/24p) of the video
"frame size / frame rate" page from the stock strings 0x82E/0x82F/0x830
('[FX] 8256x4644; ...') to the new pool ids 3237/3238/3239
('[FX] 8256x5504; ...') produced by strbuild_pool.py.

Row table lives at eg VA 0x4301C3A4 (80 rows x 44 B); rows[i].f0 (+0x00)
is the row-title string id.  Only f0 is written; f1..f10 are left stock.
"""
import json, struct, pathlib, hashlib

HERE = pathlib.Path(__file__).resolve().parent
PORT = HERE.parent
BASE = 0x40160000
EG = PORT / "_eg531.bin"

ROWS_VA = 0x4301C3A4
ROW_STRIDE = 44
TARGETS = [  # (row index, stock id, stock text, new id, new text)
    (53, 0x082E, "[FX] 8256\u00d74644;   30p", 3237, "[FX] 8256\u00d75504;   30p"),
    (54, 0x082F, "[FX] 8256\u00d74644;   25p", 3238, "[FX] 8256\u00d75504;   25p"),
    (55, 0x0830, "[FX] 8256\u00d74644;   24p", 3239, "[FX] 8256\u00d75504;   24p"),
]

eg = EG.read_bytes()
patches = []
for row, sid, stxt, nid, ntxt in TARGETS:
    va = ROWS_VA + ROW_STRIDE * row
    off = va - BASE
    got = struct.unpack_from("<I", eg, off)[0]
    assert got == sid, "row %d f0 is %#x, expected %#x" % (row, got, sid)
    # non-target fields must stay stock
    rest = eg[off + 4: off + ROW_STRIDE]
    old = eg[off: off + 4]
    new = struct.pack("<I", nid)
    patches.append({
        "name": "frame-size row %d f0: %#06x -> %d '%s'" % (row, sid, nid, ntxt),
        "eg_offset": "0x%x" % off,
        "old": old.hex(),
        "new": new.hex(),
        "va": "0x%x" % va,
        "why": "video frame size/rate page: show the true Open Gate 3:2 full-height "
               "size %s instead of the stock %s (row %d)" % (ntxt, stxt, row),
        "_rest_unchanged": rest.hex(),
    })

feat = {
    "name": "fs_og_labels",
    "note": "Video 'frame size/frame rate' page (state 237, page record 0x44D1CEC0, rows 0x4301C3A4): "
            "repoint rows 53/54/55 f0 to string-pool ids 3237/3238/3239 so the 8K 30p/25p/24p "
            "lines read '[FX] 8256x5504; ...' (3:2 full height Open Gate) instead of '[FX] 8256x4644; ...'. "
            "Texts come from framesize_og_labels/strings_fs_og.json (built by strbuild_pool.py). "
            "Cosmetic only - the pixel change is features/opengate_3254.json.",
    # NOTE: no "ids" key here on purpose - gate.py treats every declared id as a
    # claim and would report a cross-feature duplicate against strings_fs_og.json,
    # which is the feature that actually allocates 3237..3239.  This feature only
    # *references* them.
    "uses_ids": {"fs_og_labels": [3237, 3238, 3239]},
    "patch": patches,
}
out = HERE / "features" / "fs_og_labels.json"
out.parent.mkdir(exist_ok=True)
out.write_text(json.dumps(feat, indent=1, ensure_ascii=False), encoding="utf-8")
print("wrote", out)
for p in patches:
    print("  %-46s %#x  %s -> %s" % (p["name"], int(p["eg_offset"], 16), p["old"], p["new"]))
print("eg sha256 (stock base)", hashlib.sha256(eg).hexdigest())
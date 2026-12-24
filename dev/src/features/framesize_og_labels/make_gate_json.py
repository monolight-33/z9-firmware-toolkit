
#!/usr/bin/env python3
"""make_gate_json.py - merge the string-pool patch list and the row patch list
into ONE feature JSON that can be fed to port/gate.py directly.

  python port/framesize_og_labels/make_gate_json.py

Output: port/framesize_og_labels/features/fs_og_gate.json
  ids   : every id this feature owns (3205..3239) -> one owner, no cross-file dup
  patch : 3 string-pool writes (tabdir / 29 tables / text arena) + rows 53/54/55 .f0

Why one file: port/gate.py [A] treats every key under "ids" in EVERY feature json as
an occupancy claim and fails on cross-file duplicates, so the pool json and the row
json cannot both declare 3236..3238.
"""
import json, pathlib
HERE = pathlib.Path(__file__).resolve().parent
POOL = HERE / "strings_fs_og.json"
ROWS = HERE / "features" / "fs_og_labels.json"
OUT = HERE / "features" / "fs_og_gate.json"

pool = json.load(open(POOL, encoding="utf-8"))
rows = json.load(open(ROWS, encoding="utf-8"))
ids = sorted(n for lst in pool["ids"].values() for n in lst)
assert ids == list(range(3205, 3240)), ids   # 35 ids: 3205..3239, next free = 3240

patch = []
for p in pool["patch"]:
    patch.append({"name": p["name"], "eg_offset": p["eg_offset"], "new": p["new"],
                  "why": "string pool (strbuild_pool.py): %s" % p["name"]})
for p in rows["patch"]:
    patch.append({"name": p["name"], "eg_offset": p["eg_offset"],
                  "old": p.get("old"), "new": p["new"], "why": p.get("why", "")})

out = dict(name="fs_og_gate",
           note=("Combined deliverable: string-pool ids 3205..3239 (mine are 3236..3238) "
                 "+ the frame-size page rows 53/54/55 .f0 repoint. Feed together with "
                 "opengate_3254.json; see framesize_og_labels/REPORT.md."),
           ids={"string_pool+fs_og_labels": ids},
           patch=patch)
json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("wrote %s: %d ids, %d patches" % (OUT, len(ids), len(patch)))
for p in patch:
    print("   %-14s eg+%s  %d bytes" % (p["name"], p["eg_offset"], len(p["new"]) // 2))
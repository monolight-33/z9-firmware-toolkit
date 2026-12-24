
#!/usr/bin/env python3
"""make_spec.py - build the string-pool spec for THIS task from the canonical chain.

The canonical chain is port/features/string_pool_stageb_spec.json:
  stock 9 features (ids 3205..3233) -> heif_labels (3234/3235) -> card_wav_row6 (3236)
per port/STRING_IDS.md (2026-12-07 ruling).  We append our own feature AFTER it so
our three texts land on the ids reserved for agent-13: 3237/3238/3239.

  python port/framesize_og_labels/make_spec.py      # writes spec_fs_og.json
  python port/strbuild_pool.py framesize_og_labels/spec_fs_og.json
"""
import json, pathlib
HERE = pathlib.Path(__file__).resolve().parent
PORT = HERE.parent
SRC = PORT / "features" / "string_pool_stageb_spec.json"
OUT = HERE / "spec_fs_og.json"

OURS = {
    "name": "fs_og_labels",
    "fallback_lang": 1,
    "texts": {"1": ["[FX] 8256\u00d75504;   30p",
                    "[FX] 8256\u00d75504;   25p",
                    "[FX] 8256\u00d75504;   24p"]},
}

spec = json.load(open(SRC, encoding="utf-8"))
spec["base"] = "_eg531.bin"                     # stock 5.31 eg (port/_eg531.bin)
spec["out_eg"] = "framesize_og_labels/_fs_og_pool.eg.bin"
spec["out_json"] = "framesize_og_labels/strings_fs_og.json"
assert [f["name"] for f in spec["features"]][-2:] == ["heif_labels", "card_wav_row6"], spec
spec["features"] = [f for f in spec["features"] if f["name"] != OURS["name"]] + [OURS]
json.dump(spec, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
n = sum(len(f["texts"].get("1", [])) for f in spec["features"])
print("wrote %s: %d features, %d texts (expect 35 -> ids 3205..3239)"
      % (OUT.name, len(spec["features"]), n))

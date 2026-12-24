#!/usr/bin/env python3
"""mk_og_labels.py - append the three Open Gate 3:2 frame-size labels.

The shipped string pool patch (port/v3strings/features/v3_strings_append.json)
carries ids 3205..3245.  Our three 3:2 frame-size rows need their own titles
('[FX] 8256x5504  30p' / '25p' / '24p'), so this script stacks ONE
append_all_langs() call on top of that image and emits the *combined* pool
patch (same three eg_offsets: lang_tabdir / lang_tables / lang_text).

Consequences the caller must honour:
  * features/og_slots_labels.json SUPERSEDES v3_strings_append.json: it
    carries that file's whole pool (all 5 patches, incl. the two cold-start
    copy-bound words) plus our 20 appended ids, at one larger stride.  Both
    features patch the same three arena offsets with different lengths
    (gate dry-run: conflict at VA 0x42752608), so NEVER ship both: install
    og_slots_labels.json INSTEAD of v3_strings_append.json.
  * ids 3246..3262 are appended as single blanks on purpose: they are the
    registry reservations of other agents (card_wav 3246..3252, crop/rate
    3253..3262), so nothing new can be numbered inside that span later
    without a full pool rebuild.  Our real ids are 3263..3265.
  * every stock id 0..3245 keeps byte-identical text in all 29 languages
    (checker verifies this against v3_strings_append.json).
ASCII-only output: the generated JSON holds hex byte strings only.
"""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PORT = HERE.parent
ROOT = PORT.parent
sys.path.insert(0, str(PORT))
sys.path.insert(0, str(ROOT / "tool"))

import z9strings as zs                    # noqa: E402
import decrypt_firmware as fw             # noqa: E402

BASE_BIN = ROOT / "port/base/v3.bin"
STRING_FEATURE = PORT / "v3strings/features/v3_strings_append.json"
OUT_JSON = HERE / "features/og_slots_labels.json"

TABLES_VA = 0x40900000
TEXT_VA = 0x434320B8

PAD_IDS = 17                              # 3246..3262 -> blanks
LABEL_IDS = (3263, 3264, 3265)
X = "\u00d7"                              # multiplication sign used by stock titles
# Same shape as the stock 8.3K 16:9 titles ('[FX] 8256\u00d74644  30p', ids
# 2094..2096) but with the 3:2 height: the frame-size page shows the *recorded*
# geometry (8256 x 5504 = exactly 3:2), not the 8268 x 5512 sensor row.
LABELS = ("[FX] 8256%s5504  30p" % X,
          "[FX] 8256%s5504  25p" % X,
          "[FX] 8256%s5504  24p" % X)


def eg_payload():
    key = fw.load_key(str(ROOT / "nikon_key.json"))
    plain = fw.decrypt(BASE_BIN.read_bytes(), *key)
    body = plain[0x20:]
    mods = fw.validate_firmware(memoryview(body))
    eg = [m for m in mods if m[0].startswith("eg")][0]
    return bytes(body[eg[1]:eg[1] + eg[2] - 2])


def apply(eg, patches):
    eg = bytearray(eg)
    for p in patches:
        off = int(p["eg_offset"], 16)
        new = bytes.fromhex(p["new"])
        if p.get("old"):
            old = bytes.fromhex(p["old"])
            got = bytes(eg[off:off + len(old)])
            assert got == old, "patch %r: base differs at %#x (%s != %s)" % (
                p.get("name"), off, got.hex(), old.hex())
        eg[off:off + len(new)] = new
    return bytes(eg)


def main():
    ship = json.loads(STRING_FEATURE.read_text(encoding="utf-8"))
    eg0 = eg_payload()
    eg1 = apply(eg0, ship["patch"])

    s = zs.Z9Strings(eg1)
    n_old = len(s.t[0]) - 1            # index of the end mark == first new id
    assert len(s.t[0]) == 3247, "shipped pool has %d table entries, expected 3247" % len(s.t[0])
    assert s.get(3245, 1), "shipped pool id 3245 is empty"
    texts = [" "] * PAD_IDS + list(LABELS)
    info = s.append_all_langs({1: texts}, tables_va=TABLES_VA, text_va=TEXT_VA,
                              fallback_lang=1)
    got = info["new_ids"]
    assert got[-3:] == list(LABEL_IDS), "ids came out as %s" % (got,)

    # our three ids must read back exactly
    for sid, want in zip(LABEL_IDS, LABELS):
        assert s.get(sid, 1) == want, "id %d reads %r" % (sid, s.get(sid, 1))

    # The tables arena is *re-laid-out* (stride grows by one entry per language),
    # so this feature supersedes v3_strings_append.json instead of stacking on it:
    # all three patches start at the shipped arenas and carry the whole region.
    # Consequence: no "old" key anywhere (the pristine base is zero in the text
    # arena and holds stock bytes in the tables arena - both are over-written).
    pats = [
        ("lang_tabdir", 0x42752600, 8 * 29),
        ("lang_tables", 0x40900000, int(info["tables_end"], 16) - int(info["tables_va"], 16)),
        ("lang_text", 0x434320B8, int(info["text_end"], 16) - 0x434320B8),
    ]
    patches = []
    for p in ship["patch"][:2]:            # the v3 cold-start copy-bound lift
        off = int(p["eg_offset"], 16)
        patches.append({
            "name": p["name"],
            "eg_offset": p["eg_offset"],
            "va": p.get("va", "0x%x" % (0x40160000 + off)),
            "old": p["old"],
            "new": p["new"],
            "desc": p.get("desc", ""),
            "why": "v3 cold-start copy bound 0x408CF900 -> 0x40C00000 (string arenas live "
                   "at 0x40900000 / 0x434320B8, both above the stock bound)",
        })
    for name, va, nbytes in pats:
        off = va - 0x40160000
        nb = bytes(s.eg[off:off + nbytes])
        patches.append({
            "name": name,
            "eg_offset": "0x%x" % off,
            "new": nb.hex(),
            "why": "full string pool supersede: v3_strings_append ids 3205..3245 + 20 "
                   "appended ids (3246..3262 blanks, 3263..3265 = OG 3:2 titles)",
        })
    feat = {
        "name": "og_slots_labels",
        "base": "port/base/v3.bin",
        "method": "Z9Strings.append_all_langs stacked on v3_strings_append.json",
        "note": "SUPERSEDES port/v3strings/features/v3_strings_append.json - ship one or the "
                "other, never both (same three arenas, tables re-laid-out with one extra "
                "entry per language). "
                "ids 0..3245 byte-identical in all 29 langs; "
                "new ids 3246..3262 are single-blank placeholders that keep the "
                "registry reservations of other ports intact; 3263/3264/3265 = "
                "frame-size titles for the 8.3K 3:2 slots (30p/25p/24p).",
        "ids": {"og_slots_labels": list(LABEL_IDS)},
        "uses_ids": {"v3_strings_append": list(range(3205, 3246))},
        "patch": patches,
    }
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(feat, indent=1, ensure_ascii=True), encoding="utf-8")
    print("wrote %s (%d B, %d patches)" % (OUT_JSON, OUT_JSON.stat().st_size, len(patches)))
    for p in patches:
        print("  %-14s %s  %6d B" % (p["name"], p["eg_offset"], len(p["new"]) // 2))
    print("ids %s  labels %s" % (list(LABEL_IDS), LABELS))


if __name__ == "__main__":
    main()
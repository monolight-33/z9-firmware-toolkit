# Design notes

## Why a wrapper and not a rewrite

`/root/src/z9m/tools/check_feature_menus.py` already contains the hard parts:
the contact-frame transport, the settle logic, RAM diffing, the dump/discover
walkers. It took weeks of emulator work to get those right, and every mistake in
them shows up as a plausible-looking false pass. So the engine is vendored
byte-for-byte (`engine/z9menu.py`, sha `d2cccdc9…`) and qmenu adds only:

1. container → payload slicing (`image`), so nobody hand-slices with the wrong
   offset again (the correct slice is `plain[0x20+off : 0x20+off+len-2]`; the
   naive `plain[off:off+len-2]` yields a wrong sha and 92/94 false "not applied").
2. one invocation = run + OCR + assertions + exit code (`run`).
3. the two environment variables the harness needs, applied by default and
   recorded, instead of remembered per session.
4. a lock that queues instead of `pkill`.

## Evidence over intention

Every run writes `qmenu_report.json` (what was asked, what env, what shas, how
many steps/frames, unmodeled MMIO), `run/menu_dump.json`, `run/evidence.jsonl`
and the PNGs. `check` only reads those. A number that is not in the report did
not happen.

Frames carry `screen_sha256`; a passing recipe must show the expected *distinct*
screen, not merely "some frame". The 2026-11-15 failure mode — frames 002–011 all
`b5fde510…`, i.e. the panel never changed while the script believed it was
walking items — is exactly what `distinct_frames_min` and per-step hashes catch.

## Recipes carry their evidence

`recipes.json` entries have `note` and `evidence`. `video/file_type_rows` was
hypothetical (`down*2`) until 2026-11-22, when it was measured on both the full1
image and the stock v3 base: `down*4` lands on Destination and `down*5` opens the
submenu (`port/LOG_FILETYPE_SOAK.md`). Treating a hypothesis as a recipe is how
the pixel-shift walk burned a day (the correct recipe `menu,menu,ok,down*4,ok`
was only found after a wrong one was reported as a result and had to be
retracted).

## What this tool will never prove

Real recording, pixel-shift sensor movement, card write throughput, or anything
that needs a physical lever. Those stay in the "unverified on hardware" column no
matter how green the run is.

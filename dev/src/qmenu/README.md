# qmenu — scripted menu driver for the Nikon Z9 lab emulator

One command boots the Z9 C5.32 lab machine, drives the real menu through the
stock MCU contact frames, screenshots every screen, OCRs it, and asserts on the
result. Nothing about the firmware is reimplemented here: the keys are the same
`navigation_states` bodies the MCU sends, and the screens are the same pixels the
graphics model paints.

## Commands

```
qmenu doctor                     # 9 environment checks (z9m, qemu, RAW, PIL, tesseract, lock)
qmenu image  --image <container.bin> --out <dir>
qmenu run    --image <container.bin|payload.eg.bin> --actions menu,menu,down*8,ok --ocr --checks plan.json
qmenu ocr    --dir <run dir>
qmenu check  --dir <run dir> --plan plan.json
qmenu tree   --dir <run dir> [--out docs/menu_map.md]
qmenu recipes
```

`--image` accepts either the 101,846,611 B container or an 81,823,629 B eg
payload; a container is sliced with `plain[0x20+offset : 0x20+offset+length-2]`.
`--out` must be a fresh directory (or `--force`): the harness refuses to reuse
one, because a run directory is evidence.

You can pass Windows paths (`C:/...`, `C:\\...`); they are rewritten to `/mnt/c/...`.

## Driving the menu

Exactly one of:

| flag | meaning |
| --- | --- |
| `--actions` | key list, `down*8` repeats, keys = `menu ok up down left right` |
| `--recipe` / `--path` | named entry from `recipes.json` |
| `--plan` | JSON steps `[{"key":"menu","gap_s":2.0,"label":"..."}]` |
| `--dump-all` | breadth-first walk from the live view, one snapshot per node |
| `--shots N` | no input, just sample the LCD N times (boot smoke) |

Timing defaults that actually matter: `--gap-seconds 0.6`, `--press-ms 60`,
`--settle-timeout 4.0` (a screen counts as settled only after two identical
frames). A menu needs two `menu` presses, and keys sent during the open
animation are swallowed.

## The two environment variables it sets for you

`guest.py` is strict on purpose, so `run` exports:

- `WL_ALLOW_MODIFIED=1` — without it the harness only accepts the stock C5.32
  payload sha, i.e. every patched image is refused. `--strict-sha` turns it off.
- `WL_EXTRA_MACHINE='snapshot-register-image=0x15080000:0xF000;0x15280000:0x1000'`
  — the 1508 register fixture. Without it the boot path or the capture path hits
  `Z9_UNKNOWN` and the run has no evidentiary value. `--no-extra-machine` drops
  it, `--extra-machine A|B` adds more fragments.

Whatever was already exported by the caller wins and is recorded under
`harness_env` in `qmenu_report.json`. A run whose env differs from the defaults
is not comparable to earlier evidence — check the report before diffing frames.

## Machine lock

The emulator is a global singleton (`/root/qemu.lock`, `flock`). `run` queues by
default (`--lock-timeout 14400`), `--no-wait` fails immediately. Never
`pkill qemu-system`: a killed guest leaves a half-written run directory that
looks like a result.

## Checks

`check` reads `qmenu_report.json`, `run/menu_dump.json` and `ocr.json`:

| key | meaning |
| --- | --- |
| `result` | `ok` only if the engine finished without a hard error |
| `frames_min` / `distinct_frames_min` | screenshot count / unique screen hashes |
| `painted_min` | pixels actually painted (a black LCD is not a screen) |
| `unmodeled_max` | allowed count of unmodeled MMIO accesses |
| `ocr_contains_any` / `ocr_absent` | substrings over the OCR text |
| `payload_sha256` | the image the run was made from |

An unknown key is a failure, not a pass. A plan that names a key this tool does
not implement must fail loudly; silent greens are worse than no check.

## Turning a walk into a menu map

`--dump-all` walks breadth first from the live view and reaches every node by
replaying its key path, so a popup cannot trap the traversal. `tree` renders that
walk as Markdown: key path, screen hash, RAM values, and OCR text when
`qmenu ocr` has run:

```
qmenu run  --image full1.bin --out /root/qmenu/runs/walk --dump-all --max-depth 2
qmenu ocr  --dir /root/qmenu/runs/walk
qmenu tree --dir /root/qmenu/runs/walk --out menu_map.md
```

Item names are never read from the LCD; a node is a screen hash plus the presses
that reached it. Naming one means attaching a measured recipe, not guessing.

## Hard limits (measure them, do not wish them away)

- No shutter/record key: stills are captured through the capture sequence, video
  recording cannot be started at all, so nothing here is video evidence.
- No physical photo/video lever, so the movie tab can be opened but not entered
  as a recording mode.
- The MCU framing is byte-exact; guessing a frame byte makes the stock consumer
  assert (`AssertionError('complete requested contact state ...')`). Do not patch
  the navigation transport to "make it work".
- A screen that never changes is not a passing screen. Compare hashes.

## Layout

```
qmenu.py                 the CLI (this is the tool)
engine/z9menu.py         vendored copy of z9m/tools/check_feature_menus.py (unmodified)
recipes.json             measured navigation recipes, each with its evidence
examples/smoke_checks.json
docs/DESIGN.md
```

## Self-test (no emulator)

```
python3 -m unittest discover -s qmenu/tests -v
```

29 cases in ~4 s: real-container slicing (plus a regression nail on the wrong slice
formula), check pass/fail semantics and exit codes, tree rendering, recipe
expansion, path conversion. Run it after touching qmenu.py; the qemu-bound
end-to-end is separate and needs the lock.

The engine is vendored, not imported from the checkout, so a run is reproducible
from this directory alone; `qmenu doctor` reports both shas.

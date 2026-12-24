# qmenu offline tests

Fast regression tests for `qmenu/` that need **no qemu, no network, no /root
access**. Everything runs from a temporary directory; the only external file is
the real Z9 5.32 container, and its tests are skipped (not failed) when it is
missing.

## Run

From the repository root (`nikon-fw/`):

```bash
python3 -m unittest discover -s qmenu/tests -v
```

Exit code 0 means every test passed; any failure exits non-zero. One module at
a time also works (`python3 -m unittest discover -s qmenu/tests -p test_tree.py -v`).
The whole suite takes about 4 seconds; the real-container slicing test is most
of that.

Requirements: Python 3.8+, and `numpy` for the decrypt-based slicing test
(`nikon-fw/tool/decrypt_firmware.py`). `qmenu image` itself needs the same.

## The container

`test_image.py` uses the real full firmware image:

    /mnt/c/Users/csp_9/Desktop/摄影工具/尼康z9固件版本/dsh_build/Z_9_0532_full1.bin

101,846,611 bytes. Override with `QMENU_TEST_CONTAINER=/path/to/image.bin` if
the firmware lives elsewhere; if the file is absent or the size differs, both
tests are skipped with a message explaining how to point at it.

Pinned constants (re-measured on 2026-11-16, see `port/QMENU.md`):

* eg1990 MAIN module: table offset `0x8e0f4`, length `81823631`
* payload: `81,823,629` bytes,
  sha256 `1fa1a746fba3dcae1f638b4f562a24a6ffadcfb5f81bd2fc7993b74b9c5ef52a`

## What each file guards

| File | Regression it catches |
| --- | --- |
| `test_image.py` | `qmenu image` stops extracting the eg1990 MAIN payload from the container, the payload length/sha drifts, the module table is read from the wrong place, the JSON summary loses a field, or the slice formula loses the `0x20` plaintext header. Note `--out DIR` writes `DIR/image/payload.eg.bin` (the path `run` expects). |
| `test_check.py` | `qmenu check` changes its verdict or its **process exit code**: a good plan passes (0); a missing OCR word, an unknown expectation key, or a `payload_sha256` mismatch fails (1) with an explanatory reason. An unknown key must never be a silent PASS. |
| `test_tree.py` | `qmenu tree` stops rendering the key path, the 12-character screen-hash prefix, the sorted RAM values, or the OCR lines; `--out` stops writing the Markdown file; a missing `run/menu_dump.json` or an empty `nodes` list stops failing loudly (nonzero exit + message). |
| `test_recipes.py` | `recipes.json` loses `actions`, gains an unsupported key, grows past 1..512 contacts, or stops expanding `down*8` into eight contacts; `video/file_type_rows` loses its measured `down*5` offset or its evidence pointer; the vendored engine's `BINDINGS` drifts from the documented key set. |
| `test_paths.py` | `host_to_wsl` regresses for `D:/x`, `D:\\x`, `C:/Users/...` or starts rewriting already-WSL paths. |

### The wrong-slice regression

The historical bug was slicing `plain[offset:offset+length-2]` and forgetting
the 0x20-byte plaintext header, which yields a different sha256 and made 92 of
94 RAM writes look "not applied". `test_naive_slice_produces_a_different_sha`
recomputes both slices from the decrypted container and asserts:

* the naive slice has the right *length* but a **different** sha256, and
* the header-aware slice matches the pinned sha256.

So the test fails if either the documented formula or the expected payload
changes, and it never falls back to trusting qmenu's own output.

## Fix history

`expand_actions()` used to build the full action list before checking the
1..512 contact bound, so `down*1000000000` tried to allocate ~8 GB of pointers
before failing. Minimal repro (pre-fix, with a 300 MB address-space limit):

```
$ python3 - <<'PY'
import resource, qmenu
resource.setrlimit(resource.RLIMIT_AS, (300*1024*1024,)*2)
qmenu.expand_actions("down*1000000000", {"down"})
PY
MemoryError
```

After the fix the same input exits cleanly with
`SystemExit: 1..512 contacts per run (got 1000000000)`, and
`test_huge_repeat_is_rejected_without_allocating` pins that behaviour. The
parser now validates keys and counts first, then materialises; messages and the
order of validation are unchanged.

## Not covered here

* End-to-end emulator runs (`qmenu run`, screenshots, real OCR) -- those need
  qemu + the locked machine and live in `port/QMENU.md` evidence runs.
* `qmenu doctor` -- it inspects the host (qemu, KVM, z9m tools, key file) and
  is not deterministic across machines.
* The vendored emulator itself (`engine/`), which has its own tests.

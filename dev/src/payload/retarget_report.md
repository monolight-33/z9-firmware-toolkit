# Z8 -> Z9 pre-capture retarget report

Generated from `nikon-fw/nfp/NikonFirmwarePatch-main/z8precapture/firmware.c` (1536 lines)
against `nikon-fw/port/z9_pointer_map.json`.

Retargeted source: **`nikon-fw/port/agents/firmware_z9.c`**

## Method

* Every hex literal in the file was extracted and classified: `0x4xxxxxxx` (8 digits, leading
  `4`) = **module code address**; `0xa0xxxxxxxx` (9 digits, leading `a0`) = **absolute RAM
  address**; everything else (`0x80`, `0x01058600`, tags such as `0x31515650` "PVQ1", ...) is a
  constant or a field offset and was ignored.
* Code address -> module offset (`addr - 0x40000000`) -> lookup in `z9_pointer_map.json`
  -> Z9 absolute address (`0x40000000 + z9_ptr`). No interpolation and no delta extrapolation: a macro
  is rewritten only when the map has an explicit entry for that exact offset.
* Only `#define` lines were edited. Verified mechanically: the output body is 1537 lines,
  exactly as many as the source; 41 lines differ, every one of them a `#define`; 30 of those
  carry a substituted address, the other 11 only the inline UNRESOLVED note (address unchanged);
  3 of the 30 also carry a low-confidence note. All other 1496 lines are byte-identical.

## Summary

| item | count |
| --- | --- |
| `0x4xxxxxxx` code pointers found in `#define` lines | 50 |
| &nbsp;&nbsp;mapped to Z9 | **39** |
| &nbsp;&nbsp;&nbsp;&nbsp;confidence high | 29 |
| &nbsp;&nbsp;&nbsp;&nbsp;confidence medium | 7 |
| &nbsp;&nbsp;&nbsp;&nbsp;confidence low | 3 |
| &nbsp;&nbsp;&nbsp;&nbsp;of which zero-region "keep" (Z8 == Z9) | 9 |
| &nbsp;&nbsp;**unresolved (no map entry)** | **11** |
| tag word that is not an address (`AUX_MAGIC` "HN4A") | 1 |
| `0xa0........` RAM globals (cannot be validated statically) | 31 |

## 1. Substitutions applied (39)

| # | macro | line | Z8 addr | Z9 addr | module offset | conf | sim | note |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `SUBMIT` | 19 | `0x40f93098` | `0x40f98ba0` | `0xf93098` | low | 0.833 | votes 6, delta +23304 |
| 2 | `FREE_E` | 20 | `0x4104df5c` | `0x41052ed8` | `0x104df5c` | high | 0.963 | votes 28, delta +20348 |
| 3 | `XLATE` | 21 | `0x41186718` | `0x41186718` | `0x1186718` | high | None | zero-region keep (unchanged) |
| 4 | `CLOSE` | 24 | `0x402daaac` | `0x402d5c80` | `0x2daaac` | medium | 0.935 | votes 10, delta -20012 |
| 5 | `EXISTS` | 27 | `0x402db1ac` | `0x402d6380` | `0x2db1ac` | high | 1.0 | votes 19, delta -20012 |
| 6 | `FREE` | 30 | `0x40d2c448` | `0x40d30544` | `0xd2c448` | low | 0.841 | votes 14, delta +16636 |
| 7 | `CLEAN` | 31 | `0x40d2b8b8` | `0x40d2f9b4` | `0xd2b8b8` | low | 0.833 | votes 9, delta +16636 |
| 8 | `CLOCK` | 32 | `0x40c7c778` | `0x40c7e178` | `0xc7c778` | high | 0.969 | votes 25, delta +6656 |
| 9 | `DCF_GET` | 33 | `0x4085a8e0` | `0x4085a8e0` | `0x85a8e0` | high | None | zero-region keep (unchanged) |
| 10 | `DCF_NAME` | 34 | `0x4085bfe0` | `0x4085bfe0` | `0x85bfe0` | high | None | zero-region keep (unchanged) |
| 11 | `ORIG_WRITE` | 37 | `0x406cc134` | `0x406d0c48` | `0x6cc134` | medium | 0.955 | votes 5, delta +19220 |
| 12 | `LOCK` | 38 | `0x40875834` | `0x40875834` | `0x875834` | high | None | zero-region keep (unchanged) |
| 13 | `DB_ADD` | 40 | `0x408602cc` | `0x408602cc` | `0x8602cc` | high | None | zero-region keep (unchanged) |
| 14 | `DB_REMAIN` | 41 | `0x408648a8` | `0x408648a8` | `0x8648a8` | high | None | zero-region keep (unchanged) |
| 15 | `DB_CANCEL` | 42 | `0x4085ac54` | `0x4085ac54` | `0x85ac54` | high | None | zero-region keep (unchanged) |
| 16 | `RC_PARAMS` | 44 | `0x40eaecb4` | `0x40eb28ac` | `0xeaecb4` | high | 1.0 | votes 26, delta +15352 |
| 17 | `Y_ALLOC` | 47 | `0x41048d78` | `0x4104dcf4` | `0x1048d78` | high | 1.0 | votes 45, delta +20348 |
| 18 | `Y_SIZE` | 48 | `0x4104886c` | `0x4104d7e8` | `0x104886c` | high | 1.0 | votes 43, delta +20348 |
| 19 | `CAPACITY` | 49 | `0x410457cc` | `0x4104a748` | `0x10457cc` | high | 1.0 | votes 42, delta +20348 |
| 20 | `DESC_INIT` | 50 | `0x41060780` | `0x410656fc` | `0x1060780` | medium | 0.944 | votes 19, delta +20348 |
| 21 | `MAIN_ENCODE` | 51 | `0x40eaea0c` | `0x40eb2604` | `0xeaea0c` | high | 1.0 | votes 40, delta +15352 |
| 22 | `JOB_WORD` | 52 | `0x40eaec6c` | `0x40eb2864` | `0xeaec6c` | high | 1.0 | votes 29, delta +15352 |
| 23 | `CH_LOCK` | 53 | `0x40eb8854` | `0x40ebcea0` | `0xeb8854` | medium | 0.905 | votes 19, delta +17996 |
| 24 | `ENGINE` | 55 | `0x40e82090` | `0x40e82428` | `0xe82090` | high | 1.0 | votes 30, delta +920 |
| 25 | `TENC_CONFIG` | 404 | `0x40e8db3c` | `0x40e8e58c` | `0xe8db3c` | high | 1.0 | votes 46, delta +2640 |
| 26 | `POOL_ALLOC` | 405 | `0x41047478` | `0x4104c3f4` | `0x1047478` | high | 1.0 | votes 45, delta +20348 |
| 27 | `E_SIZE` | 406 | `0x4104df60` | `0x41052edc` | `0x104df60` | high | 0.961 | votes 24, delta +20348 |
| 28 | `READY_MARGIN` | 469 | `0x40ea21fc` | `0x40ea565c` | `0xea21fc` | high | 1.0 | votes 32, delta +13408 |
| 29 | `DOP_GET` | 479 | `0x40d52784` | `0x40d5686c` | `0xd52784` | high | 0.95 | votes 32, delta +16616 |
| 30 | `GUI_GET` | 490 | `0x403ec398` | `0x403e73e0` | `0x3ec398` | medium | 0.934 | votes 4, delta -20408 |
| 31 | `CAP_UPDATE` | 502 | `0x41014b2c` | `0x41019d1c` | `0x1014b2c` | high | 1.0 | votes 20, delta +20976 |
| 32 | `CB_QCODE` | 538 | `0x406a890c` | `0x406acab8` | `0x6a890c` | medium | 1.0 | votes 4, delta +16812 |
| 33 | `CB_OCODE` | 539 | `0x406a89e8` | `0x406acb94` | `0x6a89e8` | high | 0.95 | votes 10, delta +16812 |
| 34 | `CB_STAR` | 540 | `0x406a8ac4` | `0x406acc70` | `0x6a8ac4` | high | 1.0 | votes 9, delta +16812 |
| 35 | `CB_MODE` | 541 | `0x406a90bc` | `0x406ad268` | `0x6a90bc` | high | 1.0 | votes 22, delta +16812 |
| 36 | `EVENT_SET` | 543 | `0x406a6d94` | `0x406aaf50` | `0x6a6d94` | medium | 0.944 | votes 8, delta +16828 |
| 37 | `EXPAND` | 614 | `0x4086f8fc` | `0x4086f8fc` | `0x86f8fc` | high | None | zero-region keep (unchanged) |
| 38 | `DCF_ITEM` | 615 | `0x408700d0` | `0x408700d0` | `0x8700d0` | high | None | zero-region keep (unchanged) |
| 39 | `JPEG_EST` | 616 | `0x40ea5b8c` | `0x40ea902c` | `0xea5b8c` | high | 1.0 | votes 42, delta +13472 |

## 2. Unresolved (11) - Z8 address kept in the source

| # | macro | line | Z8 addr | reason | nearest anchor (NOT applied) |
| --- | --- | --- | --- | --- | --- |
| 1 | `OPEN` | 22 | `0x402daa4c` | no entry in z9_pointer_map.json | anchor `CLOSE` (`0x402daaac`, delta -0x4e2c) would give `0x402d5c20`, NOT applied |
| 2 | `CREATE` | 23 | `0x402dad04` | no entry in z9_pointer_map.json | anchor `CLOSE` (`0x402daaac`, delta -0x4e2c) would give `0x402d5ed8`, NOT applied |
| 3 | `READ` | 25 | `0x402dab4c` | no entry in z9_pointer_map.json | anchor `CLOSE` (`0x402daaac`, delta -0x4e2c) would give `0x402d5d20`, NOT applied |
| 4 | `WRITE` | 26 | `0x402dabb8` | no entry in z9_pointer_map.json | anchor `CLOSE` (`0x402daaac`, delta -0x4e2c) would give `0x402d5d8c`, NOT applied |
| 5 | `RENAME` | 28 | `0x402dad58` | no entry in z9_pointer_map.json | anchor `CLOSE` (`0x402daaac`, delta -0x4e2c) would give `0x402d5f2c`, NOT applied |
| 6 | `ALLOC` | 29 | `0x40d2c408` | no entry in z9_pointer_map.json | anchor `FREE` (`0x40d2c448`, delta +0x40fc) would give `0x40d30504`, NOT applied |
| 7 | `DCF_PUT` | 35 | `0x4085aa7c` | no entry in z9_pointer_map.json | neighbour `DCF_GET` (`0x4085a8e0`) is an identity keep: likely also unchanged, NOT applied |
| 8 | `UNLOCK` | 39 | `0x408758b4` | no entry in z9_pointer_map.json | neighbour `LOCK` (`0x40875834`) is an identity keep: likely also unchanged, NOT applied |
| 9 | `CH_UNLOCK` | 54 | `0x40eb88a4` | no entry in z9_pointer_map.json | anchor `CH_LOCK` (`0x40eb8854`, delta +0x464c) would give `0x40ebcef0`, NOT applied |
| 10 | `IS_JPEG_FORMAT` | 56 | `0x4105903c` | no entry in z9_pointer_map.json | none within +-0x4000 |
| 11 | `PROP_GET` | 542 | `0x406a6e24` | no entry in z9_pointer_map.json | anchor `EVENT_SET` (`0x406a6d94`, delta +0x41bc) would give `0x406aafe0`, NOT applied |

The anchors are printed only as a hint for the manual follow-up. **They were not applied**:
a delta that is consistent inside one cluster (the file-I/O cluster `0x402daa4c..0x402db1ac` is
uniformly -0x4e2c for the two entries that do exist) is still not proof for the missing ones.

## 3. Low / medium confidence substitutions

| macro | Z8 | Z9 | conf | sim | votes |
| --- | --- | --- | --- | --- | --- |
| `SUBMIT` | `0x40f93098` | `0x40f98ba0` | low | 0.833 | 6 |
| `FREE` | `0x40d2c448` | `0x40d30544` | low | 0.841 | 14 |
| `CLEAN` | `0x40d2b8b8` | `0x40d2f9b4` | low | 0.833 | 9 |
| `CLOSE` | `0x402daaac` | `0x402d5c80` | medium | 0.935 | 10 |
| `ORIG_WRITE` | `0x406cc134` | `0x406d0c48` | medium | 0.955 | 5 |
| `DESC_INIT` | `0x41060780` | `0x410656fc` | medium | 0.944 | 19 |
| `CH_LOCK` | `0x40eb8854` | `0x40ebcea0` | medium | 0.905 | 19 |
| `GUI_GET` | `0x403ec398` | `0x403e73e0` | medium | 0.934 | 4 |
| `CB_QCODE` | `0x406a890c` | `0x406acab8` | medium | 1.0 | 4 |
| `EVENT_SET` | `0x406a6d94` | `0x406aaf50` | medium | 0.944 | 8 |

`SUBMIT`, `FREE` and `CLEAN` are the three low-confidence ones. `SUBMIT` is the hottest call
in the payload (every submit path), so it deserves a manual disassembly check before an image is built
from this source.

## 4. RAM globals (0xa0........) - cannot be validated statically

These are **absolute runtime RAM addresses of the Z8**. Nothing statically proves that the Z9 5.31
firmware keeps the same layout: the addresses depend on the runtime allocator, the loaded module
list and the boot ordering. They keep their Z8 values in `firmware_z9.c` and must be re-derived
at runtime (property service ids via `DCF_ITEM`/`PROP_GET`, or a live trace on 5.31).

| # | macro | Z8 RAM | line | access in the payload | comment in the source |
| --- | --- | --- | --- | --- | --- |
| 1 | `G_PREVIEW_Q` | `0xa029e9fd0` | 45 | read only (LOAD32 at +0 and +4) | /* the (quality index, table half) pair the stock NEF preview encode puts at rc+0x14/+0x18 */ |
| 2 | `G_MODE` | `0xa03bc6bc8` | 58 | read only | /* HSFC release mode: 6 = C15, 3 = C30 */ |
| 3 | `G_LIMIT` | `0xa03bc6bac` | 59 | read only | /* pre-capture count of the menu setting */ |
| 4 | `G_DRAINED` | `0xa03bc5638` | 60 | read only | /* history frames drained at this full press (stale when the history is empty) */ |
| 5 | `G_WRITER_JOB` | `0xa03b891b8` | 61 | read only | /* job of the primary writer 0x40ea340c */ |
| 6 | `G_CREATE_LOCK` | `0xa048229f0` | 62 | read only (passed as a lock id to LOCK/UNLOCK) | /* creation lock of 0x40866260 */ |
| 7 | `G_DB` | `0xa04822af8` | 63 | read only | /* per-card DCF database pointers: slot 0, then slot 1 at +8 */ |
| 8 | `G_ROLE` | `0xa04841bc4` | 64 | read only | /* HN7: secondary slot role (DS 0x06000689): 0 overflow, 1 backup, 2 RAW primary - JPEG secondary */ |
| 9 | `G_PRIMARY` | `0xa04841bc8` | 65 | read only | /* HN7: primary slot (DS 0x02000688 != 0): 0 = A: CFexpress, 1 = B: SD */ |
| 10 | `G_QTYPE` | `0xa03d482c8` | 66 | read only | /* DS 0x06000604 Image quality file type: 0 RAW + JPEG, 1 RAW, 3 JPEG (group 6 RAM 0xa03d482b4 + 0x14) */ |
| 11 | `G_QGRADE` | `0xa03d482cc` | 67 | read only | /* DS 0x06000605 JPEG grade: 0 fine, 1 normal, 2 basic (+0x18; a RAW setting leaves it) */ |
| 12 | `G_QSTAR` | `0xa03d482d0` | 68 | read only | /* DS 0x06000606 star: 1 optimal quality, 0 size priority (+0x1c) */ |
| 13 | `G_RAWREC` | `0xa03d482d8` | 69 | read only | /* DS 0x06000608 RAW recording: 1 lossless compressed, 3 HE*, 4 HE (+0x24) */ |
| 14 | `G_RELMODE` | `0xa03d7c7a4` | 70 | read only | /* DS 0x00002126 release mode as the GUI reads it: 3 C30, 4 C120, 5 C60, 6 C15 */ |
| 15 | `G_REQ` | `0xa03b703b8` | 71 | base read only; **+0xb8 written** (STORE32) and read | /* Tenc request: +0xb8 budget selector (2 HE, 4 HE*), +0x88 budget bytes */ |
| 16 | `G_PHOTO` | `0xa03d74254` | 72 | read only | /* DS 0x00002200: 1 photo */ |
| 17 | `G_218C` | `0xa03d7c94c` | 73 | read only | /* DS 0x0000218c: 0 in the stock HSFC test */ |
| 18 | `G_JPEG_STATS` | `0xa03b88c18` | 74 | read only | /* per-engine statistics, 0x240 each; the preview job's template is entry +0x20 */ |
| 19 | `G_JPEG_FLAGS` | `0xa03b85920` | 75 | read only | /* bit 3: single engine */ |
| 20 | `REC_TABLE` | `0xa0295c558` | 527 | read only (through REC(i)) | /* record table, 0x41d records of 0x68 bytes (0x406b21d8 returns it) */ |
| 21 | `G_QCOUNT` | `0xa03e04bd0` | 544 | **read and written** (STORE32) | /* records queued for the next pass (the stock code appends while count <= 0x7e) */ |
| 22 | `G_QLIST` | `0xa03e04bd4` | 545 | **written** (STORE32 at +4*n), never read | /* their indexes */ |
| 23 | `G_QFULL` | `0xa03e04bcc` | 546 | **written** (STORE8), never read | /* 1: the list overflowed, the next pass takes every record */ |
| 24 | `G_SVC_EVENT` | `0xa03e04610` | 547 | read only by the payload (handed to EVENT_SET) | /* the service's event object; bit 2: a pass over the list */ |
| 25 | `G_PLAN` | `0xa048419f0` | 617 | read only | /* DCF file plan: count, then 0x28-byte items {files @+0, {type, word, bytes u64} @+8, @+0x18} */ |
| 26 | `G_RKIND` | `0xa03bc6b4c` | 629 | read only | /* plan kind, block +0: 0 ordinary, 2 when 0x218c = 1, 3 photo C30..C15 */ |
| 27 | `G_RAREA` | `0xa03bc6ab8` | 630 | read only | /* image area (property 0x2124), block +4: 0 = FX */ |
| 28 | `G_RTHUMB` | `0xa03bc6ad8` | 631 | read only | /* row of the two thumbnail tables (0x40f2f96c), block +8 */ |
| 29 | `G_RGRADE` | `0xa03bc6adc` | 632 | read only | /* effective JPEG grade (0x2834 / 0x2119), block +0x10: the HSFC item's in C15/C30 */ |
| 30 | `G_RSIZE` | `0xa03bc6ae4` | 633 | read only | /* effective image size (0x2833), block +0x14: 0 = L */ |
| 31 | `G_RSTAR` | `0xa03bc6aec` | 634 | read only | /* effective star (0x2835 / 0x211c), block +0x1c */ |

Written RAM (4): `G_REQ` (+0xb8 only), `G_QCOUNT`, `G_QLIST`, `G_QFULL`.
Everything else is read-only or handed to stock code as an opaque pointer/id. The source itself
says "Original globals, only read." above `G_MODE`..`G_JPEG_FLAGS`.

The four written ones are the highest-risk items of this whole retarget: a write to a stale Z8
address on the Z9 corrupts whatever now lives there (`G_QLIST+4*n` can walk far past the
base). They must be re-derived from the Z9 property/queue layout before any image is built, even
though `firmware_z9.c` compiles with them unchanged.

## 5. `AUX_MAGIC` is not an address

`#define AUX_MAGIC 0x41344e48u /* "HN4A" */` is a 4-byte tag, little-endian
`48 4e 34 41` = `H N 4 A`. It happens to fall in the `0x4xxxxxxx` range and even has a
matching zero-region entry in the map, but treating it as a pointer would be wrong. It is
left unchanged.

## 6. Addresses mentioned only in comments (not changed)

These document the original disassembly. They are neither `#define`d nor executed, so they
were left verbatim. A few of them also happen to be a macro target already covered above; the
whole set is listed for completeness of the Z8 -> Z9 audit (a future hook that duplicates one of
these call sites would need the Z9 value).

Code: `0x403acccc`, `0x403acce4`, `0x403acce8`, `0x403ec398`, `0x405dadd4`, `0x406a890c`, `0x406a89e8`, `0x406ba124`, `0x406cc134`, `0x406e9b30`, `0x406ea044`, `0x408648a8`, `0x4086e900`, `0x4086ebc0`, `0x4086f8fc`, `0x408700d0`, `0x408703b4`, `0x40d52784`, `0x40e8978c`, `0x40e89ac0`, `0x40e8db3c`, `0x40e8dc28`, `0x40e92ab0`, `0x40e99664`, `0x40e997c8`, `0x40ea12c0`, `0x40ea21fc`, `0x40ea5b8c`, `0x40ea9048`, `0x40ea9f3c`, `0x40eaea0c`, `0x40eaecb4`, `0x40eaeed8`, `0x40eaeefc`, `0x40eaf398`, `0x40eaf46c`, `0x40eaf570`, `0x40eaf574`, `0x40eaf618`, `0x40eb7318`, `0x40ec4640`, `0x40f24e08`, `0x40f93098`, `0x40f96c40`, `0x40f96c90`, `0x40f974e4`, `0x40f97724`, `0x40f97b60`, `0x40f98c4c`, `0x40f9a0b4`, `0x41014b2c`, `0x41047478`, `0x4104886c`, `0x41048d78`, `0x4104dea4`, `0x4104df5c`, `0x4104df60`, `0x440bf8a8`, `0x440bf8c8`, `0x441871d8`

RAM: `0xa029d1378`, `0xa02a2460c`, `0xa02a24c0c`, `0xa02a24c48`, `0xa03bc69c8`, `0xa03bc6ba0`, `0xa03bc6bcc`, `0xa03e04668`, `0xa048419f0`

## 7. Caveats

* The map holds only 40 entries; 11 of the 50 code pointers simply have no entry.
* Nine mapped entries are `kind: zero-region, keep: true` with `z9_ptr == z8_ptr` and no
  similarity score (the DCF cluster `0x4085xxxx`/`0x4086xxxx` plus `XLATE`). They are identity
  mappings: "resolved", but not independently verified by disassembly similarity.
* `nikon-fw/port/z9_precapture_map_final.json` was checked too: it maps *hook sites*
  (0x24cce8, 0x704938, 0xe0fe90, ...), none of which coincides with a macro target used here, so it
  contributed no substitutions.
* Nothing outside `nikon-fw/port/agents/` was modified; no `.bin` file was touched.

# Retarget v2 -- Z9 pre-capture source rewritten for module base 0x40160000

Inputs: `nikon-fw/nfp/NikonFirmwarePatch-main/z8precapture/firmware.c` (upstream, unmodified),
`nikon-fw/port/z9_ptr_map_rebase.json` (40 entries, Z8 VA -> Z9 VA),
`nikon-fw/port/z9_ram_map.json` (31 RAM globals by name).

Output: **`nikon-fw/port/agents/firmware_z9_v2.c`** -- 1536 upstream lines + 118-line provenance header.

## Summary

| item | count |
| --- | --- |
| code pointers in `#define` lines | 50 |
| ... substituted to Z9 | **39** |
| ... unresolved (Z8 kept) | **11** |
| RAM globals (0xa0...) | 31 |
| ... substituted to Z9 | **23** |
| ... unresolved (Z8 kept) | **8** |
| tag word (AUX_MAGIC "HN4A") | 1, untouched |
| **lines changed** | **81** (62 with a new value, 19 marker only) |
| lines byte-identical to upstream | 1455 |

Compile: **PASS** -- zig 0.13 (`-target aarch64-freestanding -O2 -Wall -Wextra -Werror`,
fp-armv8/neon disabled), object `build/precapture_v2.o` = 446,032 bytes, exit 0, no diagnostics.

## 1. Code pointer substitutions (39)

| line | macro | Z8 VA | Z9 VA | delta | sim | votes |
| --- | --- | --- | --- | --- | --- | --- |
| 19 | `SUBMIT` | `0x40f93098` | `0x40f96a20` | +14728 | 0.89 | 22 |
| 20 | `FREE_E` | `0x4104df5c` | `0x4105387c` | +22816 | 0.964 | 27 |
| 21 | `XLATE` | `0x41186718` | `0x4118b664` | +20300 | 0.963 | 48 |
| 24 | `CLOSE` | `0x402daaac` | `0x402d9f14` | -2968 | 1 | 51 |
| 27 | `EXISTS` | `0x402db1ac` | `0x402da614` | -2968 | 0.971 | 32 |
| 30 | `FREE` | `0x40d2c448` | `0x40d30498` | +16464 | 0.969 | 29 |
| 31 | `CLEAN` | `0x40d2b8b8` | `0x40d2f908` | +16464 | 1 | 18 |
| 32 | `CLOCK` | `0x40c7c778` | `0x40c7d438` | +3264 | 0.94 | 35 |
| 33 | `DCF_GET` | `0x4085a8e0` | `0x4085d7a0` | +11968 | 0.989 | 48 |
| 34 | `DCF_NAME` | `0x4085bfe0` | `0x4085eea0` | +11968 | 1 | 33 |
| 37 | `ORIG_WRITE` | `0x406cc134` | `0x406c8d9c` | -13208 | 1 | 12 |
| 38 | `LOCK` | `0x40875834` | `0x408786c4` | +11920 | 0.988 | 19 |
| 40 | `DB_ADD` | `0x408602cc` | `0x4086318c` | +11968 | 0.989 | 26 |
| 41 | `DB_REMAIN` | `0x408648a8` | `0x40867768` | +11968 | 0.92 | 26 |
| 42 | `DB_CANCEL` | `0x4085ac54` | `0x4085db14` | +11968 | 0.975 | 49 |
| 44 | `RC_PARAMS` | `0x40eaecb4` | `0x40eb2d9c` | +16616 | 0.97 | 53 |
| 47 | `Y_ALLOC` | `0x41048d78` | `0x4104e670` | +22776 | 0.989 | 44 |
| 48 | `Y_SIZE` | `0x4104886c` | `0x4104e164` | +22776 | 1 | 67 |
| 49 | `CAPACITY` | `0x410457cc` | `0x4104b0c4` | +22776 | 0.911 | 20 |
| 50 | `DESC_INIT` | `0x41060780` | `0x41066084` | +22788 | 0.958 | 21 |
| 51 | `MAIN_ENCODE` | `0x40eaea0c` | `0x40eb2af4` | +16616 | 0.989 | 45 |
| 52 | `JOB_WORD` | `0x40eaec6c` | `0x40eb2d54` | +16616 | 1 | 55 |
| 53 | `CH_LOCK` | `0x40eb8854` | `0x402701e4` | -12879472 | 0.885 | 7 |
| 55 | `ENGINE` | `0x40e82090` | `0x40e8617c` | +16620 | 0.962 | 36 |
| 404 | `TENC_CONFIG` | `0x40e8db3c` | `0x40e91c38` | +16636 | 0.92 | 25 |
| 405 | `POOL_ALLOC` | `0x41047478` | `0x4104cd70` | +22776 | 0.935 | 19 |
| 406 | `E_SIZE` | `0x4104df60` | `0x41053880` | +22816 | 0.943 | 27 |
| 469 | `READY_MARGIN` | `0x40ea21fc` | `0x40ea62dc` | +16608 | 1 | 31 |
| 479 | `DOP_GET` | `0x40d52784` | `0x40d57398` | +19476 | 0.714 | 19 |
| 490 | `GUI_GET` | `0x403ec398` | `0x403e74a8` | -20208 | 0.911 | 3 |
| 502 | `CAP_UPDATE` | `0x41014b2c` | `0x41018828` | +15612 | 0.875 | 48 |
| 538 | `CB_QCODE` | `0x406a890c` | `0x406a5afc` | -11792 | 0.864 | 23 |
| 539 | `CB_OCODE` | `0x406a89e8` | `0x406a5bd8` | -11792 | 0.955 | 39 |
| 540 | `CB_STAR` | `0x406a8ac4` | `0x406a5cb4` | -11792 | 1 | 42 |
| 541 | `CB_MODE` | `0x406a90bc` | `0x406a62c8` | -11764 | 0.935 | 11 |
| 543 | `EVENT_SET` | `0x406a6d94` | `0x406a3ec4` | -11984 | 0.875 | 31 |
| 614 | `EXPAND` | `0x4086f8fc` | `0x4087278c` | +11920 | 0.889 | 61 |
| 615 | `DCF_ITEM` | `0x408700d0` | `0x40872f60` | +11920 | 0.857 | 40 |
| 616 | `JPEG_EST` | `0x40ea5b8c` | `0x40ea9c6c` | +16608 | 1 | 34 |

## 2. Unresolved code pointers (11) -- Z8 value kept

These have **no entry at all** in `z9_ptr_map_rebase.json` (the map has 40 keys for 50 pointers):

| line | macro | Z8 VA | what to do |
| --- | --- | --- | --- |
| 22 | `OPEN` | `0x402daa4c` | needs its own match against the Z9 image |
| 23 | `CREATE` | `0x402dad04` | needs its own match against the Z9 image |
| 25 | `READ` | `0x402dab4c` | needs its own match against the Z9 image |
| 26 | `WRITE` | `0x402dabb8` | needs its own match against the Z9 image |
| 28 | `RENAME` | `0x402dad58` | needs its own match against the Z9 image |
| 29 | `ALLOC` | `0x40d2c408` | needs its own match against the Z9 image |
| 35 | `DCF_PUT` | `0x4085aa7c` | needs its own match against the Z9 image |
| 39 | `UNLOCK` | `0x408758b4` | needs its own match against the Z9 image |
| 54 | `CH_UNLOCK` | `0x40eb88a4` | needs its own match against the Z9 image |
| 56 | `IS_JPEG_FORMAT` | `0x4105903c` | needs its own match against the Z9 image |
| 542 | `PROP_GET` | `0x406a6e24` | needs its own match against the Z9 image |

Note: `OPEN`/`CREATE`/`READ`/`WRITE`/`RENAME` are one cluster
(0x402DAA4C..0x402DB1AC) and `CLOSE`/`EXISTS` from the same cluster moved by -2968
(0x402D9F14 / 0x402DA614), so the five missing ones almost certainly sit nearby -- but they were
not extrapolated here.

## 3. RAM globals substituted (23)

| line | global | Z8 | Z9 | delta | confidence | votes |
| --- | --- | --- | --- | --- | --- | --- |
| 45 | `G_PREVIEW_Q` | `0xa029e9fd0` | `0xa02a03900` | 104752 | high | 17 |
| 58 | `G_MODE` | `0xa03bc6bc8` | `0xa03d9d218` | 1926736 | high | 3 |
| 59 | `G_LIMIT` | `0xa03bc6bac` | `0xa03d9d204` | 1926744 | single-corroborated | 1 |
| 60 | `G_DRAINED` | `0xa03bc5638` | `0xa03d9bc90` | 1926744 | single-corroborated | 1 |
| 61 | `G_WRITER_JOB` | `0xa03b891b8` | `0xa03d63b58` | 1943968 | single | 2 |
| 62 | `G_CREATE_LOCK` | `0xa048229f0` | `0xa04ad1f30` | 2815296 | high | 44 |
| 63 | `G_DB` | `0xa04822af8` | `0xa04ad2038` | 2815296 | high | 62 |
| 64 | `G_ROLE` | `0xa04841bc4` | `0xa04af1104` | 2815296 | high | 8 |
| 65 | `G_PRIMARY` | `0xa04841bc8` | `0xa04af1108` | 2815296 | high | 7 |
| 66 | `G_QTYPE` | `0xa03d482c8` | `0xa04a81248` | 13864832 | derived | 0 |
| 67 | `G_QGRADE` | `0xa03d482cc` | `0xa04a8124c` | 13864832 | derived | 0 |
| 68 | `G_QSTAR` | `0xa03d482d0` | `0xa04a81250` | 13864832 | derived | 0 |
| 70 | `G_RELMODE` | `0xa03d7c7a4` | `0xa03f52474` | 1924304 | community-build | 0 |
| 71 | `G_REQ` | `0xa03b703b8` | `0xa03d4ad58` | 1943968 | high | 3 |
| 72 | `G_PHOTO` | `0xa03d74254` | `0xa03f4a838` | 1926628 | community-build | 0 |
| 74 | `G_JPEG_STATS` | `0xa03b88c18` | `0xa03d635b8` | 1943968 | high | 4 |
| 75 | `G_JPEG_FLAGS` | `0xa03b85920` | `0xa03d602c0` | 1943968 | high | 5 |
| 527 | `REC_TABLE` | `0xa0295c558` | `0xa029646a0` | 33096 | single | 2 |
| 544 | `G_QCOUNT` | `0xa03e04bd0` | `0xa03ff6fd8` | 2040840 | high | 11 |
| 545 | `G_QLIST` | `0xa03e04bd4` | `0xa03ff6fdc` | 2040840 | high | 6 |
| 546 | `G_QFULL` | `0xa03e04bcc` | `0xa03ff6fd4` | 2040840 | high | 11 |
| 547 | `G_SVC_EVENT` | `0xa03e04610` | `0xa03ff6a30` | 2040864 | high | 17 |
| 617 | `G_PLAN` | `0xa048419f0` | `0xa04af0000` | 2811408 | single | 1 |

Confidence as given by the map: 10 of the 23 are NOT 'high' (single / single-corroborated / derived / community-build) and are
marked inline in the source.

## 4. RAM globals still unresolved (8) -- Z8 value kept

| line | global | Z8 | status |
| --- | --- | --- | --- |
| 69 | `G_RAWREC` | `0xa03d482d8` | no map value; the Q* block it belongs to (Z8 +0x10 from G_QTYPE) suggests 0xA04A81258 -- not applied |
| 73 | `G_218C` | `0xa03d7c94c` | no map value; G_RELMODE+0x1A8 (the payload reads it that way) suggests 0xA03F5261C -- not applied |
| 629 | `G_RKIND` | `0xa03bc6b4c` | no Z9 value in the map |
| 630 | `G_RAREA` | `0xa03bc6ab8` | base of the R* block, unknown -> the five R* fields below cannot be derived either |
| 631 | `G_RTHUMB` | `0xa03bc6ad8` | no Z9 value in the map |
| 632 | `G_RGRADE` | `0xa03bc6adc` | no Z9 value in the map |
| 633 | `G_RSIZE` | `0xa03bc6ae4` | no Z9 value in the map |
| 634 | `G_RSTAR` | `0xa03bc6aec` | no Z9 value in the map |

This is more than the single remaining item expected: the supplied `z9_ram_map.json` has
`z9: null` for eight globals, not one. Seven of them are the R* settings block (G_RKIND/G_RAREA/
G_RTHUMB/G_RGRADE/G_RSIZE/G_RSTAR) plus G_218C and G_RAWREC. Working down from G_RAREA would give
+0x20/+0x24/+0x2C/+0x34/+0x94 for RTHUMB/RGRADE/RSIZE/RSTAR/RKIND exactly as in Z8 -- but the
handover already showed field offsets are not stable between versions, so nothing was derived.

## 4b. Which unresolved globals actually matter

Payload functions that reference each still-unresolved global (static scan of the source):

| global | referenced from | reachability note |
| --- | --- | --- |
| `G_RAWREC` | menu_word(), hs_settings(), nef_estimate() | **live** -- hs_settings() gates the HE* class in the T/E/S hooks |
| `G_218C` | follows_menu(), hn_display() | live only through the display predicates |
| `G_RKIND` | jpeg_bytes() | the JPEG byte estimate only |
| `G_RAREA` | jpeg_bytes() | the FX/DX gate; the hook that called it was already withdrawn |
| `G_RTHUMB` | jpeg_bytes() | estimate only |
| `G_RGRADE` | jpeg_bytes() | estimate only |
| `G_RSIZE` | jpeg_bytes() | estimate only |
| `G_RSTAR` | jpeg_bytes() | estimate only |

So of the eight, `G_RAWREC` is the one on the critical path (HE* budget selection); the six R*
globals plus `G_218C` only affect the JPEG size estimate and the display predicates. If the
parent's expectation was "only G_RAREA left", that holds for the R* block *as a group* (they all
hang off G_RAREA), but the supplied `z9_ram_map.json` marks all eight as `z9: null`, so all eight
are kept at their Z8 values here.

## 5. Suspect mappings (applied, but flagged)

* **`CH_LOCK` 0x40EB8854 -> 0x402701E4** -- delta -12,879,472 while the entire JPEG
  cluster (`RC_PARAMS`, `MAIN_ENCODE`, `JOB_WORD`, `ENGINE`, `TENC_CONFIG`) moves by about
  +0x40E8. Its partner `CH_UNLOCK` 0x40EB88A4 is unresolved. This looks like a bad match
  (sim 0.885, 7 votes) and should not be trusted until disassembled.
* **`G_PLAN` 0xA048419F0 -> 0xA04AF0000** -- single vote and page aligned, which the
  handover itself calls a likely pseudo-value (its other candidate is 0xA04AF0F30).
* `DOP_GET` 0x40D52784 -> 0x40D57398 has the lowest similarity in the set (sim 0.714, 19 votes);
  compute is plausible (same region) but it is the weakest match after the two above.

## 6. Every line that changed (81)

| # | line | macro | kind | old | new |
| --- | --- | --- | --- | --- | --- |
| 1 | 19 | `SUBMIT` | code | `0x40f93098` | `0x40f96a20` |
| 2 | 20 | `FREE_E` | code | `0x4104df5c` | `0x4105387c` |
| 3 | 21 | `XLATE` | code | `0x41186718` | `0x4118b664` |
| 4 | 22 | `OPEN` | unresolved code | `0x402daa4c` | (kept) |
| 5 | 23 | `CREATE` | unresolved code | `0x402dad04` | (kept) |
| 6 | 24 | `CLOSE` | code | `0x402daaac` | `0x402d9f14` |
| 7 | 25 | `READ` | unresolved code | `0x402dab4c` | (kept) |
| 8 | 26 | `WRITE` | unresolved code | `0x402dabb8` | (kept) |
| 9 | 27 | `EXISTS` | code | `0x402db1ac` | `0x402da614` |
| 10 | 28 | `RENAME` | unresolved code | `0x402dad58` | (kept) |
| 11 | 29 | `ALLOC` | unresolved code | `0x40d2c408` | (kept) |
| 12 | 30 | `FREE` | code | `0x40d2c448` | `0x40d30498` |
| 13 | 31 | `CLEAN` | code | `0x40d2b8b8` | `0x40d2f908` |
| 14 | 32 | `CLOCK` | code | `0x40c7c778` | `0x40c7d438` |
| 15 | 33 | `DCF_GET` | code | `0x4085a8e0` | `0x4085d7a0` |
| 16 | 34 | `DCF_NAME` | code | `0x4085bfe0` | `0x4085eea0` |
| 17 | 35 | `DCF_PUT` | unresolved code | `0x4085aa7c` | (kept) |
| 18 | 37 | `ORIG_WRITE` | code | `0x406cc134` | `0x406c8d9c` |
| 19 | 38 | `LOCK` | code | `0x40875834` | `0x408786c4` |
| 20 | 39 | `UNLOCK` | unresolved code | `0x408758b4` | (kept) |
| 21 | 40 | `DB_ADD` | code | `0x408602cc` | `0x4086318c` |
| 22 | 41 | `DB_REMAIN` | code | `0x408648a8` | `0x40867768` |
| 23 | 42 | `DB_CANCEL` | code | `0x4085ac54` | `0x4085db14` |
| 24 | 44 | `RC_PARAMS` | code | `0x40eaecb4` | `0x40eb2d9c` |
| 25 | 45 | `G_PREVIEW_Q` | ram | `0xa029e9fd0` | `0xa02a03900` |
| 26 | 47 | `Y_ALLOC` | code | `0x41048d78` | `0x4104e670` |
| 27 | 48 | `Y_SIZE` | code | `0x4104886c` | `0x4104e164` |
| 28 | 49 | `CAPACITY` | code | `0x410457cc` | `0x4104b0c4` |
| 29 | 50 | `DESC_INIT` | code | `0x41060780` | `0x41066084` |
| 30 | 51 | `MAIN_ENCODE` | code | `0x40eaea0c` | `0x40eb2af4` |
| 31 | 52 | `JOB_WORD` | code | `0x40eaec6c` | `0x40eb2d54` |
| 32 | 53 | `CH_LOCK` | code | `0x40eb8854` | `0x402701e4` |
| 33 | 54 | `CH_UNLOCK` | unresolved code | `0x40eb88a4` | (kept) |
| 34 | 55 | `ENGINE` | code | `0x40e82090` | `0x40e8617c` |
| 35 | 56 | `IS_JPEG_FORMAT` | unresolved code | `0x4105903c` | (kept) |
| 36 | 58 | `G_MODE` | ram | `0xa03bc6bc8` | `0xa03d9d218` |
| 37 | 59 | `G_LIMIT` | ram | `0xa03bc6bac` | `0xa03d9d204` |
| 38 | 60 | `G_DRAINED` | ram | `0xa03bc5638` | `0xa03d9bc90` |
| 39 | 61 | `G_WRITER_JOB` | ram | `0xa03b891b8` | `0xa03d63b58` |
| 40 | 62 | `G_CREATE_LOCK` | ram | `0xa048229f0` | `0xa04ad1f30` |
| 41 | 63 | `G_DB` | ram | `0xa04822af8` | `0xa04ad2038` |
| 42 | 64 | `G_ROLE` | ram | `0xa04841bc4` | `0xa04af1104` |
| 43 | 65 | `G_PRIMARY` | ram | `0xa04841bc8` | `0xa04af1108` |
| 44 | 66 | `G_QTYPE` | ram | `0xa03d482c8` | `0xa04a81248` |
| 45 | 67 | `G_QGRADE` | ram | `0xa03d482cc` | `0xa04a8124c` |
| 46 | 68 | `G_QSTAR` | ram | `0xa03d482d0` | `0xa04a81250` |
| 47 | 69 | `G_RAWREC` | unresolved ram | `0xa03d482d8` | (kept) |
| 48 | 70 | `G_RELMODE` | ram | `0xa03d7c7a4` | `0xa03f52474` |
| 49 | 71 | `G_REQ` | ram | `0xa03b703b8` | `0xa03d4ad58` |
| 50 | 72 | `G_PHOTO` | ram | `0xa03d74254` | `0xa03f4a838` |
| 51 | 73 | `G_218C` | unresolved ram | `0xa03d7c94c` | (kept) |
| 52 | 74 | `G_JPEG_STATS` | ram | `0xa03b88c18` | `0xa03d635b8` |
| 53 | 75 | `G_JPEG_FLAGS` | ram | `0xa03b85920` | `0xa03d602c0` |
| 54 | 404 | `TENC_CONFIG` | code | `0x40e8db3c` | `0x40e91c38` |
| 55 | 405 | `POOL_ALLOC` | code | `0x41047478` | `0x4104cd70` |
| 56 | 406 | `E_SIZE` | code | `0x4104df60` | `0x41053880` |
| 57 | 469 | `READY_MARGIN` | code | `0x40ea21fc` | `0x40ea62dc` |
| 58 | 479 | `DOP_GET` | code | `0x40d52784` | `0x40d57398` |
| 59 | 490 | `GUI_GET` | code | `0x403ec398` | `0x403e74a8` |
| 60 | 502 | `CAP_UPDATE` | code | `0x41014b2c` | `0x41018828` |
| 61 | 527 | `REC_TABLE` | ram | `0xa0295c558` | `0xa029646a0` |
| 62 | 538 | `CB_QCODE` | code | `0x406a890c` | `0x406a5afc` |
| 63 | 539 | `CB_OCODE` | code | `0x406a89e8` | `0x406a5bd8` |
| 64 | 540 | `CB_STAR` | code | `0x406a8ac4` | `0x406a5cb4` |
| 65 | 541 | `CB_MODE` | code | `0x406a90bc` | `0x406a62c8` |
| 66 | 542 | `PROP_GET` | unresolved code | `0x406a6e24` | (kept) |
| 67 | 543 | `EVENT_SET` | code | `0x406a6d94` | `0x406a3ec4` |
| 68 | 544 | `G_QCOUNT` | ram | `0xa03e04bd0` | `0xa03ff6fd8` |
| 69 | 545 | `G_QLIST` | ram | `0xa03e04bd4` | `0xa03ff6fdc` |
| 70 | 546 | `G_QFULL` | ram | `0xa03e04bcc` | `0xa03ff6fd4` |
| 71 | 547 | `G_SVC_EVENT` | ram | `0xa03e04610` | `0xa03ff6a30` |
| 72 | 614 | `EXPAND` | code | `0x4086f8fc` | `0x4087278c` |
| 73 | 615 | `DCF_ITEM` | code | `0x408700d0` | `0x40872f60` |
| 74 | 616 | `JPEG_EST` | code | `0x40ea5b8c` | `0x40ea9c6c` |
| 75 | 617 | `G_PLAN` | ram | `0xa048419f0` | `0xa04af0000` |
| 76 | 629 | `G_RKIND` | unresolved ram | `0xa03bc6b4c` | (kept) |
| 77 | 630 | `G_RAREA` | unresolved ram | `0xa03bc6ab8` | (kept) |
| 78 | 631 | `G_RTHUMB` | unresolved ram | `0xa03bc6ad8` | (kept) |
| 79 | 632 | `G_RGRADE` | unresolved ram | `0xa03bc6adc` | (kept) |
| 80 | 633 | `G_RSIZE` | unresolved ram | `0xa03bc6ae4` | (kept) |
| 81 | 634 | `G_RSTAR` | unresolved ram | `0xa03bc6aec` | (kept) |

## 7. Build

```
export ZIG_GLOBAL_CACHE_DIR=$PWD/tools-zig/cache-global
export ZIG_LOCAL_CACHE_DIR=$PWD/tools-zig/cache-local
tools-zig/zig-wheel/ziglang/zig.exe cc -target aarch64-freestanding \
  -Wno-invalid-command-line-argument -O2 -ffreestanding -fno-builtin \
  -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables \
  -mstrict-align -Wall -Wextra -Werror \
  -Xclang -target-feature -Xclang -fp-armv8 -Xclang -target-feature -Xclang -neon \
  -I nikon-fw/nfp/NikonFirmwarePatch-main/z8precapture \
  -c nikon-fw/port/agents/firmware_z9_v2.c -o nikon-fw/port/agents/build/precapture_v2.o
```

Result: exit 0 from a **cold cache** (empty ZIG_GLOBAL_CACHE_DIR/ZIG_LOCAL_CACHE_DIR),
no diagnostics at -Wall -Wextra -Werror.

| | |
| --- | --- |
| object | build/precapture_v2.o |
| bytes | 446,032 |
| sha256 | 72924154ab13928f8f40fb232a5657f7972736d890062136d2af42bbdd5b43c0 |
| ELF | 64-bit, e_machine=183 (EM_AARCH64), relocatable |
| .text | 32,412 bytes (unmodified Z8 source built the same way: 32,304 -- +108 bytes, i.e. ~27 instructions of address encoding) |

Control: recompiling the **unmodified** firmware.c with the same command gives 444,536 bytes
with .text 32,304; the only allocatable section that differs between the two builds is .text
(the rest is debug info, dropped at link time). So the retarget changed code size by 0.33 %.

Not linked yet: picking the payload cave for the 0x40160000 module is a separate decision.

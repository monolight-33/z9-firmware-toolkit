# 复现 FINAL35

```bash
python3 dev/tools/build_dev.py /path/Z_9_0532.bin --variant final35 --out /tmp/Z_9_0532.bin
```

- 输入：官方 Z9 C5.32，101,846,611 B，SHA-256 `2f13e75d38cd5b65da5b1f21a7828bc8a65ab17dc4c1b435b040ee62d2ed1d81`。
- 中间底座：base v3（`dev/patches/base_v3.patch.gz`），SHA-256 `34ada2fefc7d0e3f311d08ab4695168b24457eaddd1a7b211d0954056246edc2`。
- FINAL35 输出：`Z_9_0532.bin`，101,846,611 B，SHA-256 `d4db760c7bb625fadbe06952b614380f720d4049b3b57b96ce0309d9f1a275d3`。
- eg payload：81,823,629 B，SHA-256 `9cfbd759cccdb1fa5a0505790c04bf89e3afaca8c17f48032e96645700c3eeb4`；容器头 SHA-1 `413aea37da117c8eb8c62e99374e75832229a722`。
- gate 结果：PASS（fail 0, warn 1：字符串 id 3263–3265 预留区）；`verify_image.py` PASS（41 patches：25 branch + 16 immediate；3×Ver.05.32.00）。
- 14 个 feature：og_slots_labels、og_dyn_hdr、og_slots、og_slots_hdr7、og_slots_menu、h265_prores_vft34、log_tone、prores_core、prores_ui_row、flash_fix_b3、nraw41k32_safe、k41_32_delta、af_models、qdata_models。
- 真机限制：ProRes LT/Proxy 实测码率仍约 910 Mbps（编码核心仍 HQ）；Open Gate N-RAW 3:2 菜单行未产生 3:2 文件（NEV 仍 16:9 8268×4652）。

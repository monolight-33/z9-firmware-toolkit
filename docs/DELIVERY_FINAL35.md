# FINAL35 交付与真机验证记录（2026-12-23）

## 产物

- 输入：官方 Z9 C5.32 `Z_9_0532.bin`（101,846,611 B，SHA-256 `2f13e75d38cd5b65da5b1f21a7828bc8a65ab17dc4c1b435b040ee62d2ed1d81`）
- 输出：`Z_9_0532.bin`（101,846,611 B，SHA-256 `d4db760c7bb625fadbe06952b614380f720d4049b3b57b96ce0309d9f1a275d3`）
- eg payload SHA-256：`9cfbd759cccdb1fa5a0505790c04bf89e3afaca8c17f48032e96645700c3eeb4`
- 容器头 SHA-1：`413aea37da117c8eb8c62e99374e75832229a722`
- 补丁：`patches/final35.patch.gz`，8,963,165 B，SHA-256 `7c7804e57bfb16bec99b47b8abfd55ebe33728abf27b6a5999b729a60fc2df72`（752 runs / 8,963,428 差异字节）
- 14 个 feature（`dev/features/final35/`）：og_slots_labels、og_dyn_hdr、og_slots、og_slots_hdr7、og_slots_menu、h265_prores_vft34、log_tone、prores_core、prores_ui_row、flash_fix_b3、nraw41k32_safe、k41_32_delta、af_models、qdata_models

## 功能与真机测试结果

- VFT 页不卡（FINAL34 确认；FINAL35 沿用相同 VFT 结构并加入 ProRes LT/Proxy 行）。
- H.265 五档：10-bit 可录；8K30 10-bit 60% = 225.41 Mbps，20% = 77.70 Mbps（约 2.90×）。
- Log 三档：N-Log / S-Log3 / Log3G10；7 段 H.265 10-bit 4K120 样本验证黑位/灰阶/顶部与色域矩阵，多数误差≤10%。
- ProRes LT/Proxy：菜单行可选；退出后高亮保持；DSC_2062（LT，apcs）与 DSC_2063（Proxy，apco）均为 3840×2160 29.97p。
- **ProRes 三档码率实测**：LT 910.75 Mbps、Proxy 910.27 Mbps、HQ 909.67 Mbps ⇒ 编码核心仍是 HQ，LT/Proxy 仅为封装层 fourcc/名字。
- H.265 额外 8K30 10-bit 实测：DSC_2065/2066/2067 = 312.35 / 234.38 / 72.78 Mbps。
- **Open Gate 未生效**：DSC_2068.NEV 为 N-RAW 8268×4652 30p（16:9），帧头 3:2 标记 40208015 出现 0 次，16:9 标记 40202412 出现 3 次。菜单行可见但不能产生 3:2 文件。
- 五类 AF 模型 5/5 出框（FINAL27_AF 验证，模型未变）；C15/C30 RAW 预拍沿用 v3 底座。

## 未包含 / 限制

- ProRes LT/Proxy 真实低码率编码（Z9 原厂无 Z8 式编码器档位入口）；回放兼容性未充分验证。
- Open Gate N-RAW 3:2 实际录制、4.1K 3:2、N-RAW 回放。
- HN35 缓冲满续拍、HN48 Detection 60/s、Log 持久化。
- Log 元数据/NCDT/View Assist/回放标签；Log 仅当次开机有效。
- H.265 五档重开光标高亮；H.265 8-bit + Log 兼容性。

## 验证/测试命令摘要

- `python3 dev/tools/build_dev.py <官方 Z_9_0532.bin> --variant final35 --out /tmp/final35_dev.bin` → gate PASS（fail 0, warn 1，字符串 id 3263–3265 预留区），输出 SHA-256 匹配。
- Python CLI、PowerShell 核心、Windows Forms GUI 三条路径均生成同一 SHA-256。
- 未做：长时间录制/发热/连续工作稳定性、Open Gate 3:2 真机复测、ProRes 回放完整性。

## 历史失败摘要

- FINAL29：S_LABEL 动态标签破坏 x0 → VFT/Frame size 冻结。
- FINAL29–33：Log 持久化 text_w 占位地址未替换 → 空指针读，VFT 冻结；FINAL34 移除后 VFT 不卡。
- FINAL28–33：ProRes 自建子页 + 关闭序列 → 录制规格冻结；FINAL32 移除子页；FINAL35 改为 VFT 行 + stock submit 流程。

## 回退

- 官方 Z9 C5.32 `Z_9_0532.bin`（SHA-256 `2f13e75d…1d81`）；旧 FINAL27_AF 镜像本地归档，不在本仓库分发。

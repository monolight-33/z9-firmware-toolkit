# FINAL39_CLEAN 交付与验证说明（2026-12-23）

## 1. 版本定位

FINAL39_CLEAN 是本仓库当前**唯一稳定版**，基于官方 Nikon Z9 C5.32，保留 FINAL34 已真机验证的“Video file type 页不卡”结构，加入 H.265 五档、Log 三档、五类 AF 模型、C15/C30 RAW 预拍与 Open Gate N-RAW 3:2 菜单行；移除所有 ProRes LT/Proxy 与实验性功能。

## 2. 相对 FINAL27_AF / FINAL34 的变化

- 保留：v3 底座（C15/C30 RAW 预拍）、log_tone（N-Log/S-Log3/Log3G10 成像）、五类 AF 模型 + QDATA V2、Open Gate N-RAW 3:2 菜单行、4.1K 3:2 几何/码率表修正。
- 新增：H.265 五档码率行（100/60/45/30/20%），stock H.265 10-bit 行映射回 100% 档。
- 移除：ProRes 自建子页/行对象/state 909、ProRes fourcc/rate/parser 钩子；恢复原厂 ProRes 422 HQ 行/流程。
- 移除：Log 持久化（会冻结）；保留非持久化 log_tone。
- 未包含：HN35、HN48、C20/CH20、C60/C120、Turbo RAW、NEF 改进、卡内 WAV、LUT 等。

## 3. 真机验证记录

| 日期 | 版本/样本 | 结论 |
|---|---|---|
| 2026-12-15 | FINAL27_AF，7 段 H.265 10-bit 4K120（含 N-Log/S-Log3/Log3G10） | Log 曲线/色域矩阵有效；黑位/平台与标准吻合 |
| 2026-12-16 | FINAL34 | Video file type 页不卡；选 ProRes LT 后高亮回 HQ（ProRes 方案未完成） |
| 2026-12-23 | FINAL39，H.265 10-bit + Log 三档 | 可录制，Log 画面正常；H.265 虚惊一场，已确认正常 |
| 2026-12-23 | FINAL39，8K30 10-bit 60%/20% 两段 | 视频码率 225.41 Mbps / 77.70 Mbps；20% 为 60% 的 34.5%，五档码率表生效 |

## 4. 输出与校验

- 官方输入：`Z_9_0532.bin`，101,846,611 B，`2f13e75d38cd5b65da5b1f21a7828bc8a65ab17dc4c1b435b040ee62d2ed1d81`
- 补丁：`patches/final39.patch.gz`，744 个区间 / 8,961,392 差异字节，gzip 8,961,259 B，`202a9e7c9fc498c68b37a5c05ece53ed163629ea832027e13ae0f2caecf19ced`
- 输出：`Z_9_0532.bin`，101,846,611 B，`cd3ee94acfddc7d3dea53fef797c5e2ea7f3480d07305288c13bc79f01c5a99f`
- eg payload：`2ac38b8d0848aab2bc830217438df6e5a18bca7c0328f9d47bd4e97d2de22d5c`
- 容器签名 SHA-1：`017b895c7207426a73b5d9c7bb44723bfb7281fa`
- 结构校验：41 patches（25 branch + 16 immediate），25 branches land in payload，3×Ver.05.32.00，verify_image PASS。

## 5. 已知限制与风险

- Open Gate N-RAW 3:2 / 4.1K 3:2 只验证菜单行，实际录制/回放未验证；4.1K 120p/100p 可能也变成 3:2。
- Log 仅画面曲线/矩阵，元数据仍 bt709；无 View Assist、回放标签，重启需重选。
- H.265 五档重开光标回原厂 10-bit 行；H.265 8-bit + Log 可能被原厂拒绝。
- 本版本未引入 HN35/HN48；FINAL35/36/37/38 已从工具和仓库中移除，仅保留历史文档记录。
- 刷机可能导致设备无法使用；请先用官方 5.32 做好回退准备。

## 6. 工具

- `build.py` / `gui.py` / `Z9_Toolkit_GUI.ps1` 只生成 FINAL39。
- 官方固件需用户自备（放在官方位置或手动选择，工具自动校验 SHA-256）；发布包不包含固件。
- 输入/输出 SHA-256 均硬校验；不匹配自动报错并删除输出。详细操作见根目录 [使用说明.md](../使用说明.md)。

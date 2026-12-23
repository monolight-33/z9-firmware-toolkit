# 当前状态（2026-12-23）

**唯一稳定版：FINAL39_CLEAN**（真机验证）。

## 工具与产物

| 项 | 值 |
|---|---|
| 官方底座 | Z9 C5.32，101,846,611 B，SHA-256 `2f13e75d38cd5b65da5b1f21a7828bc8a65ab17dc4c1b435b040ee62d2ed1d81` |
| 补丁 | `patches/final39.patch.gz`，8,961,259 B，SHA-256 `202a9e7c9fc498c68b37a5c05ece53ed163629ea832027e13ae0f2caecf19ced` |
| 输出固件 | `Z_9_0532.bin`，101,846,611 B，SHA-256 `cd3ee94acfddc7d3dea53fef797c5e2ea7f3480d07305288c13bc79f01c5a99f` |
| eg payload | 81,823,629 B，SHA-256 `2ac38b8d0848aab2bc830217438df6e5a18bca7c0328f9d47bd4e97d2de22d5c` |
| 容器头 SHA-1 | `017b895c7207426a73b5d9c7bb44723bfb7281fa` |
| 版本标签 | 3 × Ver.05.32.00；模块 eg1990/li1990 为 053200 |

## 真机确认

- 进入 VIDEO RECORDING MENU → Video file type 不卡（沿用 FINAL34 的真机确认，FINAL39 结构相同）。
- H.265 10-bit 录制正常；N-Log / S-Log3 / Log3G10 三档 Log 画面正常。
- H.265 60% 与 20% 码率生效（8K30 10-bit：225.4 Mbps / 77.7 Mbps，比例约 2.90×）。
- 五类 AF 模型真机出框 5/5（FINAL27_AF 时期验证，模型未变）。
- C15/C30 RAW 预拍沿用 v3 底座真机验证。

## 不包含 / 已知限制

- 不含 ProRes LT/Proxy（只保留原厂 ProRes 422 HQ）。
- 不含 HN35 缓冲满续拍、HN48 Detection 60/s、Log 持久化。
- Log 元数据仍 bt709，无 View Assist/回放标签，重启需重选。
- Open Gate N-RAW 3:2 / 4.1K 3:2 菜单行可见，实际录制/回放未验证；4.1K 120p/100p 可能也显示 3:2。
- H.265 五档重开光标仍回原厂 H.265 10-bit 行；H.265 8-bit + Log 可能被原厂拒绝（Log 需 10-bit）。
- 真机刷写有风险，请保留官方 5.32 固件回退。

## 回退

- 官方 Z9 C5.32：`Z_9_0532.bin`（SHA-256 `2f13e75d…1d81`）。
- 或旧版 FINAL27_AF 镜像（本地归档，不在本仓库分发）。

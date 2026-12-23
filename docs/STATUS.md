# 当前状态（2026-12-23）

**唯一稳定版：FINAL35**（真机测试）。

## 工具与产物

| 项 | 值 |
|---|---|
| 官方底座 | Z9 C5.32，101,846,611 B，SHA-256 `2f13e75d38cd5b65da5b1f21a7828bc8a65ab17dc4c1b435b040ee62d2ed1d81` |
| 补丁 | `patches/final35.patch.gz`，8,963,165 B，SHA-256 `7c7804e57bfb16bec99b47b8abfd55ebe33728abf27b6a5999b729a60fc2df72` |
| 输出固件 | `Z_9_0532.bin`，101,846,611 B，SHA-256 `d4db760c7bb625fadbe06952b614380f720d4049b3b57b96ce0309d9f1a275d3` |
| eg payload | 81,823,629 B，SHA-256 `9cfbd759cccdb1fa5a0505790c04bf89e3afaca8c17f48032e96645700c3eeb4` |
| 容器头 SHA-1 | `413aea37da117c8eb8c62e99374e75832229a722` |
| 版本标签 | 3 × Ver.05.32.00；模块 eg1990/li1990 为 053200 |

## 真机测试

- VIDEO RECORDING MENU → Video file type 页不卡（FINAL34 确认，FINAL35 结构相同）。
- H.265 10-bit 录制正常；60% / 20% 档码率实测（8K30 10-bit：225.41 / 77.70 Mbps，约 2.90×）。
- Log 三档（N-Log / S-Log3 / Log3G10）画面正常；7 段 H.265 10-bit 4K120 样本验证曲线与色域矩阵。
- ProRes 422 LT/Proxy 菜单行可选、退出后高亮保持；MOV fourcc 为 apcs/apco（DSC_2062/2063）。
- 五类 AF 模型真机出框 5/5；C15/C30 RAW 预拍沿用 v3 底座。

## 重要限制

- **ProRes LT/Proxy 仅是封装标签**：LT/Proxy/HQ 三档实测码率都约 910 Mbps（3840×2160 29.97p），编码核心仍是原厂 HQ。
- **Open Gate N-RAW 3:2 菜单行真机未生效**：本次 N-RAW 文件仍为 16:9 8268×4652，帧头无 3:2 标记；4.1K 3:2 未验证。
- 不含 HN35 缓冲满续拍、HN48 Detection 60/s、Log 持久化；Log 元数据仍 bt709，无 View Assist/回放标签，重启需重选。
- H.265 五档重开光标仍回原厂 H.265 10-bit 行；H.265 8-bit + Log 可能被原厂拒绝。
- 刷机有风险，请保留官方 5.32 固件回退。

## 回退

- 官方 Z9 C5.32：`Z_9_0532.bin`（SHA-256 `2f13e75d…1d81`）。
- 旧版 FINAL27_AF 镜像在本地归档，不在本仓库分发。

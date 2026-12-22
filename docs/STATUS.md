# Z9 Firmware Toolkit — 状态与验证摘要

更新：2026-12-22

> 完整进度与「上机/未上机」逐项表格见 [PROGRESS_2026-12-22.md](PROGRESS_2026-12-22.md)。

## 基线

- 官方固件：Nikon Z9 C5.32，`Z_9_0532.bin`，101,846,611 B
- SHA-256：`2f13e75d38cd5b65da5b1f21a7828bc8a65ab17dc4c1b435b040ee62d2ed1d81`

## 产物

| 模式 | 补丁 | 输出 SHA-256 | 真机状态 |
|---|---|---|---|
| stable | final35_stable.patch.gz | `d4db760c7bb625fadbe06952b614380f720d4049b3b57b96ce0309d9f1a275d3` | FINAL34 确认 VFT 不卡；FINAL35 待反馈 |
| experimental | final38_experimental.patch.gz | `0b90858664207ca70aa23c05fccf75d30dbc7855bf2018044cac7c6d760d753c` | 未真机验证 |

- FINAL35 容器：41 处校验通过（25 branch + 16 immediate），3 处 `Ver.05.32.00`，header SHA-1 `413aea37da117c8eb8c62e99374e75832229a722`，eg `9cfbd759cccdb1fa5a0505790c04bf89e3afaca8c17f48032e96645700c3eeb4`。
- FINAL38 容器：41 处校验通过，3 处 `Ver.05.32.00`，header SHA-1 `2a4570ce0291f623d6b0b98b8117c8aee9ec1cde`，eg `aa6a8afb02e258486d5ea550c9f75478a15f030a3344a223280d5b3f1decfe80`。

## 验证记录

1. 2026-12-19：Windows PowerShell GUI（PrintWindow/窗口消息驱动）、PowerShell 核心函数、Python CLI 三条路径生成输出，SHA-256 均匹配上表。
2. qemu（Z9 离线模拟器）：
   - FINAL35：选 ProRes 422 LT → format=4、grade=3；重开 VFT 页高亮 ProRes 422 LT；Proxy 与 H.265 60% 重开高亮正确；Frame size 页正常。
   - FINAL38：正常启动；ProRes LT 回归通过。
3. 真机：
   - FINAL34（FINAL35 的基础）用户确认进入 Video file type 页不再卡死。
   - FINAL35 的 LT/Proxy 真实码流、H.265 档位实际码率尚未获得真机反馈。
   - FINAL38 的 HN35/HN48 未真机验证；qemu 无法触发连拍/AF 检测。

## 已知问题

- Log 三档仅当次开机有效（持久化已放弃：会触发文件类型页冻结/重启）。
- Log 元数据仍 bt709，View Assist/回放标注未实现。
- ProRes 真实编码器档位未验证（Z9 原厂无 Z8 式入口，当前为封装/侧信道方案）。
- HN35/HN48 为实验性移植，可能引发连拍/AF/发热/稳定性问题。
- Open Gate / N-RAW 回放等相关项仍需真机确认。

## 回退

- 官方 C5.32：`Z_9_0532.bin`（SHA-256 见上）。
- 历史稳定版 FINAL27_AF：需另行获取（本仓库不含固件）。

# Z9 Firmware Toolkit — 状态与验证摘要

更新：2026-12-22（工具 v1.2.0）

> 完整进度与「上机/未上机」逐项表格见 [PROGRESS_2026-12-22.md](PROGRESS_2026-12-22.md)。

## 基线

- 官方固件：Nikon Z9 C5.32，`Z_9_0532.bin`，101,846,611 B
- SHA-256：`2f13e75d38cd5b65da5b1f21a7828bc8a65ab17dc4c1b435b040ee62d2ed1d81`

## 产物（四种模式均由同一官方基线 + 补丁生成）

| 模式 | 补丁 | 输出 SHA-256 | 真机状态 |
|---|---|---|---|
| final34 | final34.patch.gz | `59463712dcce5193681f4a6867113cb34b3c7597a170455bc682bc58bb320e38` | **已上机**：VFT 页确认不卡；选 LT/Proxy 高亮仍回 HQ |
| final27_af | final27_af.patch.gz | `03477ccb88578b73d84e57a7cf1658db3f22ae885578c2e4795786aaa532a1e1` | **已上机**：AF 5/5、Log 三档曲线/色域、C15/C30 RAW 预拍；新视频格式回滚 |
| stable | final35_stable.patch.gz | `d4db760c7bb625fadbe06952b614380f720d4049b3b57b96ce0309d9f1a275d3` | 未收到真机反馈（qemu 稳定线） |
| experimental | final38_experimental.patch.gz | `0b90858664207ca70aa23c05fccf75d30dbc7855bf2018044cac7c6d760d753c` | 未真机验证 |

- 所有输出均为 101,846,611 B，版本号 `Ver.05.32.00`。
- FINAL35 容器：41 处校验通过（25 branch + 16 immediate），header SHA-1 `413aea37da117c8eb8c62e99374e75832229a722`。
- FINAL38 容器：41 处校验通过，header SHA-1 `2a4570ce0291f623d6b0b98b8117c8aee9ec1cde`。
- FINAL34 容器：header SHA-1 `c6df95ad4df6b27f04a63595813ce5d2ddc6d43c`。

## 验证记录

1. 2026-12-23：新增 `dev/` 开发资料包（base_v3 补丁 + FINAL35 features + 实验 features + 工具/映射/报告）。以官方 5.32 为输入实测：`apply_patch.py` 产出 base v3 `34ada2fe...`，`build_dev.py` 的 final35/36/37/38 分别输出 `d4db760c...`、`0f3f9854...`、`b5d134ac...`、`0b908586...`，全部匹配。
1. 2026-12-22（v1.2.0）：新增 FINAL34、FINAL27_AF 两个真机验证版补丁；Python CLI 与 Windows PowerShell 核心函数对四种模式全部生成与目标完全一致的 SHA-256。Release 另提供带官方 C5.32 固件的完整便携包（`official/Z_9_0532.bin`），GUI/CLI 自动识别并校验；仓库源码和纯补丁包仍不含固件。
2. 2026-12-22：Windows WinForms GUI 已启动并截图检查四模式布局；生成按钮复用已验证的 `Invoke-Z9Build` 核心。
3. 2026-12-19（v1.0.0）：Windows PowerShell GUI/核心、Python CLI 三条路径生成 FINAL35/FINAL38，SHA-256 与上表一致。
4. qemu（Z9 离线模拟器）：
   - FINAL35：选 ProRes 422 LT → format=4、grade=3；重开 VFT 页高亮 ProRes 422 LT；Proxy 与 H.265 60% 重开高亮正确；Frame size 页正常。
   - FINAL38：正常启动；ProRes LT 回归通过。
5. 真机：
   - FINAL27_AF：五类 AF 5/5；N-Log / S-Log3 / Log3G10 三档曲线与色域矩阵有样本支持；C15/C30 RAW 预拍可用；新视频格式选中回滚。
   - FINAL34：确认进入 Video file type 页不再卡死；选 ProRes LT 后重开页面高亮仍回 HQ。
   - FINAL35 的 LT/Proxy 真实码流、H.265 档位实际码率尚未获得真机反馈。
   - FINAL38 的 HN35/HN48 未真机验证；qemu 无法触发连拍/AF 检测。

## 已知问题

- FINAL27_AF：视频格式菜单（ProRes LT/Proxy、H.265 五档）选中后回滚；无后续修复。
- FINAL34：ProRes LT/Proxy 当前行高亮仍回 HQ（FINAL35 在 qemu 修复，未真机）；ProRes 真实编码器档位未验证。
- Log 三档仅当次开机有效（持久化已放弃：会触发文件类型页冻结/重启）。
- Log 元数据仍 bt709，View Assist/回放标注未实现。
- ProRes 真实编码器档位未验证（Z9 原厂无 Z8 式入口，当前为封装/侧信道方案）。
- HN35/HN48 为实验性移植，可能引发连拍/AF/发热/稳定性问题。
- Open Gate / N-RAW 回放等相关项仍需真机确认。

## 回退

- 官方 C5.32：`Z_9_0532.bin`（SHA-256 见上）。
- 需准备可正常使用的旧版镜像用于回退；本仓库不含任何固件二进制。


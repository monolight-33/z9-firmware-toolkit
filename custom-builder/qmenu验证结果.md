﻿# qmenu 离线验证结果（2026-12-29）

交付工具中所有功能单项 + 默认/FINAL41/FINAL42 预设，共 10 个独立构建镜像（其中默认镜像另做 3 个专项动作），逐个在 WSL Ubuntu-24.04 的 Z9 qemu（z9-qemu）中跑 qmenu。
本文件记录的是**离线模拟器**结果；qemu 不能替代真机，也不能触发 C15/C30 连拍写卡、AF/NPU 推理、编码器真实码流与传感器全链路。
图形界面允许任意勾选组合（7 项，含依赖）；本文件只覆盖上述已验证单项/预设，其他自定义组合未逐一 qemu 测试，建议优先使用已验证预设，或自行做 qemu/真机谨慎验证。

## 环境
- qmenu：`D:\z9proj\nikon-fw\qmenu\qmenu.py`（z9-qemu machine）
- 官方输入：`Z_9_0532.bin`，101,846,611 字节，SHA-256 `2f13e75d38cd5b65da5b1f21a7828bc8a65ab17dc4c1b435b040ee62d2ed1d81`
- 工具：`D:\z9proj\z9-custom-toolkit`（`tools\z9custom.ps1` 引擎 + `Z9_Custom_GUI.ps1` 界面）
- 说明：qmenu 的按键动作里 MENU 键在启动后首步会被吞掉，实际有效菜单入口是 LEFT（最终动作以各 run 记录为准）；每个测试 run 的 `qmenu_report.json` 的 `result` 均为 `ok`。

## 测试矩阵（全部 result=ok）
| # | 构建/勾选项 | 镜像 SHA-256 前 16 位 | qmenu 动作摘要 | 步数 | 结果与关键观察 |
|---|---|---|---|---|---|
| 1 | 默认（og+video+log+af+precap = FINAL40 等价） | 9598a1830ff14d1b | 进入 VFT→选 N-RAW→Frame size→选 3:2 30p→退出重进 | 44 | ok；probe `fmt 2→6`，`nsize 6→7`，`nfps 2→4`；重开高亮 `[FX] 8256×5504 30p`；菜单摘要 `8.3K 30p` |
| 2 | 默认同上 | 9598a1830ff14d1b | 进入 VFT→选 H.265 60%→确认→重开 | 19 | ok；probe `format 2→3`、`tier 0→2`；重开高亮停 H.265 60% |
| 3 | 默认同上 | 9598a1830ff14d1b | 进入 VFT→选 ProRes 422 LT→确认→重开 | 19 | ok；probe `format 2→4`、`grade 0→3`；重开高亮停 ProRes 422 LT |
| 4 | +HN35（FINAL41 等价） | 57146c19af4d4d7a | 同 #1 Open Gate 全流程 | 44 | ok；probe `nsize 6→7`、`nfps 2→4`；重开高亮 `[FX] 8256×5504 30p`；启动/菜单正常 |
| 5 | +HN35+HN48（FINAL42 等价） | 2aded8ae7c3ebd96 | 同 #1 Open Gate 全流程 | 44 | ok；probe `nsize 6→7`、`nfps 2→4`；重开高亮 `[FX] 8256×5504 30p`；启动/菜单正常 |
| 6 | 仅 Open Gate（ogonly） | 841c01f0ad2933bb | VFT→选 N-RAW（up*4）→Frame size→选 3:2 30p→退出重进 | 42 | ok；probe `fmt 2→6`，`nsize 6→7`，`nfps 2→4`；重开高亮 `[FX] 8256×5504 30p`；摘要 `8.3K 30p` |
| 7 | 仅 Video（videoonly） | d0189cd484c32fda | VFT→选 H.265 60%→确认→重开 | 19 | ok；probe `format 2→3`、`tier 0→2`；重开高亮 H.265 60% |
| 8 | 仅 Log（logonly） | 5785e7e3595a5d18 | 启动→进入 PHOTO/VIDEO 菜单 | 9 | ok；PHOTO/VIDEO 菜单正常打开，无卡死/重启 |
| 9 | 仅 AF（afonly） | d8f0dad63b5a784a | 启动→进入 PHOTO/VIDEO 菜单 | 9 | ok；菜单正常打开，无卡死/重启 |
| 10 | 仅预拍（precaponly） | 191df1cd2d423016 | 启动→进入 PHOTO/VIDEO 菜单 | 9 | ok；菜单正常打开，无卡死/重启 |
| 11 | 仅 HN48（hn48only） | 22fd61584b6f4182 | 启动→进入 PHOTO/VIDEO 菜单 | 9 | ok；菜单正常打开，无卡死/重启 |
| 12 | 仅 HN35（hn35only） | a5af018bfa15b615 | 启动→进入 PHOTO/VIDEO 菜单 | 9 | ok；菜单正常打开，无卡死/重启 |

注：表中 1–3 是同一个默认镜像分别做三个专项动作（不是三个不同镜像）；4、5、6–12 都是各自独立构建的镜像。

## 覆盖到的功能点
- Open Gate N-RAW 3:2：默认、仅 OG、+HN35、+HN48 四个组合都验证了选择 3:2 30p 后写入 size=7/fps=4，退出重进高亮保持，视频菜单摘要 8.3K 30p。
- H.265 五档：默认和仅 Video 组合验证了 60% 写入 format=3/tier=2 并保持。
- ProRes LT/Proxy：默认组合验证了选 LT 写入 format=4/grade=3 并保持；Proxy 用同一引擎逻辑（仅 UI 行差异；本轮未重复做 Proxy 专项 run，之前相同补丁的 FINAL35 版本已单独验证过 Proxy）。
- Log/AF/预拍/HN48/HN35 隔离组合：启动和菜单路径通过；其中 Log 三档/五类 AF/C15-C30 预拍的真实效果仍以真机验证为准；HN35/HN48 尚无真机验证。

## 明确的未验证项（qmenu 的边界）
1. 真机实际录制 3:2 N-RAW 的输出尺寸/回放、16:9 8.3K 30p 是否仍可用。
2. C15/C30 连拍预拍、HN35 满缓冲继续拍的写卡速度/张数、长时间稳定性。
3. HN48 Detection 60/s 对实际 AF、发热、功耗、稳定性的影响。
4. ProRes LT/Proxy 实际编码码流（当前仅菜单行/封装标签/grade 侧信道，原厂编码核心，真机仍约 910 Mbps）。
5. H.265 档位在真机的长时间录像稳定性、实际帧率/发热；已记录的真机码率样本：8K30 10-bit 60%≈225.41 Mbps、20%≈77.70 Mbps。
6. Log 写入 NCDT/View Assist/回放标签以及 Log 持久化（明确不做；Log 写回会导致无法回放视频）。

## 证据文件
- 截图见 `验证截图\`（01–13，含默认 OG/H.265/ProRes、FINAL41、FINAL42、仅 OG、仅 Video 与各隔离组合菜单）。
- qmenu 原始 run 目录：`/root/qmenu/runs/custom-*`（WSL），关键报告可从 `qmenu_report.json` 查看。

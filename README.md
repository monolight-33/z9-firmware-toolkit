# Z9 Firmware Toolkit

**Nikon Z9 C5.32 民间固件打包工具 · 唯一稳定版 FINAL35（真机测试）**

![stable](https://img.shields.io/badge/stable-FINAL35-brightgreen) ![base](https://img.shields.io/badge/base-Z9%20C5.32-blue) ![license](https://img.shields.io/badge/license-MIT-green)

> 本仓库只保留一个版本：**FINAL35**。工具只分发差异补丁（patch）与脚本，**不包含、不分发任何尼康固件代码**；需要你自备官方 Z9 5.32 固件（见 [使用说明.md](使用说明.md)）。
> 官方固件版权归尼康所有；刷机有风险，请保留官方固件用于回退。

仓库地址（不变）：<https://github.com/monolight-33/z9-firmware-toolkit>

## 0. 新工具：Z9 功能自选打包工具 5.32（补丁版）

- 源码/数据/文档：`custom-builder/`（不含官方固件）；公开补丁版下载：[Release custom-builder-5.32](https://github.com/monolight-33/z9-firmware-toolkit/releases/tag/custom-builder-5.32)
- 可勾选 7 组功能：Open Gate 3:2、H.265 五档 + ProRes LT/Proxy 菜单、Log 三档、五类 AF、C15/C30 预拍、HN35 缓冲满续拍（实验）、HN48 Detection 60/s（实验）；默认勾选前五项，等价于 FINAL40_OGTEST。
- 使用：自备官方 Z9 C5.32（`Z_9_0532.bin`，SHA-256 `2f13e75d38cd5b65da5b1f21a7828bc8a65ab17dc4c1b435b040ee62d2ed1d81`），双击 `run_gui.bat` 勾选后生成；输出的文件名仍为 `Z_9_0532.bin`，版本仍为 5.32。
- 重要说明：**Log 写回（持久化）会导致无法回放视频**，本工具不提供该功能；H.265 新压缩比 100% / 60% / 45% / 30% / 20%（真机 8K30 10-bit 实测 60%≈225.41 Mbps、20%≈77.70 Mbps）；ProRes LT/Proxy 仅封装标签，真机码率仍约 910 Mbps；Open Gate 3:2 的 qemu 修复（FINAL40）真机尚未验证；FINAL41/42 也均未真机验证，请保留官方 C5.32 与 FINAL35 回退。
- 公开补丁版不含官方固件；完整便携包（内置官方固件）仅本地使用，不上传 GitHub。
- 已验证组合与限制见 `custom-builder/qmenu验证结果.md`；默认/FINAL41/FINAL42/ogonly/videoonly 等组合均已跑 qmenu，菜单/选择/重开高亮与对应构建一致。

---

## 1. FINAL35 是什么

以官方 **Nikon Z9 C5.32** 为底座，在真机验证过的 v3 底座（C15/C30 RAW 预拍）和 FINAL27_AF（五类 AF 优化模型 + Log 三档）基础上，加入 H.265 五档码率、ProRes 422 LT/Proxy 菜单行与当前行高亮、Open Gate N-RAW 3:2 菜单行。

它是经过真机测试的功能合集，但**不是每项都完全生效**：ProRes LT/Proxy 目前只是封装标签（码率仍为 HQ），Open Gate N-RAW 3:2 菜单行真机未生效。细节见下表和限制说明。

### 真机测试结果

| 项目 | 结果 | 证据/说明 |
|---|---|---|
| Video file type 页面 | ✅ 不卡 | FINAL34 真机确认，FINAL35 沿用同一结构 |
| H.265 10-bit 录制 | ✅ 正常 | 原厂行 + 五档行均可录 |
| H.265 五档码率 | ✅ 已测 60% / 20% | 8K30 10-bit：60% = 225.41 Mbps，20% = 77.70 Mbps，约 2.90× |
| Log 三档画面 | ✅ 正常 | N-Log / S-Log3 / Log3G10；7 段 H.265 10-bit 4K120 样本验证曲线与色域矩阵 |
| 五类 AF 优化模型 | ✅ 识别 5/5 | 人 / 动物 / 鸟 / 车 / 飞机；未做原厂 vs 优化逐类量化 A/B |
| C15 / C30 RAW 预拍 | ✅ 底座验证 | v3 底座真机确认可用（HE / HE★） |
| 原厂 ProRes 422 HQ | ✅ 保留 | 原厂行/流程保留；DSC_2064 录制正常（apch，约 910 Mbps） |
| ProRes 422 LT / Proxy 菜单 | ✅ 可选/高亮保持 | FINAL35 修复选中后高亮跳回 HQ；DSC_2062/2063 的 fourcc 为 apcs / apco |
| ProRes LT / Proxy 实际编码 | ❌ 只是封装标签 | DSC_2062/2063/2064 三档码率都约 910 Mbps（3840×2160 29.97p）；编码核心仍是原厂 HQ，不是真正低码率 |
| Open Gate N-RAW 3:2 菜单行 | ⚠️ 菜单可见，**真机未生效** | 本次唯一 N-RAW 文件 DSC_2068.NEV 为 8268×4652（16:9），帧头未出现 3:2 尺寸标记 |

### 未实现 / 已知限制

- **ProRes LT/Proxy 不是真正的低码率编码**：文件 fourcc/名字是 LT/Proxy，但码流仍是原厂 HQ 码率；后期请按 HQ 码流处理，回放兼容性未完全验证。
- **Open Gate N-RAW 3:2（8.3K / 4.1K 3:2）**：菜单行可见，但真机录出的 N-RAW 仍为 16:9；4.1K 120p/100p 的 3:2 标签与几何共享串，可能也有显示/行为风险。
- **H.265 五档重开光标**：选完档位后重开 Video file type 页，高亮仍落在原厂 H.265 10-bit 行（档位设置仍保留，重新选五档行即可）。
- **Log 元数据**：成像曲线与色域矩阵已生效，但容器元数据仍 **bt709 / 无 NCDT**；View Assist、回放 Log 标签、档位持久化都没做（重启后需重新选 Log）。
- **H.265 8-bit + Log**：Log 需要 10-bit；H.265 8-bit 下选 N-Log/S-Log3 可能被相机拒绝，属原厂约束，请切到 H.265 10-bit 再选 Log。
- 菜单摘要只显示格式级文本（ProRes / H.265 10-bit 等），不显示具体档位。
- 不包含：HN35 缓冲满续拍、HN48 Detection 60/s、Log 持久化、Log 元数据/View Assist。
- 刷机有变砖风险，作者不承担任何责任；刷前请确认你有官方 5.32 恢复路径。

---

## 2. 功能清单

### 2.1 视频录制

- **H.265 五档码率**：Video file type 页追加 H.265 100% / 60% / 45% / 30% / 20% 五行；每档使用按原厂表缩放的码率表（220/147/102/45），H.265 10-bit 下生效。
- **ProRes 422 LT / Proxy 菜单行**：Video file type 页新增 ProRes 422 LT、ProRes 422 Proxy 两行；选中时写入 format=4 与 grade 侧信道（1=HQ，2=422，3=LT，4=Proxy），退出后当前行高亮保持（prores_ui_row）。
  - 封装层改动：fourcc（apcs / apco）、sample entry 名称、码率表缩放、解析器接受 apch/apcn/apcs/apco。
  - **限制**：Z9 原厂没有 Z8 式编码器档位入口；实测 LT/Proxy 码率仍约 910 Mbps，编码核心仍是 HQ，因此这只是封装标签。
- **原厂 ProRes 422 HQ**：保留原厂行与流程。
- **Open Gate N-RAW 3:2**：Frame size/frame rate 页追加 8.3K（8256×5504）30p/25p/24p 与 4.1K 3:2 菜单行；**真机未生效**（录出的 N-RAW 仍为 16:9 8268×4652）。
- **4.1K 3:2 几何/码率表**：N-RAW 与 ProRes RAW HQ 相关的 4140×2330 → 4140×2760 行几何及码率表修正（Open Gate 4.1K 3:2 路线；未验证）。
- **N-RAW 动态 HDR / 行标签 / 槽位菜单**：配套 Open Gate N-RAW 行使用的标签、动态 HDR、帧尺寸页菜单扩展。

### 2.2 Log

- 视频菜单末尾新增 **Log settings** 子页：N-Log、S-Log3 / S-Gamut3.Cine、Log3G10 / REDWideGamutRGB。
- 选中后底层写 Tone mode（0x06000F32 = 1）并设置状态字节 0xA0FFFD300；5 个成像钩子接管画面。
- 真机 7 段 H.265 10-bit 样本验证：S-Log3 黑位≈95、18% 灰≈420、顶部≈993；Log3G10 顶部平台≈771；N-Log 黑位≈128、顶部≈1022；同场景反推 S-Log3 走 S-Gamut3.Cine 方向、Log3G10 走 REDWideGamutRGB 方向，多数误差≤10%。
- 限制：仅当次开机有效（不持久化）；容器元数据仍 bt709；无 View Assist/回放标签。

### 2.3 对焦（AF 优化模型）

等长替换 7 组模型数据（不改推理代码/菜单/AF 流程）：

| 模型 | 替换区域 | 大小 |
|---|---|---:|
| PCNNP700（人物） | 0x41100F0 | 1,300,972 B |
| PCNNP740（动物） | 0x42D00B0 | 1,165,636 B |
| PCNNP744（鸟类，V4） | 0x43F00B0 | 1,543,726 B |
| PCNNP750（车辆，CAL） | 0x45700B0 | 1,130,110 B |
| PCNNP754（飞机） | 0x46900B0 | 1,540,550 B |
| QDATA Animal V2 | 0x1C6D8F0 | 1,083,248 B |
| QDATA Vehicle V2 | 0x1B6EF40 | 1,042,864 B |

- 真机确认五类主体均能识别出框（5/5）。不包含 HN48 Detection 60/s、744 V3_CAL/V3 变体、Z8 的 BIRDNP/FACENP 新模型。

### 2.4 预拍摄（C15 / C30 RAW）

- v3 底座自带 C15/C30 RAW 预拍（HE / HE★），真机确认可用；支持 RAW / RAW+JPEG / JPEG；预拍照片正常落卡。
- **flash_fix_b3**：抑制预拍/提交过程中的 604/605/606/6F10 通知、commit#1 前后夹门控；必须与整套特征同包。
- 预拍 payload 位于 eg 0x408C2570–0x408CF7BC，自带上界 0x408CF900；本工具把它扩展到 0x40C00000。
- 不包含：HN35 缓冲满续拍、C60/C120 RAW 预拍、C20/CH20 预拍、Turbo RAW。

### 2.5 其他

- 版本标签：产物显示 **Ver.05.32.00**，模块名 eg1990/li1990 为 053200，刷机文件名 **Z_9_0532.bin**。
- 容器 SHA-1 签名/CRC/模块长度完整，不改 ex 启动模块。
- 输出固件 SHA-256：`d4db760c7bb625fadbe06952b614380f720d4049b3b57b96ce0309d9f1a275d3`。

---

## 3. 使用方法

### 3.1 推荐：Windows 图形界面（无需 Python）

1. 解压发布包，准备好自己的官方 `Z_9_0532.bin`（101,846,611 字节，SHA-256 `2f13e75d…1d81`）。
2. 双击 `run_gui.bat`。
3. 点“选择原厂固件…”选中官方 `Z_9_0532.bin`（若放在 `official\Z_9_0532.bin`，工具启动时会自动识别并校验）。
4. 点击 **生成并校验**，成功后在 `out\Z_9_0532.bin` 得到成品（SHA-256 `d4db760c…a275d3`）。
5. 把 `out\Z_9_0532.bin` 复制到存储卡根目录，按尼康正常固件升级流程刷机。

### 3.2 命令行（Python 3.10+）

```bat
python build.py Z_9_0532.bin --out out\Z_9_0532.bin
python build.py --out out\Z_9_0532.bin
python gui.py
```

更完整步骤、刷机与回退说明见 **[使用说明.md](使用说明.md)**。

### 3.3 校验值

| 文件 | 大小 | SHA-256 |
|---|---:|---|
| 官方 Z9 C5.32（输入） | 101,846,611 B | `2f13e75d38cd5b65da5b1f21a7828bc8a65ab17dc4c1b435b040ee62d2ed1d81` |
| FINAL35（输出） | 101,846,611 B | `d4db760c7bb625fadbe06952b614380f720d4049b3b57b96ce0309d9f1a275d3` |
| FINAL35 eg payload | 81,823,629 B | `9cfbd759cccdb1fa5a0505790c04bf89e3afaca8c17f48032e96645700c3eeb4` |
| `final35.patch.gz` | 8,963,165 B | `7c7804e57bfb16bec99b47b8abfd55ebe33728abf27b6a5999b729a60fc2df72` |
| 容器头 SHA-1 | — | `413aea37da117c8eb8c62e99374e75832229a722` |

工具内置校验：输入不是官方 C5.32 会拒绝生成；输出 SHA-256 不匹配会自动删除并报错。

---

## 4. 目录结构

```text
build.py                 命令行构建（唯一稳定版 FINAL35）
gui.py                   Tkinter GUI（跨平台，Python 3.10+）
z9patch.py               补丁格式、官方校验、输出校验
Z9_Toolkit_GUI.ps1       Windows Forms GUI（PowerShell 5.1+，无需 Python）
run_gui.bat              双击启动 Windows GUI
tools/z9patch.ps1        PowerShell 补丁核心（纯 .NET）
patches/final35.patch.gz 官方 5.32 → FINAL35 差异补丁（只含新字节）
patches/manifest.json    版本/哈希/功能/验证/限制清单
docs/STATUS.md           当前状态与回退
docs/DELIVERY_FINAL35.md 详细交付说明与真机验证记录
docs/PROGRESS_2026-12-22.md 公开进度表（逐项标注真机/离线/未生效）
docs/REAL_DEVICE_FREEZES.md 真机死机/冻结记录（操作步骤、现象、根因、来源）
DEVELOPMENT.md           开发流程、功能源码索引、验证方法、失败教训
TOOLCHAIN.md             工具链/工作流一页纸（环境、工具、命令、实证）
dev/                     开发资料包：base_v3 补丁、FINAL35/FINAL40 实验 features、工具、地址映射、历史报告
dev/src/                 功能源码与生成器（C/汇编/Python/qmenu/报告）
```

---

## 5. 回退

1. 刷回官方 **Z9 C5.32**（`Z_9_0532.bin`，SHA-256 `2f13e75d…1d81`）。
2. 或刷回旧版已验证基线 **FINAL27_AF**（镜像在本地归档；不在本仓库分发）。
3. 刷机中途不要断电；保留官方固件与读卡器。

## 6. 历史与失败记录

- FINAL29：动态标签 S_LABEL 破坏调用者 x0 → VFT / Frame size 真机冻结。
- FINAL30：去掉 S_LABEL + H.265 当前行钩子后，Video file type 页恢复不卡。
- FINAL32/33：ProRes 自建子页 + 关闭刷新序列 → 录制规格冻结；FINAL32 移除 ProRes 子页，FINAL33 曾把 ProRes 行放回 VFT 但仍冻结。
- FINAL29–33：Log 持久化 text_w 占位地址未替换 → 空指针读，VFT 冻结；FINAL34 移除持久化后 VFT 页真机确认不卡。
- FINAL34：VFT 页不卡；选 ProRes LT 后高亮仍回 HQ。
- FINAL35：加入 ProRes LT/Proxy 行与当前行高亮；真机确认可选/高亮，H.265 10-bit、Log 三档、60%/20% 码率正常；Open Gate 未生效；ProRes LT/Proxy 只是封装标签。
- FINAL36–38：HN35 缓冲满续拍、HN48 Detection 60/s、744 变体等仅静态/离线验证，未收入本工具。
- 完整真机死机/冻结记录（含操作步骤、现象、恢复方式、根因与来源）见 [docs/REAL_DEVICE_FREEZES.md](docs/REAL_DEVICE_FREEZES.md)。

## 7. 开发资料与源码

想自己复现、修改或继续移植，请看 **[DEVELOPMENT.md](DEVELOPMENT.md)**（完整开发流程）和 **[dev/README.md](dev/README.md)**（快速开始）。

- 功能源码与生成器在 `dev/src/`：预拍摄 payload C 源码、Open Gate/H.265/ProRes/Log/AF 的生成脚本与报告、qmenu 自动化测试；目录说明见 [dev/src/README.md](dev/src/README.md)。
- 实际应用的字节补丁在 `dev/features/final35/`；构建工具在 `dev/tools/`；地址/指针映射在 `dev/maps/`。
- **Open Gate 实验修复**：`dev/features/final40_ogtest/`（qemu 已验证，真机待测；不随稳定工具分发），说明见 [dev/docs/OPEN_GATE_OGFIX_2026-12-23.md](dev/docs/OPEN_GATE_OGFIX_2026-12-23.md)。
- 历史开发交接（地址/结构/失败记录最全）见 [dev/docs/HANDOFF_2026-12-22.md](dev/docs/HANDOFF_2026-12-22.md)。
- 稳定版仍然只有一个：**FINAL35**；实验版只存在于 `dev/`，不会进入工具的发布产物。

---

## 8. 许可与声明

- 代码/脚本/补丁：MIT（见 `LICENSE`）。
- 本仓库不包含尼康固件；官方固件版权归尼康所有，请通过官方渠道获取。
- 本项目为社区非官方项目，与 Nikon 无关联；刷机风险自担。

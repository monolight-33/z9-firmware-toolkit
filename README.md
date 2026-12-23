# Z9 Firmware Toolkit

**Nikon Z9 C5.32 民间固件打包工具 · 唯一稳定版 FINAL39_CLEAN（真机验证）**

![stable](https://img.shields.io/badge/stable-FINAL39__CLEAN-brightgreen) ![base](https://img.shields.io/badge/base-Z9%20C5.32-blue) ![license](https://img.shields.io/badge/license-MIT-green)

> 本仓库**只保留一个版本：FINAL39_CLEAN**。
> 工具只分发差异补丁（patch）与脚本，**不包含、不分发任何尼康固件代码**；需要你自备官方 Z9 5.32 固件（见 [使用说明.md](使用说明.md)）。
> 官方固件版权归尼康所有；刷机有风险，请保留官方固件用于回退。

仓库地址（不变）：<https://github.com/monolight-33/z9-firmware-toolkit>

---

## 1. FINAL39_CLEAN 是什么

以官方 **Nikon Z9 C5.32** 为底座，在真机已验证的 v3 底座（C15/C30 RAW 预拍）和 FINAL27_AF（五类 AF 模型 + Log 三档）基础上，加入 H.265 五档码率、Open Gate N-RAW 3:2 / 4.1K 3:2 帧尺寸行，并做了两轮真机卡死问题修复后得到的**稳定版**。

它不是“功能最多”的实验版：凡是会导致真机卡死、或尚未通过真机验证的实验性功能（ProRes LT/Proxy、HN35 缓冲满续拍、HN48 Detection 60/s、Log 持久化）都**不包含**。

### 已真机确认

| 项目 | 状态 | 说明 |
|---|---|---|
| 进入 VIDEO RECORDING MENU → Video file type | ✅ 不卡 | FINAL34 真机确认；FINAL39 沿用同一结构 |
| H.265 10-bit 录制 | ✅ 正常 | 原厂行 + 五档行均可录 |
| Log 三档画面 | ✅ 正常 | N-Log / S-Log3 / Log3G10；H.265 10-bit 4K/8K 样本验证曲线与色域 |
| H.265 五档码率 | ✅ 部分实测 | 8K30 10-bit：60% = 225.4 Mbps、20% = 77.7 Mbps，比例约 2.90×（标称 3×） |
| 五类 AF 优化模型 | ✅ 出框 5/5 | 人 / 动物 / 鸟 / 车 / 飞机均能识别；未做原厂 vs 优化 A/B 量化 |
| C15 / C30 RAW 预拍 | ✅ 底座验证 | v3 底座真机确认可用 |
| 原厂 ProRes 422 HQ | ✅ 保留原厂行/流程 | 未修改 ProRes 编解码器；本次未单独录制复测 |

### 未验证 / 已知限制

- **Open Gate N-RAW 3:2（8.3K / 4.1K 3:2）**：真机菜单行可见，但实际录制文件与回放**尚未验证**；另外 4.1K 120p/100p 的 3:2 标签与几何共享串，可能也变成 3:2，属已知风险。
- **H.265 五档重开光标**：选完 60% 等档位后重开 Video file type 页，高亮仍落在原厂 H.265 10-bit 行（设置里 tier 仍保留，重新选五档行即可）；本次未加当前行高亮钩子。
- **Log 元数据**：成像曲线与色域矩阵已生效，但文件容器元数据仍是 **bt709 / 无 NCDT**；View Assist、回放 Log 标签、档位持久化都没做（重启后需要重新选 Log）。
- **H.265 8-bit + Log**：Log 需要 10-bit；H.265 8-bit 下选 N-Log/S-Log3 可能被相机拒绝，属原厂约束，请切到 H.265 10-bit 再选 Log。
- 摘要/页面标题：视频菜单 Video file type 摘要只显示格式级 “ProRes / H.265 10-bit” 等，不显示具体档位。
- 刷机有变砖风险，作者不承担任何责任；刷前请确认你有官方 5.32 恢复路径。

---

## 2. 功能清单（全）

### 2.1 视频录制

- **原厂 ProRes 422 HQ**：保留原厂菜单位置、行与流程，未加入 LT/Proxy。
- **H.265 五档码率**：Video file type 页追加 5 行：
  - H.265 100%
  - H.265 60%
  - H.265 45%
  - H.265 30%
  - H.265 20%
  - 每一档有独立码率表（按原厂 45 行表缩放：100/60/45/30/20%），H.265 10-bit 下生效。
- **H.265 档位选择**：选中档位时通过设置 0x06000F0E 侧信道写入 tier；原厂 H.265 10-bit 行映射回 100% 档；重启后档位可能回到原厂 10-bit 行，属预期。
- **Open Gate N-RAW 3:2**：Frame size/frame rate 页追加 8.3K（8256×5504）30p/25p/24p 与 4.1K 3:2 行（菜单行可见；录制/回放未验证）。
- **4.1K 3:2 几何/码率表**：N-RAW 与 ProRes RAW HQ 相关的 4140×2330 → 4140×2760 行几何及码率表修正（Open Gate 4.1K 3:2 路线；实际录制未验证）。
- **N-RAW 动态 HDR / 行标签 / 槽位菜单**：配套 Open Gate N-RAW 行使用的标签、动态 HDR、帧尺寸页菜单扩展。

### 2.2 Log

- 视频菜单末尾新增 **Log settings** 子页，三档可选：
  - **N-Log**
  - **S-Log3 / S-Gamut3.Cine**
  - **Log3G10 / REDWideGamutRGB**
- 选中后底层写 Tone mode（0x06000F32 = 1）并设置状态字节 0xA0FFFD300；5 个成像钩子（tone_force、rgb、nlg、m2、m1）接管画面。
- 真机 7 段 H.265 10-bit 样本验证：
  - S-Log3 10-bit 黑位约 95、18% 灰约 420、顶部约 993；
  - Log3G10 顶部平台约 771（对应 24693/32）；
  - N-Log 黑位约 128、顶约 1022；
  - 同场景反推：S-Log3 走 S-Gamut3.Cine 方向，Log3G10 走 REDWideGamutRGB 方向，多数误差 ≤10%。
- **限制**：仅当次开机有效（重启需重选）；容器元数据仍 bt709；无 View Assist/回放标签；Log 持久化因真机冻结已移除。

### 2.3 对焦（AF 优化模型）

等长替换 7 组模型数据（不修改推理代码/菜单/AF 流程）：

| 模型 | 替换区域 | 大小 |
|---|---|---:|
| PCNNP700（人物） | 0x41100F0 | 1,300,972 B |
| PCNNP740（动物） | 0x42D00B0 | 1,165,636 B |
| PCNNP744（鸟类，V4） | 0x43F00B0 | 1,543,726 B |
| PCNNP750（车辆，CAL） | 0x45700B0 | 1,130,110 B |
| PCNNP754（飞机） | 0x46900B0 | 1,540,550 B |
| QDATA Animal V2 | 0x1C6D8F0 | 1,083,248 B |
| QDATA Vehicle V2 | 0x1B6EF40 | 1,042,864 B |

- 真机确认五类主体都能出框（5/5）。
- 不包含 HN48 Detection 60/s、不包含 744 V3_CAL/V3 变体、不包含 Z8 的 BIRDNP/FACENP 新模型。

### 2.4 预拍摄（C15 / C30 RAW）

- **C15 / C30 RAW 预拍（HE / HE★）**：v3 底座自带（移植自 Z8 v0.5.0 源码的 Z9 版），C15/C30 在真机确认可用。
- 支持 RAW / RAW+JPEG / JPEG；C15/C30 预拍照片正常落卡（以 v3 底座真机验证为准）。
- **flash_fix_b3（预拍闪屏修复 B3）**：抑制预拍/提交过程中的 604/605/606/6F10 通知、commit#1 前后夹门控；它必须与整套预拍/视频特征同包，不能单独使用。
- 预拍 payload 位于 eg 0x408C2570–0x408CF7BC，自带上界 0x408CF900；本工具的特征把它扩展到 0x40C00000 并加上其他 cave。
- **不包含**：HN35 缓冲满续拍、C60/C120 RAW 预拍、C20/CH20 预拍、Turbo RAW 等实验功能。

### 2.5 其他

- 版本标签：产物显示 **Ver.05.32.00**，模块名 eg1990/li1990 为 053200，文件名 **Z_9_0532.bin**（刷机文件名必须是它）。
- 结构：容器 SHA-1 签名/CRC/模块长度保持完整；与 FINAL27_AF 相比只多出视频/帧尺寸/log 相关补丁，不修改 ex 启动模块。

---

## 3. 使用方法

### 3.1 推荐：Windows 图形界面（无需 Python）

1. 解压发布包，准备好自己的官方 `Z_9_0532.bin`（101,846,611 字节，SHA-256 `2f13e75d…1d81`）。
2. 双击 `run_gui.bat`。
3. 点“选择原厂固件…”选中官方 `Z_9_0532.bin`（若把官方固件放在 `official\Z_9_0532.bin`，工具启动时会自动识别并校验）。
4. 点击 **生成并校验**，成功后在 `out\Z_9_0532.bin` 得到成品（SHA-256 `cd3ee94a…a99f`）。
5. 把 `out\Z_9_0532.bin` 复制到存储卡根目录，按尼康正常固件升级流程刷机。

### 3.2 命令行（Python 3.10+）

```bat
:: 自备官方固件
python build.py Z_9_0532.bin --out out\Z_9_0532.bin

:: 官方固件放在 official\Z_9_0532.bin 时可省略路径
python build.py --out out\Z_9_0532.bin

:: 或使用 Tkinter GUI
python gui.py
```

旧版 `--mode` 参数仍可传 `--mode final39`，但本工具只提供这一个版本。

更完整的图文步骤、刷机与回退说明见 **[使用说明.md](使用说明.md)**。

### 3.3 校验值

| 文件 | 大小 | SHA-256 |
|---|---:|---|
| 官方 Z9 C5.32（输入） | 101,846,611 B | `2f13e75d38cd5b65da5b1f21a7828bc8a65ab17dc4c1b435b040ee62d2ed1d81` |
| FINAL39_CLEAN（输出） | 101,846,611 B | `cd3ee94acfddc7d3dea53fef797c5e2ea7f3480d07305288c13bc79f01c5a99f` |
| FINAL39 eg payload | 81,823,629 B | `2ac38b8d0848aab2bc830217438df6e5a18bca7c0328f9d47bd4e97d2de22d5c` |
| `final39.patch.gz` | 8,961,259 B | `202a9e7c9fc498c68b37a5c05ece53ed163629ea832027e13ae0f2caecf19ced` |
| 容器头 SHA-1 | — | `017b895c7207426a73b5d9c7bb44723bfb7281fa` |

工具内已内置校验：输入不是官方 C5.32 会拒绝生成；输出 SHA-256 不匹配会自动删除并报错。

---

## 4. 目录结构

```text
build.py                 命令行构建（唯一稳定版 FINAL39）
gui.py                   Tkinter GUI（跨平台，Python 3.10+）
z9patch.py               补丁格式、官方校验、输出校验
Z9_Toolkit_GUI.ps1       Windows Forms GUI（PowerShell 5.1+，无需 Python）
run_gui.bat              双击启动 Windows GUI
tools/z9patch.ps1        PowerShell 补丁核心（纯 .NET）
patches/final39.patch.gz 官方 5.32 → FINAL39 差异补丁（只含新字节）
patches/manifest.json    版本/哈希/功能/验证清单
docs/STATUS.md           当前状态与回退
docs/DELIVERY_FINAL39.md 详细交付说明与验证记录
docs/PROGRESS_2026-12-22.md  公开进度表（逐项标注真机/离线）
dev/                     开发资料包：base_v3 补丁、FINAL39 features、工具、地址映射、历史报告
（可选）official/Z_9_0532.bin  你自己放置的官方 Z9 C5.32 固件，用于自动识别，不随仓库分发
```

---

## 5. 回退

1. 刷回官方 **Z9 C5.32**（`Z_9_0532.bin`，SHA-256 `2f13e75d…1d81`）。
2. 或刷回旧版已验证基线 **FINAL27_AF**（镜像在本地归档；不在本仓库分发）。
3. 刷机中途不要断电；保留官方固件与读卡器。

---

## 6. 历史与失败记录（为什么只有 FINAL39）

- FINAL29：动态标签 S_LABEL 破坏调用者 x0 → VFT / Frame size 真机冻结。
- FINAL30：去掉 S_LABEL + H.265 当前行钩子后，Video file type 页恢复不卡。
- FINAL32/33：ProRes 自建子页 / 关闭序列导致“录制规格”冻结，已移除。
- FINAL34：移除 Log 持久化后，真机确认 Video file type 页不卡；但 ProRes LT/Proxy 只写 grade 未写 format 且高亮回 HQ，并带来回放异常风险。
- FINAL35：新增 ProRes LT/Proxy 行 + 当前行高亮，仅 qemu 验证，未真机。
- FINAL36–38：叠加 HN35 缓冲满续拍、HN48 Detection 60/s（门控）等实验功能，仅离线/Unicorn 验证，未真机。
- FINAL39：移除整个 ProRes LT/Proxy 组和 ProRes 四字节/解析钩子，保留 H.265 五档、Log 三档、AF 模型、预拍、Open Gate 菜单行；真机确认 H.265 10-bit + Log 三档 + 60%/20% 码率正常，成为本仓库唯一稳定版。

完整细节见 `docs/PROGRESS_2026-12-22.md` 与 `docs/DELIVERY_FINAL39.md`。

---

## 7. 许可与声明

- 代码/补丁/脚本：MIT License（见 `LICENSE`）。
- 本仓库不包含任何尼康固件；`official/Z_9_0532.bin` 仅可能由用户自行放置用于校验，官方固件版权归尼康所有。
- 本项目与尼康无关联；刷机风险自担。

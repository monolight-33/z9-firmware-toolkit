# Z9 Firmware Toolkit

面向 Nikon Z9（C5.32）的社区功能打包工具：用户自备官方 `Z_9_0532.bin`，工具只应用「差异补丁」生成修改版固件，**不包含、不分发尼康原厂固件**。

> 非尼康官方项目，与 Nikon 无关联。刷机有变砖风险；请仅在理解风险、并准备好官方固件回退的前提下自用。

当前工具版本：**v1.2.0（2026-12-22）**。本版把真正上过机的 **FINAL34**、**FINAL27_AF** 加入补丁模式，并在 Release 提供包含官方 C5.32 固件的完整便携包（`official/Z_9_0532.bin`）；仓库源码和补丁包本身仍不含固件。

---

## 支持的原厂固件（必须完全匹配）

| 项目 | 值 |
|---|---|
| 文件名 | `Z_9_0532.bin`（Nikon Z9 官方 C5.32） |
| 大小 | 101,846,611 字节 |
| SHA-256 | `2f13e75d38cd5b65da5b1f21a7828bc8a65ab17dc4c1b435b040ee62d2ed1d81` |

从 v1.2.0 起，Release 的 `z9-toolkit-v1.2.0-with-official.zip` 完整便携包已内含官方 `Z_9_0532.bin`（位于 `official\Z_9_0532.bin`），GUI/CLI 会自动识别并校验；仓库本身、`z9-toolkit-v1.2.0.zip` 补丁包和旧版 v1.1.0 不含固件。工具会先校验大小与 SHA-256；不匹配会直接拒绝，不写入任何文件。

## 可生成的版本

| 模式 | 名称 | 输出 SHA-256 | 真机状态 / 说明 |
|---|---|---|---|
| `final34` | **真机验证版 FINAL34（最后上机的版本）** | `59463712dcce5193681f4a6867113cb34b3c7597a170455bc682bc58bb320e38` | 最后上机：Video file type 页确认不卡；选 ProRes LT/Proxy 后当前行高亮仍会回 HQ；ProRes 录制修复未真机反馈 |
| `final27_af` | **真机验证版 FINAL27_AF（AF/Log/预拍）** | `03477ccb88578b73d84e57a7cf1658db3f22ae885578c2e4795786aaa532a1e1` | 真机验证最充分：五类 AF 5/5、Log 三档曲线/色域、C15/C30 RAW 预拍；含早期视频格式菜单，但新格式选中会回滚 |
| `stable` | **离线候选 FINAL35（未真机反馈）** | `d4db760c7bb625fadbe06952b614380f720d4049b3b57b96ce0309d9f1a275d3` | FINAL34 + ProRes LT/Proxy 当前行高亮修复 + H.265 五档；仅 qemu/静态验证通过 |
| `experimental` | **实验版 FINAL38（未真机验证）** | `0b90858664207ca70aa23c05fccf75d30dbc7855bf2018044cac7c6d760d753c` | FINAL35 + HN35 缓冲满续拍 + HN48 Detection 60/s（门控）；实验性，有崩溃/异常风险 |

四种输出大小均为 101,846,611 字节，版本号显示 `Ver.05.32.00`。命令行与图形界面默认选中 `final34`（最后上机的版本）。

> **开发进度与真机验证状态（2026-12-22）**：[docs/PROGRESS_2026-12-22.md](docs/PROGRESS_2026-12-22.md) 逐项标注「真机已验证 / 仅 qemu / 仅静态 / 未做」。摘要：FINAL35、FINAL36、FINAL37、FINAL38 均未收到真机反馈；最后真机反馈在 FINAL34；真机验证最充分的是 FINAL27_AF。

### 真机验证版 FINAL34 / FINAL27_AF

- **FINAL34**（最后上机）：在 FINAL27_AF 基础上加入 Video file type 17 行（ProRes 422 LT / Proxy、H.265 五档）、非持久化 Log 三档等；移除 Log 持久化后，真机确认进入 Video file type 页不卡。已知问题：选 ProRes LT/Proxy 后重开页面高亮仍回到 ProRes 422 HQ（FINAL35 在 qemu 中修复，但 FINAL35 本身未真机反馈）。
- **FINAL27_AF**（真机验证最充分）：五类 AF 优化模型真机识别 5/5；N-Log / S-Log3 / Log3G10 三档成像曲线与色域矩阵有 7 段真机样本支持；底座 C15/C30 RAW 预拍真机验证过。已知问题：早期视频格式菜单中选 ProRes LT/Proxy、H.265 新档位会回到原格式。
- 两者都不包含 Log 持久化（重启后需重新选择 Log 档位）；Log 元数据仍为 bt709，没有 View Assist / 回放标签。

### 离线候选 FINAL35 包含什么

- **ProRes 422 LT / Proxy**：Video file type 页新增两行；选中后写入格式与档位侧信道，重开页面高亮正确。
- **H.265 五档**：100% / 60% / 45% / 30% / 20%（含各自码率表）；重开页面高亮对应档位。
- **Log 三档**：N-Log、S-Log3 / S-Gamut3.Cine、Log3G10 / REDWideGamutRGB（**仅当次开机有效，不持久化**；成像曲线/色域矩阵有真机样本支持，文件元数据仍为 bt709）。
- **AF 优化模型**：五类主体检测 PCNNP 优化模型 + QDATA 自动飞机/车辆模型（等长模型数据替换，不改 AF 流程）。
- **Open Gate N-RAW**：3:2 8.3K、4.1K 3:2 及 N-RAW 档位相关支持。
- 其他：闪灯修正等既有补丁。

### 实验版 FINAL38 额外包含什么

- **HN35 缓冲满续拍**：C15/C30、RAW 或 RAW+JPEG 下，缓存满后继续以卡速拍摄直到松开快门（只保存被选中的帧）。
- **HN48 Detection 60/s**：主体检测状态选择器加半按门控（2 秒无调用/计数器回退自动回原厂）。
- 以上来自 Z8 上游逆向移植，**Z9 真机未验证**；qemu 只能验证启动与菜单回归，无法验证连拍/检测帧率。

## 使用方法（Windows，无需 Python）

1. 解压完整便携包（内含 `official\Z_9_0532.bin`）或补丁包/克隆本仓库。
2. 双击 `run_gui.bat`（调用系统自带 Windows PowerShell + WinForms，界面与常见打包工具类似）。
3. 完整便携包会自动填入并校验内置官方固件；若使用补丁包，点击「选择原厂固件…」选择官方 `Z_9_0532.bin`，界面自动校验 SHA-256。
4. 选择版本（默认「真机验证版 FINAL34（最后上机的版本）」；另有 FINAL27_AF、离线候选 FINAL35、实验版 FINAL38）。
5. 点击「生成并校验」；输出在 `out\Z_9_0532.bin`，界面显示输出 SHA-256。

也可以直接运行 `Z9_Toolkit_GUI.ps1`（`powershell -ExecutionPolicy Bypass -File Z9_Toolkit_GUI.ps1`）。需要 Windows PowerShell 5.1 或更高（Windows 10/11 自带）。

### 命令行 / 其他平台

需要 Python 3.10+（仅用标准库）：

```bash
# 真机验证版 FINAL34（最后上机的版本，默认）
python build.py Z_9_0532.bin --mode final34 --out out/Z_9_0532.bin

# 真机验证版 FINAL27_AF（AF/Log/预拍）
python build.py Z_9_0532.bin --mode final27_af --out out/Z_9_0532.bin

# 离线候选 FINAL35（未真机反馈）
python build.py Z_9_0532.bin --mode stable --out out/Z_9_0532.bin

# 实验版 FINAL38（未真机验证）
python build.py Z_9_0532.bin --mode experimental --out out/Z_9_0532.bin

# 列出全部模式
python build.py --list
```

Python 图形界面（需要 tkinter）：`python gui.py`。若当前目录存在 `official/Z_9_0532.bin`，CLI 和两种 GUI 都会自动填入并校验，无需再手选。

## 开发资料（dev/，2026-12-23 起）

仓库新增 [`dev/`](dev/README.md) 目录，开放复现所需的公开研究资料与工具（**不含官方固件**）：

- `dev/patches/base_v3.patch.gz`：官方 C5.32 → base v3 底座（真机验证过 C15/C30 RAW 预拍）的补丁；
- `dev/features/`：FINAL35 的 14 个 feature JSON 与 HN35/HN48 实验 feature；
- `dev/tools/`：`build_dev.py` 一键从官方固件复现 FINAL35/36/37/38；另有 `gate.py`、`apply_patch.py`、`build_all.py` 及页面/字符串/密钥/反汇编工具；
- `dev/maps/` 与 `dev/docs/`：地址映射、菜单/字符串机制、ProRes/Log/H.265/AF/预拍/HN35/HN48 报告与失败记录。

复现入口：`python3 dev/tools/build_dev.py /path/Z_9_0532.bin --variant final35 --out out.bin`（Python 3.10+ 标准库）。详见 [dev/README.md](dev/README.md) 与 [dev/docs/INDEX.md](dev/docs/INDEX.md)。


## 刷机提示

1. 把生成的 `Z_9_0532.bin` 复制到存储卡根目录（卡根只保留这一个 `.bin`，避免相机识别混乱）。
2. 相机菜单进入固件更新，按提示刷入并等待完成，**不要中途断电**。
3. **保留官方 Z_9_0532.bin**（以及可用的旧版稳定固件）用于回退。
4. 刷机文件名必须是 `Z_9_0532.bin`。

## Release 资产（v1.2.0）

- `z9-toolkit-v1.2.0.zip`：工具 + 补丁，**不含官方固件**。
- `z9-toolkit-v1.2.0-with-official.zip`：工具 + 补丁 + `official/Z_9_0532.bin`（官方 Nikon Z9 C5.32），开箱即用。
- `Z_9_0532.bin`：单独提供的官方 Nikon Z9 C5.32 固件（SHA-256 见上），仅供刷机配套/回退使用；版权归尼康，请遵守尼康软件许可。

## 校验与测试记录（2026-12-22，工具 v1.2.0）

- 官方 5.32 基线 SHA-256 校验：通过。
- 补丁由官方镜像与目标镜像逐字节 diff 生成，只保存变化字节（不保存原厂旧字节）：
  - `final34`：750 个差异区间，8,963,253 字节新数据，补丁 8,962,965 B，sha256 `5cce21d542b674f4896d72830a3d7df1cebc12451047cab9a7ba66d5f97e3664`。
  - `final27_af`：758 个差异区间，8,965,249 字节新数据，补丁 8,965,268 B，sha256 `ca6bb71c4327c91bcaa7e131b1d991e83d0b7c4757525e3ef9cb257167a2c19a`。
  - `stable`：752 个差异区间，8,963,428 字节新数据，补丁 8,963,165 B，sha256 `7c7804e57bfb16bec99b47b8abfd55ebe33728abf27b6a5999b729a60fc2df72`。
  - `experimental`：758 个差异区间，8,964,180 字节新数据，补丁 8,963,927 B，sha256 `616806b01e8ee79374745ffdaf27e5b6ba25b4a2ebeec28ed7601345573faa28`。
- 输出校验：Python CLI 与 Windows PowerShell 核心函数（`tools/z9patch.ps1`）对四种模式均生成字节完全一致的输出，SHA-256 与上表一致；输出大小均为 101,846,611 B。
- 内置固件自动识别：完整便携包目录内含 `official/Z_9_0532.bin` 时，`build.py` 省略官方路径参数会自动使用它；两种 GUI 启动时自动填入并通过 SHA-256 校验。
- 结构/签名：`verify_image` 对 FINAL34 / FINAL35 / FINAL38 均 PASS（41 处校验、25 分支落点、3 处 `Ver.05.32.00`、header SHA-1 正确）；FINAL27_AF 为此前真机验证镜像。
- 真机状态：
  - FINAL27_AF：真机确认五类 AF 5/5、Log 三档曲线/色域有样本、C15/C30 RAW 预拍可用；新增视频格式选中会回滚。
  - FINAL34：真机确认进入 Video file type 页不再卡死；选 ProRes LT 后重开页面高亮仍回 HQ。
  - FINAL35：未收到真机测试反馈；ProRes LT/Proxy 是否真正录出对应码流、H.265 档位实际码率、Log 三档成像仍需真机验证。
  - FINAL38：HN35/HN48 完全未经真机验证。

## 已知限制与风险

- **变砖风险**：非官方固件可能导致无法开机、菜单卡死、看门狗重启等；务必先准备官方固件与可回退版本。
- **FINAL34 的 LT/Proxy 高亮**：能选中并写入 format=4 + grade 侧信道，但重开页面当前行仍按 format 映射到 ProRes HQ 行；FINAL35 修了高亮但未真机验证。
- **FINAL27_AF 的视频格式**：早期实现只写档位、不写 format，选新格式会回到原格式；需要视频格式修复请用 FINAL34/FINAL35，但注意它们各自的未验证项。
- **ProRes 编码器**：Z9 原厂没有 Z8 式的 ProRes 档位入口；本补丁做了封装 fourcc/名字/码率/解析器和设置侧信道，真实硬件码流是否为 LT/Proxy 尚未真机确认。
- **Log 持久化**：已搁置（此前的持久化实现会让文件类型页冻结/重启，根因已定位为占位地址未替换）。Log 三档仅当次开机内有效，重启回默认。
- **Log 元数据**：MOV/HEVC 容器色彩标记仍为 bt709；FCP/Resolve 等需手动指定输入色彩空间/Log 曲线；View Assist/回放标注未移植。
- **实验版**：HN35/HN48 属于 Z8 上游功能的 Z9 静态移植，可能影响连拍/AF/发热/稳定性；不建议日常使用。
- 纯补丁包与源码仓库不包含尼康官方固件（完整便携包在 Release 单独提供）；`dev/` 中的键/签名数据仅用于容器校验与重封装。补丁为面向互操作性的用户自备固件修改数据。请遵守当地法律与尼康软件许可；因使用本工具产生的任何后果由使用者承担。

## 目录结构

```text
Z9_Toolkit_GUI.ps1       Windows 图形界面（WinForms，无 Python 依赖）
run_gui.bat              双击启动器
tools/z9patch.ps1        PowerShell 补丁核心
z9patch.py               Python 补丁核心
build.py                 Python 命令行
gui.py                   Python tkinter 图形界面
patches/final34.patch.gz
patches/final27_af.patch.gz
patches/final35_stable.patch.gz
patches/final38_experimental.patch.gz
patches/manifest.json    版本、补丁、输出哈希清单
official/Z_9_0532.bin   官方 C5.32 固件（仅完整便携包内含，仓库不存放）
docs/                    交付说明与状态文档
dev/                     开发资料包（补丁/feature/工具/映射/报告，不含官方固件）
```

## 致谢

社区研究（仅列出公开项目）：
- XinmiaoZhao / NikonFirmwarePatch 与 Born2Ski / NikonFirmwarePatch（Z8 4.x 功能、HN35/HN48 思路）
- WonderLantern / z9-qemu、Fenestra（Z9 模拟器与运行环境研究）
- novaglow577-arch / nikon-z9-0532、s3lemming / z9-firmware-patch 等 Z9 社区工作
- expeed7 AF 优化模型与 South-Bridge / PIPA12344 等社区模型/工具

本项目只分发打包脚本与差异补丁；原厂固件请支持正版。


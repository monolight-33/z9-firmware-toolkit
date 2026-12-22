# Z9 Firmware Toolkit

面向 Nikon Z9（C5.32）的社区功能打包工具：用户自备官方 `Z_9_0532.bin`，工具只应用「差异补丁」生成修改版固件，**不包含、不分发尼康原厂固件**。

> 非尼康官方项目，与 Nikon 无关联。刷机有变砖风险；请仅在理解风险、并准备好官方固件回退的前提下自用。

---

## 支持的原厂固件（必须完全匹配）

| 项目 | 值 |
|---|---|
| 文件名 | `Z_9_0532.bin`（Nikon Z9 官方 C5.32） |
| 大小 | 101,846,611 字节 |
| SHA-256 | `2f13e75d38cd5b65da5b1f21a7828bc8a65ab17dc4c1b435b040ee62d2ed1d81` |

请从尼康官网/官方渠道获取。工具会先校验大小与 SHA-256；不匹配会直接拒绝，不写入任何文件。

## 可生成的版本

| 模式 | 名称 | 输出 SHA-256 | 说明 |
|---|---|---|---|
| `stable` | **FINAL35（qemu 稳定线；真机待反馈）** | `d4db760c7bb625fadbe06952b614380f720d4049b3b57b96ce0309d9f1a275d3` | 当前稳定线；离线 qemu 回归通过；文件类型页在 FINAL34 已真机确认不卡，FINAL35 仅增加选中行高亮修正（FINAL35 本身未真机验证） |
| `experimental` | **FINAL38（未真机验证）** | `0b90858664207ca70aa23c05fccf75d30dbc7855bf2018044cac7c6d760d753c` | FINAL35 + HN35 缓冲满续拍 + HN48 Detection 60/s（带门控）；实验性，有崩溃/异常风险 |

两个输出大小均为 101,846,611 字节，版本号显示 `Ver.05.32.00`。

> **开发进度与真机验证状态（2026-12-22）**：[docs/PROGRESS_2026-12-22.md](docs/PROGRESS_2026-12-22.md) 逐项标注「真机已验证 / 仅 qemu / 仅静态 / 未做」。摘要：FINAL35、FINAL36、FINAL37、FINAL38 均未收到真机反馈；最后真机反馈在 FINAL34（VFT 页不卡，但选 LT 后高亮回到 HQ）；真机验证最充分的是 FINAL27_AF。

### 稳定版 FINAL35 包含什么

- **ProRes 422 LT / Proxy**：Video file type 页新增两行；选中后写入格式与档位侧信道，重开页面高亮正确。
- **H.265 五档**：100% / 60% / 45% / 30% / 20%（含各自码率表）；重开页面高亮对应档位。
- **Log 三档**：N-Log、S-Log3 / S-Gamut3.Cine、Log3G10 / REDWideGamutRGB（**仅当次开机有效，不持久化**；成像曲线/色域矩阵真机抽样验证有效，文件元数据仍为 bt709）。
- **AF 优化模型**：五类主体检测 PCNNP 优化模型 + QDATA 自动飞机/车辆模型（等长模型数据替换，不改 AF 流程）。
- **Open Gate N-RAW**：3:2 8.3K、4.1K 3:2 及 N-RAW 档位相关支持。
- 其他：闪灯修正等既有补丁。

### 实验版 FINAL38 额外包含什么

- **HN35 缓冲满续拍**：C15/C30、RAW 或 RAW+JPEG 下，缓存满后继续以卡速拍摄直到松开快门（只保存被选中的帧）。
- **HN48 Detection 60/s**：主体检测状态选择器加半按门控（2 秒无调用/计数器回退自动回原厂）。
- 以上来自 Z8 上游逆向移植，**Z9 真机未验证**；qemu 只能验证启动与菜单回归，无法验证连拍/检测帧率。

## 使用方法（Windows，无需 Python）

1. 解压/克隆本仓库。
2. 双击 `run_gui.bat`（调用系统自带 Windows PowerShell + WinForms，界面与常见打包工具类似）。
3. 「选择原厂固件…」选择官方 `Z_9_0532.bin`，界面自动校验 SHA-256。
4. 选择「稳定版 FINAL35」或「实验版 FINAL38」。
5. 点击「生成并校验」；输出在 `out\Z_9_0532.bin`，界面显示输出 SHA-256。

也可以直接运行 `Z9_Toolkit_GUI.ps1`（`powershell -ExecutionPolicy Bypass -File Z9_Toolkit_GUI.ps1`）。需要 Windows PowerShell 5.1 或更高（Windows 10/11 自带）。

### 命令行 / 其他平台

需要 Python 3.10+（仅用标准库）：

```bash
# 稳定版（推荐）
python build.py Z_9_0532.bin --mode stable --out out/Z_9_0532.bin

# 实验版
python build.py Z_9_0532.bin --mode experimental --out out/Z_9_0532.bin
```

Python 图形界面（需要 tkinter）：`python gui.py`。

## 刷机提示

1. 把生成的 `Z_9_0532.bin` 复制到存储卡根目录（卡根只保留这一个 `.bin`，避免相机识别混乱）。
2. 相机菜单进入固件更新，按提示刷入并等待完成，**不要中途断电**。
3. **保留官方 Z_9_0532.bin**（以及可用的旧版稳定固件）用于回退。
4. 刷机文件名必须是 `Z_9_0532.bin`。

## 校验与测试记录（2026-12-19）

- 官方 5.32 基线 SHA-256 校验：通过。
- 补丁生成：FINAL35（752 个差异区间，8,963,428 字节新数据）、FINAL38（758 个差异区间，8,964,180 字节新数据）；补丁只保存变化字节，不保存原厂旧字节。
- 输出校验：Windows PowerShell GUI、PowerShell 核心函数、Python CLI 三条路径实测均生成字节完全一致的输出，SHA-256 与上表一致。
- 结构/签名：`verify_image` 对 FINAL35 / FINAL38 均 PASS（41 处校验、25 分支落点、3 处 `Ver.05.32.00`、header SHA-1 正确）。
- qemu 菜单回归：
  - FINAL35：选 ProRes 422 LT → `format=4, grade=3`，重开 Video file type 高亮 LT；Proxy 与 H.265 60% 同样回归通过；Frame size 页正常打开。
  - FINAL38：启动进入 PHOTO SHOOTING MENU；ProRes LT 回归通过。
- 真机状态：
  - FINAL34（FINAL35 基础）真机确认进入 Video file type 页不再卡死。
  - FINAL35 未收到真机测试反馈；ProRes LT/Proxy 是否真正录出对应码流、H.265 档位实际码率、Log 三档成像仍需真机验证。
  - FINAL38 的 HN35/HN48 完全未经真机验证。

## 已知限制与风险

- **变砖风险**：非官方固件可能导致无法开机、菜单卡死、看门狗重启等；务必先准备官方固件与可回退版本。
- **ProRes 编码器**：Z9 原厂没有 Z8 式的 ProRes 档位入口；本补丁做了封装 fourcc/名字/码率/解析器和设置侧信道，真实硬件码流是否为 LT/Proxy 尚未真机确认。
- **Log 持久化**：已搁置（此前的持久化实现会让文件类型页冻结/重启，根因已定位为占位地址未替换）。Log 三档仅当次开机内有效，重启回默认。
- **Log 元数据**：MOV/HEVC 容器色彩标记仍为 bt709；FCP/Resolve 等需手动指定输入色彩空间/Log 曲线；View Assist/回放标注未移植。
- **实验版**：HN35/HN48 属于 Z8 上游功能的 Z9 静态移植，可能影响连拍/AF/发热/稳定性；不建议日常使用。
- 本工具不提供任何尼康固件或密钥；补丁为面向互操作性的用户自备固件修改数据。请遵守当地法律与尼康软件许可；因使用本工具产生的任何后果由使用者承担。

## 目录结构

```text
Z9_Toolkit_GUI.ps1       Windows 图形界面（WinForms，无 Python 依赖）
run_gui.bat              双击启动器
tools/z9patch.ps1        PowerShell 补丁核心
z9patch.py               Python 补丁核心
build.py                 Python 命令行
gui.py                   Python tkinter 图形界面
patches/final35_stable.patch.gz
patches/final38_experimental.patch.gz
patches/manifest.json    版本、补丁、输出哈希清单
docs/                    交付说明与状态文档
```

## 致谢

社区研究（仅列出公开项目）：
- XinmiaoZhao / NikonFirmwarePatch 与 Born2Ski / NikonFirmwarePatch（Z8 4.x 功能、HN35/HN48 思路）
- WonderLantern / z9-qemu、Fenestra（Z9 模拟器与运行环境研究）
- novaglow577-arch / nikon-z9-0532、s3lemming / z9-firmware-patch 等 Z9 社区工作
- expeed7 AF 优化模型与 South-Bridge / PIPA12344 等社区模型/工具

本项目只分发打包脚本与差异补丁；原厂固件请支持正版。

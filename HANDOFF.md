# 开发交接包（不含官方固件）

本包是把本仓库在 `main` 上的源码、补丁、地址/符号映射、功能生成器、qmenu 仿真脚本、开发文档与可直接复用的构建数据打包而成，**不包含任何尼康官方固件、改版固件成品、真机样本文件或 Ghidra 工程数据库**。

## 先看这三份

1. **[TOOLCHAIN.md](TOOLCHAIN.md)**：工具链一页纸——环境、上游项目、自建工具表、实际工作流、关键实证、最短命令。
2. **[DEVELOPMENT.md](DEVELOPMENT.md)**：完整开发流程——容器格式、地址基线、每个 feature 的设计/地址/字节、验证方法、失败教训。
3. **[dev/README.md](dev/README.md)**：目录结构、快速开始、每个文件/脚本的作用。

## 底座链

```text
尼康官方 Z9 C5.32 (Z_9_0532.bin)
  │ dev/patches/base_v3.patch.gz  （Z8 预拍摄 payload 重定位到 Z9，真机验证）
  ▼
base v3
  │ dev/features/final35/01..14  （14 个 feature JSON）
  ▼
FINAL35 稳定版
  │ dev/features/final40_ogtest/{05,15}（Open Gate 保持修复，qemu 验证）
  ▼
FINAL40_OGTEST 实验版
```

## 最短复现

需要自备官方 `Z_9_0532.bin`（101,846,611 B，SHA-256 `2f13e75d38cd5b65da5b1f21a7828bc8a65ab17dc4c1b435b040ee62d2ed1d81`）。

```bash
python3 dev/tools/build_dev.py /path/Z_9_0532.bin --variant final35 --out out/Z_9_0532.bin
python3 dev/tools/verify_image.py --image out/Z_9_0532.bin

# Open Gate 修复实验版
python3 dev/tools/build_dev.py /path/Z_9_0532.bin --variant final40_ogtest --out out/Z_9_0532.bin
```

预期哈希（SHA-256）：

- FINAL35：`d4db760c7bb625fadbe06952b614380f720d4049b3b57b96ce0309d9f1a275d3`
- FINAL40_OGTEST：`9598a1830ff14d1bc65b02946e9fb0f7203c98ef3ce7fe68f0b7ca91bf5b27f6`

## 包里有什么

- 根目录：README / 使用说明 / **TOOLCHAIN.md** / **DEVELOPMENT.md** / 打包 CLI（`build.py`、`z9patch.py`）与两套 GUI（Python + PowerShell / WinForms）。
- `patches/`：FINAL35 的差量补丁（`final35.patch.gz`）与 manifest。
- `dev/patches/`：base v3 的差量补丁（`base_v3.patch.gz`）。
- `dev/features/`：FINAL35 全部 14 个 feature JSON + FINAL40_OGTEST 覆盖（05/15）。
- `dev/src/`：所有功能生成器源码（Open Gate 菜单、H.265、ProRes、Log、AF、N-RAW 4.1K 3:2、预拍闪存修复、Open Gate 修复）、Z8 预拍 payload 的 C 源码与重定位/zig 编译脚本、完整 qmenu 菜单仿真框架。
- `dev/maps/` 与 `dev/nikon_key.json` / `dev/sig_z9.json`：AArch64 地址/符号映射、RAM 全局表、容器加密与签名元数据。
- `dev/tools/`：解密/重打包、补丁应用、多 feature 构建、门禁校验、验证、Ghidra/反汇编辅助、页面与字符串工具等。
- `dev/src/payload/precapture_z9.bin`：由本包 C 源码构建出的预拍 payload 二进制（33,757 B，不是官方固件，供构建脚本直接使用）。
- `MANIFEST_SHA256.txt`：包内每个文件的 SHA-256 清单。

## 不包含 / 需要私下另行获取

- 官方固件 `Z_9_0532.bin` 及任何改版固件成品（base v3 / FINAL27_AF / FINAL35 / FINAL40_OGTEST 等）。
- 真机拍摄的 MOV/NEF 样本。
- Ghidra 工程数据库（`.gpr`）不在包内；`gh_decomp.py` 已收录在 `dev/tools/`，关键函数地址列表见 TOOLCHAIN.md；真机死机记录见 `docs/REAL_DEVICE_FREEZES.md`。
- GitHub token、本地绝对路径、临时构建产物。

## 当前验证状态（截至 2026-12-24）

- **真机已验证**：C15/C30 RAW 预拍（base v3）；五类 AF 5/5；Log 三档成像曲线与色域矩阵（7 段 H.265 10-bit 样本）；H.265 五档可选，真机 8K30 10-bit 60% 225.41 Mbps / 20% 77.70 Mbps；ProRes 422 HQ 原厂行/流程；VFT 页不卡（FINAL34/35 线）。
- **仅离线/qemu 验证**：FINAL35 的 ProRes LT/Proxy 当前行高亮、H.265 档位持久化菜单显示、FINAL40_OGTEST 的 Open Gate 3:2 菜单保持（qemu step42 nsize=7/nfps=4，重开高亮 8256×5504 30p）。
- **实验/未上机**：FINAL40_OGTEST 真机 Open Gate 3:2 保持与实际 N-RAW 文件尺寸；HN35 满缓冲续拍；HN48 Detection 60/s；Log 持久化（因冻结已停用）；Log 元数据（仍 bt709，无 NCDT / View Assist / 回放标签）。
- **已知限制**：ProRes LT/Proxy 真机实际码流仍约 910 Mbps（编码核心未换）；视频菜单摘要仍按格式级显示，不显示 H.265 档位或 ProRes 档位；Open Gate 页头/摘要只显示 8.3K 30p，不区分 3:2 与 16:9。

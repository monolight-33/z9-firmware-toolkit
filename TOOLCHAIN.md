# 工具链与工作流一页纸（给接手开发者）

一句话：**官方 Z9 C5.32 二进制 + 上游 z9-qemu/Fenestra/NikonFirmwarePatch + 我们自建的补丁/生成器/qmenu/Ghidra 脚本**。
所有改动的最终事实来源是 `dev/features/final35/*.json` 与 `dev/features/final40_ogtest/*.json`（字节补丁），不是任何反编译伪代码。

## 1. 环境

- **Windows 主机**：PowerShell 5.1+（WinForms GUI、GitHub API、文件处理）；Python 3.10+（构建/验证脚本，标准库即可）。
- **WSL2 Ubuntu 24.04**：跑 z9-qemu / qmenu / Ghidra；apt 走阿里云镜像。
- **逆向**：Ghidra 12.2 + pyghidra 3.2.0 + JDK 25；raw AArch64 加载器 `ghidra.app.util.opinion.BinaryLoader`，基址 `0x40160000`；也可用 capstone / objdump 做单条指令核对。
- **编译 payload**：zig 0.13（或 clang aarch64-freestanding）。关键参数：
  `-target aarch64-freestanding -Wno-invalid-command-line-argument -O2 -ffreestanding -fno-builtin -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables -mstrict-align -Xclang -target-feature -Xclang -fp-armv8 -Xclang -target-feature -Xclang -neon`
  （`-mgeneral-regs-only` 会被 zig 静默忽略，必须用上面的 `-Xclang` 对。）
- **媒体取证**：ffmpeg / ffprobe + Python（numpy/Pillow）分析真机 MOV/NEF（码率、fourcc、帧尺寸、Log 曲线）；tesseract 做菜单截图 OCR。
- **模拟器**：WonderLantern z9-qemu（从源码构建）；qmenu 是建在它上面的菜单驱动脚本。

## 2. 上游

| 项目 | 地址 | 我们用它做什么 |
|---|---|---|
| z9-qemu | https://github.com/WonderLantern/z9-qemu | 启动 Z9 C5.32 镜像、运行原厂菜单、截图/内存探针 |
| Fenestra | https://github.com/WonderLantern/Fenestra | Z9 C5.32 运行时/平台配置、加载地址/内存基线参考 |
| NikonFirmwarePatch | https://github.com/XinmiaoZhao/NikonFirmwarePatch | Z8 C3.11 工具包；Z8 预拍摄 `firmware.c` 源码来源，AF/Log/Open Gate 方案参考 |
| 本仓库 | https://github.com/monolight-33/z9-firmware-toolkit | Z9 补丁、打包工具、生成器源码、地址映射、流程文档 |

## 3. 我们自建/改造的工具（都在仓库）

| 工具 | 位置 | 用途 |
|---|---|---|
| `decrypt_firmware.py` / `repack_firmware.py` | `dev/tools/` | 容器 XOR 加解密、模块解析、CRC16、K8 签名、重打包 |
| `extract_key.py` / `solve_signature_e7.py` | `dev/tools/` | 密钥/签名结构分析辅助（K8 等） |
| `apply_patch.py` | `dev/tools/` | 应用 Z9PATCH1 差异补丁（官方 5.32 → base v3） |
| `build_all.py` | `dev/tools/` | 多 feature JSON 合并；cave 分类、禁区位/冲突检查、冷启动 copy-bound 补丁 |
| `gate.py` | `dev/tools/` | 静态门禁：字符串 id、dry-run、版本串/模块名/header SHA-1/CRC 断言 |
| `build_dev.py` | `dev/tools/` | 一键复现：官方 C5.32 → base v3 → FINAL35 / FINAL40_OGTEST（含哈希校验） |
| `verify_image.py` | `dev/tools/` | 对成品镜像做容器/CRC/签名/版本串结构审计 |
| `asm64.py` / `asmcave.py` / `audit_asm.py` | `dev/tools/`、`dev/src/features/og_slots/` | AArch64 机器码生成、cave 汇编与逐条审计 |
| `z9pages.py` / `z9strings.py` | `dev/tools/` | 页面/状态表/菜单项分析；字符串池追加与语言表重定向 |
| `qmenu.py` + `engine/z9menu.py` | `dev/src/qmenu/` | 驱动 z9-qemu：按键、截图、OCR、RAM 探针、输出 `menu_dump.json` |
| `gh_decomp.py` | `dev/tools/` | pyghidra 按 VA 反编译 eg payload（raw AArch64，基址 `0x40160000`） |
| `make_z9_source.py` / `retarget_build.py` / `toolchain_build.py` | `dev/src/payload/` | 把 Z8 预拍摄 C 源码地址重定位到 Z9，zig 编译/重定位生成 `precapture_z9.bin` |
| 各功能生成器 | `dev/src/features/*/` | 见下表 |

### 功能生成器

| 功能 | 生成器 |
|---|---|
| Open Gate 菜单行/标签 | `features/og_slots/mk_og_slots.py`、`mk_og_labels.py`、`features/framesize_og_labels/` |
| H.265 五档 | `features/h265_fix/mk_h265_fix.py`、`mk_h265_ui.py` |
| ProRes LT/Proxy | `features/prores_select/gen_prores_lt.py`、`mk_lt6.py`、`mk_prores_ui.py` |
| Log 三档 | `features/logtone/mk_logtone.py` |
| 五类 AF 模型 | `features/af_models/build_af_feature.py`、`build_qdata_feature.py` |
| 4.1K 3:2 | `features/nraw41k32/gen.py`、`gen2.py`、`features/k41_32/gen.py` |
| 预拍闪存修复 | `features/precap_flash/unit_b3.py` |
| FINAL40 Open Gate 修复 | `features/ogfix/mk_ogfix.py` |

## 4. 实际工作流（我们做过的事）

```text
官方 Z9 C5.32 (Z_9_0532.bin)
  │ apply_patch.py + dev/patches/base_v3.patch.gz
  ▼
base v3（C15/C30 RAW 预拍，真机验证）
  │ build_all.py + gate.py（14 个 feature JSON）
  ▼
FINAL35 稳定版（H.265 五档 / ProRes 行 / Log 三档 / Open Gate 菜单 / AF / flash_fix）
  │ 05 覆盖 + 15_og_scan
  ▼
FINAL40_OGTEST（Open Gate 菜单保持修复，qemu 已验证、真机未测）
```

每一步用的工具：

1. **拆容器/拿地址**：`decrypt_firmware.py` 解密，定位 `eg1990` 模块；`eg_offset` 相对模块起点，`VA = 0x40160000 + eg_offset`。
2. **逆向/找函数**：Ghidra（`gh_decomp.py`）反编译关键函数（如 `0x40567d78` 菜单 handler、`0x4056a8a0`/`0x40564220` 摘要、`0x40564f24` VFT 提交、`0x403e74a8/ac` 设置读写）；把指针/RAM/符号写入 `dev/maps/`。
3. **写补丁**：用 `asm64.py`/`asmcave.py` 生成指令字节，或由功能生成器产出；写成 feature JSON（`eg_offset` + 等长 `new` 字节）。
4. **合包与门禁**：`build_all.py --dry-run` 查冲突/越界/禁区位；`gate.py` 检查字符串 id、版本串、CRC、header SHA-1；`build_dev.py` 从官方固件一键复现并核对哈希。
5. **仿真验证**：WSL 里启动 z9-qemu，`qmenu.py run --actions ... --probe ... --ocr`；查看截图/OCR/`menu_dump.json`；确认设置槽位与菜单高亮。环境变量：
   `WL_ALLOW_MODIFIED=1`；
   `WL_EXTRA_MACHINE='snapshot-register-image=0x15080000:0xF000;0x15280000:0x1000'`。
6. **真机验证**：用户确认后刷入（文件名必须 `Z_9_0532.bin`），采集 MOV/NEF，用 ffprobe/ffmpeg/Python 检查码率、fourcc、尺寸；记录失败与回滚。
7. **打包发布**：`patches/final35.patch.gz` + `patches/manifest.json` + CLI `build.py` / Python GUI `gui.py` / PowerShell GUI `Z9_Toolkit_GUI.ps1`；用 PowerShell UIAutomation/Win32 截图做 GUI 校验。

## 5. 关键实证（知道每个工具找到了什么）

| 功能 | 发现/改动 | 验证 |
|---|---|---|
| H.265 五档 | VFT 17 行；item 0x30C4..0x30C8 → tier 1..5；S_SUB `0x40B70000` 写设置 0x06000F0E；S_RATE `0x40B70100` 选 5 张码率表 | qemu: 选 60% → format=3, tier=2；真机 8K30 10-bit 60% 225.41 Mbps / 20% 77.70 Mbps |
| ProRes LT/Proxy | 新增行 item 0x30CA/0x30CB；S_SUB 写 grade 设置 0x06000F0D（3/4）；format 仍 0x06000F06=4；prores_ui_row 修当前行高亮 | qemu: format=4, grade=3，重开高亮 LT；真机 fourcc apcs/apco，但实测码率仍约 910 Mbps（HQ 编码核心） |
| Log 三档 | 设置 0x06000F32 + RAM 状态字节 0xA0FFFD300；5 个成像钩子接管曲线/矩阵 | 真机 7 段 H.265 10-bit 样本验证 N-Log/S-Log3/Log3G10 曲线与色域矩阵；非持久化、元数据仍 bt709 |
| Open Gate 3:2 | 新增 Frame size 行 80–82；参数表 cave `0x40AF3500`；FINAL35 参数 format=7/size=6 写错，FINAL40 改 format=6/size=7；摘要扫描 base→`0x40AF3500`、count 80→83（6 个立即数） | qemu: step42 nsize=7/nfps=4，重开高亮 `[FX] 8256×5504 30p`；真机待测 |
| 五类 AF | 7 组等长替换模型数据（人/动物/鸟/车/飞机 + 2 QDATA） | 真机 5/5 出框 |
| C15/C30 RAW 预拍 | base v3：Z8 预拍 payload 重定位到 Z9，C15/C30 HE/HE★ | 真机验证可用 |

## 6. 从哪开始

```bash
# 1) 取得官方 Z_9_0532.bin（101,846,611 B，sha256 2f13e75d…1d81）
python3 dev/tools/build_dev.py /path/Z_9_0532.bin --variant final35 --out out/Z_9_0532.bin
python3 dev/tools/verify_image.py --image out/Z_9_0532.bin

# 2) 看一个已定位的问题样例（Open Gate 修复）
python3 dev/src/features/ogfix/mk_ogfix.py --check
# 读 dev/docs/OPEN_GATE_OGFIX_2026-12-23.md

# 3) 仿真（需上游 z9-qemu + WSL）
python3 dev/src/qmenu/qmenu.py doctor
python3 dev/src/qmenu/qmenu.py run --image out/Z_9_0532.bin --out /tmp/run1 \
  --actions 'menu,menu,menu,left,left,down,right,down*5,ok' --ocr
```

## 7. 不在仓库里的东西

- 官方/改版固件二进制（版权/体积原因）：官方 5.32、base v3、FINAL35、FINAL40_OGTEST、真机 MOV/NEF 样本均私下保存。
- Ghidra 工程数据库（`.gpr`）不在仓库；`gh_decomp.py` 已收录在 `dev/tools/`。没有完整反编译源代码工程，仓库主要是补丁 + 地址/符号映射 + 生成器源码。
- `dev/features/final35/13_af_models.json`、`14_qdata_models.json` 是等长替换的数据块（非源码）；生成脚本在 `dev/src/features/af_models/`。
- 原作者机器绝对路径（`D:\z9proj\...`、`/root/...`）出现在部分脚本/报告中，复用前按本机路径调整。

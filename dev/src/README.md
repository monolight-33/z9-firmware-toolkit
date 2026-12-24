# dev/src/ — 功能源码与生成器

本目录放 **FINAL35 / FINAL40_OGTEST 实际使用的功能生成脚本、汇编/C 源码与报告**。
二进制补丁本身在 `dev/features/`；`dev/src/` 说明这些补丁是怎么算出来、怎么验证的。

> 官方固件仍不随仓库分发。所有脚本里的绝对路径（`D:\z9proj`、`/root/...`、`/mnt/d/...`）是原作者开发机的路径，阅读/复用时按你的环境修改即可。
> 补丁数据是字节级差异，不依赖脚本重新运行；复现稳定版只跑 `dev/tools/build_dev.py` 即可。

## 目录

| 目录 | 内容 | 对应 feature |
|---|---|---|
| `payload/` | Z8 预拍摄 payload 的 C 源码（重定位到 Z9）、zig 编译/重定位脚本、清单与报告；`precapture_z9.bin` 为构建产物 | v3 底座（C15/C30 RAW 预拍） |
| `features/og_slots/` | N-RAW Frame size 页（Open Gate）行克隆、标签/参数表、汇编器 | 01–05 |
| `features/framesize_og_labels/` | Open Gate 帧尺寸页标签生成脚本与规范 | 01 / 05 的字符串部分 |
| `features/h265_fix/` | H.265 五档 VFT 行、S_SUB/S_RATE 钩子、码率表缩放 | 06（h265_prores_vft34）、H.265 五档 |
| `features/prores_select/` | ProRes 422 LT/Proxy 菜单行、选择逻辑、当前行高亮 | 06 / 08 / 09 |
| `features/logtone/` | N-Log / S-Log3 / Log3G10 成像钩子与色彩矩阵；持久化失败分析 | 07 |
| `features/af_models/` | 五类 AF 优化模型 / qdata 二进制特征的打包脚本与验证 | 13 / 14 |
| `features/nraw41k32/` | N-RAW 4.1K 3:2 安全标签与相关表修改 | 11 |
| `features/k41_32/` | 4.1K 3:2 增量与 4.1K 行处理 | 12 |
| `features/precap_flash/` | 预拍摄底座在「整包/闪存写入」场景的 B3 修复 | 10（flash_fix_b3） |
| `features/ogfix/` | **FINAL40_OGTEST** 的 Open Gate 菜单保持修复脚本与说明 | final40_ogtest/05 + 15 |
| `qmenu/` | 基于 z9-qemu 的菜单自动化测试脚本（qmenu CLI、引擎、recipes、测试） | 仿真验证 |
| `../tools/verify_image.py` | 镜像结构审计（容器/CRC/签名/版本串） | 验证 |

## 运行环境

- Python 3.10+，标准库即可运行 `build_dev.py` / `gate.py` / `verify_image.py`。
- 重新编译 payload 需要 zig 0.13 或 clang（目标 aarch64-freestanding）。见 `payload/toolchain_build.json` 的编译命令：
  `-target aarch64-freestanding -Wno-invalid-command-line-argument -O2 -ffreestanding -fno-builtin -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables -mstrict-align -Wall -Wextra -Werror -Xclang -target-feature -Xclang -fp-armv8 -Xclang -target-feature -Xclang -neon`。
  **注意**：上游 `-mgeneral-regs-only` 在 zig 下会被静默忽略，必须用上面的两个 `-Xclang -target-feature` 对替代（否则会生成 NEON/FP 指令，体积变大）。
- 运行 qmenu 需要 WSL/Linux、已构建的 z9-qemu（见 `../qmenu/README.md`）和官方 C5.32 固件。

## 重要提醒

- 这些脚本不是「一键重跑就得到 FINAL35」的完整历史脚本集；历史探索脚本大量在原作者 `D:\z9proj\nikon-fw\port/` 中。**最终结果以 `dev/features/` 里的 JSON 字节补丁为准**；本目录的脚本用于理解、修改和重新生成这些补丁。
- 地址一律以官方 Z9 C5.32 为基准：`VA = 0x40160000 + eg_offset`（不是 0x40000000）。
- 不要写 `0x40C00000..0x412A817C`（冷启动第二缓冲区），不要写 `0x43E3C48C` 附近（冷启动活内存）；字符串池追加文本放在 `0x434320B8` 之上。
- 真机刷写前务必保留官方 C5.32 与已验证回退镜像；刷机文件必须叫 `Z_9_0532.bin`。

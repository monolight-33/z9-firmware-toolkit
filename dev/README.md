# Z9 开发资料包（dev/）

本目录放可复现的逆向产物与构建工具，面向想继续研究/修改 Nikon Z9 C5.32 社区固件的开发者。**不包含尼康官方固件**；需自备官方 `Z_9_0532.bin`（101,846,611 B，SHA-256 `2f13e75d38cd5b65da5b1f21a7828bc8a65ab17dc4c1b435b040ee62d2ed1d81`）。所有地址、字节与补丁均基于该官方 C5.32 镜像。

当前唯一稳定版为 **FINAL35**；本目录还含一个实验变体 **FINAL40_OGTEST**（Open Gate 菜单保持修复，qemu 已验证、真机未测，**不进入稳定工具**）。

## 快速开始

依赖：Python 3.10+，仅标准库（`struct`/`gzip`/`hashlib` 等）。Linux/macOS/WSL 直接运行；Windows 需 `python` 在 PATH 中。

```bash
# 官方 C5.32 -> base v3 底座（真机验证过 C15/C30 RAW 预拍的底座）
python3 dev/tools/apply_patch.py /path/Z_9_0532.bin dev/patches/base_v3.patch.gz /tmp/base_v3.bin \
  --expect-sha256 34ada2fefc7d0e3f311d08ab4695168b24457eaddd1a7b211d0954056246edc2

# base v3 + final35 的 14 个 feature -> FINAL35
python3 dev/tools/build_dev.py /path/Z_9_0532.bin --variant final35 --out /tmp/Z_9_0532.bin
# 期望输出 SHA-256: d4db760c7bb625fadbe06952b614380f720d4049b3b57b96ce0309d9f1a275d3
```

## 目录

- `src/`：功能源码、生成器、qmenu 测试与报告（见 `src/README.md`）
- `features/final35/`：FINAL35 的 14 个等长替换/补丁特征 JSON（01–14）
- `features/final40_ogtest/`：FINAL40_OGTEST 实验覆盖（`05_og_slots_menu.json`、`15_og_scan.json`）
- `patches/base_v3.patch.gz`：官方 C5.32 → v3 底座（C15/C30 预拍）差异补丁
- `tools/gate.py`：统一构建入口（安全检查 + 字符串池 + copy bound + 写回）
- `tools/build_dev.py`：从官方固件一键复现 FINAL35 / FINAL40_OGTEST
- `maps/`、`docs/`：开发地址映射/报告/历史交接（`HANDOFF_2026-12-22.md` 为历史快照，`OPEN_GATE_OGFIX_2026-12-23.md` 为 FINAL40 实验报告）

## 关键地址/机制摘要

- 容器格式：`plain[i] = cipher[i] ^ T1[i&0xFF] ^ T2[(i>>8)&0xFF] ^ T3[(i>>16)&0xFF]`；CRC16 poly 0x1021；header[0:20] = SHA1(body || K8)；Z9 K8 `aebe03fc95065d70`。
- 模块：主应用 eg1990（约 81.8MB）；所有编辑都在 eg 内；eg_offset = 模块起点相对偏移，VA = 0x40160000 + eg_offset。
- 字符串池：语言表 0x42752600（步长 0x3214），blob 指针 0x42DF4AC0；追加文本须放在各语言 blob 之上（0x434320B8+）。
- H.265 五档：VFT 17 行，item 0x30C4..0x30C8 → tier 1..5；S_SUB 写设置 0x06000F0E；S_RATE 读 tier 选 5 张码率表。
- ProRes LT/Proxy：VFT 行 item 0x30CA/0x30CB；S_SUB 写设置 0x06000F0D=grade（3/4）；prores_ui_row 修复当前行高亮；编码核心未改，实测码率仍 HQ。
- Log 三档：设置 0x06000F32 + RAM 状态字节 0xA0FFFD300（1=N-Log，2=S-Log3，3=Log3G10）；5 个成像钩子；不持久化。
- 失败教训：不要 writable 改运行时行表（S_ROWLBL 挂死）；Log 持久化曾因 text_w 占位地址未替换导致空指针；S_LABEL 会破坏调用者 x0，必须保存/恢复。
- 完整开发流程/源码地图/Open Gate 案例：见仓库根目录 `DEVELOPMENT.md` 与 `dev/src/README.md`。

## 校验

- `gate.py` 输出 PASS（fail 0, warn 1：字符串 id 3263–3265 为预留区）。
- `verify_image.py` 结构校验（容器/签名/版本串）。
- 工具生成的三条路径（Python/PowerShell/GUI）均输出 SHA-256 `d4db760c…a275d3`。

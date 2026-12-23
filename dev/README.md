# Z9 开发资料包（dev/）

本目录放可复现的逆向产物与构建工具，面向想继续研究/修改 Nikon Z9 C5.32 社区固件的开发者。**不包含尼康官方固件**；需自备官方 `Z_9_0532.bin`（101,846,611 B，SHA-256 `2f13e75d38cd5b65da5b1f21a7828bc8a65ab17dc4c1b435b040ee62d2ed1d81`）。所有地址、字节与补丁均基于该官方 C5.32 镜像。

## 快速开始

依赖：Python 3.10+，仅标准库（`struct`/`gzip`/`hashlib` 等）。Linux/macOS/WSL 直接运行；Windows 需 `python` 在 PATH 中。

```bash
# 1) 官方 C5.32 -> base v3 底座（真机验证过 C15/C30 RAW 预拍的底座）
python3 dev/tools/apply_patch.py /path/Z_9_0532.bin dev/patches/base_v3.patch.gz /tmp/base_v3.bin \
  --expect-sha256 34ada2fefc7d0e3f311d08ab4695168b24457eaddd1a7b211d0954056246edc2

# 2) 一键重建 FINAL35 / 36 / 37 / 38
python3 dev/tools/build_dev.py /path/Z_9_0532.bin --variant final35 --out /tmp/final35.bin
```

`build_dev.py` 会自动应用 `base_v3` 补丁，然后调用 `gate.py` 合并 features，再校验官方/底座/输出 SHA-256。可选 `--variant`：`final35`、`final36`、`final37`、`final38`。

## 可复现哈希（2026-12-23 实测）

| variant | 输出 SHA-256 | 说明 |
|---|---|---|
| `final35` | `d4db760c7bb625fadbe06952b614380f720d4049b3b57b96ce0309d9f1a275d3` | 稳定线：ProRes LT/Proxy 行 + H.265 五档 + Log 三档（非持久化）+ 五类 AF + C15/C30 RAW 预拍；仅 qemu/静态验证 |
| `final36` | `0f3f9854738b79fd88a1ae96e07117e351ac1cc4ae3fb94a0df327f8b424c84b` | FINAL35 + HN35 缓冲满续拍；未上机 |
| `final37` | `b5d134acec226cffc7f6484ef1912ec686a250c1deb1d7bf0b09c8ae447af07f` | FINAL35 + HN35 + HN48 Detection 60/s（无门控）；未上机 |
| `final38` | `0b90858664207ca70aa23c05fccf75d30dbc7855bf2018044cac7c6d760d753c` | FINAL35 + HN35 + HN48 Detection 60/s（带门控）；未上机 |

以官方 5.32 为输入实测通过：`apply_patch.py` 产出 base v3 `34ada2fe...`；`build_dev.py` 四个 variant 输出分别匹配上表。

## 目录说明

- `patches/base_v3.patch.gz`：官方 C5.32 → base v3 的差异补丁（38 runs、53,484 字节新数据；格式 `Z9PATCH1` + gzip）。
- `features/final35/`：FINAL35 的 14 个 feature JSON（含 AF/QDATA 模型，约 18.7 MB）；`features/experimental/`：HN35/HN48 三个实验 feature。
- `tools/`：`build_dev.py`（一键构建）、`apply_patch.py`（补丁格式）、`gate.py`（合并+校验闸门）、`build_all.py`（合并器）、`decrypt_firmware.py`/`repack_firmware.py`（容器解析/重封）、`asm64.py`（汇编辅助）、`z9pages.py`/`z9strings.py`（菜单页/字符串池）、`extract_key.py`/`solve_signature_e7.py`/`scan_stubs.py`（密钥/签名/桩扫描）。`tools/reference/` 是原始生成器（部分含原作者机器路径，仅作参考，不参与 `build_dev.py`）。
- `maps/`：Z9 指针/预拍/全局/符号映射 JSON（`z9_pointer_map*.json`、`z9_precapture_map_final.json`、`z9_ram_map.json`、`z8_to_z9_symbols.json`）。
- `docs/`：逆向与功能报告、实验映射、失败记录（见 [docs/INDEX.md](docs/INDEX.md)）。
- `nikon_key.json`、`sig_z9.json`：`gate.py` 使用的键/签名数据（不含官方固件）。

## 风险与边界

- 仅研究/自用；刷机有变砖风险，请先备份官方 C5.32 与可用回退版本。
- 只包含差异补丁与脚本，不含尼康原厂固件；请支持正版并遵守尼康软件许可与当地法律。
- 真机状态以根仓库 [docs/PROGRESS_2026-12-22.md](../docs/PROGRESS_2026-12-22.md) 为准：FINAL35 未收到真机反馈，FINAL36/37/38 为实验版，均未上机。
- 已知失败/放弃项：Log 持久化（导致 VFT 冻结）、ProRes 自建子页（录制规格冻结）、S_ROWLBL 运行期改行表（挂死）；分析见 `docs/LOG_PERSIST_FREEZE_ANALYSIS.md` 与根目录进度文档。

## 社区来源与致谢

部分思路、符号与上游资料来自公开社区项目：XinmiaoZhao / Born2Ski 的 NikonFirmwarePatch（Z8 C3.11 功能与 HN35/HN48）、WonderLantern z9-qemu / Fenestra、novaglow577-arch/nikon-z9-0532、s3lemming/z9-firmware-patch、expeed7 AF 模型、South-Bridge / PIPA12344 等。本目录只重新整理并公开我们自己的 Z9 5.32 移植实现、补丁与报告；原厂固件与第三方权利归各自权利人。
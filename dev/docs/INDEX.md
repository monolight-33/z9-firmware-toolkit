# dev/docs 文档索引

所有地址基于官方 Nikon Z9 C5.32（`Z_9_0532.bin`，VA 基址 `0x40160000`）。

## 基础、打包与总览
- [HANDOFF_2026-12-22.md](HANDOFF_2026-12-22.md)：完整交接（版本、哈希、成功/失败项、待办）。
- [BUILD_FINAL35.md](BUILD_FINAL35.md)：FINAL35 稳定线 feature 清单与构建说明。
- [BASE_ADDRESS.md](BASE_ADDRESS.md)：Z9 模块/VA/偏移关系与链接基址。
- [COPY_BOUND.md](COPY_BOUND.md)：冷启动拷贝上界（`0x40C00000`）与 cave 可用范围。
- [MERGE.md](MERGE.md)：`build_all.py` 合并器规则与冲突检查。
- [BUILD_RULES.md](BUILD_RULES.md)：构建/刷机红线。

## 菜单、字符串与页面机制
- [FINDING_STRINGPOOL_V3.md](FINDING_STRINGPOOL_V3.md)：Z9 字符串池（语言表/文本 blob/追加池）。
- [MENU_PAGE_REGISTRY.md](MENU_PAGE_REGISTRY.md)：页面槽/状态表/页面描述符。
- [MENU_LABEL_MECHANISM.md](MENU_LABEL_MECHANISM.md)：行表、f0/f5、widget 文本槽与值列。
- [Z9_STRINGS.md](Z9_STRINGS.md)：字符串工具与 id 速查。

## 功能实现报告
- [H265_REPORT.md](H265_REPORT.md)：H.265 五档（tier 设置、码率表、VFT 行/摘要）。
- [PRORES_REPORT.md](PRORES_REPORT.md)：ProRes LT/Proxy（封装层、grade 侧信道、VFT 行、当前行）。
- [LOGTONE_REPORT.md](LOGTONE_REPORT.md)：N-Log/S-Log3/Log3G10 成像钩子与设置。
- [AF_MODELS_REPORT.md](AF_MODELS_REPORT.md)、[AF_MODELS_REPORT_FINAL27.md](AF_MODELS_REPORT_FINAL27.md)：五类 PCNNP / QDATA 模型替换。
- [PORT_PRECAP_V2.md](PORT_PRECAP_V2.md)：C15/C30 RAW 预拍 v2 移植。

## 实验映射
- [HN35_Z9_MAP.md](HN35_Z9_MAP.md)：Continue when buffer full 的 Z9 地址映射与钩子。
- [HN48_Z9_MAP.md](HN48_Z9_MAP.md)：Detection 60/s 状态选择器映射、门控与风险。

## 失败与根因
- [LOG_PERSIST_FREEZE_ANALYSIS.md](LOG_PERSIST_FREEZE_ANALYSIS.md)：Log 持久化导致 VFT 冻结的根因（text_w 占位地址未替换）。

## 外部生态与调研
- [Z9_TOOLS_ECOSYSTEM_2026-12-16.md](Z9_TOOLS_ECOSYSTEM_2026-12-16.md)：Z9 工具/模拟器/社区生态调研。
- [RESEARCH_2026-12-15_PRORES_LOG_PIPELINE.md](RESEARCH_2026-12-15_PRORES_LOG_PIPELINE.md)：ProRes/Log 管线研究报告。
- [PRECAP_UPSTREAM_2026-12-15.md](PRECAP_UPSTREAM_2026-12-15.md)：预拍摄上游（Born2Ski v16/v18 等）调研。
- [SYMBOL_MAP.md](SYMBOL_MAP.md)：Z8→Z9 符号映射说明（对应 `maps/z8_to_z9_symbols.json`）。

## 复现入口
- `../README.md`：`apply_patch.py` 与 `build_dev.py` 用法、输出哈希。
- `../patches/base_v3.patch.gz`：官方 C5.32 → base v3。
- `../features/`、`../tools/`、`../maps/`：feature、构建/逆向工具与地址映射。
# 真机死机 / 冻结记录（Nikon Z9 C5.32 民间固件）

范围：本文件只记录**真机（相机本体）**上出现过的死机、冻结、自动断电重启事故；离线 qemu 的失败实验单列在文末，避免和真机事故混淆。内容来自交付说明和交接文档（见每条来源），不含固件二进制、密钥或真机样本。

## 一览表

| 版本 / 阶段 | 操作步骤 | 现象 | 恢复方式 | 根因与修复 | 来源 |
|---|---|---|---|---|---|
| 早期 `log_colour_z9` 原型（FINAL27_AF 之前） | 刷入含旧 Log 实现的镜像 → 视频菜单 → Log settings → 选择任一非默认项（N-Log / S-Log3 / Log3G10） | 整机卡死，按键无响应 | 拔电池 | 旧实现两处致命 bug：写 payload 触发 data abort；BL 偏移少 4 字节导致 sp 漂移野跳。后改为 RAM 状态字节 `0xA0FFFD300` + 5 个成像钩子，真机三档可用 | `port/logz9/LOG_CRASH_AUDIT.md:4`；`port/RELEASE_V3LOG.md:22` |
| 早期 VFT 崩溃试验（13e，未作为 FINAL 交付） | 给 Video file type 增加 format 值 7..13 的行并选中，向设置 `0x06000F06` 写入 7..13 | 真机 ES R `0x96000006` 冻结，PC=`0x40C036E4` 自旋 | 拔电池 | `0x06000F06` 的 1..6 是硬契约；Z8 也不走这条路。该路线放弃，改为 tier/grade 侧信道 | `port/prores_select/REPORT.md:81`；`port/vft_crash/PRO_RES_MENU.md:87` |
| **FINAL29**（2026-12-16） | 视频菜单 → 进入「文件类型（Video file type）」或「画面尺寸（Frame size/frame rate）」子页（H.265 10-bit / ProRes 路径触发） | 菜单卡死，只能拔电池 | 拔电池 | 新增的 S_LABEL hook（`0x405642B8` 处 stock `ldr w1,[x8,#4]` → `bl S_LABEL`）调用 getter `0x403E74A8` 破坏 caller `x0`；调用者 `0x40564220` 在 `0x405642B4` 设 `x0=x25`，`0x405642BC` 紧接 `bl 0x403f165c`，收到垃圾对象。qemu 默认 format=2 不触发，离线未复现。FINAL30 删掉 S_LABEL 与 S_ENTRY（改 103 字节 / 19 段） | `port/DELIVERY_2026-12-16_FINAL30.md:4,14-18` |
| **FINAL30**（2026-12-16） | 文件类型页已不卡（用户确认「30 只有文件类型不卡」）；进入 ProRes 422 HQ 行 → `Video quality (ProRes)` 子页 → 打开/选择档位（用户称「录制规格」） | ProRes 子页卡死 | 拔电池 | 自定义 S_MENU0..3 在真机子页打开/选中事件中执行「写 format=4 + stock 关闭/刷新序列」：`0x403CE8D4`、`0x403EB0DC(0x403EB078,3,7)`、`0x403E3400(0x1388)`、`b 0x403CFA70`；qemu 不触发这些事件，离线正常。FINAL31 过渡版退回 grade-only 仍无法真正选 ProRes；FINAL32 移除整个 ProRes 改造组 | `port/DELIVERY_2026-12-16_FINAL32.md:4,24-26,35` |
| **FINAL32**（2026-12-16） | 视频菜单 → 进入 Video file type 页 | 进入页面即卡死，随后看门狗断电重启；官方 C5.31 正常 | 看门狗自动重启 / 断电 | Log 持久化 cave `0x408E6600` 的 TEXT_W 占位地址未注入：`0x408E660C` 处 `ldr w10,[x9]`，`x9=0` 空指针读；VFT 值栏 Log 分支触发。FINAL32 已移除 ProRes 仍复现 | `port/DELIVERY_2026-12-16_FINAL32.md:49-51`；`port/logtone/PERSIST_FREEZE_ANALYSIS.md:110-118,174,198` |
| **FINAL33**（2026-12-16） | 视频菜单 → 选择/进入 Video file type 页（新增 17 行 VFT，含 ProRes LT/Proxy） | 用户反馈「选择视频文件类型时仍会卡死」；交接文档记录 FINAL32 / FINAL33 均在进入 VFT 页卡死后看门狗断电重启 | 看门狗自动重启 / 断电 | 同 FINAL32 的 Log 持久化 TEXT_W 空指针（FINAL33 仍保留持久化）；FINAL34 移除持久化后真机确认 VFT 页不卡 | `port/DELIVERY_2026-12-16_FINAL32.md:49-51`；`port/DELIVERY_2026-12-16_FINAL34.md:4,26`；`port/DELIVERY_2026-12-16_FINAL35.md:4` |
| **FINAL34**（2026-12-16） | 进入 Video file type 页（不卡）→ 选 ProRes 422 LT → 按 OK | 不卡死；但返回后黄色高亮跳回 ProRes 422 HQ（UI 回读问题） | 无需恢复 | S_ENTRY 当前行映射未做好；FINAL35 用 `prores_ui_row` 修复（LT/Proxy 行 + S_ENTRY 0x40B70200） | `docs/DELIVERY_FINAL35.md:4`；`dev/docs/HANDOFF_2026-12-22.md:25` |
| 早期 v3 / C30 连拍研究线 | C30 连拍结束后 | 挂死：无法退出、快门声不停、需拔电池 | 拔电池 | 根因未定位；当时怀疑 P2 释放钩子的 retain 逻辑、就绪门 margin 判定或函数地址差几字节。后续 v3 底座真机 C15/C30 已验证可用，但该次事故根因未单独闭环 | `port/PORT_STATUS.md:68` |

## 真机冻结三大根因（交接汇总）

详见 `dev/docs/HANDOFF_2026-12-22.md:73-78`：

1. **S_LABEL / S_ENTRY（FINAL29）**：钩子破坏调用约定（`x0`/`x1`），或改变 VFT 当前行映射；真机 H.265 10-bit / ProRes 路径才触发，qemu 默认 format=2 看不到。
2. **Log 持久化 TEXT_W 占位地址（FINAL29–33）**：`0x408E660C` 空指针读，进入 VFT 渲染时触发，表现为卡死后看门狗复位；FINAL34 移除持久化后真机确认不卡。
3. **ProRes 自定义子页的 stock 关闭/刷新序列（FINAL29/30）**：自定义 S_MENU handler 调用 `0x403CE8D4 / 0x403EB0DC / 0x403E3400 / 0x403CFA70` 在真机冻结；qemu 子页事件不触发，离线看不出来。

## 不是真机事故：qemu 中的失败实验

- **S_ROWLBL（ui5 / mk_lt8 实验）**：在 qemu 中，选中 ProRes 档位改写 VFT 行标签后，确认框按 OK 不再返回（19–21 步画面相同）；两次尝试（getter 版、直接读 grade RAM 版）均失败，**从未随包交付**，不是真机事故。来源：`port/DELIVERY_2026-12-15.md:10,31,37`。
- FINAL31 为过渡版（不交付）：qemu 24 步正常，只是 ProRes 选不上，不构成真机事故记录。

## 安全建议

- **不要使用 FINAL29 / FINAL30 / FINAL32 / FINAL33**（FINAL34 已移除 Log 持久化根因；当前稳定线为 FINAL35，实验线为 FINAL40_OGTEST）。
- 真机若卡死，先拔电池；卡里保留官方 C5.32 作为回退。
- 不要重新加入：Log 持久化（TEXT_W 未修前）、ProRes 自定义子页、S_ROWLBL、S_LABEL hook。参考 `dev/docs/HANDOFF_2026-12-22.md:104,157`。
- 真机验证原则：qemu 复现不了上述冻结路径，**离线通过不等于真机安全**；每次只增量改一组功能并保留上一稳定版本回退。

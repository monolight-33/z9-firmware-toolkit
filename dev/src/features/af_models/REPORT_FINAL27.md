# FINAL27_AF（七检测器版）报告 2026-12-15

## 1. 产物

- 构建输出：`port/af_models/Z_9_0532_af_qdata.bin`（101,846,611 B）
- container sha256：`03477ccb88578b73d84e57a7cf1658db3f22ae885578c2e4795786aaa532a1e1`
- eg payload sha256：`752b96b9064e2619ab8c3bdc7acd162773aa6d131cbde4c9bca97fe8dc4b6299`
- header SHA-1：`ba2e9c051ff951fb73bafb20b6d5d074f891e012`
- 模块 CRC 6/6；版本串 Ver.05.32.00 ×3。
- 交付位置：`C:\Users\csp_9\Desktop\Z9_flash_5.32_FINAL27_AF\` 与 `D:\Z9_firmware\01_推荐刷机_FINAL27_AF\`（说明.md / 验收证据.md / SHA256SUMS.txt）；旧 FINAL26_AF 归档到 `D:\Z9_firmware\02_已发布\FINAL26_AF\`。

FINAL27_AF = FINAL26_AF + `qdata_models` feature。共 13 个 feature（FINAL24 的 11 个 + af_models + qdata_models）。

## 2. 上游结论（2026-12-15）

- modfusion 最新 commit `20352a87c93bba99c124a075164177ba3c7d3928`（2026-12-14，docs(release): record GUI rebuild with 0x3F36A3C0 patch）；expeed7 最新 `ba7270a658793eb3cb0d1136e5aa2241d54ccb0c`（2026-12-11）。本机 D:\z9proj\modfusion、D:\z9proj\expeed7、D:\z9proj\spaf 即最新。
- expeed7 共 16 个核心模型 + 4 个校准 profile；原厂固件只存在两类推理管线：
  - IPU PCNNP 五类（700/740/744/750/754）→ 已用推荐组合（700 opt / 740 opt / 744 V4 / 750 CAL / 754 opt，FINAL26_AF 已含）。
  - Auto 模式 NeuPro-S 两类（qdata_animal / qdata_vehicle）→ 本次新增 QDATA_ANI_V2 / QDATA_VEH_V2。
- BIRDNP / FACENP / FACENP_V2 / LAND5MDL / FACEMDL_A1A 在 Z9 原厂没有对应推理管线，不纳入。
- Z9 5.31 原生已有 spaf 单点 AF 主体侦测能力，不移植 Z8 spaf 补丁。

## 3. NeuPro-S QDATA 格式与定位

- 参考 expeed7 `measurement/cdnn/NOTES.md`、`cdnn_model.py`：完整资产 = 0x40 头 + graph 段 + data 段；+0x04 为 `XM6NeuPro`；+0x40 u32 graph size、+0x44 u32 data size；文件大小 = 0x40 + 两者；输入 384×256 YUV、INT16、动物 30 通道 / 车辆 26 通道。
- 在 Z9 v3 eg（81,823,629 B，sha256 `d6920dfffc19c39f2f60181db23d631473c76c380cdee085984ebc9e4165068d`）中：
  - animal 唯一命中 eg+0x1C6D8F0（VA 0x41DCD8F0），记录长度 1,083,248（0x108770），gsize=0x3380 / dsize=0x1053B0；
  - vehicle 唯一命中 eg+0x1B6EF40（VA 0x41CCEF40），记录长度 1,042,864（0xFE9B0），gsize=0x30C0 / dsize=0xFB8B0；
  - 两条记录相邻（vehicle 末尾正好接 animal），附近无 VA/offset 直接引用。
- 源资产 sha256：
  - stock qdata_animal.bin `418f21fae72c525a7d9b598f0375b520464daeabda8018696e1db69405bb2541`；
  - stock qdata_vehicle.bin `1a14b38f7905898d4de87f477d7ec945f4cbcbdcd28482640f16cffc3e156a76`；
  - QDATA_ANI_V2.BIN `1be1ce6e46203a1cbd9b422a4f4c695a121553b01034874aa1ba5b5b9431e82d`；
  - QDATA_VEH_V2.BIN `70e33d0ffe4d7abf89d7da9423f60b15fd84b1ad54a0674fcb9145ac267f9f0e`。
- Z8 3.11 原厂 eg（port/burst_analysis/eg_z8_stock.bin，sha256 `2b43a31c…`）中同样存在这两条记录，stock 记录内容与 Z9 逐字节一致。
- V2 与 stock：0x40 头 + graph 段逐字节相同，仅 data 段不同（ani 559,916 B / veh 551,477 B 变更）。记录长度/拓扑不变 ⇒ 可整条等长覆盖。

## 4. 构建方式

`port/af_models/build_qdata_feature.py` 读取 v3 base eg，校验 stock 记录匹配、V2 头/图一致与文件 sha，生成 `port/af_models/features/qdata_models.json`（4,252,378 B，2 个 patch，feature name `qdata_models`）。

构建命令：
```
cd /mnt/d/z9proj/nikon-fw
python3 port/gate.py --base port/base/v3.bin --out port/af_models/Z_9_0532_af_qdata.bin \
  port/og_slots/features/og_slots_labels.json port/og_extra/features/og_dyn_hdr.json \
  port/og_slots/features/og_slots.json port/og_slots/features/og_slots_hdr7.json \
  port/og_slots/features/og_slots_menu.json port/h265_fix/features/h265_fix_v5.json \
  port/logtone/features/log_tone.json port/prores_select/features/prores_lt6.json \
  features/flash_fix_b3.json port/nraw41k32/features/nraw41k32_safe.json \
  port/k41_32/features/k41_32_delta.json port/af_models/features/af_models.json \
  port/af_models/features/qdata_models.json
```
=> RESULT PASS fail 0 warn 1（串 id 3263–3265 历史预留）；13 feature / 323 writes；changed vs base 5,872,822 B。

## 5. 验证

- `port/verify_image.py --image port/af_models/Z_9_0532_af_qdata.bin --payload-window 0x762570:0x770000 --no-payload-compare --allow-target 0x712f60`：signature ok / 41 patches（25 branch + 16 immediate）/ 25 branches land payload / 3×Ver.05.32.00 / OK。
- `python3 port/af_models/verify_af_qdata.py`：ALL CHECKS PASS（5 条 PCNNP 仍通过；两条 QDATA 记录与源资产 sha 一致；V2 头+graph 与 stock 一致；相对 FINAL26_AF eg 差异 1,111,393 B 全在两条记录内；非 eg 模块逐字节一致；邻接字节不变）。
- 与 FINAL24 独立比对：eg 模块差异 5,605,458 B（含 2 B CRC）；内容差异 5,605,456 B 全在 7 条记录内；记录外仅 2 B CRC；其余五模块逐字节一致。
- qmenu：`/root/qmenu/runs/final27-smoke`（`--actions 'menu,menu,down*8,ok' --ocr --checks qmenu/examples/smoke_checks.json --gap-seconds 2.0`）：result ok、11 步、4/4 PASS、frames=11 / distinct=10 / painted_max=670984 / unmodeled_mmio=0 / wall=108.2 s；report 内 container/payload sha 与镜像一致。

## 6. 未验证与回滚

- qemu 不跑 PCNNP / NeuPro-S 推理；7 个检测器的真机识别效果、AF 速度/稳定性/功耗均未验。
- QDATA V2 上游离线数据（Auto 飞机锁定 38.8%→54.9%→71.8%、远景小目标 4.0%→24.5%→55.0%、鸟误判降至 1/7.75）仅作参考。
- 回滚：FINAL26_AF（`D:\Z9_firmware\02_已发布\FINAL26_AF\Z_9_0532.bin`，sha256 2705d29f…b46a3）、FINAL24（60c40b3b…dbd9b）、RESTORE_v3、官方 5.31。

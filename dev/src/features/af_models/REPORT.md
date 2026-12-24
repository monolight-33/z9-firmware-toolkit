# AF 模型移植报告（Z9 5.32 / FINAL26_AF）2026-12-15

## 1. 上游调研

- GitHub `GoldJohnKing/z8-modfusion`（v1.0.0 / 05.00p1，基于官方 Z8 C3.11）：对焦相关分两层：
  1) `z8-single-point-subject-detection`（spaf，单点 AF 主体侦测）v36-lite：26 补丁 + 33 hooks + 39 spans + `core_lite.bin` + `arena_v35.bin`；另有 `spaf_defaults.py` 首次默认全开。
  2) `expeed7-models`（YCX81）：五类 PCNNP 主体检测模型权重（人物 / 动物 / 鸟类 / 车辆 / 飞机），等长 body 覆盖（`src/z8aio/pcnnp.py`）。
- 已 clone 到本机：`D:\z9proj\modfusion`、`D:\z9proj\spaf`、`D:\z9proj\expeed7`。
- **关键判断**：Z9 官方 5.30 更新说明已写明单点 AF 与动态区域 AF S/M/L 支持主体侦测（5.31 修复单点 AF 对焦框问题）⇒ Z9 5.31/5.32 原生已有 spaf 能力，**不移植 Z8 spaf 代码补丁**，只移植模型权重层。
- NFP v0.5.2（2026-12-14）没有对焦模型相关更新，不影响本次。

## 2. 兼容性证据（为什么可等长直覆）

Z9 5.31 官方 eg（81,823,629 B）与 Z9 5.32 官方 eg 的 PCNNP 模型区逐字节相同：

| 类别 | Z9 eg 记录偏移 | header | body 长度 | header SHA256（与 Z8 3.11 / modfusion 规格相同） |
|---|---|---|---|---|
| 人物 700 | 0x4110000 | 0xF0 | 0x13D9EC | 448b99b1…ada1b |
| 动物 740 | 0x42D0000 | 0xB0 | 0x11C944 | 389c45db…9f2 |
| 鸟类 744 | 0x43F0000 | 0xB0 | 0x178E2E | 5f380e85…eb07 |
| 车辆 750 | 0x4570000 | 0xB0 | 0x113E7E | 2ca1da3d…b4e6 |
| 飞机 754 | 0x4690000 | 0xB0 | 0x1781C6 | d2268402…cfae |

- Z8 原厂基准模型 `e7_weights/ipu/pcnnp_{700_people,740_animal,744_bird,750_vehicle,754_airplane}.bin` 的 body SHA 与 Z9 5.31/5.32 的 body 逐项相同。
  ⇒ 这些模型 body 不含模型专属地址或重定位信息，Z8 与 Z9 原厂数据本身一致，优化版可直接替换。
- Z9 模型区另有 0x4250000 / 0x4280000 / 0x4810000 三条非目标记录，未触碰。
- 记录 header 保留原样（SHA 与 modfusion 规格相同），记录长度字段原样。

## 3. 采用的优化模型

按 modfusion 默认推荐组合：
- 700 人物：`PCNNP700.BIN`（body SHA 719f4b12…9061）
- 740 动物：`PCNNP740.BIN`（89c0bd9d…f286）
- 744 鸟类：`PCNNP744_V4.BIN`（b29bb376…cfa8）
- 750 车辆：`PCNNP750_CAL.BIN`（aabf107a…c14e）
- 754 飞机：`PCNNP754.BIN`（cf5ff57d…0d3f）

可选变体（未进本包）：744 V3 / V3_CAL、750 opt 等。

## 4. 产物

- feature：`port/af_models/features/af_models.json`（13,362,308 B，5 patch，总 body 6,680,994 B）。
- 生成脚本：`port/af_models/build_af_feature.py`。
- 镜像：`port/af_models/Z_9_0532_af.bin`（101,846,611 B）
  - container sha256 `2705d29f9fdd85baeae306d19f1d91f10bdfe840c5defad7caa8c3a4cd8b46a3`
  - eg payload sha256 `5718a5b77230e24aec482154918873a9920e6a04e787b19fd1cb69800f326243`
  - header SHA-1 `01e4fbfcda8d27ebdcc497b03a9677a64455a753`
- 交付副本：桌面 `Z9_flash_5.32_FINAL26_AF` 与 `D:\Z9_firmware\01_推荐刷机_FINAL26_AF`（含 bin、说明.md、验收证据.md、SHA256SUMS.txt）；上一版 FINAL24 归档到 `D:\Z9_firmware\02_已发布\FINAL24`。

## 5. 验证结果

- `port/gate.py`：PASS，fail 0 / warn 1（字符串 id 3263–3265 预留区，历史遗留）；12 feature / 321 写入 / 变更 4,761,429 B。
- `port/verify_image.py`：签名 OK；41 patches（25 branch + 16 immediate）；25 branch 落 payload；3×Ver.05.32.00。
- `port/af_models/verify_af.py`：五条记录头 SHA、body SHA、源文件逐字节、长度字段、body 外 0 差异、非 eg 模块逐字节一致 — 全部 PASS。
- qmenu/z9-qemu：冷启动到拍摄 UI；`menu,menu,down*8,ok` 11 接触；4/4 检查 PASS；OCR 11 帧；run `/root/qmenu/runs/run-20261215-091811`。

## 6. 未验证边界

- **qemu 不跑 PCNNP 推理**：五类识别效果、对焦速度、稳定性、功耗均未证，需真机验证。
- 真机验证建议：刷后分别用单点 AF / 区域 AF 对人物、动物、鸟、车辆、飞机各拍一组，和原厂/ FINAL24 对比识别框、追焦粘性、失败率。
- FINAL24 原有真机未验项（4.1K 3:2 实拍、预拍摄 NEF 落卡/首下快门闪屏）继续沿用。
- 回滚路径：FINAL24 / RESTORE_v3 / 官方 5.31；ex1990 引导模块逐字节未动。
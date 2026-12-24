# FINAL24 报告（4.1K 3:2 安全变体）

- 底座：`port/base/v3.bin`（container 34ada2fe…）
- 产物：Z_9_0532.bin，101,846,611 B，container sha256 **60c40b3b77e43ae7c66a88159c2357585090c38227d9b90a4567358da93dbd9b**，eg sha256 949c69abddacb908acb314b7a29ebac85611b7547e84df49e1778873edf73737
- 11 feature：og_slots_labels / og_dyn_hdr / og_slots / og_slots_hdr7 / og_slots_menu / h265_fix_v5 / log_tone / prores_lt6 / flash_fix_b3 / nraw41k32_safe（165 处 / 348 B）/ k41_32_delta（38 处 / 86 B）
- 316 处写入、267,366 B；gate PASS（fail 0 / warn 1：串 id 3263–3265 落预留区）

## 与 FINAL23 的差别
行 5(119.9p)、6(100p) 保持 **4140×2330 16:9**，标签 2097/2098 保持 2322；行 7（59.9p）及以下 3:2 = 4140×2760、标签 2752。

## 验证
- 几何表实测：FINAL24 行 5/6 = 4140×2330、行 7 = 4140×2760；标签 2097/2098=2322、2099–2103=2752。
- 模拟器 capture：/root/runs/f24-cap3/DSC_0001.NEF，80,790,016 B，整文件 sha caa0d412…c6f0，**像素区 [0x100000,end) sha256 = 9e0680f80255cd650f7fa676ca1e738a4654b6bb56490d18382a8e0928dd84da（= v3 基线）**。
- 第一次 capture 卡在 contact 41（/root/runs/f24-cap），重跑通过 ⇒ 判为一次性抖动，不是回归。

## 未验证
60p 及以下 4.1K 3:2 实拍（编码器接受度、文件头标称）、ProRes RAW HQ 4.1K 3:2、120/100p 16:9 与 stock 完全一致（只比了表与标签）。

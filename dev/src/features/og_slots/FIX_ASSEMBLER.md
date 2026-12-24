# FIX_ASSEMBLER — og_slots 线：真汇编器重生成全部桩

日期 2026-12-08 · 作者 子代理 og-asmfix · 底座 `port/base/v3.bin`（101,846,611 B，已含 05.32 版本戳）

---

## 0. 结论（先看这段）

**这个包已经可以交给 lead 跑 qemu 冷启动判据。**

| 项目 | 值 |
|---|---|
| 出包容器 | `port/out_gate/og_slots_fix.bin` |
| container sha256 | `65755a6992a5a8606c69f4971a3f4d8638c52498d5da87f1ab57bd6870fb696b` |
| eg payload | `port/og_slots/out/og_slots_fix.eg.bin`（81,823,629 B） |
| eg sha256 | `ff100d3629485414760cc1eb2a064271d8e2dbe8119bb3561b591346d0029e52` |
| 静态检查 | `check_og_slots.py` → **54 checks, 0 failed, RESULT PASS** |
| 出包后检查 | `check_og_slots.py --build …` → **62 checks, 0 failed, RESULT PASS** |
| 反汇编审计 | `audit_asm.py` → **47 insns / 14 branches audited, 0 failures** |
| gate | **RESULT: PASS (fail 0, warn 1)** |
| 桩机器码来源 | 全部由 clang + ld 汇编链接产出，生成器里**已不存在任何手写编码器** |

唯一的 warn 是串 id 3263..3265 落在 `port/STRING_IDS.md` 的预留区（本项目自己登记的 3246..3262 占位之后），不涉及字节正确性。

---

## 1. 死机根因复核 —— 与 lead 给的叙事不一致，必须如实更正

lead 的判据：上一版 `og_slots` 包冷启动即死，根因是「cave 桩内部的回跳被写成 0x17EF6EE5 / 0x17EF6EFA，偏了约 1.6 万条指令」。

实测结论：**这两个桩字节本来就是对的，不是死因。**

对上一版已交付包 `port/og_slots/out/og_slots_full.eg.bin` 做 objdump，桩 A 在 VA 0x40AF0600：

```
0x40AF0618  17ef6ee5  b  0x406cc1ac      <- lead 说的"偏了 1.6 万条"
0x40AF061C  17ef6efa  b  0x406cc204      <- lead 说的"偏了 1.6 万条"
```

0x406CC1AC 与 0x406CC204 正是站点 0x406CC1A4 被 hook 之后 stock 代码的两个续点（fall-through 与 `b.le` 目标），见 stock 原始布局：

```
0x406cc19c  b.eq   0x406cc1d0
0x406cc1a0  ldrh   w9, [x20, #166]      <- 站点 A 上一句
0x406cc1a4  cmp    w9, #0x911           <- 站点 A（被 b 覆盖）
0x406cc1a8  b.le   0x406cc204           <- 续点1
0x406cc1ac  cmp    w9, #0x912           <- 续点2
```

所以「0x14109117 / 0x14109147 的 hook 是对的、cave 回跳偏了」这个判断是错的：**两边都对**。因此上一版若真在冷启动死掉，原因在别处（h265_fix 的 `bl` imm26 越界、hdr7/dyn_hdr 分派、标签池或拷贝上界），不在本线的桩编码里。

本次改造的价值因此不是「修一个算错的偏移」，而是**结构性防错**：把桩的机器码从手写位域改成汇编器产物，让这类错误不可能再发生（并且用逐字节等价比对证明了语义没变）。

> 顺带记录一个测量口径提醒：`17ef6ee5` 的 imm26 = 0x1EF6EE5，×4 = 0x7BDBB94 ≈ 130 MB，看起来"超过 ±128 MB"，但那是**对站点地址**而言的直觉；对它自己所在地址 0x40AF0618 而言位移只有 −0x42446C（−4.34 MB），完全合法。判 b/bl 是否越界必须按"指令自身地址 → 目标"算，不能拿别的基址比。

---

## 2. 改造范围

### 2.1 新增 `port/og_slots/asmcave.py`

走真工具链（WSL Ubuntu-24.04）：`clang --target=aarch64-linux-gnu -c` → `aarch64-linux-gnu-ld -Ttext=<base> -e 0 --defsym=NAME=VA …` → `objcopy -O binary --only-section=.text` → `nm -n` 取符号 → `objdump -d` 保反汇编。

```python
assemble(source, base_va, defs=None, label="cave") -> Code
    .bytes .words .syms .disasm .at(off)
abs_text(reg, value)          # movz/movk 文本（不链接也能用的绝对地址装载）
disasm_binary(raw, base_va)   # 任意 blob 反汇编
parse_disasm(text) -> [(va, hex, mnem, ops)]
```

关键点：**外部目标一律通过链接脚本的 `--defsym=<name>=0xVA` 让 ld 自己算 rel32/rel19**，不再由 Python 拼 imm 位域。

### 2.2 重写 `port/og_slots/mk_og_slots.py`

- 删掉全部手写编码器：`b_imm26 / b_cond / movz_w / movz_x / movk_x16 / add_w / sub_w / cmp_w_imm / cmp_w_reg / csel_w / ldrh_w / words` 与 `class Asm`。
- 新增 `asm_at(va, src, defs, what)`（汇编并断言长度）、`cur(eg, va, n)`、`stock(eg, va, src)`（**汇编 stock 原文并断言字节与底座里现存的完全一致**，等于每次生成都反向自校基准）。
- 站点/表布局/语义/补丁顺序/why 与 note 文案全部保持不变。
- 桩内分支全部用局部标签（`b.eq 1f` 风格写作显式 label：`set4:` / `replay_taken:`），外部续点用 `--defsym`。

### 2.3 等价性证明（重要）

新生成器产出的三个 feature 与上一版**已交付文件逐字节相同**（说明"换实现不换语义"）：

| feature | 大小 | sha256 |
|---|---|---|
| `features/og_slots.json` | 7593 B | `ee14e5e1de09ab2cfd680989685df275c97dac18e5986e1ace0cc394a68054e1` |
| `features/og_slots_hdr7.json` | 785 B | `6beeaf055a9b28386b84b772c79033484c79ada657ed5e983c1d972242a7d147` |
| `features/og_slots_menu.json` | 14812 B | `3e1ae0c92c1a9106e0178ee96ab78c8ed6198e6ddf245d8f61d76ac4384f7603` |

与 `REPORT.md` 里登记的 sha256 完全一致。`og_slots_labels.json` 由既有的 `mk_og_labels.py` 产出，未改。

> 已知文案瑕疵（不影响字节）：`og_slots.json` 的 note 仍写 "hook at 0x406CC19C"，实际两个 hook 站点是 **0x406CC1A4** 与 **0x406CC1E4**。为保持逐字节等价没有改它，在此更正。

---

## 3. 桩清单 + 反汇编

完整逐条反汇编（含每句十六进制）见 **`port/og_slots/out/asm_audit.txt`**，由 `audit_asm.py` 从**出包容器**里解出来的 eg 直接 objdump 生成。摘要：

### 3.1 有分支的桩（全部 14 条分支）

```
cave_arm_fine              0x40AF0580  20 B   (eg+0x990580)
  0x40AF0580  51001109  sub    w9, w8, #0x4
  0x40AF0584  71000d3f  cmp    w9, #0x3
  0x40AF0588  11005528  add    w8, w9, #0x15
  0x40AF058C  1a9f3108  csel   w8, w8, wzr, cc
  0x40AF0590  1408c0f7  b      0x40d2096c        <- indexer tail

cave_arm_basic             0x40AF05A0  20 B
  0x40AF05A0  51001109  sub    w9, w8, #0x4
  0x40AF05A4  71000d3f  cmp    w9, #0x3
  0x40AF05A8  1100b528  add    w8, w9, #0x2d
  0x40AF05AC  1a9f3108  csel   w8, w8, wzr, cc
  0x40AF05B0  1408c0ef  b      0x40d2096c        <- indexer tail

cave_h_class4_406cc1a4     0x40AF0600  40 B   (站点 A 的 5512 高度桩)
  0x40AF0600  79414e89  ldrh   w9, [x20, #166]
  0x40AF0604  5282b10b  mov    w11, #0x1588      // 5512
  0x40AF0608  6b0b013f  cmp    w9, w11
  0x40AF060C  540000a0  b.eq   0x40af0620        <- 本地 set4 标签
  0x40AF0610  7124453f  cmp    w9, #0x911
  0x40AF0614  5400004d  b.le   0x40af061c        <- 本地 replay 标签
  0x40AF0618  17ef6ee5  b      0x406cc1ac        <- stock 续点 fall-through
  0x40AF061C  17ef6efa  b      0x406cc204        <- stock 续点 b.le 目标
  0x40AF0620  52800089  mov    w9, #0x4
  0x40AF0624  17ef6f15  b      0x406cc278        <- stock class-4 臂入口
hook_h_class_406cc1a4      0x406CC1A4  4 B
  0x406CC1A4  14109117  b      0x40af0600        <- 站点 A hook

cave_h_class4_406cc1e4     0x40AF0700  40 B   (站点 B 的 5512 高度桩)
  0x40AF0700  79414e8a  ldrh   w10, [x20, #166]
  0x40AF0704  5282b10b  mov    w11, #0x1588      // 5512
  0x40AF0708  6b0b015f  cmp    w10, w11
  0x40AF070C  540000a0  b.eq   0x40af0720        <- 本地 set4 标签
  0x40AF0710  7121bd5f  cmp    w10, #0x86f
  0x40AF0714  5400004c  b.gt   0x40af071c        <- 本地 replay 标签
  0x40AF0718  17ef6eb5  b      0x406cc1ec        <- stock 续点 fall-through
  0x40AF071C  17ef6ec6  b      0x406cc234        <- stock 续点 b.gt 目标
  0x40AF0720  52800089  mov    w9, #0x4
  0x40AF0724  17ef6ed5  b      0x406cc278        <- stock class-4 臂入口
hook_h_class_406cc1e4      0x406CC1E4  4 B
  0x406CC1E4  14109147  b      0x40af0700        <- 站点 B hook
```

### 3.2 无分支的桩（保持 4/8 B 就地改写）

| 补丁 | VA | B | 反汇编 |
|---|---|---|---|
| guard_fine_5class | 0x40D208B8 | 4 | `7100113f cmp w9, #0x4`（stock `cmp w9,#3`） |
| guard_basic_5class | 0x40D208EC | 4 | `7100113f cmp w9, #0x4` |
| jt_base_fine | 0x40D208C0 | 8 | `d280a00a mov x10,#0x500` + `f2a815ea movk x10,#0x40af,lsl16` → **0x40AF0500** |
| jt_base_basic | 0x40D208F4 | 8 | `d280a80a mov x10,#0x540` + `f2a815ea` → **0x40AF0540** |
| reader_base_40d20798 | 0x40D20798 | 4 | `d280000a mov x10,#0` |
| reader_base_40d207a0 | 0x40D207A0 | 4 | `f2a815ea movk x10,#0x40af,lsl16` → x10 = 0x40AF0000（Fine 行表） |
| sibling_base_40d209c4 | 0x40D209C4 | 4 | `d280000a mov x10,#0` |
| sibling_base_40d209cc | 0x40D209CC | 4 | `f2a815ea movk x10,#0x40af,lsl16` |
| basic_shift_40d20914 | 0x40D20914 | 4 | `11005908 add w8,w8,#0x16`（stock #0x13） |
| basic_shift_40d20940 | 0x40D20940 | 4 | `11007509 add w9,w8,#0x1d`（stock #0x1a） |
| basic_shift_40d20950 | 0x40D20950 | 4 | `11008908 add w8,w8,#0x22`（stock #0x1f） |
| basic_shift_40d20960 | 0x40D20960 | 4 | `1100a509 add w9,w8,#0x29`（stock #0x26） |
| hdr_sizeidx_7 | 0x406CFDD8 | 4 | `7100153f cmp w9, #0x5`（stock #4） |
| menu param_base | 0x40AF3500 装载点 | 8 | `abs_text("x21", 0x40AF3500)` |
| menu param_count | 同上 | 4 | `movz w1, #83`（stock #0x50=80） |

---

## 4. 每条外部跳转的计算依据

机制：源文件里写 `b <symbol>`；`ld --defsym=<symbol>=0x<VA>` 提供绝对地址；**imm26/imm19 由 ld 计算**，Python 只负责把 `.text` 抠出来。所以下表里的 imm 是 ld 的产物、不是人算的：

| 桩 | 指令 VA | 类型 | 目标 VA | delta | imm | 合法性 |
|---|---|---|---|---|---|---|
| cave_arm_fine | 0x40AF0590 | b | 0x40D2096C | +0x2303dc | 573687 | ok |
| cave_arm_basic | 0x40AF05B0 | b | 0x40D2096C | +0x2303bc | 573679 | ok |
| 桩A | 0x40AF060C | b.eq | 0x40AF0620 | +0x14 | 5 | ok |
| 桩A | 0x40AF0614 | b.le | 0x40AF061C | +0x8 | 2 | ok |
| 桩A | 0x40AF0618 | b | 0x406CC1AC | −0x42446c | −1085723 | ok |
| 桩A | 0x40AF061C | b | 0x406CC204 | −0x424418 | −1085702 | ok |
| 桩A | 0x40AF0624 | b | 0x406CC278 | −0x4243ac | −1085675 | ok |
| 桩B | 0x40AF070C | b.eq | 0x40AF0720 | +0x14 | 5 | ok |
| 桩B | 0x40AF0714 | b.gt | 0x40AF071C | +0x8 | 2 | ok |
| 桩B | 0x40AF0718 | b | 0x406CC1EC | −0x42452c | −1085771 | ok |
| 桩B | 0x40AF071C | b | 0x406CC234 | −0x4244e8 | −1085754 | ok |
| 桩B | 0x40AF0724 | b | 0x406CC278 | −0x4244ac | −1085739 | ok |
| hook A | 0x406CC1A4 | b | 0x40AF0600 | +0x42445c | 1085719 | ok |
| hook B | 0x406CC1E4 | b | 0x40AF0700 | +0x42451c | 1085767 | ok |

- 最大跨度 ±4.35 MB，|imm26| ≤ 1,085,771 < 2^25（33.5 M），余量约 30 倍；`b.cond` 的 imm19 更是只有 2~5。
- 本次**没有**任何桩需要退化成 `abs(x16, target)` + `br x16`（跨度根本不够触发）。`abs_text` 只用于 3 处"把地址装进寄存器"的补丁（jt base ×2、reader/sibling base、menu param base）。
- 搬运绝对地址的补丁（`movz/movk` 对）同样是 `abs_text` 生成，与 stock 原文一起被 `stock()` 断言过：例如 `jt_base_fine` 的 stock 是 `movz x10,#0xff60` + `movk x10,#0x41f8` = 0x41F8FF60（stock 的 Fine 行表），新值 0x40AF0500 是 cave 里的联合表 —— 只换地址，指令形状不变。

---

## 5. 检查脚本输出

```
$ python3 port/og_slots/check_og_slots.py
...
54 checks, 0 failed
RESULT PASS
```

```
$ python3 port/og_slots/check_og_slots.py --build port/out_gate/og_slots_fix.bin
PASS  build carries og_slots                   21 patches, 1416 B
PASS  build carries og_slots_hdr7               2 patches, 12 B
PASS  build carries og_slots_menu               7 patches, 6408 B
PASS  build carries og_slots_labels             5 patches, 380438 B
PASS  copy-bound lift carried verbatim (0x408CF900 -> 0x40C00000) 080080d2/0818a8f2
PASS  build: state 237 -> cave page record      0x40AF3400
PASS  build: cave rows 80..82 titles            ['0xcbf', '0xcc0', '0xcc1']
PASS  build: cave 48-row table matches the generator 0x40AF0000
PASS  label ids 3263..3265 read 8256x5504 30/25/24p  ['[FX] 8256×5504  30p', ...]
62 checks, 0 failed
RESULT PASS
```

内容包括：JSON 卫生（纯 ASCII / 无 CRLF / offset 不重复 / 新数据不落 0x40C00000..0x412A817C）、包内 5 个 feature 无字节重叠、cave 48 行表逐字段、unicorn 索引器全扫 264 例（area×size×fps）+ A≤3 的 54 例不变 + class-4 上界、两个高度桩的 8 个出口地址、帧头分派（cmp word 必须是 0x7100153F、slot5==0x40AE0700、slot4 仍 0x40AE0700）、菜单结构与 83 行闸门、串 id 登记、标签池 supersede 全套、出包后逐补丁核对。

---

## 6. gate 出包

### 6.1 为什么不能带 `--stamp`

`port/base/v3.bin` **已经是打过版本戳的底座**（eg 里 `Ver.05.32.00` ×3、`Ver.05.31.00` ×0；模块名 `eg1990_053200.bi` / `li1990_053200.bi`）。`--stamp` 分支去找 `Ver.05.31.00` 命中 0 处，直接报 `FAIL 底座版本串命中 0 处（expect 3）` 并 exit(1)（`port/gate.py:63`）。

因此实际命令不带 `--stamp`；gate 的 `[C]` 段仍然**无条件**校验版本串 ×3、6 个模块 CRC、header SHA-1，所以验证强度没有损失。

### 6.2 为什么不喂 `v3_strings_append`

实测冲突：

```
conflict at VA 0x42752608: v3_strings_append wants 0xBC, og_slots_labels wants 0x0C
```

`og_slots_labels.json` 是**全量取代**关系（它把 v3_strings_append 的 5 个 patch 连同 lang tables/text 一起重新生成，见 `mk_og_labels.py` 的 ship 搬运逻辑），所以只喂 labels，不喂 v3strings。

### 6.3 最终 5 个 feature 与结果

```
python3 port/gate.py --base port/base/v3.bin --out port/out_gate/og_slots_fix.bin \
  port/og_slots/features/og_slots_labels.json \
  port/og_extra/features/og_dyn_hdr.json \
  port/og_slots/features/og_slots.json \
  port/og_slots/features/og_slots_hdr7.json \
  port/og_slots/features/og_slots_menu.json
```

`og_dyn_hdr` 必须带：`og_slots_hdr7` 的 slot5 指向 0x40AE0700，`check_og_slots.py` 第 132/154 行也会去读它。

```
dry-run: 0 conflicts
total writes 37   bytes changed vs base 253140
regions: opengate=7800 stock=344 string_pool=378972 string_text=1226
size 101846611
sha256 65755a6992a5a8606c69f4971a3f4d8638c52498d5da87f1ab57bd6870fb696b
PASS  module CRC (6 modules)
PASS  version string Ver.05.32.00 x3
PASS  header SHA-1 7bdd59ad8ccf6e7cf2cd59eead4cc7b545915080
RESULT: PASS (fail 0, warn 1)
```

warn 内容：串 id 3263..3265 落在 `STRING_IDS.md` 预留区（3246..3262 占位之后），属预期。

---

## 7. N-RAW 表读回（从出包容器读，不是从生成器读）

gate 的 `[D]` 段只在 feature 列表里出现 `opengate_3254` 时才跑（`port/gate.py:157`），本包按 `REPORT.md` 明令**不装**该 feature，所以读回由 `audit_asm.py` 自己做：

```
Fine  r21  VA 0x40AF01F8  8268x5512  30000/1001  4145 Mbps
Fine  r22  VA 0x40AF0210  8268x5512  25000/1000  3458 Mbps
Fine  r23  VA 0x40AF0228  8268x5512  24000/1001  3328 Mbps
Basic r45  VA 0x40AF0438  8268x5512  30000/1001  2095 Mbps
Basic r46  VA 0x40AF0450  8268x5512  25000/1000  1752 Mbps
Basic r47  VA 0x40AF0468  8268x5512  24000/1001  1681 Mbps
stock Fine r02  VA 0x41F901F0  8268x4652  30000/1001  3498 Mbps (16:9 kept)
stock Fine r03  VA 0x41F90208  8268x4652  25000/1000  2918 Mbps (16:9 kept)
stock Fine r04  VA 0x41F90220  8268x4652  24000/1001  2808 Mbps (16:9 kept)
```

新增行是真的 8256×5504（记录里存 8268 × 现场计算），stock 的 16:9 行没有被吃掉。

---

## 8. 交付物清单

| 路径 | 说明 |
|---|---|
| `port/out_gate/og_slots_fix.bin` | 出包容器（gate PASS） |
| `port/og_slots/out/og_slots_fix.eg.bin` | 抽出的 eg payload，81,823,629 B |
| `port/og_slots/out/asm_audit.txt` | 逐桩反汇编 + 14 条分支审计 + N-RAW 读回 |
| `port/og_slots/asmcave.py` | clang+ld 汇编后端（新） |
| `port/og_slots/mk_og_slots.py` | 生成器（重写为汇编器驱动） |
| `port/og_slots/audit_asm.py` | 出包后反汇编审计器（新） |
| `port/og_slots/features/{og_slots,og_slots_hdr7,og_slots_menu}.json` | 重生成，与旧交付逐字节相同 |

## 9. 复现

```bash
wsl.exe -d Ubuntu-24.04 -- bash -c 'cd /mnt/d/z9proj/nikon-fw && python3 port/og_slots/mk_og_slots.py --base port/base/v3.bin --outdir port/og_slots/features --nraw41k32 1 --menu 1'
wsl.exe -d Ubuntu-24.04 -- bash -c 'cd /mnt/d/z9proj/nikon-fw && python3 port/og_slots/check_og_slots.py'
wsl.exe -d Ubuntu-24.04 -- bash -c 'cd /mnt/d/z9proj/nikon-fw && python3 port/gate.py --base port/base/v3.bin --out port/out_gate/og_slots_fix.bin port/og_slots/features/og_slots_labels.json port/og_extra/features/og_dyn_hdr.json port/og_slots/features/og_slots.json port/og_slots/features/og_slots_hdr7.json port/og_slots/features/og_slots_menu.json'
wsl.exe -d Ubuntu-24.04 -- bash -c 'cd /mnt/d/z9proj/nikon-fw && python3 port/og_slots/check_og_slots.py --build port/out_gate/og_slots_fix.bin'
wsl.exe -d Ubuntu-24.04 -- bash -c 'cd /mnt/d/z9proj/nikon-fw && python3 port/og_slots/audit_asm.py'
```

## 10. 未证项（与上一版 REPORT.md 一致，未被本次改动消除）

1. 菜单新增的 3 行（cave 行 80..82）在 UI 里能否被选中 —— 需要真机/模拟器交互。
2. `[x20+0xa6]` 是否真为 5512 选择器值 —— 由站点上下文推断，桩按"等于 5512 就走 class-4"实现。
3. size index 7 是否真能到达 —— 本包把闸门从 4 抬到 5、并让 hdr 的 size idx 7 落入新分支，但"相机确实会送 7"需运行验证。

## 11. 给 lead 的话

- 本包 **已可交给你跑 qemu 冷启动判据**（selector 应回到 27、lines > 83k）。
- 但请同时注意：**本线的桩不是上一版死机的根因**（第 1 节证据）。若冷启动仍死，请优先看 h265_fix 的 `bl`（`0x97E1DCE4`，imm26 = 0x3E1DCE4 ×4 ≈ 260 MB，对自身地址仍是越界 → 一执行必飞），以及 hdr7/dyn_hdr 分派链和标签池 supersede。
- 同理，如果单装本包仍死而**去掉 h265_fix** 就活，那就直接锁定 h265_fix。

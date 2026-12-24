# H.265 100/60/45/30/20% 五档「选中」修复（h265_fix）

> 目标页：视频菜单 → **Video file type**（页记录 VA `0x44D1CE30`，页 id 0x0F 家族）
> 症状：五档行能滚到、能高亮，按 OK 后**静默回退原格式**，档位无效。
> 本包：`port/h265_fix/out/h265_fix.v3.bin`（container sha256 `96d5839d…`）
>
> **⚠ 已被 FIX_ASSEMBLER.md 取代（2026-12-08）。** 本文描述的桩是手写 A64 编码生成的，
> 该版本冷启动即死：S_RATE 尾进入却没保存 x30（memcpy 返回落回桩内 → 死循环），
> S_SUB 漏掉被替换的 `ldr w2,[x8,#0x18]`（key 恒为垃圾值 → 全部回退 value 2）。
> 新的包 `port/out_gate/h265_fix2.bin`（eg sha256 `cf56e0cc…`）把全部桩改成
> clang+ld 产物，站点/表/语义未变，check 161 项 + gate 全 PASS。见 **FIX_ASSEMBLER.md**。
> 本文其余部分（机制、站点、表结构、页面记录）仍然有效。

---

## 0. 结论速览（已证 / 未证）

| 判定 | 内容 |
| --- | --- |
| ✅ 已证（静态+正向模拟） | ① 五档行 key `0x30C4..0x30C8` 现在能查到格式值 **3 = stock H.265 10-bit MOV**，不再走回退值 2；② 提交桥把档位 1..5 写进 RAM 设置 `0x06000F0E`（unicorn 实测 setter 调用 5 次、参数正确）；③ 码率钩子按档位选 5 张预缩放表之一并把 `dst`/`行号`/`w2=0x24` 正确交给真 memcpy（5 档 src 地址与 bps 逐条验证）；④ 17 行页表/指针表/count 与 5 档 label 串 id 全部对齐；⑤ 包本身 gate **RESULT: PASS**、6 模块 CRC 全过、版本串 Ver.05.32.00 x3；⑥ 运行时**零写入 0x40xxxxxx**（反汇编 + unicorn 双查，无任何 ld/st 目标落在 payload 镜像段）。 |
| ⚠️ 未证（需真机/qemu 动态） | D1 菜单选中后 `0xA03F31B1C`（档位设置单元）真的变成 1..5；D2 提交后 `0xA03F31AFC`（格式设置单元）= 3、不再回退；D3 17 行在真机 LCD 上的渲染与滚动；D4 新 bps 表真的被编码器消费（录一段比对比特率）；D5 档位设置在重启后是否保持。→ §5 给出 lead 可直接跑的 qmenu 命令与判据。 |

**根因一句话**：stock 提交函数 `0x40564F24` 用行记录 f6 去 `0x41FFC7D4` 的 item→value 表里查格式值（count 硬编码 `0xA`），查不到就走 `0x40564F9C mov w21,#2` 静默回退「H.265 8-bit」。已部署的 13e 包把五档 key 塞进了表里但给了非法值 9..13，等于「查到了、但格式值非法」，下游同样丢弃 ⇒ 表现为回退。本包把表扩到 17 条、五档一律 **3**，并补上档位与码率两条链路。

---

## 1. 机制复核（用户已定死，本轮只补证，不重查）

### 1.1 提交路径 `0x40564F24`（逐条字节核对）
```
stp x21,x20,[sp,#-0x20]! ; stp x19,x30,[sp,#0x10]
mov w19,#0xf06 ; movk w19,#0x600,lsl#16        ; 设置 id 0x06000F06（当前格式）
mov x20,x0 ; bl 0x403E74A8                      ; 旧值 -> w20
ldr x8,[x20]                                    ; 菜单 ctx
mov x21,#0xc7d4 ; movk x21,#0x41ff,lsl#16       ; 表 0x41FFC7D4   <-- 站点 0x40564F44
ldrh w10,[x8,#0x58] ; ldrh w8,[x8,#0x32]
mov w10,#0x2c ; madd x8,x8,x10,x9               ; row = rows[idx], 44 B/行
mov w1,#0xa                                     ; count 10        <-- 站点 0x40564F60
ldr w2,[x8,#0x18]                               ; key = 行记录 f6  <-- 站点 0x40564F80
mov w3,#-1 ; bl 0x403E67BC                      ; 有界线性查找
cmn w0,#1 ; b.eq 0x40564F9C                     ; 查不到 -> w21=2 回退
add x8,x21,w0,uxtw#3 ; ldr w21,[x8,#4]          ; 命中 -> 表项 value
mov w0,w19 ; mov w1,w21 ; bl 0x403E74AC         ; setter(0x06000F06, value)
cmp w20,w21 ; b.ne 0x40564FC0                   ; 值变了才 OSD + 应用提示
```
- 表 `0x41FFC7D4`：**8 B/条（u32 key, u32 value）**，stock 实有 19 条但 count=10 遮住后 9 条；值域 1..6。
- value 语义（决定性）：`3 = H.265 10-bit MOV（label 0x7DC）`、`2 = H.265 8-bit（0x72C）`、`1 = H.264 8-bit（0x72D）`、`4 = ProRes 422 HQ 10-bit（0x736）`、`5 = ProRes RAW HQ（0x82B）`、`6 = N-RAW 12-bit（0x82A）`。
  → 旧 `port/h265_menu` 把五档映射成 **6（N-RAW）** 是错的；正确目标是 **3**。
- **「别处是否还校验 10」的答案**：还有一处 `0x405657D4 mov w1,#0xa`（函数 `0x4056569C`），但它在 `0x40565844` 之前就把非 stock key 全部 `b` 出去（只处理 0x2FF2/0x307F/0x30B6/0x2FF3/0x30B7/0x3080），我们的 `0x30C4..0x30C8` 在第 2 步就退出 ⇒ **该处 count 保持 10 不动**（最小改动，见自检 A5）。
- 页面信息行构造 `0x40564220` 读的是 `getter(0x06000F06)`，用 6 条 value→label 表 `0x41FFBE88`（count 在 `0x4056429C`）查文案 ⇒ 我们把这张表扩到 8 条（多出 value 7/8 = ProRes LT/Proxy）。

### 1.2 码率选择器 `0x402F2078`
key = (mode, depth, size, fpsIdx) 4 元组 → 行号 0..44；尾部 `0x402F2154` 构造表基址 `0x41EDC924`（全镜像唯一一处）、`w2=0x24`，然后
```
0x402F216C mov x0,x1
0x402F2170 mov x1,x8
0x402F2174 b  0x4127F880        ; 原词 0x143E35C3，memcpy(dst=x0, src=x1, 0x24)
```
表 = 45 行 × 36 B（9×u32）：+0x00 mode、+0x04 (w<<16)|depth、+0x08 高、+0x0C fps×1000、+0x10 1000/1001、+0x14 fps、+0x18 1|2、**+0x1C bps**、+0x20 1|2。行 0..10 = H.264；11..27 = HEVC 8-bit；**28..44 = HEVC 10-bit**。

---

## 2. 实现（对照任务的 5 条要求）

### 2.1 要求①：表复制到 cave、扩到 15/17 条、改 count
- `0x41FFC7D4` 前 10 条原样复制到 **`0x40B71000`**，追加 7 条：
  `(0x30CA,7) (0x30CB,8) (0x30C4,3) (0x30C5,3) (0x30C6,3) (0x30C7,3) (0x30C8,3)`
- `0x40564F44/48`：`movz x21,#0x1000 / movk x21,#0x40B7,lsl#16`
- `0x40564F60`：`mov w1,#0xa`（0x52800141）→ `mov w1,#17`（0x52800221）
- `0x405657D4`（第二处 count）**保持 10**：该路径只对 stock key 生效，已在 §1.1 证明。
- 值为什么是 3 而不是 15 条里"新造一个 7/8"：**下游只认 1..6**；新 value 必被丢弃 ⇒ 五档必须复用 value 3。

### 2.2 要求②：页面保持 17 行渲染
页记录 `0x44D1CE30` 20 B 改写（只动这 20 B，`+0x14` 的 0x4C 之后保持 stock）：
`rows=0x40B71200`、`ptrs=0x40B71500`、`u16 count=17`、`u16 0x004C`（保留）。
行表 `0x40B71200`（17 × 44 B）与指针表 `0x40B71500`（17 × u64）完全搬到 cave：

| idx | f0 串 id | f6 item id | 来源 | 期望格式值 |
| --- | --- | --- | --- | --- |
| 0..3 | 0x82A / 0x82B / 0x736 / 0x736 | 0x307F / 0x3080 / 0x2FF2 / 0x30B6 | stock 原样 | 6 / 5 / 4 / 4 |
| 4 | 0xC86 = 3206 'ProRes 422 LT' | 0x30CA | 克隆 stock row2 | 7 |
| 5 | 0xC87 = 3207 'ProRes 422 Proxy' | 0x30CB | 克隆 stock row3 | 8 |
| 6..11 | stock | 0x2FF3 / 0x30B7 / 0x2FF4 / 0x30B8 / 0x2FF5 / 0x30B9 | stock 原样 | 3 / 3 / 2 / 2 / 1 / 1 |
| 12..16 | 0xC88..0xC8C = 3208..3212 | 0x30C4..0x30C8 | 克隆 stock row5（0x7DC H.265 10-bit） | **3** 全同 |

- 顺带修掉 13e 的两个 bug：13e 丢了 stock 的 `0x2FF2` 行、且 `0x30B7` 出现两次；本包按 stock 顺序还原，17 行 f6 **唯一**。
- `ptrs` 新行一律复用 stock item blob `0x4304F5D0`（真机已证能进提交路径；提交路径按**行记录自己的 f6** 查表，与 blob 无关）。
- 五档行 `f5=0xFFFF`、ProRes 两行 `f5=0`（与已部署 13e 的真机实测形态一致 ⇒ 行渲染路径已证）。
- 串 id：**不新增任何 id**，复用 port/v3strings 已登记的 3208..3212（`H.265 100%/60%/45%/30%/20%`）与 3206/3207，见 `port/STRING_IDS.md` 的 h265_5tiers 段。

### 2.3 要求③：五个菜单桩 —— 本方案**没有桩**
五档行沿用 stock item blob，提交时直接进 `0x40564F24`；档位写入由**提交桥 S_SUB** 完成（挂在 `0x40564F80`，全页唯一入口）：

```
S_SUB @ 0x40B70000（23 条 / 0x5C B，用 b 不用 bl；从 0x40564F80 进入）
  movz w10,#0x30C4 ; sub w10,w2,w10 ; cmp w10,#5 ; b.lo .tier   ; 0x30C4..0x30C8
  movz w11,#0x2FF3 ; cmp w2,w11 ; b.eq .one                       ; stock H.265 10-bit 行
  movz w11,#0x30B7 ; cmp w2,w11 ; b.eq .one
  b 0x40564F84                                                    ; 其它 key 逐字节走 stock
.tier: add w10,w10,#1 ; b .write                                  ; tier = 1..5
.one:  mov w10,#1                                                 ; 回到 100%
.write: stp x22,x30,[sp,#-0x10]! ; stp w1,w2,[sp,#-0x10]!
        mov w1,w10 ; mov w0,#0xF0E ; movk w0,#0x600,lsl#16
        bl 0x403E74AC                                             ; setter(0x06000F0E, tier)
        ldp w1,w2,[sp],#0x10 ; ldp x22,x30,[sp],#0x10
        b 0x40564F84                                              ; 回 stock 继续查表+写格式
```
- **RAM-safe**：全程只有 `stp/ldp` 打到**栈**，状态只经 setter 写进设置服务（其值单元在 DDR `0xA03F31B1C`）；**没有任何 0x40xxxxxx 写**（自检 B2 + unicorn C1 双查）。
- save/restore 保全了现场：`w1=count`、`w2=key`、`x8=行记录`、`x21=表基址` 在回跳后都必须原样（C1 已断言），因此 stock 的 `bl 0x403E67BC` 与 `setter(0x06000F06)` 行为完全不变。
- 效果：OK → 先写档位（1..5）→ 再走 stock 全流程（写格式值 3 + OSD + 应用提示）。

### 2.4 要求④：码率钩子 S_RATE
```
S_RATE @ 0x40B70100（27 条 / 0x6C B，从 0x402F2174 进入；活寄存器 x0=dst、x9=行号、w2=0x24）
  stp x19,x20,[sp,#-0x20]! ; stp x21,x22,[sp,#0x10]
  mov x19,x0 ; mov x20,x9
  getter(0x06000F06) ; cmp w0,#3 ; b.ne .zero      ; 非 H.265 10-bit -> 用 stock 表
  getter(0x06000F0E) ; sub w0,w0,#1 ; cmp w0,#5 ; b.lo .go
.zero: mov w0,#0                                    ; 未设/越界 -> tier0
.go:   movz x8,#0x2000 ; movk x8,#0x40B7,lsl#16     ; 表阵 0x40B72000
       lsl w0,w0,#11 ; add x8,x8,w0,uxtw            ; +tier*0x800
       mov w9,#0x24 ; madd x1,x20,x9,x8             ; src = 表 + 行号*0x24
       mov x0,x19 ; mov w2,#0x24
       ldp x21,x22,[sp,#0x10] ; ldp x19,x20,[sp],#0x20
       b 0x4127F880                                 ; 尾跳真 memcpy
```
- 5 张表 @ `0x40B72000` 步长 `0x800`（每表 45×36 = 1620 B，尾部补 0）：tier0 = stock 逐字节拷贝；tier1..4 把 **每行 +0x1C 的 bps** 按 100/60/45/30/20% 缩放，`(bps*pct+50)//100`（四舍五入），其余 32 字节一字不改。例：1080p30 10-bit 行 56 Mbps → 56 / 33.6 / 25.2 / 16.8 / 11.2 Mbps；8K30 10-bit 480 → 480 / 288 / 216 / 144 / 96。
- 夹取 + 格式门控都做在钩子里，所以「档位没设 / 设了别的格式」时行为与 stock **逐字节一致**（C2 已断言 src 落回 tier0 表、bps=56000000）。
- hook 结构合规：**原指令语义回放**（`mov x0,x1 / mov x1,x8 / w2=0x24` 在块内重建）+ **尾跳真 memcpy**；BL 的 PC 从 site+4 起算（本块内 `bl` 均以 `va+0x4C/0x18/0x2C` 计算）。

### 2.5 要求⑤：只用一套新设置 id
- 档位 = `0x06000F0E`（page 0x0F item 14，条目标 sign 9，值单元 **`0xA03F31B1C`**，5.31 全模块 **0 消费**；注册闸门只看页码 ⇒ 0x06/0x07 双命名空间同一单元）。
- 五档分别写 **1..5**（100/60/45/30/20%）；stock 的两个 H.265 10-bit 行写 1（避免「从档位 5 切到普通 H.265 10-bit 后仍是 20%」）。
- 格式值照旧写 `0x06000F06`（stock 行为，未改语义）。

### 2.6 改动清单（13 patch + 必需前置 feature）
| # | eg_offset | VA | 大小 | 内容 |
| --- | --- | --- | --- | --- |
| 1 | 0x0A10000 | 0x40B70000 | 364 B | cave 代码：S_SUB(+0x00) / S_RATE(+0x100) |
| 2 | 0x0A11000 | 0x40B71000 | 136 B | item→format 表 17 条 |
| 3 | 0x0A11100 | 0x40B71100 | 64 B | value→label 表 8 条 |
| 4 | 0x0A11200 | 0x40B71200 | 748 B | 17 行记录 |
| 5 | 0x0A11500 | 0x40B71500 | 136 B | 17 个 item blob 指针 |
| 6 | 0x0A12000 | 0x40B72000 | 10240 B | 5 张预缩放码率表 |
| 7 | 0x04BBCE30 | 0x44D1CE30 | 20 B | 页记录 rows/ptrs/count |
| 8 | 0x00404F44 | 0x40564F44 | 8 B | 表基址 → 0x40B71000 |
| 9 | 0x00404F60 | 0x40564F60 | 4 B | count 10 → 17 |
| 10 | 0x00404F80 | 0x40564F80 | 4 B | `ldr w2,[x8,#0x18]` → `b S_SUB` |
| 11 | 0x0040428C | 0x4056428C | 8 B | label 表基址 → 0x40B71100 |
| 12 | 0x0040429C | 0x4056429C | 4 B | label 表 count 6 → 8 |
| 13 | 0x00192174 | 0x402F2174 | 4 B | `b 0x4127F880` → `b S_RATE` |

**必需前置**：`port/v3strings/features/v3_strings_append.json`（把冷启动拷贝上界 0x408CF900 抬到 0x40C00000；否则 cave 0x40B7xxxx 不会被拷进 RAM）。cave 全区 0x40B70000..0x40B74800 位于 v3 全零窗口 0x40B652D0..0x40BE4000 内，且避开禁碰窗 0x40C00000..0x412A817C。

---

## 3. 已证（静态 / 正向模拟）明细

### 3.1 自检脚本 `port/h265_fix/check_h265_fix.py` → **114 checks passed, 0 failed, RESULT: PASS**
```
wsl.exe -d Ubuntu-24.04 -- bash -c "cd /mnt/d/z9proj/nikon-fw && python3 port/h265_fix/check_h265_fix.py"
```
分组：
- **A 结构**：patch 边界/重叠/禁写窗；cave 在 stock 全零且在空档内；17 行顺序与克隆关系（逐字节比对 stock 模板）；item→value 17 条（value 1..8）；label 表 8 条；页记录 & ptrs；6 个代码站点逐字与原词对照（含「0x405657D4 保持 10」）；5 张码率表逐行 bps 与其余字节；冷启动拷贝上界（stock 0x408CF900 < CAVE_LO ⇒ 必须并 v3strings；并后 0x40C00000 ≥ CAVE_HI）。
- **B 反汇编**：S_SUB / S_RATE 用 capstone 反汇编并与设计逐条比对；**扫描全块确认没有任何 `ldr/ldrb/str/strb` 的基址来自 0x40xxxxxx 常量**（硬禁令检查）。
- **C unicorn 正向模拟**：
  - C1（S_SUB）：五个 key `0x30C4..0x30C8` 分别调用 `setter(0x06000F0E, 1..5)`；stock key `0x2FF3/0x30B7` → 1；`0x2FF2/0x30B9/0x1234` → **零 setter 调用**（纯 pass-through）；回跳后 `w1/w2/x8/x21/sp` 全部完好。
  - C2（S_RATE）：tier1..5 的 src = `0x40B72*0C`（cave + tier*0x800 + 43*0x24），对应 bps 56M/33.6M/25.2M/16.8M/11.2M（100/60/45/30/20%）；`sp/x19..x22` 恢复；档位=0、档位=6、格式=2、格式=4 一律落回 stock 表（bps=56000000）。

### 3.2 出包与字节归因
```
wsl.exe -d Ubuntu-24.04 -- bash -c "cd /mnt/d/z9proj/nikon-fw && python3 port/gate.py \
  --base port/base/v3.bin --out port/h265_fix/out/h265_fix.v3.bin \
  port/v3strings/features/v3_strings_append.json port/h265_fix/features/h265_fix.json"
```
- `[B] dry-run 0 冲突`；`[C]` **RESULT: PASS (fail 0, warn 1)**；warn 仅来自 v3_strings 的 id 3205..3245 落在登记表预留区（与本 feature 无关）。
- 出包后独立复核（`_work/verify_final.py`）：从容器里抽出 eg payload，与 base eg 逐字节 diff ⇒ **97213 个变化段、全部落在 18 个 patch 区间内**（13 个本 feature + 5 个 v3strings），**无一处越界改动**，总变化 251859 B（与 gate 一致）。

### 3.3 哈希
| 文件 | sha256 |
| --- | --- |
| 容器 `port/h265_fix/out/h265_fix.v3.bin` | `96d5839d2d971589bf379b5189954eed3a25e6ecc2479cfa74beaa19c925e9c1` |
| eg payload（容器内，gate 报告 `h265_fix.v3.eg.bin` 同） | `3103032a32a0b85b49a863ef99980ff4b940d6ee0b0c20cb8d2b670e5355c61e` |
| `features/h265_fix.json` | `699ecebd1eb134f050758f37865a36afbb03d7a1c5dd0e25e5b1d1df526b7ca3` |
| `mk_h265_fix.py` | `969512c8a4e8a1b36e5424b1088c6f1af402bcab77a99a3952fdaa29d7e84413` |
| `check_h265_fix.py` | `f33c32720807e18a71bf237929487ab6d6386547e430f09819313eb5a5e2f73b` |

容器 size 101846611 B；header SHA-1 `5a9861bbd8fb0a2a064504145ed2e7af251ff97c`；6 模块 CRC 全过；版本串 Ver.05.32.00 ×3；regions battery=11688 / stock=292 / string_pool=376652 / string_text=1078。

---

## 4. 与既有 feature 的关系（集成注意）

1. **不可再叠加 `port/features/video_file_type_13e.json`**：本 feature 已接管同一批站点（0x40564F44/48、0x40564F60、0x44D1CE30、0x4056428C/9C），叠加会字节冲突（gate 会 SystemExit）。
2. **必须同时并 `port/v3strings/features/v3_strings_append.json`**（cave 在上界之上；自检 A7 会拦）。
3. **与 `port/settings_bridge/features/prores_grade_g2.json` 冲突**：两者都改 `0x40564F80`（提交桥）、`0x44D1CE30`、`0x40564F44`、`0x40564F60`。要合并需由 lead 决定：把 prores 的两行也并进本包的 17 行表（本包已含 `0x30CA/0x30CB` = ProRes 422 LT/Proxy，value 7/8，label 3206/3207），或把两份 S_SUB 合成一个 key 分派表。**本包未做这个合并**，与 prores_grade_g2 二选一。
4. 串 id 未新增（只复用已登记的 3206..3212），无需改 `port/STRING_IDS.md`。

---

## 5. 未证（动态）——给 lead 的 qmenu 命令

> 真机/模拟器由 lead 跑（本 agent 不起 qemu）。以下命令按仓库既有约定书写，`<repo>` = nikon-fw 所在路径。
> 单跑 5~8 分钟，**必须串行**（并行会撞 `continuous native MCU reads ACK high`）。17 行页里五档位于末尾（idx 12..16）。

**准备**：容器可直接喂 qmenu（`--image` 接受容器或 eg），也可以先抽 eg：
```bash
wsl.exe -d Ubuntu-24.04 -- bash -c "cd /mnt/d/z9proj/nikon-fw && \
  python3 port/h265_fix/_work/extract.py port/h265_fix/out/h265_fix.v3.bin /root/fw/h265_fix.eg.bin"
```

### D1+D2（核心判据：档位落 RAM + 格式值 = 3）
```bash
cd /root/src/z9m && WL_ALLOW_MODIFIED=1 \
  WL_EXTRA_MACHINE='snapshot-register-image=0x15080000:0xF000;0x15280000:0x1000' \
  python3 <repo>/nikon-fw/qmenu/qmenu.py run --image /root/fw/h265_fix.eg.bin \
  --actions 'menu,menu,menu,left,left,down,right,down*5,ok,down*12,ok' \
  --probe 'tier=0xA03F31B1C,fmt=0xA03F31AFC,sub=0x40B70000' \
  --gap-seconds 6.0 --press-ms 100 --seconds 900 \
  --out /root/runs/h265fix-100 --force --ocr
```
判据（run 结束后读 `qmenu_report.json` / `run/evidence.jsonl` 的探针序列）：
- `tier == 1`（= 100% 档；对应 60/45/30/20% 请把 `down*12` 换成 `down*13/14/15/16`，期望 `tier == 2/3/4/5`）。
- `fmt == 3`（H.265 10-bit MOV）。若 `fmt == 2` 且 OCR 看到行高亮回跳 ⇒ 仍回退，失败。
- `sub == 0x5286188A`（S_SUB 首字 `movz w10,#0x30C4`）⇒ cave 被冷启动拷进 RAM、代码真的在 0x40B70000 处。
- 从别的格式（如 H.264）首次选档时 stock 会弹「应用/重启」提示：若 OCR 报告出现提示而没被确认，末尾补 `,ok` 再跑。

### D3（17 行渲染 + 滚动）
同一条 run 的 OCR 帧即可判：页面应显示 17 行，倒数 5 行为 `H.265 100% / H.265 60% / H.265 45% / H.265 30% / H.265 20%`；第 5/6 行应为 `ProRes 422 LT / ProRes 422 Proxy`。若标签列空白 ⇒ 串 id 未生效（检查是否漏并 v3strings）。

### D4（码率钩子真的被消费）—— 弱判据 + 强判据
- 弱（一次 run 可得）：无。钩子只在 memcpy 时生效，qmenu 探针看不到 dst 缓冲区（其地址未定位）。
- 强（要录一段）：选 8K30 H.265 10-bit，分别用 100% 与 20% 各录 5 s，比较 NEV 文件尺寸，期望约 5 倍差（480 vs 96 Mbps）。或在后续轮次加一个「调试变体」把选中的 tier 写进 RAM 探针字（本包未加，保持交付纯净）。

### D5（重启后档位保持）
选 20% → 关机重启 → 直接进 Video file type 页看高亮行 & `tier` 探针是否仍为 5；预期取决于 page 0x0F 的持久化策略（未证，属附加项）。

---

## 6. 已知限制 / 风险（写清楚，不要当成 bug 返修）

1. **页信息行文案不随档位变**：`0x40564220` 用 `getter(0x06000F06)` 查 6 条 value→label 表，五档 value 全是 3 ⇒ 信息行永远显示 stock 的「H.265 10-bit (MOV)」。档位只体现在**行标题**（H.265 100%/60%/…）与档位设置上。这是有意的取舍（下游只认 1..6）；若要信息行也显示档位，需另挂 `0x40564220`。
2. **切档不触发「应用」提示**：stock 只在格式值变化时弹提示，五档 value 相同 ⇒ 只有档位变。编码器是否立即重读 bps 表取决于下游何时重新配置（D4 未证）。若真机上必须"退出菜单再进"才生效，属可接受范围，但要在验收单里写明。
3. **ProRes 两行不写档位**：value 7/8 走原路径，S_SUB 对它们 pass-through（ProRes 档位由 prores_grade_g2 负责，本包不含）。
4. **与 prores_grade_g2 互斥**（§4.3），合并需人工决策。
5. 五档行的 `f0` 串 id 来自 v3strings 的 3208..3212（`H.265 100%`…）——若最终选择不并 v3strings，则本 feature 无法出包（cave 越界 + 标签缺失）。

---

## 7. 复现步骤

```bash
# 1) 生成 feature（从 port/base/v3.bin 抽 eg，再做全部断言/编码）
wsl.exe -d Ubuntu-24.04 -- bash -c "cd /mnt/d/z9proj/nikon-fw && python3 port/h265_fix/mk_h265_fix.py"

# 2) 静态自检（114 项）
wsl.exe -d Ubuntu-24.04 -- bash -c "cd /mnt/d/z9proj/nikon-fw && python3 port/h265_fix/check_h265_fix.py"

# 3) 出包
wsl.exe -d Ubuntu-24.04 -- bash -c "cd /mnt/d/z9proj/nikon-fw && python3 port/gate.py \
  --base port/base/v3.bin --out port/h265_fix/out/h265_fix.v3.bin \
  port/v3strings/features/v3_strings_append.json port/h265_fix/features/h265_fix.json"

# 4) 出包后复核（字节 diff 归因）
wsl.exe -d Ubuntu-24.04 -- bash -c "cd /mnt/d/z9proj/nikon-fw && python3 port/h265_fix/_work/verify_final.py"
```

**未做 / 没做**：没有动 0x405657D4 的 count；没有给码率钩子加调试探针；没有与 prores_grade_g2 合并；没有起 qemu。

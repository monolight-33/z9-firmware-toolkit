# k41_32 — 视频帧尺寸 4.1K 3:2（4128×2752）变体 · 静态分析 + gate dry-run 报告

> 子代理：k41-32（Agent Team）。工作目录 D:/z9proj/nikon-fw。
> **证据级别**：本报告只产出 **gate dry-run** 与 **静态（反汇编 / 数据表 dump）** 两级。
> 没有跑 qemu/qmenu/capture，没有真机，没有写 NAS，没有改 port/base 与任何他人目录，没有 git commit。
> 文中所有「PASS」仅指 port/gate.py 的 dry-run（只查不出包），**不代表功能可用**。引用他人历史证据处均单独标注来源。

---

## 0. 结论

**能做，但只能做「改现有 4.1K 行」的 conversion；不能「新加一条 3:2 的 4.1K 行」。**

| 文件（port/k41_32/features/） | 用途 | 规模 | gate dry-run |
|---|---|---|---|
| k41_32.json | **独立全套**：在 stock v3 底座上把 4.1K 全家族（N-RAW 7 档 + ProRes RAW HQ 5 档）改成 3:2 | 269 处 / 573 B | **PASS**（RUN 1） |
| k41_32_alt.json | **方案 B**：只改 60/50/30/25/24p，保留 120p/100p 的 16:9 | 203 处 / 434 B | **PASS**（RUN 5） |
| k41_32_delta.json | **增量**：叠加在已验收的 port/nraw41k32/features/nraw41k32.json 上（补 ProRes RAW 5 行 + 帮助文案 2682） | 38 处 / 86 B | **PASS**（RUN 3、4） |

- 关系：k41_32.json ≡ nraw41k32.json ∪ k41_32_delta.json，**逐字节一致**（RUN 4 实测 231 处/487 B + 38 处/86 B = 269 处/573 B）。k41_32_alt.json 与它们互斥，三选一。
- 目标几何：标称 **4128×2752**（4128/2752 = 1.5 精确 3:2），Z9 对齐 w+12 / h+8 ⇒ 表里写 **4140×2760**（4140/2760 仍 = 1.5）。Z8 同尺寸写 4140×2756（Z8 对齐 +12/+4），Z9 不能照抄。
- 硬代价：**4.1K 16:9（4128×2322）消失**（同一批行被改成 3:2），与 port/nraw41k32 已知代价相同。方案 B 可保住 120p/100p 16:9。
- 未验证核心风险（详见 §9）：编码器是否接受 4140×2760（N-RAW 与 ProRes RAW 两条路径）；文件头标称尺寸 vs 实际帧；4.1K 3:2 的 sensor 读出存在性；120p/100p@3:2 吞吐（+18.5% 像素）；Fine 120p 4.265 Gbps 的卡写入。

---

## 1. 底座与坐标约定

- 底座 port/base/v3.bin，container sha256 34ada2fefc7d0e3f311d08ab4695168b24457eaddd1a7b211d0954056246edc2。
- 抽出的 eg payload（_work/base_eg.bin）81,823,629 B，sha256 d6920dfffc19c39f2f60181db23d631473c76c380cdee085984ebc9e4165068d —— 与 Lead 给的底座指纹一致。
- 坐标：**VA = 0x40160000 + eg_offset**；feature JSON 用 eg_offset，本报告两者尽量都给。
- v3.bin 是 stock 底座：24 B 几何/码率表仍是 4140×2330，帧尺寸页文案仍是 4128×2322；opengate_3254 / nraw41k32 都是出包时叠加的。本次所有 patch 都带 old 字节断言（对着 stock v3 校验）。
- Python 用打包运行时：/c/Users/csp_9/.dsh/dsh-runtimes/dsh-primary-runtime/dependencies/python/python.exe（WindowsApps 的 python3.exe 是静默 stub，不可用）。

---

## 2. 数据结构层依据

### 2.1 帧尺寸/帧速率页 P80（行记录在哪）

| 项 | VA | 内容 |
|---|---|---|
| 页记录 | **0x44D1CEC0**（eg+0x4BBCEC0） | +0x00 0x0000000080001000（页类型 0x80001000）；+0x08 0x4301C250（layout）；+0x10 **0x4301C3A4（行数组）**；+0x18 0x4301D168（逐行事件指针数组）；+0x20 0x004C0050（**低 16 位 = 行数 80**）；+0x28 0x02C40074004C01E0（几何 0x1E0,0x4C,0x74,0x2C4）；+0x40 0x432DC438；+0x50 0x80001008；+0x58 0x4301D3E8 |
| 行表 | **0x4301C3A4**（eg+0x2EBC3A4） | 80 行 × **44 B**，11 个 u32 |
| 行字段 | | +0x00 label 字符串 id；+0x04/+0x08 help id（0xFFFF=无）；+0x0C 0；+0x10 style；+0x14 值槽（= 项表 value）；+0x18 item id；+0x1C 0x00050005；+0x20/+0x24 0xFFFFFFFF；+0x28 2 |
| 项表（参数表） | **0x41FFBEB8**（eg+0x1E9BEB8） | 80 × **24 B**：{item, q=文件类型, rate, size_group, flag, value}；**P80 第 i 行的值槽 == 项表第 i 项的 value** |
| 行数消费者 | 0x40567ED0 mov w1,#0x50（=80）；0x405643A8 cmp x23,#0x790（=16+80*24）；0x4056A980 mov x21,#-0x50 | OK 处理器 0x40567EC0 先把基址装成 0x41FFBEB8（0x40567EC0/0x40567EC4），再 bl 0x403e6874 批量取 80×24 |

stock 相关行：
- 行 51..55 = [FX] 8256×4644 60/50/30/25/24p（label 2092..2096，item 0x308B..0x308F，q=6）；
- 行 **56..62 = [FX] 4128×2322 120/100/60/50/30/25/24p**（label **2097..2103**，item 0x3090..0x3096，q=6 N-RAW，style 0x101005）；
- 行 63..67 [DX] 5392×3032；68..69 [2.3×] 3840×2160 120/100p；
- 行 **70..74 = [FX] 4128×2322 60/50/30/25/24p**（q=5 **ProRes RAW HQ 12-bit (MOV)**，item 0x309E..0x30A2，**label 复用 2099..2103**，style 0x101001）；
- 行 75..77 [DX] 30/25/24p；78..79 [2.3×] 60/50p。

推论：4.1K 只存在于 **N-RAW（行 56..62，含 120/100p）** 与 **ProRes RAW HQ（行 70..74，仅 60..24p）**。H.265 / ProRes 422 / H.264 的位率表 0x41EDC924（34 行 × 36 B）只有 1080/2160/4320，**没有 4.1K**，本次动不到非 RAW 路径。
另外行 70..74 **复用 2099..2103 标签**，所以「只改 N-RAW 不改 ProRes RAW」会让菜单说谎 —— 这是必须一起改 ProRes RAW 5 行的原因。

### 2.2 24 B 几何 + 码率表（三张，按文件类型分）

结构（小端）：+0x00 u16 w / +0x02 **u16 h（编码高度）** / +0x04 u32 num / +0x08 u32 den / +0x0C u32 res / +0x10 **u64 bps（bit/s）**。

| 表 | 文件类型 | 基址 VA | 行数 | 备注 |
|---|---|---|---|---|
| type2 | N-RAW | **0x41F901C0**（eg+0x1E301C0） | 42 = 2 段 × 21 | r00..r20 = quality High（Fine），r21..r41 = quality Normal（Basic，段基址 0x41F903B8） |
| type0 | 其它 | **0x41F8FF80**（eg+0x1E2FF80） | 24 | 紧贴 type2 之前 |
| type1 | ProRes RAW HQ | **0x41F90058**（eg+0x1E30058） | 15 | **是 type0 r09..r23 的别名**（同一段字节） |

stock 4.1K（4140×2330）行：
- type2 Fine r05..r11（120/100/60/50/30/25/24p）h=2330，bps = 3,600,000,000 / 3,020,000,000 / 1,796,000,000 / 1,506,000,000 / 898,000,000 / 758,000,000 / 728,000,000；
- type2 Basic r05..r11，同 4140×2330，bps = 1,870,000,000 / 1,580,000,000 / 936,000,000 / 786,000,000 / 468,000,000 / 398,000,000 / 378,000,000；
- type1 r00..r04（60/50/30/25/24p）4140×2330，bps = 4,696,000,000 / 3,926,000,000 / 2,348,000,000 / 1,968,000,000 / 1,888,000,000。

### 2.3 索引函数：class / rate / quality → 行号（证明改 h/bps 不会错位）

cfg = {+0x00 type, +0x04 class(A), +0x08 rate(B), +0x0C quality(C)}。

- **bps/几何行解析器 0x40D20748**：0x40D20750 ldr w8,[x0] → 0x40D20758 cmp w8,#2 → 0x40D2075C b.eq 0x40D20790（type2：0x40D20794 bl 0x40D208A4，0x40D20798 mov x10,#0x1c0 / 0x40D207A0 movk x10,#0x41f9 ⇒ 基址 **0x41F901C0**）；0x40D20760 cmp w8,#1 → 0x40D20764 b.eq 0x40D207B4（type1：bl 0x40D2084C，0x40D207C0/0x40D207C4 ⇒ **0x41F90058**）；0x40D20768 cbnz w8,0x40D207E8（type≥3 直接返回、**不写输出**）；type0 走 0x40D20770 bl 0x40D207F4，基址 **0x41F8FF80**（0x40D20778 mov x10,#0xff80 / 0x40D2077C movk #0x41f8）。
- 取行拷贝：0x40D207D4 madd x8,x9,x8,x10（行号 × **0x18** + 基址）；0x40D207D8 ldp x9,x10,[x8]；0x40D207DC ldr x8,[x8,#0x10]；0x40D207E0 stp x9,x10,[x19]；0x40D207E4 str x8,[x19,#0x10] ⇒ **整行 24 B 原样拷到输出**。
- type2 行号公式（0x40D208A4，quality 决定跳表 0x41F8FF60 / 0x41F8FF40，class>3 非法）：High(0) class1 ⇒ **rate+5**（r05..r11，N-RAW Fine）；Normal(1) class1 ⇒ **rate+26**（Basic r05..r11）；class0 ⇒ 0 / rate+21（8.3K）；class2 ⇒ 12+ / 33+（DX）；class3 ⇒ 17..20 / 38..41（4K）。
- type1 行号公式（0x40D2084C）：class1 ⇒ rate-2（rate 2..6 → **r00..r04**）；class2 ⇒ rate+3；class3 ⇒ rate+8；其它 ⇒ 5。
- **A-chain（class 判定）0x406CC1A0**：ldrh w9,[x20,#0xa6]（读**标称高度**）→ cmp w9,#0x911；cmp #0x912 相等 ⇒ 0x406CC264 mov w9,#1（class1）；mov w10,#0x1224（4644）⇒ 0x406CC26C mov w9,wzr（class0）；cmp #0xbd8（3032）⇒ 0x406CC274 mov w9,#2；≤0x911 再分 1080/2160/codec。
  ⇒ **标称 +0xa6 保持 2322 时 class 仍是 1，仍命中 type2 r05..r11 / r26..r32 / type1 r00..r04，索引不变** —— 所以只改 24 B 表的 h/bps 不会让菜单选错行，也不需要 A-chain 桩（§8）。

### 2.4 谁读这张表（下游消费者）

| 消费者 | 地址 | 行为 |
|---|---|---|
| 行解析 | 0x40D20748 | 整行拷贝；BL 调用者 0x40D1F5E8、0x40D20698、0x40D20724、0x40D20C58、0x40D232E0 |
| bps 包装 | **0x40D1F5B8** | 用 {A,B,C,type} 组 cfg 调 0x40D20748，取 out+0x10 的 bps 夹到 u32；唯一 BL 调用者 **0x406CC64C**，之后 **0x406CC79C str w8,[x19,#0x20]** 落成 bytes/s（bps/8） |
| 几何解析 | **0x40D20974** | 同三路分发，读 row+0xC（add x8,x8,#0xc; ldrh w8,[x8]）；唯一调用者 0x40D1F5A8（包装 **0x40D1F58C**，cfg.type 硬编码 0 = 永远查 type0 表），其 BL 调用者 **0x40724678** |
| **记录构造（关键）** | **0x40D2315C**（函数体 0x40D2315C..0x40D2335C，其间无返回分支） | 0x40D232E0 bl 0x40D20748（24 B 行进 x23 = 0x0A031E3D30）；**0x40D232E4 ldrh w8,[x23]（w）、0x40D232EC ldrh w10,[x23,#2]（h）→ 0x40D23328 str d0,[x21,#0x10] ⇒ rec+0x10 = w、rec+0x14 = h 直接来自表行 +0/+2**；0x40D232F4 ldp w8,w11,[x23,#4]（num,den）→ 0x40D23308 stp w11,w8,[x21,#0x18] ⇒ rec+0x18 = den、+0x1C = num；0x40D23318 ldrh w9,[x23,#0xc] → 0x40D23324 stp wzr,w9,[x21,#0x20] ⇒ rec+0x24 = res |

**这就是「改 24 B 表 ⇒ 录制几何/码率直接变」的静态证明**：h 与 bps 被原样搬进 rec+0x10/+0x14 与 bytes/s 字段，中间没有白名单或上限校验。
（0x40D2315C 没有 BL/B 直接调用者、也无绝对地址引用 —— 与 port/nraw41k32 结论一致：经描述符函数指针间接进入。静态只能证明该函数消费这张表，未能定位菜单侧入口。）

### 2.5 标称尺寸写作者（+0xa4/+0xa6，本次不动）

- 宽度写手 **0x406CF87C**：ldrb w8,[x0,#0xe0]（HFR 守卫）→ ldr w8,[x0,#0xc]（size index）→ cmp w8,#6 / b.hi 非法 → 跳表 **0x43482FA0**（7 槽）→ mov w8,#imm → **0x406CF898 strh w8,[x1,#0xa4]**。
- 高度写手 **0x406CF8FC**：同结构，跳表 **0x43482FD8** → **0x406CF918 strh w8,[x1,#0xa6]**。
- 跳表实测：idx0 = 0x500/0x2d0（1280×720）；idx1 = 0x780/0x438（1920×1080）；idx2 = 0xf00/0x870（3840×2160）；idx3 = 0x1e00/0x10e0（7680×4320）；**idx4 = 0x1020/0x912（4128×2322）**；idx5 = 0x1510/0xbd8（5392×3032）；idx6 = 0x2040/0x1224（8256×4644）。
  ⇒ 4.1K 的**标称**尺寸硬编码在 size index 4；本次故意不动它（标称 2322 / 编码 2760），代价见 §9-2。

---

## 3. 为什么是「改行」而不是「加行」

新增一条 3:2 4.1K 行需要动到（逐项实测）：

1. **行表无空位**：0x4301C3A4 共 80×44 B，末尾 0x4301D164，紧接 0x4301D168 的逐行事件指针数组（80 项），没有可插缝隙。按项目已知机制：中间插行出黑带；行表 44 B/行；页记录 +0x10/+0x18/+0x20 就地改才有效；追加到末尾才安全；每行 companion 块必须带 0x3CA 终止符。
2. **行数 80 硬编码**：0x40567ED0 mov w1,#0x50、0x405643A8 cmp x23,#0x790(16+80*24)、0x4056A980 mov x21,#-0x50 三处要改，且 list / summary 两条构建路径的上界都要重算（含 0x405643B4 mov w8,#0x293d 计数器）。
3. **项表**：0x41FFBEB8 的 80×24 末尾 0x41FFC638，下一对象 0x41FFC6F0（间隔 184 B ≈ 7 项余量）；容量勉强够，但「第 i 行 ↔ 第 i 项」是硬对应，只能末尾追加，插入会整体错位。
4. **每行还需**：新 label 字符串 id、值槽 f5、item id、style、菜单 companion/事件块（0x3CA）。字符串池是 29 语言 × 3205 槽定长表，stock 已满；v3_strings_append 把池搬到 0x40900000 并扩到 3247 槽，**理论空 id 3240..3246（7 个）**，但要用必须改 v3_strings_append 的定长结构（tabdir 232 B / 表 stride 12988 / 文本块 1078 B），属跨 feature 结构改造。
5. 页记录 +0x10/+0x18/+0x20 与 layout 0x4301C250、事件数组 0x4301D168 都要同步。

结论：加行 = 3 处 count 立即数 + 行表/项表插槽 + 7 个新字符串 id + 菜单 companion 块 + 跨 feature 改池，静态能写但零动态证据，违反「没真机判据不进包」。**route B（加行）否决**，采用 route A（conversion）。

先例：opengate_3254.json 就是同一种 conversion —— 只改 6 个 24 B 行（Fine/Basic 的 30/25/24p，h 4652→5512），60/50p 保持 16:9 并靠 fs_og_patchonly 给 3 行换新 label id（3237..3239，文案 8256×5504）。本次沿用同一手法，区别是 4.1K 全部 7 档都改（16:9 无保留价值）；保守路线见 k41_32_alt.json。

---

## 4. 改动设计

- **尺寸**：标称 4128×2752（1.5），Z9 对齐 +12/+8 ⇒ 表里 **4140×2760**（仍 1.5）。
- **码率**：bits/px 不变，bps_new = ceil(bps_old × 2760 / 2330) 取整到 1 Mbps（与 nraw41k32 同规则，保证两者字节一致）。
- **标签**：就地改 stock 池里的 2322 → 2752（UTF-16LE、**长度不变**，仍 4 个码位），保留各语言分隔符（es 用 2.322、ko 用 2,322、其余 2322；宽度分隔符与 ×/x 字形不动）。
  关键：v3_strings_append 搬家后的新表对 stock id **保留完全相同的偏移**（实测 id 2097 L00 = 0x100CA，新旧一致），所以就地改文本在最终包里依然生效（另见 §9-10）。
- **帮助文案 2682**（扩展快门不可用清单含 4128×2322 120p/100p）同步改 2752；有的语言是短版（无尺寸清单，如 zh-Hans），**自动跳过而不断言**（实测 28/29 有高度 token）。
- **不动**：索引函数（0x40D20748 / 0x40D208A4 / 0x40D207F4 / 0x40D2084C）、A-chain 0x406CC1A0、描述符 0x406CF87C / 0x406CF8FC、P80 行表/项表/行数、字符串池表与 tabdir、任何 H.265/4K 表。

---

## 5. 改动点清单（VA / eg_offset）

| 组 | 处数 | VA 范围 | eg_offset 范围 | 说明 |
|---|---|---|---|---|
| N-RAW Fine | 14 | 0x41F9023A – 0x41F902D8 | 0x1E3023A – 0x1E302D8 | type2 quality High，r05..r11 的 +0x02(h) 与 +0x10(bps) |
| N-RAW Basic | 14 | 0x41F90432 – 0x41F904D0 | 0x1E30432 – 0x1E304D0 | type2 quality Normal，r05..r11 的 +0x02(h) 与 +0x10(bps) |
| ProRes RAW HQ | 10 | 0x41F9005A – 0x41F900C8 | 0x1E3005A – 0x1E300C8 | type1 r00..r04 的 +0x02(h) 与 +0x10(bps)（与 type0 r09..r13 别名） |
| label 2097..2103 | 203 | 0x427627C6 – 0x42DDB230 | 0x26027C6 – 0x2C7B230 | 帧尺寸页 7 条行文案，29 语言，2322→2752（等长原位） |
| help 2682 | 28 | 0x4276B6DC – 0x42DEBE56 | 0x260B6DC – 0x2C8BE56 | 扩展快门帮助文案里的 4128×2322 120p/100p → 2752 |
| **合计** | **269** | | | 573 B 实际变更（gate 统计） |

### 5.1 N-RAW 24 B 行（Fine 段 + Basic 段，各 7 行）

| 行 | 帧率 | 行记录 VA | h 字段 VA | h eg_offset | h 旧→新 | bps VA | bps eg_offset | bps 旧 → 新 (bit/s) |
|---|---|---|---|---|---|---|---|---|
| r05 | 120p | 0x41F90238 | 0x41F9023A | 0x1E3023A | 2330 → 2760 | 0x41F90248 | 0x1E30248 | 3,600,000,000 → 4,265,000,000 |
| r06 | 100p | 0x41F90250 | 0x41F90252 | 0x1E30252 | 2330 → 2760 | 0x41F90260 | 0x1E30260 | 3,020,000,000 → 3,578,000,000 |
| r07 | 60p | 0x41F90268 | 0x41F9026A | 0x1E3026A | 2330 → 2760 | 0x41F90278 | 0x1E30278 | 1,796,000,000 → 2,128,000,000 |
| r08 | 50p | 0x41F90280 | 0x41F90282 | 0x1E30282 | 2330 → 2760 | 0x41F90290 | 0x1E30290 | 1,506,000,000 → 1,784,000,000 |
| r09 | 30p | 0x41F90298 | 0x41F9029A | 0x1E3029A | 2330 → 2760 | 0x41F902A8 | 0x1E302A8 | 898,000,000 → 1,064,000,000 |
| r10 | 25p | 0x41F902B0 | 0x41F902B2 | 0x1E302B2 | 2330 → 2760 | 0x41F902C0 | 0x1E302C0 | 758,000,000 → 898,000,000 |
| r11 | 24p | 0x41F902C8 | 0x41F902CA | 0x1E302CA | 2330 → 2760 | 0x41F902D8 | 0x1E302D8 | 728,000,000 → 863,000,000 |
| r05 | 120p | 0x41F90430 | 0x41F90432 | 0x1E30432 | 2330 → 2760 | 0x41F90440 | 0x1E30440 | 1,870,000,000 → 2,216,000,000 |
| r06 | 100p | 0x41F90448 | 0x41F9044A | 0x1E3044A | 2330 → 2760 | 0x41F90458 | 0x1E30458 | 1,580,000,000 → 1,872,000,000 |
| r07 | 60p | 0x41F90460 | 0x41F90462 | 0x1E30462 | 2330 → 2760 | 0x41F90470 | 0x1E30470 | 936,000,000 → 1,109,000,000 |
| r08 | 50p | 0x41F90478 | 0x41F9047A | 0x1E3047A | 2330 → 2760 | 0x41F90488 | 0x1E30488 | 786,000,000 → 932,000,000 |
| r09 | 30p | 0x41F90490 | 0x41F90492 | 0x1E30492 | 2330 → 2760 | 0x41F904A0 | 0x1E304A0 | 468,000,000 → 555,000,000 |
| r10 | 25p | 0x41F904A8 | 0x41F904AA | 0x1E304AA | 2330 → 2760 | 0x41F904B8 | 0x1E304B8 | 398,000,000 → 472,000,000 |
| r11 | 24p | 0x41F904C0 | 0x41F904C2 | 0x1E304C2 | 2330 → 2760 | 0x41F904D0 | 0x1E304D0 | 378,000,000 → 448,000,000 |

### 5.2 ProRes RAW HQ 24 B 行（type1 = 0x41F90058，5 行）

| 行 | 帧率 | 行记录 VA | h 字段 VA | h eg_offset | h 旧→新 | bps VA | bps eg_offset | bps 旧 → 新 (bit/s) |
|---|---|---|---|---|---|---|---|---|
| r00 | 60p | 0x41F90058 | 0x41F9005A | 0x1E3005A | 2330 → 2760 | 0x41F90068 | 0x1E30068 | 4,696,000,000 → 5,563,000,000 |
| r01 | 50p | 0x41F90070 | 0x41F90072 | 0x1E30072 | 2330 → 2760 | 0x41F90080 | 0x1E30080 | 3,926,000,000 → 4,651,000,000 |
| r02 | 30p | 0x41F90088 | 0x41F9008A | 0x1E3008A | 2330 → 2760 | 0x41F90098 | 0x1E30098 | 2,348,000,000 → 2,782,000,000 |
| r03 | 25p | 0x41F900A0 | 0x41F900A2 | 0x1E300A2 | 2330 → 2760 | 0x41F900B0 | 0x1E300B0 | 1,968,000,000 → 2,332,000,000 |
| r04 | 24p | 0x41F900B8 | 0x41F900BA | 0x1E300BA | 2330 → 2760 | 0x41F900C8 | 0x1E300C8 | 1,888,000,000 → 2,237,000,000 |

> 注：type1 r00..r04 与 type0 r09..r13 是同一段字节（别名）。type0 的索引函数 0x40D207F4 只产生行号 0..4（class4）与 7/8/5/6（class5 经 0x41F90740 的 u32 表 [7,8,5,6]），**到不了 9..13**，所以连带改到的 type0 r09..r13 不可达、无副作用。

### 5.3 帧尺寸页文案（label id 2097..2103，29 语言）

**id 2097**（29 语言，2322 → 2752），首处 VA 0x427627C6 / eg 0x26027C6：

| lang | eg_offset | VA | lang | eg_offset | VA |
|---|---|---|---|---|---|
| L00 | 0x26027C6 | 0x427627C6 | L15 | 0x29405A6 | 0x42AA05A6 |
| L01 | 0x262E544 | 0x4278E544 | L16 | 0x297F466 | 0x42ADF466 |
| L02 | 0x266EF5A | 0x427CEF5A | L17 | 0x29BCEB6 | 0x42B1CEB6 |
| L03 | 0x26B61CA | 0x428161CA | L18 | 0x29F9326 | 0x42B59326 |
| L04 | 0x26FC0B4 | 0x4285C0B4 | L19 | 0x2A37F0C | 0x42B97F0C |
| L05 | 0x273F6A8 | 0x4289F6A8 | L20 | 0x2A75D22 | 0x42BD5D22 |
| L06 | 0x27808C6 | 0x428E08C6 | L21 | 0x2AB4FF0 | 0x42C14FF0 |
| L07 | 0x27BFBE8 | 0x4291FBE8 | L22 | 0x2AF97B2 | 0x42C597B2 |
| L08 | 0x27E9F86 | 0x42949F86 | L23 | 0x2B3DA16 | 0x42C9DA16 |
| L09 | 0x27FF972 | 0x4295F972 | L24 | 0x2B8021C | 0x42CE021C |
| L10 | 0x281997E | 0x4297997E | L25 | 0x2BBD432 | 0x42D1D432 |
| L11 | 0x28496C2 | 0x429A96C2 | L26 | 0x2BFCCB4 | 0x42D5CCB4 |
| L12 | 0x2883502 | 0x429E3502 | L27 | 0x2C3F252 | 0x42D9F252 |
| L13 | 0x28BCC0C | 0x42A1CC0C | L28 | 0x2C7B108 | 0x42DDB108 |
| L14 | 0x28FD7BE | 0x42A5D7BE |  | |  |

**id 2098**（29 语言，2322 → 2752），首处 VA 0x427627EC / eg 0x26027EC：

| lang | eg_offset | VA | lang | eg_offset | VA |
|---|---|---|---|---|---|
| L00 | 0x26027EC | 0x427627EC | L15 | 0x29405CE | 0x42AA05CE |
| L01 | 0x262E56C | 0x4278E56C | L16 | 0x297F492 | 0x42ADF492 |
| L02 | 0x266EF82 | 0x427CEF82 | L17 | 0x29BCEDE | 0x42B1CEDE |
| L03 | 0x26B61F4 | 0x428161F4 | L18 | 0x29F9350 | 0x42B59350 |
| L04 | 0x26FC0E0 | 0x4285C0E0 | L19 | 0x2A37F34 | 0x42B97F34 |
| L05 | 0x273F6D0 | 0x4289F6D0 | L20 | 0x2A75D4A | 0x42BD5D4A |
| L06 | 0x27808F6 | 0x428E08F6 | L21 | 0x2AB501C | 0x42C1501C |
| L07 | 0x27BFC10 | 0x4291FC10 | L22 | 0x2AF97DE | 0x42C597DE |
| L08 | 0x27E9FAE | 0x42949FAE | L23 | 0x2B3DA3E | 0x42C9DA3E |
| L09 | 0x27FF99A | 0x4295F99A | L24 | 0x2B80248 | 0x42CE0248 |
| L10 | 0x28199AA | 0x429799AA | L25 | 0x2BBD45A | 0x42D1D45A |
| L11 | 0x28496EE | 0x429A96EE | L26 | 0x2BFCCDC | 0x42D5CCDC |
| L12 | 0x288352A | 0x429E352A | L27 | 0x2C3F27A | 0x42D9F27A |
| L13 | 0x28BCC34 | 0x42A1CC34 | L28 | 0x2C7B138 | 0x42DDB138 |
| L14 | 0x28FD7E6 | 0x42A5D7E6 |  | |  |

**id 2099**（29 语言，2322 → 2752），首处 VA 0x42762812 / eg 0x2602812：

| lang | eg_offset | VA | lang | eg_offset | VA |
|---|---|---|---|---|---|
| L00 | 0x2602812 | 0x42762812 | L15 | 0x29405F6 | 0x42AA05F6 |
| L01 | 0x262E594 | 0x4278E594 | L16 | 0x297F4BE | 0x42ADF4BE |
| L02 | 0x266EFAA | 0x427CEFAA | L17 | 0x29BCF06 | 0x42B1CF06 |
| L03 | 0x26B621E | 0x4281621E | L18 | 0x29F937A | 0x42B5937A |
| L04 | 0x26FC10C | 0x4285C10C | L19 | 0x2A37F5C | 0x42B97F5C |
| L05 | 0x273F6F8 | 0x4289F6F8 | L20 | 0x2A75D72 | 0x42BD5D72 |
| L06 | 0x2780926 | 0x428E0926 | L21 | 0x2AB5048 | 0x42C15048 |
| L07 | 0x27BFC38 | 0x4291FC38 | L22 | 0x2AF980A | 0x42C5980A |
| L08 | 0x27E9FD6 | 0x42949FD6 | L23 | 0x2B3DA66 | 0x42C9DA66 |
| L09 | 0x27FF9C2 | 0x4295F9C2 | L24 | 0x2B80274 | 0x42CE0274 |
| L10 | 0x28199D6 | 0x429799D6 | L25 | 0x2BBD482 | 0x42D1D482 |
| L11 | 0x284971A | 0x429A971A | L26 | 0x2BFCD04 | 0x42D5CD04 |
| L12 | 0x2883552 | 0x429E3552 | L27 | 0x2C3F2A2 | 0x42D9F2A2 |
| L13 | 0x28BCC5C | 0x42A1CC5C | L28 | 0x2C7B168 | 0x42DDB168 |
| L14 | 0x28FD80E | 0x42A5D80E |  | |  |

**id 2100**（29 语言，2322 → 2752），首处 VA 0x42762838 / eg 0x2602838：

| lang | eg_offset | VA | lang | eg_offset | VA |
|---|---|---|---|---|---|
| L00 | 0x2602838 | 0x42762838 | L15 | 0x2940620 | 0x42AA0620 |
| L01 | 0x262E5BE | 0x4278E5BE | L16 | 0x297F4EC | 0x42ADF4EC |
| L02 | 0x266EFD4 | 0x427CEFD4 | L17 | 0x29BCF30 | 0x42B1CF30 |
| L03 | 0x26B624A | 0x4281624A | L18 | 0x29F93A6 | 0x42B593A6 |
| L04 | 0x26FC13A | 0x4285C13A | L19 | 0x2A37F86 | 0x42B97F86 |
| L05 | 0x273F722 | 0x4289F722 | L20 | 0x2A75D9C | 0x42BD5D9C |
| L06 | 0x2780958 | 0x428E0958 | L21 | 0x2AB5076 | 0x42C15076 |
| L07 | 0x27BFC62 | 0x4291FC62 | L22 | 0x2AF9838 | 0x42C59838 |
| L08 | 0x27E9FFE | 0x42949FFE | L23 | 0x2B3DA90 | 0x42C9DA90 |
| L09 | 0x27FF9EA | 0x4295F9EA | L24 | 0x2B802A2 | 0x42CE02A2 |
| L10 | 0x2819A02 | 0x42979A02 | L25 | 0x2BBD4AC | 0x42D1D4AC |
| L11 | 0x2849748 | 0x429A9748 | L26 | 0x2BFCD2E | 0x42D5CD2E |
| L12 | 0x288357C | 0x429E357C | L27 | 0x2C3F2CC | 0x42D9F2CC |
| L13 | 0x28BCC86 | 0x42A1CC86 | L28 | 0x2C7B19A | 0x42DDB19A |
| L14 | 0x28FD838 | 0x42A5D838 |  | |  |

**id 2101**（29 语言，2322 → 2752），首处 VA 0x4276285E / eg 0x260285E：

| lang | eg_offset | VA | lang | eg_offset | VA |
|---|---|---|---|---|---|
| L00 | 0x260285E | 0x4276285E | L15 | 0x294064A | 0x42AA064A |
| L01 | 0x262E5E8 | 0x4278E5E8 | L16 | 0x297F51A | 0x42ADF51A |
| L02 | 0x266EFFE | 0x427CEFFE | L17 | 0x29BCF5A | 0x42B1CF5A |
| L03 | 0x26B6276 | 0x42816276 | L18 | 0x29F93D2 | 0x42B593D2 |
| L04 | 0x26FC168 | 0x4285C168 | L19 | 0x2A37FB0 | 0x42B97FB0 |
| L05 | 0x273F74C | 0x4289F74C | L20 | 0x2A75DC6 | 0x42BD5DC6 |
| L06 | 0x278098A | 0x428E098A | L21 | 0x2AB50A4 | 0x42C150A4 |
| L07 | 0x27BFC8C | 0x4291FC8C | L22 | 0x2AF9866 | 0x42C59866 |
| L08 | 0x27EA026 | 0x4294A026 | L23 | 0x2B3DABA | 0x42C9DABA |
| L09 | 0x27FFA12 | 0x4295FA12 | L24 | 0x2B802D0 | 0x42CE02D0 |
| L10 | 0x2819A2E | 0x42979A2E | L25 | 0x2BBD4D6 | 0x42D1D4D6 |
| L11 | 0x2849776 | 0x429A9776 | L26 | 0x2BFCD58 | 0x42D5CD58 |
| L12 | 0x28835A6 | 0x429E35A6 | L27 | 0x2C3F2F6 | 0x42D9F2F6 |
| L13 | 0x28BCCB0 | 0x42A1CCB0 | L28 | 0x2C7B1CC | 0x42DDB1CC |
| L14 | 0x28FD862 | 0x42A5D862 |  | |  |

**id 2102**（29 语言，2322 → 2752），首处 VA 0x42762884 / eg 0x2602884：

| lang | eg_offset | VA | lang | eg_offset | VA |
|---|---|---|---|---|---|
| L00 | 0x2602884 | 0x42762884 | L15 | 0x2940674 | 0x42AA0674 |
| L01 | 0x262E612 | 0x4278E612 | L16 | 0x297F548 | 0x42ADF548 |
| L02 | 0x266F028 | 0x427CF028 | L17 | 0x29BCF84 | 0x42B1CF84 |
| L03 | 0x26B62A2 | 0x428162A2 | L18 | 0x29F93FE | 0x42B593FE |
| L04 | 0x26FC196 | 0x4285C196 | L19 | 0x2A37FDA | 0x42B97FDA |
| L05 | 0x273F776 | 0x4289F776 | L20 | 0x2A75DF0 | 0x42BD5DF0 |
| L06 | 0x27809BC | 0x428E09BC | L21 | 0x2AB50D2 | 0x42C150D2 |
| L07 | 0x27BFCB6 | 0x4291FCB6 | L22 | 0x2AF9894 | 0x42C59894 |
| L08 | 0x27EA04E | 0x4294A04E | L23 | 0x2B3DAE4 | 0x42C9DAE4 |
| L09 | 0x27FFA3A | 0x4295FA3A | L24 | 0x2B802FE | 0x42CE02FE |
| L10 | 0x2819A5A | 0x42979A5A | L25 | 0x2BBD500 | 0x42D1D500 |
| L11 | 0x28497A4 | 0x429A97A4 | L26 | 0x2BFCD82 | 0x42D5CD82 |
| L12 | 0x28835D0 | 0x429E35D0 | L27 | 0x2C3F320 | 0x42D9F320 |
| L13 | 0x28BCCDA | 0x42A1CCDA | L28 | 0x2C7B1FE | 0x42DDB1FE |
| L14 | 0x28FD88C | 0x42A5D88C |  | |  |

**id 2103**（29 语言，2322 → 2752），首处 VA 0x427628AA / eg 0x26028AA：

| lang | eg_offset | VA | lang | eg_offset | VA |
|---|---|---|---|---|---|
| L00 | 0x26028AA | 0x427628AA | L15 | 0x294069E | 0x42AA069E |
| L01 | 0x262E63C | 0x4278E63C | L16 | 0x297F576 | 0x42ADF576 |
| L02 | 0x266F052 | 0x427CF052 | L17 | 0x29BCFAE | 0x42B1CFAE |
| L03 | 0x26B62CE | 0x428162CE | L18 | 0x29F942A | 0x42B5942A |
| L04 | 0x26FC1C4 | 0x4285C1C4 | L19 | 0x2A38004 | 0x42B98004 |
| L05 | 0x273F7A0 | 0x4289F7A0 | L20 | 0x2A75E1A | 0x42BD5E1A |
| L06 | 0x27809EE | 0x428E09EE | L21 | 0x2AB5100 | 0x42C15100 |
| L07 | 0x27BFCE0 | 0x4291FCE0 | L22 | 0x2AF98C2 | 0x42C598C2 |
| L08 | 0x27EA076 | 0x4294A076 | L23 | 0x2B3DB0E | 0x42C9DB0E |
| L09 | 0x27FFA62 | 0x4295FA62 | L24 | 0x2B8032C | 0x42CE032C |
| L10 | 0x2819A86 | 0x42979A86 | L25 | 0x2BBD52A | 0x42D1D52A |
| L11 | 0x28497D2 | 0x429A97D2 | L26 | 0x2BFCDAC | 0x42D5CDAC |
| L12 | 0x28835FA | 0x429E35FA | L27 | 0x2C3F34A | 0x42D9F34A |
| L13 | 0x28BCD04 | 0x42A1CD04 | L28 | 0x2C7B230 | 0x42DDB230 |
| L14 | 0x28FD8B6 | 0x42A5D8B6 |  | |  |


### 5.4 帮助文案（id 2682；28 语言有 token，1 语言短版跳过）

| lang | eg_offset | VA | 旧 → 新（高度 token） |
|---|---|---|---|
| L00 | 0x260B6DC | 0x4276B6DC | 2322 → 2752 |
| L01 | 0x2640366 | 0x427A0366 | 2322 → 2752 |
| L02 | 0x2684C72 | 0x427E4C72 | 2322 → 2752 |
| L03 | 0x26CD314 | 0x4282D314 | 2322 → 2752 |
| L04 | 0x2710E56 | 0x42870E56 | 2.322 → 2.752 |
| L05 | 0x27558E6 | 0x428B58E6 | 2322 → 2752 |
| L06 | 0x2793814 | 0x428F3814 | 2 322 → 2 752 |
| L07 | 0x27D47F4 | 0x429347F4 | 2322 → 2752 |
| L09 | 0x28063BA | 0x429663BA | 2322 → 2752 |
| L10 | 0x282298A | 0x4298298A | 2,322 → 2,752 |
| L11 | 0x285D3C0 | 0x429BD3C0 | 2322 → 2752 |
| L12 | 0x2893CB6 | 0x429F3CB6 | 2322 → 2752 |
| L13 | 0x28CFE04 | 0x42A2FE04 | 2322 → 2752 |
| L14 | 0x2912AA8 | 0x42A72AA8 | 2322 → 2752 |
| L15 | 0x2954C50 | 0x42AB4C50 | 2322 → 2752 |
| L16 | 0x2992564 | 0x42AF2564 | 2 322 → 2 752 |
| L17 | 0x29D0254 | 0x42B30254 | 2322 → 2752 |
| L18 | 0x2A0BB1A | 0x42B6BB1A | 2322 → 2752 |
| L19 | 0x2A4C13A | 0x42BAC13A | 2322 → 2752 |
| L20 | 0x2A89442 | 0x42BE9442 | 2322 → 2752 |
| L21 | 0x2AC9C1C | 0x42C29C1C | 2322 → 2752 |
| L22 | 0x2B0F316 | 0x42C6F316 | 2322 → 2752 |
| L23 | 0x2B536F0 | 0x42CB36F0 | 2322 → 2752 |
| L24 | 0x2B949CE | 0x42CF49CE | 2322 → 2752 |
| L25 | 0x2BCFA50 | 0x42D2FA50 | 2322 → 2752 |
| L26 | 0x2C12516 | 0x42D72516 | 2322 → 2752 |
| L27 | 0x2C532D8 | 0x42DB32D8 | 2322 → 2752 |
| L28 | 0x2C8BE56 | 0x42DEBE56 | 2322 → 2752 |

> 跳过 1 个语言（该语言帮助为短版、无尺寸清单，不做断言/改动）。

---

## 6. gate dry-run 实际输出

统一命令（**不带 --out，只查不出包**）：

    python port/gate.py --base port/base/v3.bin <features...>

### RUN 1 — k41_32.json 单独

    base: D:\z9proj\nikon-fw\port\base\v3.bin
    features: 1  stamp=False
    [A] 字符串 id
      PASS  本批 feature 不含字符串追加
    [B] 合包 dry-run
      PASS  dry-run 0 冲突
      copy bound: SKIP, expected D2849908/F2A81188 found D2800015/F2C00008
      feature k41_32                 269 entries      573 bytes changed
      total writes 269, bytes changed vs base 573
      regions: stock=2102
      dry run, nothing written

    RESULT: PASS  (fail 0, warn 0)

### RUN 2 — BUILD_RULES 全套 + k41_32.json

    features: 7  stamp=False
    [A] 字符串 id
      ids 占用 41 个: [3205 ... 3245]
      WARN  id [3205 ... 3245] 落在登记表预留区（确认归属）
    [B] 合包 dry-run
      PASS  dry-run 0 冲突
      feature log_colour_z9_ram_nohook  21 entries     6516 bytes changed
      feature k41_32                 269 entries       86 bytes changed
      total writes 544, bytes changed vs base 255270
      regions: log_colour=10288, stock=4137, string_pool=376652, string_text=1078, video=1124
      dry run, nothing written

    RESULT: PASS  (fail 0, warn 1)

> 解读：k41_32 在这套里只「新增」86 B ⇒ 另外 487 B 与 nraw41k32 写值**逐字节相同**（否则 build_all 报 conflict）。WARN 来自 v3_strings_append 的 3205..3245 落在 port/STRING_IDS.md 预留区，与本次无关。
> RUN 2 调用的是 BUILD_RULES 列的 6 个 feature：v3strings/features/v3_strings_append.json、framesize_og_labels/features/fs_og_patchonly.json、nraw41k32/features/nraw41k32.json、features/opengate_3254.json、features/video_file_type_13f_lockdown.json、logz9/log_colour_z9_ram_nohook.json。

### RUN 3 — k41_32_delta.json 单独

      PASS  本批 feature 不含字符串追加
    [B] 合包 dry-run
      PASS  dry-run 0 冲突
      copy bound: SKIP, expected D2849908/F2A81188 found D2800015/F2C00008
      feature k41_32_delta            38 entries       86 bytes changed
      total writes 38, bytes changed vs base 86
      regions: stock=282
      dry run, nothing written

    RESULT: PASS  (fail 0, warn 0)

### RUN 4 — nraw41k32.json + k41_32_delta.json（推荐集成）

    features: 2  stamp=False
    [A] 字符串 id
      PASS  本批 feature 不含字符串追加
    [B] 合包 dry-run
      PASS  dry-run 0 冲突
      copy bound: SKIP, expected D2849908/F2A81188 found D2800015/F2C00008
      feature nraw41k32              231 entries      487 bytes changed
      feature k41_32_delta            38 entries       86 bytes changed
      total writes 269, bytes changed vs base 573
      regions: stock=1640
      dry run, nothing written

    RESULT: PASS  (fail 0, warn 0)

### RUN 5 — k41_32_alt.json（方案 B）单独

      PASS  本批 feature 不含字符串追加
    [B] 合包 dry-run
      PASS  dry-run 0 冲突
      copy bound: SKIP, expected D2849908/F2A81188 found D2800015/F2C00008
      feature k41_32_alt             203 entries      434 bytes changed
      total writes 203, bytes changed vs base 434
      regions: stock=1582
      dry run, nothing written

    RESULT: PASS  (fail 0, warn 0)

> copy bound: SKIP 是 v3 底座已知现象（两条冷启动拷贝上界指令字节与 gate 预期不同：D2800015/F2C00008 vs D2849908/F2A81188），由 v3_strings_append 单独修（eg 0x1029CA0 / 0x1029CA4），与本 feature 无关。

---

## 7. 与既有 feature 的关系 / 可引用的历史证据（非本子代理产出）

- port/BUILD_RULES.md 记录已验收项「4.1K 3:2（4140×2760）| port/nraw41k32/features/nraw41k32.json | 捕获 PASS（/root/runs/cap_v3n）」—— 那是 **qmenu 捕获级**证据（不是真机），覆盖 N-RAW 的 14 个行位 + 203 处标签字节；**不覆盖**本次新增的 ProRes RAW HQ 5 行与 2682 帮助文案。
- k41_32.json 与 nraw41k32.json 的重叠是**字节相同的写**，可同时喂 gate（PASS，0 冲突），但**几何只应选一个**；不要与 k41_32_alt.json 混用。
- 集成建议：包里已有 nraw41k32.json 时，只加 **k41_32_delta.json（38 处）** 即可获得完整效果；想一步到位则用 k41_32.json 替换它（字节相同 + 86 B 增量）。

---

## 8. OPENGATE_BITRATE 那条链能不能复用？

那条链（port/OPENGATE_BITRATE.md）解决的是**需要新标称高度 / 新 size index** 的场景：把 24 B 表复制到 cave 0x40AE0000（48 行）、改 3 处基址立即数、在 0x40AE0540/0x40AE0580 放 A>3 桩（stubA: cmp w9,#6; b.ne row0; sub w9,w8,#4; cmp w9,#2; b.hi row0; add w9,w9,#42）、g1 覆盖描述符写手（0x44DDCA60→0x40AE0600、0x44DDCAA0→0x40AE0640，桩里判 ldrb w8,[x0,#0xe0] + ldr w8,[x0,#0xc]==7 后写 0x2040/0x1580）、g2 把 0x406CC1C4 改成 b 0x40AE0680（5504→A=6）。

**本方案不需要复用，理由三条（都可静态验证）：**

1. **编码几何来自 24 B 表的 +0/+2，不来自 +0xa6**：0x40D232E4/0x40D232EC 读出 → 0x40D23328 str d0,[x21,#0x10] 写 rec+0x10/+0x14。改表即生效。
2. **标称高度不变 ⇒ 无需 A-chain 桩**：A-chain 按 +0xa6 = 2322 判 class1，索引公式 rate+5 / rate+26 仍命中目标行；g2 那类桩是为处理 5504 这种「未在 {0x911,0x912,0x1224,0xbd8} 登记」的高度，本方案不产生。
3. **不需要 size index 7 / 动态高度**：描述符写手保持原样，标称仍 4128×2322；因此也不触发 8.3K 3:2 的 [x19+0x26c]=5（数组 0x43482ED0）那种未知消费者风险。

**反过来**：若要做「4.1K 3:2 + 4.1K 16:9 并存」，就必须走 size 新增路线 —— 那时才需要：给 0x406CF87C/0x406CF8FC 的 7 槽跳表加第 8 槽（cmp w8,#6 → #7，补两个 mov w8,#imm 块与跳表项，表在 0x43482FA0/0x43482FD8）；A-chain 0x406CC1A0 加 0xAC0(2760)→class1 判定（g2 式 cave 桩）；处理 0x43482ED0 的 [x+0x26c]=5 副作用（消费者未定位，未知风险）。更贵、更脏，静态无法证明安全，不建议。

---

## 9. 未验证（一条都不许当成已验证）

1. **编码器是否接受 4140×2760**（N-RAW NEV 与 ProRes RAW MOV 两条路径都未验证）。静态只能证明配置值被写入 rec+0x10/+0x14 和 bytes/s，不能证明编码器不拒绝。
2. **标称 vs 编码尺寸不一致的后果**：.nraw/.mov 头可能记标称 4128×2322 而实际帧 4140×2760；NX Studio / 第三方解码如何解释未验证。
3. **4.1K 3:2 的 sensor 读出模式是否存在**（可能裁切/缩放，或 rolling shutter 恶化）。
4. **120p/100p @3:2 吞吐**（+18.5% 像素）与 **Fine 120p 4.265 Gbps ≈ 533 MB/s** 卡持续写入（8.3K 3:2 Fine 30p 3.455 Gbps ≈ 432 MB/s 有先例，但 120p 更高）。
5. **ProRes RAW HQ 4.1K 3:2 60..24p 是否可用**（本次改 type1 表；type1 的 bps/几何消费者已静态确认，ProRes RAW 编码器是否二次校验尺寸/码率未知）。
6. **菜单/实机效果**：标签是否显示 2752、行是否可选、选后是否真按 2760 录，均未验证。旁证仅 nraw41k32 的 qmenu 捕获（/root/runs/cap_v3n，覆盖同一批 203 处标签与 14 个行位，但属历史证据、只覆盖 N-RAW）。
7. **帮助文案 2682 的短版语言**（1 个语言无尺寸清单）不做改动，是否需在别处补说明未验证。
8. **gate [A] 不做 id 归属校验**：本 feature 用既有 stock id（2097..2103、2682），JSON 里用 uses_ids 说明（gate 只读 ids 字段，故不参与登记表检查）；没有新增 id，也没有占用 3205..3245。
9. **多语言字形**：正则只改数字码位、保留分隔符与 ×/x，但**未逐一目视 29 种语言渲染**；只有字节级断言（长度不变、token 唯一匹配）。
10. **字符串池搬家后的文本归位**：已验证 v3_strings_append 的新表对 stock id 保留相同偏移、blob 目录未改、其产物 eg 里 id 2097 仍解析到 stock 文本；但若将来出现「重建/复制整个池」的 feature，需要重算本 feature 的偏移。

---

## 10. 风险

| 风险 | 影响 | 缓解 |
|---|---|---|
| 编码器拒绝 4140×2760 | 4.1K 全废（16:9 也没了），比不改更差 | 进包前必须真机录像判据；先用 k41_32_alt.json（只动 ≤60p）缩小爆炸半径 |
| 标称/编码尺寸不一致 | 文件头与实际帧不符，第三方软件可能报错 | 可选 size 新增路线把标称也改 2752（成本高、风险更大）；或真机确认 NX Studio 能读 |
| 4.1K 3:2 sensor 读出不存在 | 画面裁切/放大或失败 | 未验证，需真机 |
| bps 提升（最多 +18.5%） | 超卡速 / 相机限流 | 方案 B 保留 120p/100p 16:9 避开最高码率 |
| 与 alt 或未来 crop 类 feature 几何冲突 | 菜单说谎 | 一次只选一个几何；gate 能拦字节冲突但拦不住语义冲突 |
| 就地改 stock 字符串池 | 若将来有 feature 重建池并覆盖文本，改动失效 | v3_strings_append 已验证保留原偏移、不动 blob；新增 text 追加 feature 时需重算 |
| 帮助文案与真实行为不同步 | 文案写 2752 但录制被拒 | 同未验证 1/6 |

---

## 11. 复现 / 文件清单

    port/k41_32/
    ├── REPORT.md                   # 本文件
    ├── gen.py                      # 生成 k41_32.json（读 _work/base_eg.bin，逐处断言 old 字节）
    ├── make_report.py              # 生成本报告（含附录表）
    ├── features/
    │   ├── k41_32.json             # 269 处 / 573 B  独立全套（可替换 nraw41k32）
    │   ├── k41_32_alt.json         # 203 处 / 434 B  方案 B（只改 ≤60p）
    │   └── k41_32_delta.json       # 38 处 / 86 B    叠加在 nraw41k32 之上
    └── _work/
        ├── base_eg.bin             # port/base/v3.bin 的 eg payload（sha256 d6920dff…5068d）
        ├── x_eg.py                 # 从 v3.bin 抽 eg（load_key/decrypt/validate_firmware）
        ├── x_lang.py / x_2682.py   # 多语言文案检查
        ├── x_pool.py / x_pool2.py  # v3_strings_append 搬家后偏移不变性验证
        ├── x_dis.py / x_callers.py / x_jt.py / x_descr.py / x_refs.py / x_callers2.py  # 反汇编证据
        └── x_alt.py / x_delta.py   # 生成 alt / delta

复现命令：

    PY="/c/Users/csp_9/.dsh/dsh-runtimes/dsh-primary-runtime/dependencies/python/python.exe"
    cd /d/z9proj/nikon-fw
    "$PY" port/k41_32/gen.py
    "$PY" port/gate.py --base port/base/v3.bin port/k41_32/features/k41_32.json
    "$PY" port/gate.py --base port/base/v3.bin port/nraw41k32/features/nraw41k32.json port/k41_32/features/k41_32_delta.json
    "$PY" port/gate.py --base port/base/v3.bin port/k41_32/features/k41_32_alt.json

---

## 附录 A：本次没做的事（边界）

- 没占用 qemu 锁、没跑 qmenu/capture、没写 NAS、没真机。
- 没改 port/base/、port/features/、port/nraw41k32/、port/v3strings/ 等他人目录；只写 port/k41_32/。
- 没 git commit。
- 没新增字符串 id、没改字符串池表、没改 P80 行表/项表/行数、没改索引函数/A-chain/描述符。

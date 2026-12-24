# Open Gate 并列槽位（8.3K 16:9 + 8.3K 3:2）— 交付报告

状态：**静态验证全通（54 项 + 出包后 62 项），两个容器 RESULT PASS；真机行为未验证（本 agent 不起 qemu）。**
底座：`port/base/v3.bin`（container `34ada2fefc7d0e3f311d08ab4695168b24457eaddd1a7b211d0954056246edc2`，101,846,611 B；eg payload `d6920dff…5068d`）。VA = 0x40160000 + eg_offset。

---

## 1. 交付物

| 文件 | 作用 | bytes | sha256 |
|---|---|---|---|
| `port/og_slots/features/og_slots.json` | 表搬 cave + 索引函数 5 档 + class 4 臂 + 高度钩子 | 7,593 | `ee14e5e1de09ab2cfd680989685df275c97dac18e5986e1ace0cc394a68054e1` |
| `port/og_slots/features/og_slots_hdr7.json` | 帧头几何分派允许 size index 7，slot5 → 0x40AE0700 | 785 | `6beeaf055a9b28386b84b772c79033484c79ada657ed5e983c1d972242a7d147` |
| `port/og_slots/features/og_slots_menu.json` | 帧尺寸页 83 行（多 3 行 3:2 入口） | 14,812 | `3e1ae0c92c1a9106e0178ee96ab78c8ed6198e6ddf245d8f61d76ac4384f7603` |
| `port/og_slots/features/og_slots_labels.json` | 串池 supersede（含 3263..3265 文案） | 763,243 | `61f5734a57c020763b60138720d4e77253e216825cdabe4fcc30c939212edc20` |
| `port/og_slots/mk_og_slots.py` | 生成器（含 mini aarch64 汇编器） | — | `2310413f051e050bbebdff610133e58b0c2f5d7f590e9940f6a00f930589d876` |
| `port/og_slots/mk_og_labels.py` | 串池 feature 生成器 | — | `7cf592b480cd81304ef9185a9c3bbe0a728e31dba55e37869ae2c70edb02eaee` |
| `port/og_slots/check_og_slots.py` | 自检（PASS/FAIL 明细；`--build <container>` 做出包后核对） | — | `7922e4c41738a0c5eff6985442af91871010540440804e8cdce13ecffe3eefb3` |
| `port/og_slots/out/og_slots_full.bin` | **full 包（含菜单）** | 101,846,611 | container `5bf015acd30ccfd95eac049d791a8bf050a9f60b750122dbafd9e8b7bcb00c63` / eg `1f79dc8305c41d3ec5788f9c642fe54edbacc2dd7896cc40dac38655b767fc6d` |
| `port/og_slots/out/og_slots_core.bin` | **core 包（无菜单，回退/对照组）** | 101,846,611 | container `f84fa35b04fec45ad3f3602786f2089fdf86c8c0b1b1cdea8f90743e6c0b7d61` / eg `1b7655ad0eb5399646b1379e3f5faf84c557224dd524ebcd33c94f5be3e6c06e` |

header SHA-1：full `e6fbbc866b4d8abd65024148bdac693929d0d47b`，core `a17b4bf397d162ce107da179a7fb3b132120d1d8`。

---

## 2. 设计

**并列，不是二选一**：16:9 的 8.3K 三档（30/25/24p）与新增的 3:2 三档各占记录表里自己的三行，菜单里是两组各自可选的条目；没有运行时开关字节，也没有任何互斥逻辑。

**表必须搬走**：stock 是 Fine 21 行 @0x41F901C0、Basic 21 行 @0x41F903B8，两半首尾相接、末尾 0x41F905B0 已是别的数据，原地扩不了。所以两半整体搬到 cave 0x40AF0000，各 24 行（Fine r00..r23 然后 Basic r00..r23 = 48 行 × 0x18 = 0x480 B），r00..r20 逐字节等于「装了 nraw41k32 之后」的原厂 16:9 行（其中只有 nraw41k32 改的 row 05..11 那 7 行与 pristine v3 不同）。

**为什么 3:2 行填 8268×5512，菜单却写 8256×5504**：这是本固件自己的规矩，不是四舍五入。
- 原厂 8.3K 16:9：行表 8268×4652，帧头几何（分派器 slot4 常数）写 **8256×4644**，菜单文案「[FX] 8256×4644  30p」（串 2094..2096）。差值 (−12, −8)。
- 3:2：8268×2/3 = **5512**（行表），8256×2/3 = **5504**（帧头几何），同一套 (−12, −8) 偏移，8256/5504 精确 1.5000。
- 帧头几何写入器 0x406CFDE0 的 slot5 被 og_dyn_hdr 的桩 0x40AE0700 接走：该桩读 `s0 = [0x0A031E3C68 + 0x14]`（正是 reader 写进行行结构 +0x10/+0x14 的 float {w,h} 的 h 槽），`fcvtzs` 后与 5000 比较：≤5000 写 8256×4644，**>5000 写 8256×5504**。我们的行 h=5512 ⇒ 走 5504 分支，得到 3:2 的帧头几何。链子闭合。
- 因此串 3263..3265 用 `[FX] 8256×5504  30p/25p/24p`（与 stock 2094..2096 同格式、同维度口径）。若你更想在菜单上看到感光行数值，只改 `mk_og_labels.py` 的 3 个字符串重跑即可，不影响任何代码补丁。

**行号模型（连续、可推导；Basic 整体 +3 是关键）**：Fine r21..r23 插在原 21 行之后，Basic 的 21 行因此从 21..41 挪到 24..44，四个 Basic 臂的立即数各 +3（`basic_shift_*` 4 个补丁）。

| area | class A (size index) | fps 下标 B | 行号 | 备注 |
|---|---|---|---|---|
| 0 Fine | 0 | 3..6 (50/30/25/24) | B−2 = 1..4 | B=2 落到 0（=59.94 行，原厂行为） |
| 0 Fine | 1 | 0..6 | B+5 = 5..11 | 4.1K |
| 0 Fine | 2 | 2..6 | B+10 = 12..16 | 5.4K |
| 0 Fine | 3 | 0..3 | B+17 = 17..20 | 3.8K |
| 0 Fine | **4** | 4..6 (30/25/24) | 21+(B−4) = **21..23** | 新增 8.3K 3:2 |
| 1 Basic | 0 | 2..6 | 22+B = 24..28 | |
| 1 Basic | 1 | 0..6 | 29+B = 29..35 | |
| 1 Basic | 2 | 2..6 | 34+B = 36..40 | |
| 1 Basic | 3 | 0..3 | 41+B = 41..44 | |
| 1 Basic | **4** | 4..6 | 45+(B−4) = **45..47** | 新增 8.3K 3:2 |

fps 下标语义：0=120, 1=100, 2=60, 3=50, 4=30, 5=25, 6=24。

---

## 3. cave 布局（VA，eg_offset = VA − 0x40160000）

| VA | eg_offset | 内容 |
|---|---|---|
| 0x40AF0000 | 0x990000 | 48 行记录表（Fine 0..23 + Basic 24..47），0x480 B |
| 0x40AF0500 | 0x990500 | Fine 跳表 5×u64（size 0..4） |
| 0x40AF0540 | 0x990540 | Basic 跳表 5×u64 |
| 0x40AF0580 | 0x990580 | class-4 臂 Fine（`sub w9,w8,#4; cmp w9,#3; add w8,w9,#0x15; csel w8,w8,wzr,lo; b 0x40D2096C`） |
| 0x40AF05A0 | 0x9905A0 | class-4 臂 Basic（同上，`add #0x2d`） |
| 0x40AF0600 | 0x990600 | 高度桩 A（0x406CC1A4 钩子目标） |
| 0x40AF0700 | 0x990700 | 高度桩 B（0x406CC1E4 钩子目标） |
| 0x40AF2000 | 0x992000 | 菜单 83 行 × 44 B = 0x910 |
| 0x40AF3000 | 0x993000 | 菜单 item 指针 83 × 8 |
| 0x40AF3400 | 0x993400 | 帧尺寸页页记录 0x50 B |
| 0x40AF3500 | 0x993500 | 参数表 83 × 24 = 0x7C8（到 0x40AF3CC8） |

串池（og_slots_labels.json）：lang_tables 0x40960000/378,972 B、lang_tabdir 0x42752600/232 B、lang_text 0x434320B8/1,226 B、冷启动拷贝上界两字 0x41189CA0/A4。全部 >= 0x408CF900，所以本 feature **自带** v3strings 的拷贝上界抬升（0x080080d2 / 0x0818a8f2），不需要另装。

---

## 4. 补丁清单

### og_slots.json（21）
| name | VA | old → new | 语义 |
|---|---|---|---|
| cave_rows_48 | 0x40AF0000 |（新数据 0x480 B）| 48 行表 |
| cave_jt_fine | 0x40AF0500 |（新 40 B）| `40dc08d2…` 5 项 → 0x40D208DC/20924/2092C/20938/40AF0580 |
| cave_jt_basic | 0x40AF0540 |（新 40 B）| → 0x40D20910/20940/2094C/20960/40AF05A0 |
| cave_arm_fine | 0x40AF0580 |（新 20 B）| class4 Fine 臂 |
| cave_arm_basic | 0x40AF05A0 |（新 20 B）| class4 Basic 臂 |
| hook_h_class_406cc1a4 | 0x406CC1A4 | `3f452471` → `17911014` | `cmp w9,#0x911` → `b 0x40AF0600` |
| hook_h_class_406cc1e4 | 0x406CC1E4 | `5fbd2171` → `47911014` | `cmp w10,#0x86f` → `b 0x40AF0700` |
| guard_fine_5class | 0x40D208B8 | `3f0d0071` → `3f110071` | `cmp w9,#3` → `cmp w9,#4` |
| guard_basic_5class | 0x40D208EC | 同上 | 同上（Basic 路径） |
| jt_base_fine | 0x40D208C0 | `0aec9fd20a3fa8f2` → `0aa080d2ea15a8f2` | mov x10,#0xff60/movk 0x41f8 → #0/movk 0x40af ⇒ 0x40AF0500 |
| jt_base_basic | 0x40D208F4 | `0ae89fd2…` → `0aa880d2…` | ⇒ 0x40AF0540 |
| reader_base_40d20798 | 0x40D20798 | `0a3880d2` → `0a0080d2` | reader type2 基址 lo：mov x10,#0x1c0 → #0 |
| reader_base_40d207a0 | 0x40D207A0 | `2a3fa8f2` → `ea15a8f2` | movk x10,#0x41f9 → #0x40af ⇒ 0x40AF0000 |
| sibling_base_40d209c4 | 0x40D209C4 | 同 reader lo | 兄弟函数 0x40D20974 的 type2 基址 |
| sibling_base_40d209cc | 0x40D209CC | 同上 | ⇒ 0x40AF0000 |
| basic_shift_40d20914 | 0x40D20914 | `084d0011` → `08590011` | Basic A0：`add w8,w8,#0x13` → #0x16 |
| basic_shift_40d20940 | 0x40D20940 | `09690011` → `09750011` | Basic A1：#0x1a → #0x1d |
| basic_shift_40d20950 | 0x40D20950 | `087d0011` → `08890011` | Basic A2：#0x1f → #0x22 |
| basic_shift_40d20960 | 0x40D20960 | `09990011` → `09a50011` | Basic A3：#0x26 → #0x29 |

（cave 新数据补丁共 7 条：rows、jt×2、arm×2、stub×2。跳表实测：Fine `[0x40d208dc, 0x40d20924, 0x40d2092c, 0x40d20938, 0x40af0580]`，Basic `[0x40d20910, 0x40d20940, 0x40d2094c, 0x40d20960, 0x40af05a0]`。3:2 行的 bps：Fine 4145/3458/3328 Mbps（≈3.03 bit/px @30p），Basic 2095/1752/1681 Mbps（≈1.53 bit/px），num/den = 30000/1001、25000/1000、24000/1001，res 字段沿用原厂同组值。）

### og_slots_hdr7.json（2）
| name | VA | old → new | 语义 |
|---|---|---|---|
| hdr_sizeidx_7 | 0x406CFDD8 | `3f110071` → `3f150071` | `cmp w9,#4` → `cmp w9,#5`（前面已 `sub w9,#2`，故允许 index 7） |
| hdr_dispatch_slot5 | 0x434830A8 | `7c216d40…` → `0007ae40…` | slot5 → 0x40AE0700（**依赖包内有 og_dyn_hdr.json**；该地址是 og_dyn_hdr 写进去的桩） |

### og_slots_menu.json（7）
| name | VA | 语义 |
|---|---|---|
| cave_menu_rows_83 | 0x40AF2000 | stock 80 行 + 3 行 clone（行 80/81/82 ← clone 行 53/54/55；f0=3263/3264/3265，f6=0x30c0/0x30c1/0x30c2，item 指针复用源行） |
| cave_menu_ptrs_83 | 0x40AF3000 | 83 个 item 指针（80 个原样） |
| cave_menu_pagerec | 0x40AF3400 | 页记录 clone：+0x10 rows→0x40AF2000、+0x18 ptrs→0x40AF3000、+0x20 u16 count→83 |
| cave_menu_params_83 | 0x40AF3500 | 参数表 clone：新 key 0x30c0..0x30c2 的 size 字段 = 7，fps = 4/5/6 |
| page237_cell | 0x44D572E0（RAM 镜像里的指针单元） | → 0x40AF3400 |
| param_base | 0x40567EC0 | 参数表基址立即数 → 0x40AF3500 |
| param_count | 0x40567ED0 | `mov w1,#0x50` → `#0x53`（行数闸门 80→83） |

另外生成器把 cave 里行 53/54/55 的 f0 **恢复原厂 0x82E/0x82F/0x830**（「[FX] 8256×4644  30p」），因为本包不装 opengate_3254，8.3K 30/25/24p 仍是 16:9 4652；fs_og_patchonly 对 3237..3239 的就地改写在我们的页记录生效后是死写。

### og_slots_labels.json（5，全量取代 v3_strings_append.json）
0x41189CA0 / 0x41189CA4（拷贝上界，原样搬）、0x42752600 lang_tabdir（232 B）、0x40960000 lang_tables（378,972 B）、0x434320B8 lang_text（1,226 B = shipped 1,078 + 我们 148）。id：3246..3262 = 单空格占位（其他 port 的预留区，防将来撞号），**3263/3264/3265 = `[FX] 8256×5504  30p/25p/24p`**。已登记 `port/STRING_IDS.md` 83–86 行。

---

## 5. class 4 触发链（高度 → size class）

og_dyn_hdr 那套（`og_dyn_hdr.json`，本包必装）负责帧头高度，本 feature 负责**记录表选择**，两者靠「记录配置高度」这一条事实耦合：

1. reader 0x40D20748（type2）用我们的行号 × 0x18 取行，把 float {w,h} 写到 x21+0x10/+0x14（x21 = 0x0A031E3C68），num/den → +0x18、res → +0x20。
2. 高度→class 选择器 0x406CC168 读 `[x20+0xa6]`（记录高度，u16）与 size code `[x20+0xa0]`，两条支路各被我们的一个**无条件 b**（imm26，±128 MB 够到 cave）拉进桩：
   - 站 A 0x406CC1A4（原 `cmp w9,#0x911`；回放语义 `h ≤ 0x911 → 0x406CC204`，否则 → 0x406CC1AC），桩长 w9=高度，scratch w10。
   - 站 B 0x406CC1E4（原 `cmp w10,#0x86f`；回放 `h > 0x86f → 0x406CC234`，否则 → 0x406CC1EC），桩长 w10，scratch w9。
   - 桩逻辑：`if h ∈ H_ACCEPT: { mov w9,#4; b 0x406CC278 }` 否则按上面两条语义回放。`H_ACCEPT = [5512]`（**只认 3:2 的真行高**，故意不含 5504，以免和 og_dyn_hdr 的 16:9 OG-high 混淆）。
3. 结果：3:2 记录 ⇒ class 4 ⇒ 索引函数取 size 档 4 ⇒ 返回行 21..23；16:9 记录 ⇒ 逐字节等价原逻辑。

为什么用 csel 而不是分支：class-4 臂只有 5 条指令，`sub w9,w8,#4; cmp w9,#3` 后 3:2 的 fps 30/25/24（B=4/5/6）都在界内，`csel w8,w8,wzr,lo` 一次出结果，省掉 `b.hi` 的短跳距离问题；A>4 一律 0（上界保留）。

---

## 6. 静态验证（`python3 port/og_slots/check_og_slots.py`）

54 项全 PASS，涵盖：JSON 纯 ASCII/无 CRLF；无重复 offset；**新增数据不落 0x40C00000..0x412A817C**（就地代码补丁豁免——0x40D2xxxx 本身就在该窗口内，这是窗口约束只针对新数据的关键事实）；与 6 个必装 feature 逐字节无重叠；cave 行与 nraw41k32 之后的行逐字节相等（14/21 与 pristine 相同）；3:2 行字段与 bit/px 预算；**unicorn 全扫 area×A(0..9)×B(0..11) = 264 例与模型一致**；stock class A≤3 的 54 例逐例不变；class4+50p/100p → 0；两个高度桩 8 例出口地址全对（5512→0x406CC278；5504/4652/1080 与 stock 分支一致）；帧头分派 slot4/slot5；菜单 rows/params/页记录/立即数/state-237 单元；串池 ASCII、supersede 全部 5 个 offset、拷贝上界两字原样、0..3245 在 4 语言下与 v3_strings_append 逐字相同、3263..3265 文案、3246..3262 空格；`STRING_IDS.md` 已登记。

`--build <container>` 再加 8 项（full 62 项 / core 59 项全 PASS）：解密容器 → 4 个 feature 每个补丁字节逐一在位、标签可读、state-237 单元 → 0x40AF3400、cave 行 80..82 标题、48 行表与生成器逐字节相等。core 包（无菜单 feature）自动把 3 项菜单检查标 SKIP 而不是 FAIL。

---

## 7. 已证 / 未证

**已证（静态 + unicorn 仿真）**
- 48 行表内容、行号公式、class 4 臂、上界回 0。
- 索引函数 5 档改造后，全部 stock 组合（area 0/1 × A≤3 × B 0..11）结果与 base 逐例相同。
- 两个高度桩在 5512 与非 5512 上的分支出口与设计一致。
- 帧头分派槽 5 指向 0x40AE0700；0x40AE0700 的桩读 [0x0A031E3C68+0x14]（reader 写的 h float）并与 5000 比较 → 3:2 得 8256×5504。
- 出包后字节级复核通过，两个容器 RESULT PASS（模块 CRC、版本串、header SHA-1）。

**未证（必须真机）**
1. **菜单新增 3 行能否显示、光标能否落上去**。历史上（`port/framesize_og_labels/REPORT.md` §2、`port/og_extra/REPORT.md` §4）追加行真机渲染但光标落不上；本次走的是 `opengate_s1` 的机制（页记录 +0x10/+0x18/+0x20 与参数表条数闸门），该机制在 Z8 上过机，**在 Z9 上没有动态证据**。这是本交付最大的未知。
2. **记录配置高度 [x20+0xa6] 到底是不是 5512**。它是 class 4 的唯一触发条件；若该字段在 3:2 档下不等于 5512（例如仍报 4652，或报 5504），class 4 不会命中，录出来仍是 16:9 行。
3. **size index 7 能否把帧头分派索引带到 7**。`hdr_sizeidx_7` + slot5 只在「参数 size 字段 7 → 记录 +0xc == 7」成立时才起作用；opengate_s1_og_size7 当年就是这么用的，但那段从未动态确认过。
4. 传感器/码率侧：8.3K 3:2 是否被接受、4145/3458/3328 Mbps 是否被固件 clamp。
5. 菜单三行的文案渲染（宽字符 `×`、行宽是否截断）。

---

## 8. 动态验证（由 lead 跑；本 agent 不起 qemu）

**装包**：full 包（`og_slots_full.bin` → 相机固件分区），冷启动。

**步骤与判据**
1. 冷启动无 data abort/黑屏（防止 cave 落到未拷贝段：本包 cave 0x40AFxxxx < 0x40C00000，串池已并入拷贝上界 feature）。进「视频 → 帧尺寸」页：应看到 8.3K 区域多出三条 `[FX] 8256×5504  30p / 25p / 24p`；**光标必须能停在上面**（判据 1，最大风险点）。
2. 选 3:2 30p 录 N-RAW 一段（≥2 s），停止。检查：菜单页仍显示该档被选中（不是跳回 16:9）；文件信息页/媒体信息显示 3:2。
3. **帧头几何判据**（最硬的证据）：帧头几何写入器写 u16 pair 到 header +0x102/+0x104，3:2 应为 `0x2040, 0x1580`（8256, 5504），16:9 对照组为 `0x2040, 0x1224`（8256, 4644）。把录制文件拷出来：
   ```
   python3 -c "d=open('你的.NEF','rb').read();print('3:2',d.find(bytes.fromhex('40208015')));print('16:9',d.find(bytes.fromhex('40202412')))"
   ```
   3:2 文件里应能找到 `40 20 80 15`（小端 8256,5504）。若只有 `40 20 24 12`（8256,4644）说明 slot5 没走到（§7 未证 3）。
4. **class 4 是否命中**的旁证：若菜单能选 3:2、但录出来的帧头/媒体信息仍是 4652 或 4644，说明高度字段没到 5512（§7 未证 2）；此时需要走「查 [x20+0xa6] 来源」的后续动作。
5. **回归**：16:9 8.3K 30p 录一段，帧头仍应是 8256×4644、画面正常；4.1K/5.4K/3.8K 各档切换正常（stock 路径已静态证明逐例不变）；OG High（og_dyn_hdr 的 5504 档）行为不变。
6. core 包对照：core 无菜单三行，只验 16:9 回归 + 冷启动。若 full 包在菜单上出问题，用 core 包确认几何/表侧无害。

**即时回退**：两个包都只改了 eg 的 cave 与少数立即数，装回之前的 `port/base/v3.bin` 基线包即可；不存在一次性状态。

---

## 9. 复现命令

```
cd /mnt/d/z9proj/nikon-fw
python3 port/og_slots/mk_og_slots.py --menu     # og_slots.json / og_slots_hdr7.json / og_slots_menu.json
python3 port/og_slots/mk_og_labels.py            # og_slots_labels.json
python3 port/og_slots/check_og_slots.py          # 54 项静态

# full 包（含菜单）—— 注意 og_slots_labels.json 取代 v3_strings_append.json，两者不可同装
python3 port/gate.py --base port/base/v3.bin --out port/og_slots/out/og_slots_full.bin \
  port/og_slots/features/og_slots_labels.json \
  port/framesize_og_labels/features/fs_og_patchonly.json \
  port/nraw41k32/features/nraw41k32.json \
  port/features/video_file_type_13f_lockdown.json \
  port/logz9/log_colour_z9_ram_nohook.json \
  port/og_extra/features/og_dyn_hdr.json \
  port/og_slots/features/og_slots.json \
  port/og_slots/features/og_slots_hdr7.json \
  port/og_slots/features/og_slots_menu.json

# core 包（无菜单，去掉最后一行）
python3 port/gate.py --base port/base/v3.bin --out port/og_slots/out/og_slots_core.bin <same minus menu>

python3 port/og_slots/check_og_slots.py --build port/og_slots/out/og_slots_full.bin
```

## 10. 包组合规则

- 必装（顺序无关，但都在）：og_slots_labels.json（**取代** v3_strings_append.json）、fs_og_patchonly.json、nraw41k32.json、video_file_type_13f_lockdown.json、log_colour_z9_ram_nohook.json、**og_dyn_hdr.json（og_slots_hdr7 的 slot5 目标就是它写的桩）**、og_slots.json、og_slots_hdr7.json、og_slots_menu.json（full 才有）。
- **禁装**：opengate_3254.json（会原地把 Fine/Basic r02/r03/r04 改成 h=5512，吃掉 16:9 8.3K 三档）；任何第二份 v3_strings_append.json（与 og_slots_labels.json 在 0x42752608 冲突）。
- 只读段纪律：所有代码补丁都是**就地改立即数/分支**（0x40D2xxxx、0x406Cxxxx、0x434xxxxx、0x40567xxx），所有新数据都在 0x40AF0000..0x40AF3CC8 与串池三块（0x40960000 / 0x42752600 / 0x434320B8），没有任何"新状态写进 payload 代码区"的行为。
- 唯一的 DDR 侧写入是 0x44D572E0（页对象指针单元）与 0x0A031E3C68+0x10..0x14（reader 写的行结构，由 stock 代码自己写，本 feature 只读）——都是 RAM 地址，不是代码只读段。运行期没有开关字节，因此不存在"RAM 开关忘记初始化"的失败模式。

## 11. 若真机上菜单行显示但不可选（预案，未实现）

按风险排序，两条路都只动 `og_slots_menu.json`，代码/表 feature 不动：

1. **交换方案（推荐）**：把 stock 行 53/54/55（当前 16:9 30/25/24）就地改成 3:2 参数（f6=0x30c0..0x30c2、f0=3263..3265），把 16:9 三档挪到新增的 80..82 行。理由：stock 行一定可选，把必须能选中的 3:2 放在 stock 行上，新增行只承载 16:9（若新增行不可选，损失的是 16:9 三档的新入口，而这档在 opengate_3254 里本来也被改坏过）。需要同时把 cave 行 53..55 的 f0/f6 改成 3:2、行 80..82 改成 16:9，参数表里 0x30c0.. 的 size/fps 也要跟着对调。
2. **页记录选中区**：state-237 页对象运行期重建，参数消费者 0x40567DE0 读页对象 +0x32 的 u16 选中索引。如果光标被夹在 80 行以内，说明该字段或页记录 +0x20 之外的另一个 count 副本在别处（页对象里），需要在真机上 dump 页对象 0xA028C7EC0 附近找 count/选中索引，再决定第 3 个补丁点。

两个预案都需要真机数据，因此本次没有实现。


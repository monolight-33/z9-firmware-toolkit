# ProRes 422 LT / ProRes 422 Proxy 可选 + 编码侧真换 fourcc（Z9 5.32 / v3 底座）

状态：静态完成并可出包（gate PASS），**动态未验**（lead 排队 qemu / 真机）。
产物：`port/prores_select/features/prores_lt.json`（32 条 patch，纯 ASCII）、
`port/prores_select/prores_lt_check.py`（223 项静态断言全过）、`port/prores_select/gen_prores_lt.py`（生成器）。

出包命令（**不加 --stamp**）：

    python3 port/gate.py --base port/base/v3.bin --out <bin> \
        port/v3strings/features/v3_strings_append.json \
        port/prores_select/features/prores_lt.json

本机结果：`RESULT: PASS (fail 0, warn 1)`（warn 是 v3strings 那 41 个 id 落在登记表预留区的既有提示），
容器 sha256 `6c175f4e…0850aebf`，eg payload sha256 `7167c13b…8c4a96e6`，size 101,846,611。

> `v3_strings_append.json` 是**必须**同包的：它既提供字符串 3206/3207（ProRes 422 LT / Proxy）、
> 3242/3243/3244（"Video quality (ProRes)" / "ProRes 422 HQ" / "ProRes 422"），
> 又把冷启动拷贝上界抬到 0x40C00000（否则 0x40B38000 的桩在冷启动后是零页）。

---

## 0. 一句话结论

Z9 **没有**「ProRes 档位」这个录制维度：编码器只认 fourcc 的 `ap` 前缀、硬件没有 grade 输入，
设置服务也不接受值 7/8。所以唯一可行的路线与 Z8 相同——**菜单层自建子页 + 1 字节 grade 侧信道 +
封装层（sample entry / 码率 / 解析器）按 grade 分支**：

* 菜单侧：不改原厂 Video file type 页（真机上追加的行光标落不到），而是把原厂**可选中**的
  「ProRes 422 HQ 10-bit (MOV)」行改成打开自建子页（state 909），子页 4 行 HQ / 422 / LT / Proxy，
  每行是标准 radio option 行，handler 直接写设置值 4（合法值域）并把 grade 写成 0/1/2/3。
* 编码侧：4 个钩子按 grade 换 fourcc（apch/apcn/apcs/apco）、换编码器名、换码率（× NUM/220），
  并让 MOV 解析器接受这 4 个 fourcc（自己录的片子能回放）。

---

## 1. 逐环地址与缺口

### 1.1 环 1：行可选（菜单层）

| 事实 | Z9 地址 |
| --- | --- |
| Video file type 页记录（ROM） | VA `0x44D1CE30`：+0x00 rows=`0x4301BC98`，+0x08 ptrs=`0x4301BE50`，+0x10 u16 count=`0x000A`(10) |
| 行记录 0x2c 字节 11 字段 | f0=label id, f1=help id, f2=0x516, f3, f4=style, f5, **f6=item id**, f7=flags(0x40004), f8=f9=0xFFFFFFFF, f10=2 |
| 行对象块（0x1E0 = 15 条 0x20 记录） | (u32 event_id, u32, u64 p1, u64 p2, u64 f)；stock 10 行在 `0x4304EFD0 + i*0x200` |
| stock 「ProRes 422 HQ 10-bit (MOV)」= page row 3 → 行对象 | `0x4304F5D0`（item f6=`0x30B6`） |
| 该对象里的关键记录 | 0x291 p1=`0x403B20C8` f=0x6B8（available）；**0x298 p1=`0x403B20C0` f=0xEC（select → 状态 0xEC）**；**0x29D p1=`0x40564F24` f=0x6B9（OK → 页提交）**；0x2B1/0x2C0 同族 |
| 子页记录指针槽（Z8 式侧信道） | state **909** 的 +0x50 槽：VA `0x44D66EE0`（stock 值 `0x0000000A028C61B0`，是个未被使用的垃圾值） |

**缺口**：

* 「往原厂页追加行」在真机上**渲染得出但光标落不到**（用户回报；13f 的 17 行页与更早的 H.265 五档子页都栽在这）。
  即：rows 表 / ptrs / count 都改了也没用，行对象必须是引擎认得的 option 模板。
* 13f lockdown 把 0x30CA/0x30CB 映射成 3，即使能点也提交成 H.265 10-bit。
* Z9 的 state 909 是**所有**自建子页类 feature 共用的槽（pixelshift_* / h265_ram* / prores_grade_* 全写
  `0x44D66EE0`）⇒ 同一个包里只能有一个子页类 feature，见 `5。

**本 feature 的做法（最小改动）**：只改 stock 行对象 `0x4304F5D0` 的 6 个调度槽
（0x298/0x29D/0x2B1/0x2C0 的 f → **0x38D = 909**，0x29D/0x2C0 的 p1 → `0x403B20C0`），
再把 state 909 +0x50 指向自建子页记录 `0x40B38600`。原厂页的 rows/ptrs/count/代码立即数**一律不动**。

### 1.2 环 2：提交（值从行 → 设置键）

| 事实 | Z9 地址 |
| --- | --- |
| 页提交函数（stock OK 尾） | `0x40564F24`：0x40564F38 bl `0x403E74A8`（读当前值）→ w20 |
| item→value 表 | `0x41FFC7D4`，count 立即数在 `0x40564F60 mov w1,#0xa`（10 条，每条 8B：u32 item, u32 value） |
| 线性查找 | 0x40564F80 `ldr w2,[x8,#0x18]`（行记录 f6 = item id）→ 0x40564F84 bl `0x403E67BC`(表, 10, item, -1) |
| 命中/未命中 | 命中 0x40564F90/94 取 value；未命中 **0x40564F9C `mov w21,#2`** 静默退化成 H.265 8-bit |
| 写设置 | 0x40564FA0/F4/F8：w0=key 0x06000F06，w1=value → bl `0x403E74AC` |
| 关闭/刷新 | 0x40564FC0 起：`0x164`→`0x403CE8D4`；(`0x403EB078`,3,7)→`0x403EB0DC`；`0x1388`→`0x403E3400`；尾跳 `0x403CFA70` |
| 设置写真正的落点 | `0x403E74AC` → `0x410DB954` → 组包投递邮箱 `0x4A8CC880`（**设置服务不在 eg 模块**） |

stock item→value（10 条）：`0x307F→6, 0x3080→5, 0x30B6→4, 0x30B7→3, 0x30B8→2, 0x30B9→1,
0x2FF2→4, 0x2FF3→3, 0x2FF4→2, 0x2FF5→1`。

**缺口**：

* 页面提交函数只认这 10 个 item，未命中就默默变成 2；这就是 grade_f 的 4 行子页「点了没反应」的机制。
* 设置服务在别的模块，值域裁决**不在 eg**：eg 里没有任何 `cmp w8,#6` 之类检查，边界只是
  `0x40564F60 mov w1,#0xa`（条数）与 `0x4056429C mov w1,#0xd`（label 条数）这类立即数。
  13e 曾把新值 7..13 直接塞进设置（真机 ES R `0x96000006` 冻结，PC=`0x40C036E4`），Z8 自己也不走这条路。

**本 feature 的做法**：子页每行的 0x298/0x29D/0x2C0 三个调度槽 p1 换成自建 handler
S_MENU0..3（f 保持 0x6B9 = 标准 handler 分派码），handler 自己
`w0=0x06000F06, w1=4 → bl 0x403E74AC`，然后照抄 stock 关闭/刷新序列并尾跳 `0x403CFA70`。
即**提交链完全不经过 0x40564F80 的查表**，因此不存在「查不到 → 退化」的风险。

行记录的 item id 仍然取 stock 值（0x30B6 / 0x2FF2 / 0x30B7 / 0x30B8，四条互不重复且全部命中 10 条表），
这样引擎侧任何按 item 取值的逻辑（选中态、可用性判断）都拿得到合法值 4/4/3/2，而不是 -1。

### 1.3 环 3：值域（设置键 0x06000F06）

| 事实 | Z9 地址 |
| --- | --- |
| 设置键 | `mov w0,#0xf06 + movk w0,#0x600,lsl#16`（`0x40564F2C/30`），eg 内 55 处引用 |
| 值→label 表 | `0x41FFBE88`（13 条 8B：(4,0x736)(3,0x7DC)(2,0x72C)(1,0x72D)(6,0x82A)(5,0x82B)…） |
| 唯一引用点 | 摘要 builder `0x40564220`：0x4056428C base、0x4056429C count=`0xd`、**0x405642B8 `ldr w1,[x8,#4]`**（label id） |

**缺口**：Z9 值域是 1..6（1=H.264 8-bit MP4，2=H.265 8-bit，3=H.265 10-bit，4=ProRes 422 HQ，
5=ProRes RAW HQ，6=N-RAW），7/8 写进去不持久化（真机确认：确认后重进页面回到 H.265 8-bit、摘要不变）。
⇒ **不能把 LT/Proxy 做成新的设置值**，只能把值 4（ProRes 422 HQ 模式）当载体，档位放侧信道。

**本 feature 的做法**：1 字节 grade 放 `0x40B38480`（冷启动为 0）；提交时永远写值 4。
另外在 **0x405642B8** 挂 S_LABEL，让摘要/标题在 grade=1/2/3 时显示
`0xCAC`（"ProRes 422"）/ `0xC86`（"ProRes 422 LT"）/ `0xC87`（"ProRes 422 Proxy"），grade=0 保持 stock 0x736。

### 1.4 环 4：fourcc / 编码器名 / 码率（编码侧）

| 事实 | Z9 地址 |
| --- | --- |
| sample entry 模板 | VA `0x41F8E64A`，长 **0x56**：+0x04 fourcc `apch`，+0x32 name-len=`0x13`，+0x33..+0x51 name[31]="Apple ProRes 422 HQ"，**+0x52 depth=`0x0018`（大端）**，+0x54 colortable=`0xffff` |
| 模板唯一引用 | `0x40CF00B0/B4`（builder `0x40CF002C`），0x40CF00C8 `bl 0x40CE5BE0`（memcpy 0x56 字节到 dst=[x19+0x248]） |
| 码率选择器 | `0x40D20748`：class0 → 表 `0x41F8FF80`（9 行 × 0x18，bps 在行内 +0x10），共用尾段 0x40D207D4 madd → **0x40D207E4 `str x8,[x19,#0x10]`** |
| MOV 解析器 | `0x40CEB5C0`：0x40CEB644/650 取 fourcc（大端 ASCII 字），**0x40CEB6D0-6D8 `0x61706368` apch** → 描述符 `0x41605878`；不匹配 0x40CEB6DC `b.ne` → `0x40CEB7C0` reject |
| 录制服务注册 | `0x40D1F6A0`（PRRSEV2/PRRSMX2/PRRSCY1），**无 grade 维度** |
| Z8 对照 | Z8 有硬件类型字段 `[x23,#0x68]`（0x40D1EB88 ldr / 0x40D1EB90 cmp w8,#2），Z9 **没有等价物**（8 处 `ldr w8,[x23,#0x68]` 紧跟 `cmp w8,#2` 的一个都没有） |

**缺口**：eg 内 `apcs / apco / apcn` **0 命中**，`apch` 只有解析器 1 处；编码器模块（li，
body off 0x05004E21）里 `apch/apcs/apcn/ProRes` 也 0 命中 ⇒ **编码器不按 fourcc 字符串选档位**，
硬件没有 LT/Proxy 输入。Z9 能做的最深处就是封装层写对 fourcc/名字/码率，实际编码器跑的是 HQ 内核。

**本 feature 的做法**（4 个编码钩 + 1 个显示钩）：

| 钩点 | 原指令 | 替换 |
| --- | --- | --- |
| `0x40CF00C8` | `bl 0x40CE5BE0`（memcpy 模板） | `bl 0x40B38040` S_FOURCC：先 memcpy，再按 grade 写 dst+4 fourcc、dst+0x32 name-len、dst+0x33..+0x4A 名字 24 字节 |
| `0x40D207E4` | `str x8,[x19,#0x10]` | `bl 0x40B38100` S_RATE：`bps = bps * NUMTAB[grade] / 220` |
| `0x40CEB6D8` | `cmp w0,w8`（apch） | `bl 0x40B38180` S_PARSE：接受 `ap` + h/n/s/o |
| `0x40CEB6DC` | `b.ne 0x40CEB7C0` | `cbz w0,0x40CEB7C0` |
| `0x405642B8` | `ldr w1,[x8,#4]` | `bl 0x40B38200` S_LABEL：摘要文本按 grade 显示 LT/Proxy |

数据表：`0x40B38500` 4×0x28（fourcc, len, name[32]，名字最长 22 字节，落在 24 字节拷贝窗口内）；
`0x40B385C0` NUMTAB = `220,147,102,45`（Z8 比例，grade 0 时 ×220/220 恒等，HQ 路径逐字节不变）。

---

## 2. 最小改动集合（32 条 patch）

1. 桩页新代码：`0x40B38000` S_GRADE（读 grade 并 clamp 0..3）、`0x40B38040` S_FOURCC、
   `0x40B38100` S_RATE、`0x40B38180` S_PARSE、`0x40B38200` S_LABEL、
   `0x40B38280/0x40B38300/0x40B38380/0x40B38400` S_MENU0..3（grade 0..3）。
2. 桩页数据：grade 字节 `0x40B38480`（=0）、fourcc 表 `0x40B38500`、NUMTAB `0x40B385C0`、
   子页记录 `0x40B38600`、layout `0x40B38700`、4 条行记录 `0x40B38900`、ptrs `0x40B38A00`、
   4 个 option item 块 `0x40B38B00/0x40B38D00/0x40B38F00/0x40B39100`。
3. 菜单侧 7 条：行对象 `0x4304F5D0` 的 +0xB8/+0xC8/+0xD8/+0x138/+0x168/+0x178，state 槽 `0x44D66EE0`。
4. 编码侧 5 条钩：见 `1.4 表。

**明确不动**（因此本 feature 与 13f / grade_f 互斥，见 `5）：
原厂页 rows/ptrs/count、item→value 表 `0x41FFC7D4`、value→label 表 `0x41FFBE88`、
代码立即数 `0x40564F44 / 0x40564F60 / 0x4056428C / 0x4056429C`、sample entry 模板本体
（模板 fourcc/depth/colortable 在镜像里保持 stock，运行期才换）。

---

## 3. 静态验收

### 3.1 gate.py 出包

    [A] 字符串 id：ids 占用 41 个 [3205..3245]（v3strings 的预留区，warn）
    [B] 合包 dry-run：0 冲突，prores_lt 32 entries / 1418 bytes changed
    [C] 出包：模块 CRC 全通过(6)、Ver.05.32.00 x3、header SHA-1 7ab06bfc…c65f26
    RESULT: PASS (fail 0, warn 1)

### 3.2 prores_lt_check.py：223 项断言（带 --bin 时含成品镜像回读），0 fail

* **预映像**：5 个钩点在 v3 底座上仍是 stock 指令；行对象 6 个槽仍是 `0xEC / 0x40564F24 / 0x6B9`；
  桩页 `0x40B38000..0x40B392FF` 在底座里**全零**（干净 cave）；模板 fourcc 仍是 `apch`。
* **不越界**：每条 patch 要么在桩页区间内，要么是 5 个钩点/行对象/state 槽之一；
  桩页终点 `0x40B39300 < 0x40B40000`，且在抬升后的冷启动拷贝上界 `0x40C00000` 之内。
* **不抢字节**：本 feature 内部零重叠；与其他 feature 的唯一重叠是被替代的 prores_* 家族，
  以及 pixelshift_* / h265_* 这些**互斥的子页类** feature（只在 state 909 槽上冲突，不会同包）。
* **钩子语义**：capstone 回读，5 个钩点都成了预期 `bl`/`cbz`，BL 位移在 ±128MB 内。
* **S_FOURCC**：`bl memcpy 0x40CE5BE0` 仍在、fourcc 写 `[x19,#4]`、name-len 写 `[x19,#0x32]`、
  名字只写到 `[x19,#0x43]+8 = +0x4B`，**绝不写 +0x52/+0x54**（模板 depth 0x0018 / colortable 0xffff 不会被打穿——
  这是 grade_f 的 S_FOURCC 的已知缺陷：它从 +0x33 拷 32 字节，压掉了 +0x52 的 depth）。
* **S_RATE**：`ldr w2,[x2,w0,uxtw#2]` 索引 NUMTAB（基址 `0x40B385C0`）、`mul`、`mov w3,#220`、`udiv`、
  存 `[x20,#0x10]`；NUMTAB=(220,147,102,45)，grade 0 恒等。
* **S_PARSE**：前缀 0x6170、掩码 `0xffffff00`、4 个后缀 0x68/0x6E/0x73/0x6F、返回 1/0。
* **S_LABEL**：只在 label id == 0x736 时改文本，grade 1/2/3 → 0xCAC/0xC86/0xC87，grade 0 保持。
* **S_MENU0..3**：写 grade 字节、`key 0x06000F06 / value 4`、调用序列
  `[0x403E74AC, 0x403CE8D4, 0x403EB0DC, 0x403E3400]`、末尾尾跳 `0x403CFA70`（与 stock OK 尾一致）。
* **子页证据链**：page record 魔数 0x80001008、+0x08/+0x10/+0x18 分别指向 layout/rows/ptrs、
  +0x20/+0x28 与 grade_f 模板一致；layout +0x44 标题串 3242；4 条行记录
  label=0xCAB/0xCAC/0xC86/0xC87、item=`0x30B6/0x2FF2/0x30B7/0x30B8`、style=0x101000、f7=0x20002；
  4 个 ptrs 指向 4 个 option item；**每个 option item 的 15 条记录 id 序列与 stock option 模板完全一致**，
  且 0x298/0x29D/0x2C0 三条都指向本行对应的 S_MENU，0x291 的可用性判定保持 stock `0x403B20C8`。
* **f6 唯一且能命中**：4 个 item 互不重复，且全在 stock 10 条 item→value 表里（值 4/4/3/2）。
* **码率单调**：stock class0 9 行 ×102/220、×45/220 都严格递减（HQ > LT > Proxy）。

---

## 4. 未证与风险（动态验证清单，供 lead 排队）

1. **子页能否打开并渲染**：grade_f 在模拟器里能打开并画出 4 行（同样 state 909 + 同 layout 模板），
   但它是从「追加的第 11 行」进入的，真机进不去。本 feature 改从 **stock row 3** 进入，
   这一段（`0x4304F5D0` 的 0x298/0x29D → 909）**没有动态证据**，是最主要的未知。
   若失败，备选：改挂 N-RAW 行（row 0，`0x4304EFD0`）或 H.265 行，改动同构（只换对象地址）。
2. **0x403B20C0 是否适合当 OK 目标**：grade_f 把 0x29D 的 p1 换成它并声称能开子页（模拟器），
   本 feature 照抄；若真机上按 OK 无反应，可尝试保留 0x29D 原指向（`0x40564F24`）只改 0x298 的 f=909。
3. **MOV 内 fourcc 是否真的变 apcs/apco**：模板 fourcc 在镜像里没改（运行期写），需导出片段后看 stsd。
   同时确认 depth 仍是 0x0018、name `Apple ProRes 422 Proxy`（22 字符）完整。
4. **码率是否真喂 rate control**：与 prores422lt_from_hq.json 同样的未知（改的是封装层 bps 字段）。
5. **编码器硬件仍跑 HQ 内核**（Z9 无 grade 输入）：预期产物是「标称 LT/Proxy、码率按比例下降、
   画面细节等同 HQ」。Z8 的先例也是这个近似。若必须真 LT，需要在 li 模块里另找档位入口（本报告未找到）。
6. **8.3K / Open Gate 档位问题与本 feature 无关**（用户报的 N-RAW 尺寸数变少是 opengate 包的事）。

回退：本 feature 只有 32 处写入，菜单侧（7 条）与编码侧（5 钩）可分开打包；
去掉 state 槽写入即恢复原厂行行为；去掉 4 个编码钩即恢复 stock fourcc/码率。

---

## 5. 与其他 feature 的关系

* **必须同包**：`port/v3strings/features/v3_strings_append.json`（字符串 3206/3207/3242/3243/3244 +
  拷贝上界 0x40C00000）。
* **互斥（不能同包）**：`port/features/video_file_type_13f_lockdown.json`、
  `port/features/prores_grade_f.json`、`port/features/prores_grade_A..e/g2.json`、
  `port/settings_bridge/features/prores_grade_g2.json`、`port/features/prores_bridge_f.json`、
  `port/features/prores422lt_from_hq.json`，以及所有自建子页类 feature（`pixelshift_*`、`h265_ram*`、`h265_sb`）——
  它们都占 state 909 的 +0x50 槽。
* cave 占用：本 feature 用 `0x40B38000..0x40B39300`，位于扫描出的空档
  `0x40B30718..0x40B40000` 内，与已占用的 `0x40B40000`（prores_grade_*/bridge）不重叠。

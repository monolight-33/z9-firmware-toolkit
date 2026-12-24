# Log 三选项真正成像（log_tone）

底座：`port/base/v3.bin`（md5 32f1695be023f73db897ec85e1a7e874，101,846,611 B，带预拍摄 RAW）
产物：`port/logtone/features/log_tone.json`（28 patch，纯 ASCII）、`port/logtone/log_tone_check.py`
构建器：`port/logtone/mk_logtone.py`（从 v3 现读站点原字，不硬编码回放词）
状态：静态全绿（28/28 + gate PASS + 出包字节复核）；**动态验证未做**（qemu 由 lead 排队）。

---

## 1. 为什么"选了没变化"

四条独立原因，任何一条都足以让画面不变：

1. **旧实现根本没有成像钩子。**
   `port/logz9/log_colour_z9_ram_nohook.json` 只做三件事：视频菜单末行 "Log settings"、三选项子页、选中后写设置字节。
   它没有替换任何色彩表，所以选中只是"记账"，成像链照旧走 stock 的 SDR/N-Log 行。
2. **写的是不存在的设置 id。**
   旧 `mk_ram.py` 写 `0x07000F65`。全 81 MB eg payload 里 `movz wN,#0xF65` 只有 4 处
   （0x4056F9AC / 0x4056FA04 / 0x4082F684 / 0x4082F6C8），每处下一条都是 `movk wN,#0x600,lsl#16`，
   即 **0x06000F65**；`0x07000F65` 在整颗固件里没有任何使用者。
   真正的 Tone mode 是 **0x06000F32**（3 态，SDR/N-Log/HLG，8 处使用者，radio 处理器在 0x4056F970/980/990）。
   而 0x06000F65 只是"当前就是 N-Log"的派生 2 态标志（0x4056F9FC 用 resource 词 0x30CF 同步）。
   ⇒ 旧版从没改过 Tone mode，tone 字节一直是 0（SDR）。
3. **钩子站点按 5.31（乃至 Z8）语义写。**
   v3 的五个候选站点指令与 5.31 完全不同（`add` 而非 `movk`、madd 前移一条、`ldrb` 而非 `ldrsh`）。
   按旧语义回放 = 把一条正确指令改写成另一条语义不同的指令，现场直接被破坏。
4. **跳回地址少 4 字节。**
   `port/logz9/mk2.py:85` 的 `bl` 用块首当 PC，而 BL 实际位于块首 +4（块首是 `mov x0, sp`），
   目标偏 +4 B 落到指令中间、绕过栈帧保存 → sp 漂移 → 野跳。这就是"带 5 钩子版本冷启动崩"的根因；
   去钩子后自然不崩，但也就没有成像。

## 2. 完整链条：Tone mode → 色彩矩阵表 → NCDT 元数据

### 2.1 设置 → work 结构（tone 字节的来源）

| 位置 | 指令 | 作用 |
|---|---|---|
| 0x4111C434 | `ldr w16, [x9, #0xbc]` | 取设置结构 +0xBC |
| **0x4111C454** | **`strb w16, [x8, #0x31]`** | **写进 work 结构 T[+0x31] = tone** |
| 0x4112312C | `ldrb w9, [x8, #0x31]` | 取 tone（x8 = 同一个 T） |
| 0x41123130 | `cbz w9, 0x41123190` | tone==0 → SDR 分支 |

设置结构 +0xBC 由 Tone mode 设置 0x06000F32 驱动（0x4082EB44/EB94/EC5C/ECF8 经 3 项表 0x434AEF78 映射，
字节缓存到 DDR 0xA04A840E4；三处使用都不在 0x4111xxxx 成像区）。
0x411232EC 也直接读 T[+0x31]，得到 `min(tone,2)` 选表索引。

### 2.2 四个消费点（本期接的四个钩子）

| 站点 | stock 指令 | 语义 | 表（stock） | 表长/步长 |
|---|---|---|---|---|
| 0x41123148 | `0x9123C914 add x20,x8,#0x8f2` | x8 = RGB LUT 基址；x9 = 3*tone | 0x44015850 | 6×458，按 3*tone 取 3 行 |
| 0x41123314 | `0x8B090100 add x0,x8,x9` | x0 = dst，x1 = 源表（0x4112330C madd，基 0x44016AC2，len 0x1ca） | 0x44016AC2 | 3×458，idx = min(tone,2) |
| 0x4111EC4C | `0x9B0C39A0 madd x0,x13,x12,x14` | x0/x17 = 3×3 矩阵行；w12=0x12；x13=行 | 0x4401528A | 4×18（单位阵×1024） |
| 0x4111F8EC | `0x9B0B250B madd x11,x8,x11,x9` | 行指针；x9=0x44019EE8；w11=0x12 | 0x44019EE8 | ≥8×18 |

RGB 站点下游（tone==1 时）：x21=表+0、x20=表+0x1CA、x23=表+0x394，三段 458 B 分别 memcpy 到
[x19+0x50] 的 +0xBE6/+0xF7A/+0x130E 等偏移 ⇒ **一个 1374 B 表 = 三条 458 B 曲线**，与 Z8 data.json 的 LG_RGB1/RGB2 尺寸完全一致。

还有两处按 tone 选表但**本期没接**（无对应数据、也不影响主通路）：
0x41123380（基 0x440173EE，stride 0x1CA）与 0x4112413C（基 0x44024294 / 0x4402435A，stride 0x42）。

### 2.3 NCDT 元数据（录制容器里写什么）

Z8 用 15 个额外钩子处理元数据，与"画面像素"无关：

* `lg_tag26_tail`：tone tag（S-Log3/Log3G10 → w8=1）
* `lg_keycount_hook` / `lg_keyclass`：Log3G10 只写 manufacturer+model
* `lg_cc_copy_hook`：把 `com.nikon.bt2020.n-log` 换成 `com.sony.s-log3-cine`（20 B，LG_CC_SLOG3）
* `lg_pc_write` / `lg_pc_parse_tail`：picture control 名字写 S-Log3/Log3G10
* 其余（pb_label/pb_info/icon/lv_clear/bank/key*/va_*）是播放信息与 view assist

v3 上这些消费点的站点**尚未定位**（Z8 的偏移平移不可用，见 `port/WHY_Z8_CAN.md` 的方法论）。
本期不改元数据 ⇒ 后果：**画面与即时取景已按 S-Log3/Log3G10 曲线走，但录下的文件在 NCDT 里仍标 n-log**
（ProRes/HEVC 的 tone 标签与 cc_string 不变）。要彻底一致需要第二轮专门做 NCDT 链条。

## 3. 五个钩子（log_tone.json 实际内容）

统一约定：**先按原字回放站点指令（字节级等价），再尾跳 site+4**；门控只看本功能 RAM 状态字节
**0xA0FFFD300**（1=N-Log 透传，2=S-Log3，3=Log3G10；0 与任何垃圾值全部透传）。

| hook | site | stock word | 回放位置 | 保存 | 表替换 | 尾跳 |
|---|---|---|---|---|---|---|
| tone_force | 0x4111C454 | 3900C510 | 最后 | x9,x10 | —（把 w16 强制为 1） | 0x4111C458 |
| rgb | 0x41123148 | 9123C914 | 最先 | x10,x11 | x8 = RGB1/RGB2（本地门 `cmp x9,#3` = tone 必须是 N-Log） | 0x4112314C |
| nlg | 0x41123314 | 8B090100 | 最先 | x10,x11 | x1 = NLG1/NLG2（另有 T[+0x31]==1 本地门） | 0x41123318 |
| m2 | 0x4111F8EC | 9B0B250B | 最后 | x12,x13,nzcv | x9 = M2_n − x8*0x12（`msub`） | 0x4111F8F0 |
| m1 | 0x4111EC4C | 9B0C39A0 | 最后 | x15,x16,nzcv | x14 = M1_n − x13*0x12（`msub`） | 0x4111EC50 |

出包后的站点字：17DF2887 / 17DF0D56 / 17DF0CFB / 17DF1B9D / 17DF1EDD。
代码 cave @0x408E6600（536 B：text_w + 5 钩子；tone_force@6670 / rgb@66A0 / nlg@6700 / m2@6760 / m1@67C0），
数据 blob @0x408E5000（5396 B），set_common @0x408E2000。

**tone_force 是本期最关键的一步**：它把"tone 字节"钉在 1（N-Log 行），
于是所有"按 tone 选行/选表"的 stock 代码都走到我们放了 Log 数据的那一行，
包括我们没动的 0x41123380 / 0x4112413C。没有它，只换表会让 SDR/HLG 行读到 Log 数据，颜色会错。

**m1/m2 的 msub 是关键细节**：stock 的 x14/x9 是"表基址"，下游用 `madd xN, row, 0x12, x14` 取行。
给 `表 − row*0x12` 才能让 row=2（N-Log）时正好落在我们 18 B 的矩阵上，且 x0 与 x17（同一行）同时命中。

### 为什么 cpxs（Z8 的 lg_cpxs_hook）没有移植

Z8 在 0x4111A198 处 `str x9,[x19,#0xb0]` 存表指针，v3 的 CPXS 表基是**立即数**
（0x44157BC0 / 0x44158160 / 0x44157A60，stride 0x58），全 payload 0x41110000-0x41130000 内
[x19+0xB0] 只有 strh/strb，**没有对应的指针站点**；且 Z8 的 CPXS blob 是 2×384 B，与 v3 的 0x58 行形状不符。
硬移植 = 拿错长度的表去填，故改用 tone_force 达到同样的"钉住 N-Log 通路"效果。

## 4. 菜单联动

* 前 11 条 patch 沿用 `port/logz9/log_colour_z9.json`：视频菜单末行 "Log settings" + 三选项子页
  （子页 layout 0x408E0C00、三 option item、3 行 labels 1849/3229/3230、page record 0x44D2C6E0/0x44D1CA60）。
* 三个 option 桩 0x408E1500/1540/1580：`mov w8,#k` + `b set_common`（k=1/2/3）。
* set_common @0x408E2000：`strb w8,[0xA0FFFD300]` → `mov w1,#1` →
  `w0=0x06000F32` → `bl 0x403E74AC`（stock setter(id,value)）→ `mov w0,#0` → `ret`。
  **ret0 才关页**（ret1 不关，见 `port/LOG_COLOUR_S3_DECISION.md` 的四判据）。
  ⇒ 选 S-Log3（或 Log3G10）时，Tone mode 同时被推成 N-Log(1)，菜单显示与成像链一致；
  值栏 4 处文本块（0x40564A58/ACC/B48/BC4 → `mov x0,sp; bl text_w; nop×3`）显示 N-Log/S-Log3/Log3G10。

## 5. 数据 blob

来自 Z8 `data.json`（sha256 a809cba37b4cc3f3…，5396 B），布局：
RGB1 +0x000(1374) / RGB2 +0x600(1374) / NLG1 +0xC00(458) / NLG2 +0xE00(458) /
M2_1 +0x1000(18) / M2_2 +0x1020(18) / M1_1 +0x1040(18) / M1_2 +0x1060(18) /
CPXS1 +0x1100(384) / CPXS2 +0x1300(384) / CC_SLOG3 +0x1500（`com.sony.s-log3-cine`）。
注意 `M2_1 == M2_2`、`CPXS1 == CPXS2`（逐字节相同），M1_1/M1_2 不同；
blob 与 v3 stock 表**没有相似到可以靠比对判行的程度**（rgb1 只有 5/1374 字节相同），所以行号来自 Z8 语义而非相似度。

## 6. 拷贝上界（必须自带，不能靠 gate）

v3 的冷启动拷贝上界在 0x41189CA0/0x41189CA4（mode-1 分支，函数 0x41189C04）：
`mov x8,#0xF900`(D29F2008) + `movk x8,#0x408C,lsl#16`(F2A81188) ⇒ 0x408CF900；
源固定 0x40200000，长度 `sub w22,x8,x21` → 之后 bl 0x4118B65C / bl 0x40CAB1A4 拷进目标。
本功能 cave 在 0x408E5000-0x408E68xx（> 0x408CF900），故 log_tone.json **自带两词**
`eg 0x1029CA0: D29F2008 -> D2800008`、`eg 0x1029CA4: F2A81188 -> F2A81808`（上界抬到 0x40C00000）。

`port/build_all.py:47` 的 COPYBOUND 校验站点是 0x1029CA8/0x1029CAC，v3 那两处是
D2800015 / F2C00008 ⇒ gate 打印 `copy bound: SKIP, expected D2849908/F2A81188 found D2800015/F2C00008`，
**自动抬上界在 v3 上不生效**；本 JSON 的两词与 `v3_strings_append.json` 字节完全相同，重叠写同字节不冲突。

## 7. 静态验证

`python3 port/logtone/log_tone_check.py` → **ALL CHECKS PASSED**（capstone 逐指令核对）：

* 文件：纯 ASCII、28 patch、4 字节对齐、payload 内、无重叠、不写 2nd buffer 的全零区（build_all 规则）
* 上界：两词到位，按 imm 解出 0x408CF900 → 0x40C00000
* 5 站点：每条都是一条 B 到 16 对齐的 cave 地址
* 5 钩子：尾跳 == site+4；**回放词 == 未打过补丁的 stock 字**（rgb/nlg 在首、tone_force/m2/m1 在末）；
  被 tail 读取的寄存器全部 stp/ldp 保存（m2/m1 另存 nzcv）；m2/m1 有 msub；
  cave 内只出现预期的绝对地址（RAM 字节、两张表、setter、cave 自身、站点）
* set_common：strb w8 → 0xA0FFFD300、set(0x06000F32, 1)、mov w0,#0、ret
* 3 个 option 桩 w8=1/2/3 → set_common
* 4 个值栏站点：mov x0,sp / bl text_w / nop×3
* text_w 指令级仿真：状态 0/1 → "N-Log"、2 → "S-Log3"、3 → "Log3G10"

出包：

```
python3 port/gate.py --base port/base/v3.bin --out port/logtone/out/log_tone_v3.bin \
        port/logtone/features/log_tone.json
```

结果 RESULT: PASS（fail 0, warn 0），28 entries / 6918 bytes changed，
容器 sha256 a6122b40b017aec9…（md5 65fdf5dcfdc2e9998660658f6c6f8c5b），eg payload sha256 3607ce62…f466ef8；出包字节复核：
`0x41189CA0 = 080080d20818a8f2`，五个站点字 17DF2887/17DF0D56/17DF0CFB/17DF1B9D/17DF1EDD，
钩子体内 `d29a600a f2a1ffea f2c0014a` = 0xA0FFFD300（不是 0，旧版靠 0 地址读会 data abort）。

## 8. 仍未验证 / 风险（需要动态跑）

1. **执行次序**：tone_force（0x4111C454，在 0x4111C434 一带的设置→work 拷贝里）必须在 rgb/nlg/m1/m2 读 tone 之前跑。
   静态看是同一次设置刷新内的先后（0x41122DA0 / 0x4111E3E0 分别由 0x4111CB84 / 0x4111C1FC / 0x4111C784 调用），但没有动态证据。
2. **m1/m2 行号 = 2**：依赖 tone_force 把 T[+0x31] 钉成 1 ⇒ ctx+0xBC 派生行 = 2（Z8 的注释同结论）。
   若某条路径行号 != 2，m1 会读到 M1_n±0x12 的邻域（blob 里 M2/M1 相邻，不会立刻崩，但颜色会错）。
3. **RAM 字节 0xA0FFFD300**：需确认不被其它功能/固件清零；若被清，菜单显示 S-Log3 但画面回 SDR（可用号段需要 lead 定）。
4. **NCDT 未接**：录下的 ProRes/HEVC 元数据仍标 n-log（见 2.3）。
5. **菜单四判据**（行可见 / OK 开页 / 上下移动 / OK 关页不冻且可重开）需真机复测；
   本功能同时改了 Tone mode，注意与 stock Tone mode 菜单的显示联动是否自洽。
6. 旧 `port/logz9/*` 的 26 patch 版本已被 supersedes 列表取代，不要与 log_tone 同时进包（cave 区间重叠）。

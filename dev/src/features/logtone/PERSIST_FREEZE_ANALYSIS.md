# Z9 5.32 移植固件 Log 持久化导致 Video file type 冻结的静态分析

- 日期：2026-12-16
- 范围：仅静态反汇编、字节级对比、ABI 审查；未修改共享代码，未启动 qemu。
- 交付：本文件；临时反汇编与对比脚本位于 `D:\z9proj\tmp\lp_research\`（WSL `/mnt/d/z9proj/tmp/lp_research/`）。
- 反汇编对象：`port/af_models/` 下各版本对应的 raw eg payload `*.eg.bin`（81,823,629 B），stock 为 `/root/v3.eg.bin`（与 `port/base/v3.bin` 解密结果一致）。以下地址均为 eg 内的 VA（base 0x40160000），指令字为 objdump 打印值（内存中为小端）。

## 0. 结论摘要

**高置信根因：`log_tone_persist` 生成的文本函数 `text_w`（VA 0x408E6600）没有把 RAM 单元地址注入进机器码，入口把 `x9` 置 0 后立即执行 `ldr w10,[x9]`，必然对地址 0 发起一次空指针读。该函数正位于 Video file type（VFT）子页四条值栏的渲染路径中；真机一旦走到任一被替换的 N-Log 分支，就在 0x408E660C 触发数据异常，异常不可恢复时看门狗断电重启。FINAL27_AF 的同一位置读取有效 RAM 字节 0xA0FFFD300，所以同样站点在 FINAL27_AF 上正常。**

- FINAL29/30/31/32/33 的 0x408E6600 起始指令完全相同（`D2800009 F2A00009 F2C00009` = mov x9,#0; movk x9,#0,lsl16; movk x9,#0,lsl32）。
- 真正的漏洞只在持久化生成器：`port/logtone/mk_logtone_persist.py:301` 直接 `txt = TEXT_W`，从未把 `TEXT_W` 中的 `ld64('x9', 0)` 占位替换为 `0xA03F31B18`；非持久化生成器 `port/logtone/mk_logtone.py:259` 有这步替换。
- 该错误与 ProRes 改造组无关：FINAL30→FINAL32 删掉的只是 ProRes 代码；三版 VFT 与 log cave 字节相同。
- 修复首选：回退到已验证的 `log_tone`（非持久化，RAM 字节 0xA0FFFD300），同时恢复 stock 的三个 Tone mode 处理器。次选：若短期保留持久化，至少给 `TEXT_W` 注入 `0xA03F31B18`；但长期不建议继续占用 0x06000F0D 高位或改写 stock Tone 处理器。

## 1. 直接证据：`text_w` 是空指针读

### 1.1 各版本 0x408E6600 的机器码

对比脚本：`/mnt/d/z9proj/tmp/lp_research/cmp_versions.py`（结果见同目录 `cmp_versions.txt`）。

| 版本（raw eg） | 0x408E6600 起前 4 条指令（指令字） | 实际行为 |
|---|---|---|
| stock `/root/v3.eg.bin` | `00000000 00000000 00000000 00000000`（cave 空洞） | 未改；值栏走 stock 内联分支 |
| FINAL27_AF `Z_9_0532_af_qdata.eg.bin` | `D29A6009 F2A1FFE9 F2C00149 3940012A` | `x9=0xA0FFFD300`；`ldrb w10,[x9]` 读有效 DDR 字节 |
| FINAL29 `Z_9_0532_final29.eg.bin` | `D2800009 F2A00009 F2C00009 B940012A` | `x9=0`；`ldr w10,[x9]` 读地址 0 |
| FINAL30 / FINAL31 / FINAL32 / FINAL33 | 同 FINAL29（0x408E6600..6614 逐字相同） | 同上 |

FINAL27_AF 的完整开头（objdump 0x408E6600..0x408E661C）：

```
408e6600: d29a6009  mov  x9, #0xd300
408e6604: f2a1ffe9  movk x9, #0xfff, lsl #16
408e6608: f2c00149  movk x9, #0xa, lsl #32      // x9 = 0xA0FFFD300
408e660c: 3940012a  ldrb w10, [x9]               // 读 Log 状态字节，合法
408e6610: 7100095f  cmp  w10, #2                 // 2 -> S-Log3
408e6614: 54000120  b.eq 0x408e6638
408e6618: 71000d5f  cmp  w10, #3                 // 3 -> Log3G10；否则 N-Log
```

FINAL32/FINAL33 的完整开头（objdump 0x408E6600..0x408E6624）：

```
408e6600: d2800009  mov  x9, #0x0
408e6604: f2a00009  movk x9, #0x0, lsl #16
408e6608: f2c00009  movk x9, #0x0, lsl #32      // x9 = 0x0000000000000000
408e660c: b940012a  ldr  w10, [x9]               // <-- 读 [0]，同步 data abort
408e6610: 53047d4a  lsr  w10, w10, #4
408e6614: 1200054a  and  w10, w10, #0x3
408e6618: 7100095f  cmp  w10, #0x2
408e661c: 54000120  b.eq 0x408e6640
408e6620: 71000d5f  cmp  w10, #0x3
408e6624: 540001a0  b.eq 0x408e6658
```

0x408E6628 起是三条返回路径：state 非 2/3 写 `"N-Log\0"`（`5285A9C9 72ADE989 B9000009 52800CEA B900040A D65F03C0`）；2 写 `"S-Log3\0"`（0x408E6640）；3 写 `"Log3G10\0"`（0x408E6658）。因此后面的字符串逻辑本身没有问题，**故障点就在 0x408E6600..660C 的地址构造**。

### 1.2 生成器源码证据

`D:\z9proj\nikon-fw\port\logtone\mk_logtone_persist.py`：

- L61-64 `ld64(reg, addr)`：addr 为 0 时生成 `movz reg,#0; movk reg,#0,lsl16; movk reg,#0,lsl32`。
- L85-89 `TEXT_W`：入口用 `ld64('x9', 0)` 占位，随后 `ldr w10,[x9]`。
- L300-303：`txt = TEXT_W`；`srcs = txt + ...`；直接送汇编 `code, sy = asm(srcs, 'c0')`。
- L305-311 只替换五个成像钩子的回跳和 `tu_get/tu_set1/tu_set2` 三个调用目标，没有任何地方改写 `TEXT_W` 的 `x9`。
- L315-316 把结果原样写入 `log_tone_persist.json` 的 "cave: text_w + 5 imaging hooks + 3 tone stubs" patch。

对照 `D:\z9proj\nikon-fw\port\logtone\mk_logtone.py`：

- L242：`sc_src = SET_COMMON.replace(ld64('x9', 0), ld64('x9', ram))`
- L259：`txt = TEXT_W.replace(ld64('x9', 0), ld64('x9', ram))`（默认 ram=0xA0FFFD300）
- FINAL27_AF 构建结果正是有效的 `x9=0xA0FFFD300`。

持久化版其余位置（SET_COMMON、tone_common、5 个成像钩子）都通过 `STATE_RD`/`ld64` 正确构造了 `0xA03F31B18`，**只有 `TEXT_W` 漏了注入**。这不是 RAM 地址本身无效：qemu 报告中 0xA03F31B18 是可读写的真实设置值单元（`DELIVERY_2026-12-16.md`、`h265_fix/REPORT.md` 均用探针读过）；问题纯粹是机器码里被编成了 0。

## 2. 四个文本站点确实在 VFT 页渲染路径中

### 2.1 函数 0x405649F8 的身份

先前报告 `D:\z9proj\nikon-fw\port\log_val_z9\REPORT.md`（§2.2/§3）已做值栏取证：整个 eg 里 ASCII "SDR" 只出现一次，即 0x405649F8 内联常量 `w22=0x00524453`（0x40564A14/40564A20）；"N-Log/HLG" 也只由它的四个分支产生；函数把四个子 widget 的值文案写入全局文本表并绑定槽位。

静态复核 FINAL32 的 0x405649F8（`/mnt/d/z9proj/tmp/lp_research/f32_vft_fn.asm`）：

- 0x405649F8 `D10643FF sub sp,sp,#0x190`；保存 x28/x22、x21/x20、x19/x30（0x40564A40 前后栈帧 0x190）；0x40564C50 `D65F03C0 ret`。
- 0x40564A24 起依次 `bl 0x40503DE8` 取 widget，style/刷新调用 `0x403F14D8/0x403ECC44`，值文案经 `0x403EDB20(buf, slot, 0x46)` 落地，再 `0x403F13EC(child, 3, slot)` 绑定。

| 槽 | 子 widget ID | stock 文案来源分支 | 读的 stock 设置 | 分支条件 | FINAL27/FINAL32 替换后入口 |
|---|---|---|---|---|---|
| 0 | 0x307F | 0x40564A58 | getter(0x04000F58)，调用 0x40564A44 | w0==2 | 0x40564A58: `910003E0` add x0,sp,#0；0x40564A5C: `940E06E9` bl 0x408E6600 |
| 1 | 0x3080 | 0x40564ACC | getter(0x04000F59)，0x40564AB8 | w0==2 | 0x40564ACC: `910003E0`；0x40564AD0: `940E06CC` bl 0x408E6600 |
| 2 | 0x30B6 | 0x40564B48 | getter(0x06000F49)，0x40564B34 | w0==2 | 0x40564B48: `910003E0`；0x40564B4C: `940E06AD` bl 0x408E6600 |
| 3 | 0x30B7 | 0x40564BC4 | getter(0x06000F4A)，0x40564BA8 | w0==2（N-Log）或 w0==1（HLG） | 0x40564BC4: `910003E0`；0x40564BC8: `940E068E` bl 0x408E6600；HLG 分支 0x40564BEC/0x40564C14 仍为 stock 内存比较与常量，未改 |

每个站点的 BL 被四个 NOP（`D503201F`）补齐到 20 B。FINAL32 在 0x40564A50 `B90003F6 str w22,[sp]`（w22="SDR"）写 fallback；条件不满足时根本不调用 0x408E6600。

### 2.2 正确还原调用路径

```
VFT 子页刷新（参数 x0/x19 = Video file type 页容器）
  -> 0x405649F8 值栏渲染函数
       -> 0x40503DE8 取 widget 0x307F/0x3080/0x30B6/0x30B7
       -> getter 0x403E74A8（0x04000F58 / 0x04000F59 / 0x06000F49 / 0x06000F4A）
       -> 条件命中 w0==2（第 4 个槽另含 ==1 HLG）
            -> 0x40564A5C/0x40564AD0/0x40564B4C/0x40564BC8  bl 0x408E6600 (text_w)
                 -> FINAL32/33: 0x408E6600..6608 x9=0; 0x408E660C ldr w10,[x9]  ==> data abort
       -> 返回后 0x403EDB20 落文本表、0x403F13EC 绑定槽位（正常时）
```

FINAL27_AF 与 FINAL32 在 0x40564220..0x40565000 内**只有 4 字节不同**：0x405642B8:0x405642BC。FINAL27_AF 那里还是旧的 S_LABEL `BL`，FINAL32/33 已按 FINAL30 的修复恢复成 stock `B9400501 ldr w1,[x8,#4]`（0x405642B4 `AA1903E0 mov x0,x25`、0x405642BC `97FA34E8 bl 0x403F165C` 的寄存器不变量已恢复）。这说明**四个文本站点在稳定的 FINAL27_AF 上本来就存在且真机不冻**；把同一批站点从"可用实现"变成"冻结实现"的差异是 cave 内 0x408E6600 的代码，而不是站点本身。

## 3. 寄存器 / 调用约定审查

### 3.1 text_w（若地址正确则 ABI 是干净的，现状是未返回先异常）

- 调用点先 `add x0,sp,#0`，x0 指向 0x405649F8 自己用 `sub sp,sp,#0x190` 分配的栈缓冲；后续 `0x403EDB20` 传 w2=0x46（70 B），text_w 三个分支最多写到 [x0+0..7] 共 8 B（N-Log/S-Log3/Log3G10 各含 NUL），不越界。
- text_w 不改 sp、不压栈，只用调用者保存的 x9/x10，并 `ret`；x19/x20/x21/x22/x28 等 callee-saved 均未动。x0 内容写入正确，x30 由 BL/ret 维护。故一旦 x9 指向合法可读单元，这段代码不会破坏寄存器或栈。
- 现状在 0x408E660C 读 [0]。真机内核/固件通常不映射 VA 0（或只读保护），同步异常进入固件异常向量；VFT 渲染上下文未完成，恢复路径不存在或再次异常，最终看门狗复位 → 与用户看到"进入 VFT 即卡死、随后断电重启"吻合。
- 注意：这里的空读不是"可能读到垃圾导致偶发显示错"，而是每次执行到该指令必然访问地址 0，属于确定性 fault。

### 3.2 Tone mode 处理器（0x4056F970/980/990）

FINAL32 反汇编（`f32_tone.asm`）对 stock（`st_tone.asm`）：

| 地址 | stock | FINAL29..FINAL33 |
|---|---|---|
| 0x4056F970 | `5281E640` mov w0,#0xf32; `72A0C000` movk w0,#0x600,lsl16; `2A1F03E1` mov w1,wzr; `17F9DECC` b 0x403E74AC | `140DDBBC` b 0x408E6860 (tone_sdr) |
| 0x4056F980 | 同上，w1=1（`320003E1`），尾调 setter | `140DDBBB` b 0x408E686C (tone_nlog) |
| 0x4056F990 | 同上，w1=2（`321F03E1`），尾调 setter | `140DDBBA` b 0x408E6878 (tone_hlg) |

Cave 0x408E6860 起（`f32_tone_cave.asm`）：tone_sdr 设 w19=0,w20=0；tone_nlog 设 w19=1,w20=1；tone_hlg 设 w19=0,w20=2；三者 `b 0x408E6884`。tone_common：
```
408e6884: a9bf7bfd  stp x29,x30,[sp,#-16]!
408e6888: 910003fd  mov x29,sp
408e688c: a9bf53f3  stp x19,x20,[sp,#-16]!
408e6890: ... mov w0,#0x6000F0D (0x408E6890/94)
408e6898: 97EC0304  bl 0x403E74A8   // getter(GK)
408e689c: 12000800  and w0,w0,#7      // 保留 ProRes grade 低3位
408e68a0: 2A131001  orr w1,w0,w19,lsl#4 // 填 Log state bits4-5
408e68ac: 97EC0300  bl 0x403E74AC   // setter(GK, packed)
408e68b0: 2A1403E1  mov w1,w20
408e68bc: 97EC02FC  bl 0x403E74AC   // setter(0x06000F32, 0/1/2)
408e68c0-c8: ldp x19,x20 / ldp x29,x30 / ret
```
栈 32 B 对齐、x29/x30/x19/x20 均保存恢复；没有未保存的 callee-saved 破坏。入口先写 w19/w20（callee-saved）再进 common，调用者若依赖则 common 会恢复原值，也合规。与 stock 的唯一 ABI 语义差异是 stock 尾调 setter 把 setter 的返回值直接返回，而 persist 的 common 固定 `ret` 时 w0=0（或 set_common 0x408E2040 mov w0,#0）。**这是可审查的返回值契约变化，但静态上没有证据表明 VFT 页面打开依赖该返回值**；且它不在 VFT 值栏路径上。

SET_COMMON（`f32_setcommon.asm`，0x408E2000）：保存 x29/x30/x19/x20，w19=w8（菜单选项状态 1/2/3），getter(0x06000F0D) → and #7 → orr w1,w0,w19,lsl#4 → setter(0x06000F0D) → setter(0x06000F32,#1) → mov w0,#0 → 恢复返回。三个菜单选项 stub 0x408E1500 `52800028 mov w8,#1; 140002BF b 0x408E2000`，0x408E1540 设 w8=2、0x408E1580 设 w8=3。栈平衡，未见重入：getter/setter 0x403E74A8/AC 是普通设置访问尾跳 0x410DB64C/0x410DB954，不回调 Tone 处理器。

### 3.3 五个成像钩子不在 VFT 值栏路径

FINAL32 在五个站点的分支与 cave 落点（均由 0x408E6600 后的 cave 反汇编核对）：

| 站点 | 原 stock 指令字 | FINAL32 指令字 | 跳到 cave | 回放到 stock 尾部 |
|---|---|---|---|---|
| tone_force 0x4111C454 | `3900C510` strb w16,[x8,#49] | `17DF288B` | 0x408E6680 | 0x4111C458 |
| rgb 0x41123148 | `9123C914` add x20,x8,#0x8f2 | `17DF0D5E` | 0x408E66C0 | 0x4112314C |
| nlg 0x41123314 | `8B090100` add x0,x8,x9 | `17DF0D03` | 0x408E6720 | 0x41123318 |
| m2 0x4111F8EC | `9B0B250B` madd x11,x8,x11,x9 | `17DF1BA9` | 0x408E6790 | 0x4111F8F0 |
| m1 0x4111EC4C | `9B0C39A0` madd x0,x13,x12,x14 | `17DF1EED` | 0x408E6800 | 0x4111EC50 |

这些是成像/色彩曲线重放钩子：tone_force、m1、m2 按 state 选择 Log3G10/S-Log3 的曲线表地址（数据表在 0x408E5000.. 区），rgb/nlg 做类似替换。cave 内它们均以成对 `stp ... [sp,#-N]!` / `ldp ...,[sp],#N` 保存恢复（tone_force/rgb/nlg -16；m2 -32 且 mrs/msr nzcv；m1 -16 且 mrs/msr nzcv；tone_force 有意改 w16 后回放原 strb），hook 是 4 字节分支，尾 b 目标等于 site+4。静态审查未见栈失衡或 ABI 问题，且 VFT 渲染函数 0x405649F8 的调用图只涉及 UI/widget/getter/memcpy/setter 类 API，不调用 0x4111xxxx 成像钩子。**因此没有证据把它们列为 VFT 卡死根因。**

注意 0x40564F80（VFT submit 内 0x40564F24 函数）在 FINAL27_AF、FINAL29..FINAL33 中都已是 `14182C20 b 0x40B70000`，不是持久化新增。FINAL27_AF 真机在此代码下正常。

## 4. 根因概率排序

### P1（≈95%，高置信，代码级确定缺陷）：`text_w` 空指针读

证据链完整：
1. 生成器 `mk_logtone_persist.py:85-113,301` 把 x9 编成 0；
2. FINAL29/30/31/32/33 的 raw eg 在 0x408E6600 实测 `D2800009 F2A00009 F2C00009 B940012A`；
3. 四个站点 0x40564A5C/AD0/B4C/BC8 均 BL 到 0x408E6600，且此函数就是 VFT 四值栏的渲染函数 0x405649F8 的一部分；
4. FINAL27_AF 同样站点、同样 BL 目标，但 0x408E6600 为 `D29A6009 F2A1FFE9 F2C00149 3940012A` 读有效 0xA0FFFD300，且真机长期稳定。
=> 这是唯一能同时解释"真机 VFT 卡死→复位"、"FINAL27_AF 可用"、"ProRes 组增删不影响（F32/33 仍坏）"的确定性缺陷。

触发条件：只在 stock getter 值使分支命中时调用。静态条件为 getter(0x04000F58)==2、getter(0x04000F59)==2、getter(0x06000F49)==2、getter(0x06000F4A)∈{2,1} 之一。stock 下这些值 2 对应 N-Log、1 对应 HLG；因此当相机处于/残留有 Log/HLG 相关设置时走 text_w。持久化版菜单桩每次选 Log 档都会 `setter(0x06000F32, 1)`（N-Log），而非 Log 状态则可能是 SDR，所以"刚用过 Log（尤其重启后仍保留状态）再进 VFT"很容易满足。至于 0x06000F0D 的 bits4-5 本体：分支前并不读它；它只在本应正常执行的 text_w 内部被读取做三态显示，因此高位残留不是空指针异常的直接原因，但持久化让相机长期停留在会走该分支的状态，提高了暴露概率。

### P2（低，待真机动态证实）：触发状态/高 bits 与 stock 消费者的兼容性

- 持久化把 0x06000F0D 当侧信道，0x20/0x23 等值超出 stock 原本的低位取值域。静态能确认低 3 位保留逻辑正确、qemu 探针可读，但**未穷举所有 stock 消费者是否先 `and #7` 再使用**。若有生产者/消费者直接比较完整 w0 或把高位当 grade，可能造成另一条路径异常。不过 F30 与 F32 在这条代码上相同，且没有看到它进入 VFT 打开路径的直接证据，故只列次要风险，不作为本次主因。
- 三个 Tone 处理器的返回 w0 由 setter 返回值变为固定 0；栈/保存寄存器合规。属接口语义差异，需要调用者契约才能定性，当前不认为它是 VFT 冻结的直接原因。

### P3（很低，基本排除）：5 个成像钩子或 ProRes 代码

钩子不在 VFT UI 调用图；F32 已无旧 ProRes 子页/标签钩子、S_LABEL/S_ENTRY 已删除，仍复现同样卡死；F32 与 F33 的 VFT/log cave 字节完全相同。它们可以是别的录制/显示问题来源，但不能解释本次共同冻结。

## 5. 为什么 FINAL30 曾表现"文件类型不卡"、FINAL32/33 却卡？

**从代码不能把 FINAL30 与 FINAL32/33 的 VFT 行为解释成确定性差异，必须承认这一点。**

字节对比（cmp_versions）：
- FINAL30 vs FINAL32：0x40564220..0x40565000（含全部 VFT 标签与 submit 相关站点）diff=0；0x408E1400..0x408E7400（含 text_w/tone stubs/5 钩子）diff=0；0x40B70000..0x40B76400 diff=0。FINAL30→FINAL32 删除的只是 0x40B38xxx 等 ProRes LT/Proxy 旧组代码。
- FINAL32 vs FINAL33：同样这两个区间 diff=0；差异只在 0x40B70000..（ProRes core/VFT 行表）和 0x402F2174 等 ProRes 速率钩子。
- FINAL30/32/33 的 0x408E6600 都是 `D2800009...B940012A`，同样坏。

所以在"都走到 0x408E6600"的前提下，三版应同样在 0x408E660C 崩。FINAL30 那次真机不卡，最合理的解释是条件/状态差异而不是代码更安全：
1. **分支未命中**：FINAL30 测试时相机的 stock getter 未返回 2/1（Tone mode 为 SDR 或相关设置未置位），四个站点直接写 SDR 常量，从未调用坏 text_w；之后在测试 FINAL32/33 前，相机被留在 Log/HLG 或对应残留状态，getter 命中，空读才暴露。持久化正是让这种状态跨重启保留，因此后期版本更容易一进 VFT 就踩雷。
2. **观察范围不同**："文件类型不卡"可能只指外层视频菜单/列表能开，而真正渲染四条带值栏的子页或从某格式返回后刷新时仍冻；FINAL30 的"录制规格卡"当时被归到旧 ProRes S_MENU 子页，后来移除 ProRes 却仍现 VFT 卡，说明还有这枚独立的持久化地雷。FINAL29 也带同款坏 text_w，当时把冻结全归给 S_LABEL 并不完整。
3. 旧 ProRes 组（F30 独有）是否偶然改变了某些相机设置/执行时序，从而让 getter 不返回 2？没有调用图证据支持这种因果，只能作为待测假设。要区分需真机在按进入 VFT 前读出上述 getter 值，或 qemu 中显式设 Tone=N-Log/HLG 后复现，不能仅凭跨次真机报告断言 F30 的 VFT 代码优于 F32。

同样，qemu 早先 f32-prores/f33c-prores-lt 运行报告 ok 只说明其默认状态下可能没走到调用（或模拟环境未把空读表现为真机级复位），不等于该指令安全；这些 run 也没有 PC trace/异常记录可证明 text_w 被执行。

## 6. 修复建议

### A（首选、已真机验证风险最低）：Log 回到非持久化 `log_tone`

- 构建列表移除 `log_tone_persist`，恢复 FINAL27_AF 使用的 `log_tone`（`port/logtone/features/log_tone.json` / `mk_logtone.py` 生成物）：
  - 状态字节仅在 RAM `0xA0FFFD300`，1=N-Log、2=S-Log3、3=Log3G10；
  - 文本函数 0x408E6600 正确构 `x9=0xA0FFFD300` 后 ldrb；
  - stock Tone 处理器 0x4056F970/980/990 保持原厂，不改 0x06000F0D 任何位；
  - 5 个成像钩子读 RAM 字节；实现与 FINAL27_AF raw eg 一致。
- 先以 FINAL27_AF 的 log 代码为黄金对照做字节校验：0x408E6600 应为 `D29A6009 F2A1FFE9 F2C00149 3940012A`；三个 tone 入口应为 stock `5281E640`；0x06000F0D 无 persist 写入。此项同时也是最快救砖/回退路径（真机刷回 FINAL27_AF 或仅带回退 log 的新构建）。

### B（若必须保留持久化：先做最小止血，再考虑是否重设计）

1. 修生成器：在 `mk_logtone_persist.py:301` 之前注入真实地址：
   ```python
   txt = TEXT_W.replace(ld64('x9', 0), ld64('x9', 0xA03F31B18))
   ```
   然后才 `srcs = txt + ... asm`。预期 0x408E6600 起指令字为
   `D2836309 F2A07E69 F2C00149 B940012A`（movz x9,#0x1b18; movk x9,#0x3f3,lsl16; movk x9,#0xa,lsl32; ldr w10,[x9]），对应 x9=0xA03F31B18；后接 `53047D4A 1200054A ...`。
2. 在生成器/gate 加硬断言：反汇编或检查生成 blob 入口，禁止 `D2800009 F2A00009 F2C00009` 三连出现在任何可执行入口；断言 text_w 首条为 movz 非零且第 4 条目标是有效 ldr/ldrb。FINAL29..33 都因缺此类检查流入真机。
3. 修复后至少验证三个内部状态在 VFT 值栏显示符合预期（N-Log/S-Log3/Log3G10）。但即使修好空读，此设计仍有架构风险：
   - 不碰 stock 0x06000F0D 高位更稳妥。该设置同时是 ProRes grade 的实际设置单元，0x20/0x23 超出 stock 正常低值域，长期可能被未知 stock 消费者误读；若未来还要持久化，优先使用独立、stock 不消费且掉电保存的专用设置/备份区，并先证明无消费者冲突。不要把 Log 状态塞回 grade 同一个字。
   - 尽量不重写 stock Tone mode 处理器 0x4056F970/980/990。它们是 stock UI/成像共用状态机；若必须保留 pack 方案，至少保持原处理器语义/返回值或原样尾调，不要把返回 setter 结果改成 0 而不核对调用者。若独立存储，则 processor 完全不动最安全。
   - 四个 VFT 文本站点可以保留"读 Log 状态显示"的意图，但必须调用合法地址、ABI 干净；若不想维护整套 cave，恢复 stock 文本分支并退回非持久化即可。0x405649F8 的值栏 fallback 不可被替换成未初始化指针的函数。
4. 只修地址而不回退时，旧高 bits 残留（0x20/0x23）仍在：新构建首次启动应通过 stock Tone/SDR 或新菜单重新写规范值，测试前清理旧 0x06000F0D 高位（让低3位保留或按需重选 ProRes），否则无法区分"空读已修"与"高位消费者问题"。

### C（不要做）

- 不要再通过 S_LABEL/S_ENTRY 或旧 ProRes S_MENU 去"绕过"本次 VFT 冻结；它们最多是其它问题，且 F32 已没有它们仍坏。
- 不要把 text_w 的 x9 改成硬编码只读常量池或写回 payload 区：那是只读镜像，之前已记录会 data abort（见 port/OG_LOG_TEST_2026-12-08.md）。用已证可读写的 DDR/设置单元。

## 7. 若要做动态验证（仅建议，未执行，避免抢 qemu 全局锁）

以下命令由主代理在持有全局锁时运行；本代理未启动任何模拟器。

### 7.1 最快的静态回归检查（任意机器，无 qemu）

```bash
aarch64-linux-gnu-objdump -D -b binary -m aarch64 --adjust-vma=0x40160000 \
  --start-address=0x408E6600 --stop-address=0x408E6618 \
  /mnt/d/z9proj/nikon-fw/port/af_models/Z_9_0532_final32.eg.bin
# 期望（坏版本）可见 mov x9,#0 / movk 0 / movk 0 / ldr w10,[x9]
# 修复后对照 AF：
aarch64-linux-gnu-objdump -D -b binary -m aarch64 --adjust-vma=0x40160000 \
  --start-address=0x408E6600 --stop-address=0x408E6618 \
  /mnt/d/z9proj/nikon-fw/port/af_models/Z_9_0532_af_qdata.eg.bin
```
（本报告结论即由此类命令得出。）

### 7.2 qmenu 复现触发顺序（需要先选 Log 再进 VFT）

`QMENU.md` 规定 `qmenu` 自己加全局锁并接受 raw payload 作 `--image`。建议用与 report sha 匹配的 FINAL32/33 payload 目录，动作序列从已验证 recipe 拷贝 `--actions`，在其中**先进入 Log settings 选 N-Log（或 S-Log3）并返回，再进入 Video file type**；另外跑一遍未选 Log、Tone=SDR 的对照：

```bash
cd /mnt/d/z9proj/nikon-fw
python3 qmenu/qmenu.py run \
  --image /root/qmenu/images/<final32或final33的payload目录>/image/payload.eg.bin \
  --actions <从recipe取得的：先选N-Log/Log后进入Video file type的按键序列> \
  --ocr --checks <断言视频菜单/Video file type或异常复位的checks.json>
```
预期判据不是仅"帧不同"，而是：SDR 对照路径不调用或跳过 0x40564A58 的 BL；选 N-Log/HLG 后若真机级异常反映到 run 的复位/丢帧/串口，则锁定；qemu 若仍 ok，不等于真机安全，需看下一节断点。

### 7.3 指令级断点（最直接证明 PC/x9）

若 qemu 驱动可挂 GDB stub（`-s`/自定端口，或在 `guest.py`/驱动里加 `-gdb tcp::<port>`；以主代理实际 runner 为准），对 FINAL32 payload：

```gdb
# gdb-multiarch -q <payload.eg.bin>；先按你们 runner 的加载方式映射到 base 0x40160000
target remote :<port>
hbreak *0x408E660c
hbreak *0x40564a5c
continue
# 进入 VFT（并确保已选 N-Log/HLG）后预期先停在 0x40564A5C，再停 0x408E660C；此时：
info registers pc x9 x0 w10
x/4i $pc
# 坏 FINAL32/33 预期 x9 == 0x0；AF/F27 或已修持久化版本预期 x9 == 0xA0FFFD300 或 0xA03F31B18。
# 若 hbreak 0x408E6600/660C 从未命中：该次运行没走条件分支，只是未触发，不是安全证明。
```
也可在 0x40564A48/ABC/B38/BAC 处断在 `cmp w0,#2` 后查看 w0（getter 实际返回值）。若底层可直接追加 QEMU 参数，建议加 `-d int,guest_errors -D /mnt/d/z9proj/tmp/lp_research/qemu_f32_int.log`，预期日志出现 PC=0x408E660C、FAR≈0 的数据异常。

### 7.4 修复候选的对照

- 非持久化候选：跑 qemu/真机 VFT 三态值栏应显示 N-Log/S-Log3/Log3G10 或至少不再在 0x408E660C 异常；FINAL27_AF 对照 0x408E6600 = `D29A6009...`。
- 仅注入地址的持久化候选：0x408E6600 = `D2836309 F2A07E69 F2C00149 B940012A`；断点处 x9=0xA03F31B18；选 N-Log 后 VFT 值栏应出正常文本；再做重启后高 bits 保留/清理与 ProRes 录制回归。

## 8. 留下的不确定项

1. 未读取真机运行时的 getter 返回值和异常寄存器；"进入 VFT 时四站点条件必定命中"由真机复现现象反推，具体是哪几个 getter 返回 2/1、是否四个槽都触发，需 7.3 动态确认。
2. FINAL30 与 FINAL32/33 同码却不同真机观感，无法仅凭静态代码消除，最可能是测试时相机 Tone/grade 残留状态不同（或对"文件类型不卡"观察范围不同）；需对照实验或串口/PC trace。
3. 0x06000F0D 高位对所有 stock 消费者的兼容性未穷举；返回 0 的 Tone stub 对调用者的影响未逐个审查。它们不影响 P1 空读的确定性，但在考虑保留持久化方案时应作为独立风险验证。
4. 本分析未运行 qemu、未写共享固件/生成器/feature JSON；如主代理已在后续构建中处理，以本报告证据核对其最终字节即可。

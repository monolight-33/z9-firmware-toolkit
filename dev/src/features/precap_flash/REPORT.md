# Z9 v3 预拍摄（pre-release capture）按快门闪屏 —— 静态根因报告

作者: agent-59（子代理）  日期: 2026-12-09  对象: port/base/v3.bin 的 eg payload（/root/fw/v3.eg.bin，81823629 B，VA = 0x40160000 + file offset）

## 0. 结论（TL;DR）

**根因（静态可证到 settings-changed 通知这一层）：**

v3 把 5.32 的设置表提交钩子 0x408C3488 重定向到了新函数 **0x408CF600**（指令 b 0x408CF600，bytes 5e 30 00 14）。
这个 wrapper 在 C15/C30（预拍摄）门控成立时，先把调用者传入的未翻转记录表原样提交到设置数据库（0x408CF628 bl 0x41018828），
再用 0x41018524 从设置数据库读回 4 条记录（DS 0x06000604 / 0x06000605 / 0x06000606 / 0x04006F10），
把前三条的 value 由 1 改成 0（RAW -> RAW+JPEG）、第四条由 0 改成 1，然后第二次调用 0x41018828 写回设置数据库（0x408CF754）。

0x41018828 只在记录内容比较不同而进入写回路径、且记录 +0x20 非零时才置位 changed 标志（0x41018924-0x41018960 比较，0x41018990/0x410189A4 置位），
并在 0x410189D8-0x410189E0 处 ldr w8,[sp,#0xc]; tbz; bl 0x41016920，
由 0x41016920 把事件位 0x20（settings changed）投递给设置 GUI 的事件对象 0xA03DB4A4C（b 0x40D2FCDC）。

stock 5.32 的同一钩子（0x408C3488 处 cbz x0,0x408C34C0，函数体 0x408C3494..0x408C3550）只改调用者传入的临时记录表，最后 tail-call 0x41018828 一次；
v3 的先写未翻转值、再写翻转值使得每一次拍摄计划提交都产生一次可观测的值变化（中间态与最终态不同），
于是每次按快门都会向 GUI 投递 settings-changed 事件，GUI/显示链路刷新（并很可能触发画质处理链路重配），表现为 LCD 与 EVF 同时闪一下。

**一句话根因：** 预拍摄 wrapper 0x408CF600 在快门路径上对设置数据库做 读-翻转-写回（0x41018524 + 两次 0x41018828），
把 DS 0x06000604（图像质量文件类型）从 1 改成 0 并触发 settings-changed 通知（0x41016920 -> 0xA03DB4A4C/bit 0x20），
而 stock 只在临时记录表里翻转、不产生每次按快门都变化的效果。

**未证的最后一跳：** 事件位 0x20 之后到屏幕真的闪的这一段（GUI 重绘 vs LV 管线重启）静态无法闭合，见第 5 节与第 6 节的动态验证清单。

## 1. 方法与工具

- 反汇编: capstone 5.0.7（WSL Ubuntu-24.04 的 python3），脚本在 port/precap_flash/：_wrap.py、_apply3.py、_notify2.py、_callers2.py、_callers3.py、_ptr.py、_bytes.py、_disp.py、_diff_v3.py、_scan1.py 等。
- 文本/字符串扫描（_strings.py）在 0x408A0000-0x408D4000 无有意义的 format string —— payload 是纯编译代码，字符串反查路线不通。
- 全部地址为 VA，eg 文件偏移 = VA - 0x40160000（下文同时给出）。

## 2. 证据链

### E1. v3 把设置提交钩子重定向到新 wrapper（v3 与 5.32 的差异点）

- VA 0x408C3488（eg 0x763488）: bytes 5e 30 00 14 = word 0x1400305E = b 0x408CF600
  （5.32 原值 bytes c0 01 00 b4 = 0xB40001C0 = cbz x0, 0x408C34C0）
- 0x408C3488 在 stock 里有 5 个调用点：
  - 0x40ECA248（在 0x40EC9BC8 内；0x40EC9BC8 被 0x40EC9B40 以 phase 0/1/2 调 3 次，0x40EC9B40 在 0x40ECxxxx release 模块里）
  - 0x40EC7DFC（单指令 thunk b 0x408C3488）
  - 0x40F29A80（在 0x40F2999C 内，互斥量 0xA03D77E00）
  - 0x41018818（在 0x41018808 内：str x0,[sp,#8]; add x0,sp,#8; mov w1,#1; bl 0x408C3488; and w0,w0,#1; ret，GUI 单条设置提交）
  - 0x410ECD7C（未细查）

### E2. wrapper 0x408CF600 的精确行为（v3 新增，444 B）

| VA | 指令 | 含义 |
|---|---|---|
| 0x408CF600 | sub sp,sp,#0x180 + 保存 x19-x30 | 入口 |
| 0x408CF620/24 | mov w25,w1 / mov x26,x0 | 保存调用者 (recs,count) |
| 0x408CF628 | bl 0x41018828 | 第一次提交：调用者未翻转的原表 |
| 0x408CF630-640 | cbz w0/x26/w25; cmp w25,#0x200; b.hi | 失败/空表/超长直接返回 |
| 0x408CF648-0x408CF688 | 读 0xA03F493C4==1；[0xA03F5206C+0x1A8]==0；[0xA03F5206C]==3 或 6 | 与 5.32 钩子完全一致的 C15/C30 门控，成立则 w23=1 |
| 0x408CF6A0-0x408CF744 | 循环 4 项（表 0x408CF780，stride 0x10） | 每项 {u64 rec_ptr, u32 id, u32 pad} |
| 0x408CF6C8 | cmp w21,#3（w21 是循环下标 0..3） | 第 4 项走 0->1 分支 |
| 0x408CF6D0/D4 | cmp w28,#1; csel w28,wzr,w28,eq | id 0x06000604/5/6：value 1 -> 0 |
| 0x408CF6DC/E0/E4 | cmp w28,#0; mov w8,#1; csel w28,w8,w28,eq | id 0x04006F10：value 0 -> 1 |
| 0x408CF6E8/EC | add x8,x20,#0x18; str x8,[x20,#0x10] | 组装 0x20 字节记录块 |
| 0x408CF6F8 | bl 0x41018524 | 从设置数据库按 id 读记录到块 |
| 0x408CF700-0x408CF71C | 校验块 id/count | 防御性检查 |
| 0x408CF71C-0x408CF730 | ldr w8,[x20,#4]; cmp w8,w28; b.eq 跳过；str w28,[x20,#4]; str x20,[x24,w22,uxtw #3]; w22++ | 只在值不同时列入待写 |
| 0x408CF748 | cbz w22, 0x408CF75C | 无可写项则返回 |
| 0x408CF754 | bl 0x41018828 | 第二次提交：翻转后的值写回设置数据库 |

表 0x408CF780（eg 0x76F780，4 x 16 字节）：
- 0x408CF780: ptr 0x0000000A03D75178, id 0x06000604（图像质量文件类型）
- 0x408CF790: ptr 0x0000000A03D75130, id 0x06000605
- 0x408CF7A0: ptr 0x0000000A03D751D0, id 0x06000606
- 0x408CF7B0: ptr 0x0000000A03D75148, id 0x04006F10

### E3. stock 5.32 的同一钩子只改临时表

函数体 0x408C3494..0x408C3550（在 v3 里已是死代码，但可读）：

- 0x408C3494 mov x8,#0x93c4; movk x8,#0x3f4,lsl16; movk x8,#0xa,lsl32 = 0xA03F493C4
- 0x408C34AC 读 0xA03F5206C；0x408C34B8 ldr w9,[x8,#0x1a8]；随后判 mode 3/6
- 循环：rec = [x0 + k*8]（调用者传入的 8 字节指针数组），id=[rec]，add w15,w14,w9（w9=0xF9FFF9FC）：id+0xF9FFF9FC<3 即 0x06000604/5/6，value [rec+4]==1 时 str wzr,[rec+4]（1->0）；id==0x04006F10 且 value==0 时存 1
- 0x408C34C0 mov w2,#0x8828; movk w2,#0x4101,lsl16; br x2 = tail-call 0x41018828 一次

即 stock 语义 = 改调用者的临时记录 -> 提交一次；没有数据库读回、没有第二次提交。

### E4. 0x41018828 的 changed 标志与通知

- 0x41018840 sub sp,sp,#0x410；0x41018860 bl 0x40D306C4（互斥量 0xA03F16BC0 加锁）
- 0x4101886C str wzr,[sp,#0xc]（changed=0）
- 逐条：按 id 在表 0xA02950198（count 0xA02AB217C，stride 0x28）找记录（0x410188C8-0x410188E8）
- 0x410188F8-0x41018918 复制并比较记录内容（0x4127F880 memcpy、0x4127E678、0x4127F740 比较）
- 0x41018924-0x41018960 比较新/旧 value 与 value 数组（b.ne 进写回 0x4101896c）；0x41018990-A4 在写回后 [rec+0x20]!=0 时 mov w9,#1; sturb w9,[x24,#-8]; str w8,[sp,#0xc]（changed=1）
- 0x410189D8-E0：ldr w8,[sp,#0xc]; tbz w8,#0,#0x410189f8; bl 0x41016920
- 0x41016920：mov x0,#0x4a4c; movk #0x3db,lsl16; movk #0xa,lsl32 = 0xA03DB4A4C，mov w1,#0x20，b 0x40D2FCDC（事件对象投递 bit 0x20）

=> 只要 0x41018828 检测到某条记录值改变，就会向设置 GUI 事件对象发 settings changed。

### E5. 调用链：release 模块的设置提交

- 0x40EC9B40 调 0x40EC9BC8 三次（phase 0/1/2，sp+0x10 = 0/1/2），见 _callers2.py 输出
- 0x40EC9BC8 构建记录表（0x40F2BB60(x0=sp+0x48, x1=0xA03D727B8, x2=0xA03D72600)），在 0x40ECA248 bl 0x408C3488（x0=记录指针数组，w1=条数）
- 0x40EC9B40 没有静态 b/bl 调用者（_callers3.py / _ptr.py 均未找到），只能经函数指针/间接路径进入 —— 它是否在按快门时被调用，属于未证项（第 5 节 U1）

### E6. Z8 官方工具包源码对照（nfp/NikonFirmwarePatch-main/z8precapture/firmware.c）

- L66: #define G_QTYPE 0xa03d482c8ul /* DS 0x06000604 Image quality file type: 0 RAW + JPEG, 1 RAW, 3 JPEG (group 6 RAM 0xa03d482b4 + 0x14) */
- L502-514: precapture_cap_update(recs,n) 的官方写法 —— if(recs && n<=0x200 && LOAD32(G_PHOTO)==1 && LOAD32(G_218C)==0 && follows_menu(LOAD32(G_RELMODE))) { for(k) { r=LOAD64(recs+8*k); id=LOAD32(r); if((id==0x06000604||0x06000605||0x06000606) && LOAD32(r+4)==1) STORE32(r+4,0); else if(id==0x0400650a && LOAD32(r+4)==0) STORE32(r+4,1); } } return CAP_UPDATE(recs,n);
  即官方设计就是 改调用者的临时记录后调用原函数，与 Z9 5.32 的钩子体一致。
- L627-637: HN11 注释说明 release 模块有 settings cache，计划项从该 cache 构建（0x40f97724 / 0x40f97b60 / 0x40f974e4）；L623-626 定义 ID_QTYPE/ID_QGRADE/ID_QSTAR/ID_RAWREC。

### E7. 负结果（排除项）

- 对 payload 调用的 29 个 stock 目标 + 一层被调函数做 0x10000000-0x20000000 绝对常量扫描（_mmio.py）：没有任何 MMIO 常量。payload 不直接写显示/传感器寄存器，闪屏只能来自软件状态变化。
- payload 里唯一的 MMIO 形态常量 0x15902058（0x408C4EF4/EF8/EFC）是与 [x0+0x38] 比较的尺寸常量（FX 尺寸），不是写寄存器。
- 其它 v3 新增函数（0x408CF220/260/2A0/2E0/320/420）只做错误码守卫/重定向，不碰设置库；0x41189CA0 的 movz 立即数只在冷启动拷贝上界使用。

## 3. 根因判断（机制）

1. 预拍摄模式下每次提交拍摄计划设置（release 模块 0x40EC9B40 -> 0x40EC9BC8 -> 0x40ECA248）都会进 0x408C3488。
2. v3 把它换成 0x408CF600：先提交未翻转的调用者记录（0x408CF628）——这会把 DS 0x06000604 恢复成用户设定值（1=RAW）；再读库、翻转成 0（RAW+JPEG）、第二次提交（0x408CF754）。
3. 两次提交中至少一次（通常是恢复 1 那次）会改变库里的值，0x41018828 置 changed 并 bl 0x41016920，向 GUI 事件对象 0xA03DB4A4C 投递 bit 0x20。
4. GUI/显示链路收到 settings-changed：刷新状态栏/画质指示（HN8 钩子 0x408C3740 等读 0x06000604）与可能的画质处理链路重配；LCD 与 EVF 同源显示因此同时闪一下。
5. stock 5.32 只在临时表翻转一次提交：稳态下库值已与提交值一致，0x41018828 不再置 changed，GUI 不会每次按快门都被通知。

=> 与选择预拍摄并按下快门后闪一下的触发条件（C15/C30 门控 + 快门路径提交）一致。

## 4. 可行修法（按优先级）

### 修法 A（最小改动、最接近官方语义，推荐先做实验）
把第二次提交去掉，改成 stock/Z8 的 改调用者临时记录 语义：
- 0x408CF754（eg 0x76F754，bl 0x41018828，bytes 35 24 1d 94）改成 nop（bytes 1f 20 03 d5）。
- 在 0x408CF628 之前（或之后、第一次提交前）遍历调用者表（x26, w25），对 4 个 id 的 [rec+4] 做 1->0 / 0->1 翻转（照 0x408C3494..0x408C34C0 的 stock 循环写即可）。这才与 Z8 L502-514 的官方写法等价；第一次提交自然把翻转值写进库，且不再有先 1 后 0 的中间态。
- 风险：需要确认第一次提交是否被 release 模块用于构建计划项（若计划项读的是库，翻转值会生效；若读的是 release cache，则需要在 cache 上做翻转，见 U3）。

### 修法 B（最保守，恢复 5.32 行为）
- 0x408C3488（eg 0x763488）恢复 bytes c0 01 00 b4（cbz x0,0x408C34C0）；
- 同时把 0x408C3494/0x408C34AC/0x408C34E8 等被 v3 改过的 stock 函数体字节从 fw/Z_9_0532.bin 的同一 eg 偏移恢复（v3 只是把入口改成 b，函数体 diff 行数很少）；
- 0x408CF600 保持原样成为死代码即可。
- 风险：可能回退预拍摄的 RAW/JPEG 组合行为（这正是钩子要改的东西）。

### 修法 C（保留库写回但不发通知，工作量最大）
用一个不置 changed 标志、不 bl 0x41016920 的写库路径替换 0x41018828：直接在互斥量 0xA03F16BC0 保护下扫表 0xA02950198（stride 0x28）按 id 找到记录，写 [rec+4]/[rec+8]/[rec+0x10]，不碰 [rec+0x1c]/[rec+0x20]/[sp+0xc]。
- 缺点：新代码需要塞进 payload 空位并保证不触发 GUI 的未保存标志；风险高于 A/B。

### 修法 D（先验证用，不是修法）
0x408CF628（eg 0x76F628，bl 0x41018828）也 nop 掉，看闪屏是否消失，用来区分第一次提交（恢复用户值）还是第二次提交（翻转）是触发源。

## 5. 未证清单

- U1: 0x40EC9B40（release 设置提交顶层）在按快门时是否被调用（静态无调用者，可能是函数指针/间接跳转）。
- U2: 事件位 0x20 到达 GUI 后，是 GUI 重绘还是 LV 管线重启造成可见闪屏（0x4101C100/0x41018114 是设置任务初始化路径，未闭合到显示驱动）。
- U3: 调用者表（x26/w25）里的记录值在每次按快门时是否重新来自用户设定（1）还是来自 release cache（若来自 cache 且已被改写，则第二次提交不一定有变化）。
- U4: 社区 5.32 基线（无 v3 的 710 字节）在 C15/C30 下是否也闪（若也闪，根因在社区 payload 的钩子设计，v3 只是加重）。
- U5: DS 0x04006F10 的语义（Z8 对应 0x0400650A；Z9 的说明未知）。
- U6: 0x410ECD7C 这个调用点的作用。

## 6. 给 lead 的动态验证清单（qemu 侧）

eg 偏移 = VA - 0x40160000，patch 时按 eg payload 偏移写。

1. **断点/计数（不 patch）**：在 0x40ECA248、0x408CF628、0x408CF754、0x410189E0 四下断点或计数，按一次快门，确认：0x408CF628 命中（wrapper 进入第一次提交）；0x408CF754 命中（第二次提交发生；若没命中说明 w22==0，库值已翻转）；0x410189E0 命中（changed->通知）——这是闪屏必伴随通知的直接证据。
2. **观察库值**：快门前后读 0xA03D75178+4（0x06000604）、0xA03D75130+4（0x06000605）、0xA03D751D0+4（0x06000606）、0xA03D75148+4（0x04006F10）。预期：快门后 604 由 1 变 0、6F10 由 0 变 1。
3. **实验 1（最强判据）**：0x408CF754 改 NOP（eg 0x76F754，bytes 1f 20 03 d5）。若闪屏消失 => 根因就是第二次提交/通知。
4. **实验 2**：0x408CF628 改 NOP（eg 0x76F628）单独测，区分第一次/第二次提交谁是触发源。
5. **实验 3**：把 0x408CF788（eg 0x76F788，表项 0 的 id）由 0x06000604 改成 0x06000699（bytes 99 06 00 06），只去掉 QTYPE 翻转；若闪屏消失 => 图像质量文件类型变化是关键（很可能触发 LV/画质链路重配）。
6. **实验 4**：0x408C3488 恢复成 5.32 的 cbz x0,0x408C34C0（bytes c0 01 00 b4），即完全回到 5.32 行为，测 C15/C30 抓拍功能是否仍工作、闪屏是否消失。
7. **基线对照**：社区 5.32 原版（无 710 字节）在 C15/C30 下按快门是否闪（U4）。
8. **事件观察**：若 qemu 能挂事件对象 0xA03DB4A4C 的 bit 0x20 的等待者，观察 GUI 任务是否在快门瞬间被唤醒并重绘。

## 7. 附：脚本与数据

- port/precap_flash/_wrap.py: 反汇编 0x408CF600-0x408CF77C
- port/precap_flash/_apply3.py: 反汇编 0x41018828 提交函数 + 关键 VA->eg 偏移表
- port/precap_flash/_notify2.py: 0x41018828 尾部通知路径 + 所有 bl 0x41016920 位置
- port/precap_flash/_callers2.py: 0x40EC9BC8 的静态调用者（0x40EC9B40 三次 phase）
- port/precap_flash/_callers3.py / _ptr.py: 0x40EC9B40 的 b/bl 与指针表反查（均空，间接调用）
- port/precap_flash/_bytes.py: 关键指令原始字节 + 0x408CF780 表内容
- port/precap_flash/_disp.py: 0x41018114 / 0x4101C100 / 0x4101671C 反汇编
- port/precap_flash/_diff_v3.py 等: v3 vs 5.32 的差异定位（早期）

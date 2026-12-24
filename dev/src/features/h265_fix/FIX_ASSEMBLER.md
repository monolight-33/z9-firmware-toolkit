# h265_fix 桩重生成报告（真汇编器版）

范围：port/h265_fix 这条线。本文取代 port/h265_fix/REPORT.md 里关于"手写编码桩"的部分；
站点 hook、表结构、页面语义全部保持原设计，只把机器码换成 clang + ld 的产物，并顺带修掉两个
上一版就存在、与手写编码无关的语义缺陷（见 §1.1 / §1.2）。

本次只做**静态重建 + 自检 + 出包**。没有启动 qemu / qmenu / qfast（串行资源由 lead 统一验证）。

---

## 0. 交付物与结论

| 项 | 值 |
| --- | --- |
| 包 | port/out_gate/h265_fix2.bin，101,846,611 B |
| 容器 sha256 | `86fcd5d5182397ec054e37c8b9b7a4093afa5ad5279117a877bf182a23cc8723` |
| eg payload sha256 | `cf56e0cc1535ef1692a45075aadfe00477a837a25490325145da02394ddfa586` |
| header SHA-1（digest = sha1(body + sig)） | `2b3a7c7a5a324efd5aed65c7bc9e593fa9b8734c` |
| 抽出的 eg 副本 | port/h265_fix/out/h265_fix2.eg.bin，81,823,629 B（sha256 = cf56e0cc…） |
| feature | port/h265_fix/features/h265_fix.json，25,011 B，13 patches |
| feature sha256 | `d2e327b2d07d93a499c07a90a8bbdaa49e736b8b7f4d77edb7cedeb05711a866` |
| 底座 | port/base/v3.bin，101,846,611 B（唯一允许的底座；容器 sha256 与 v3 原包一致） |
| 自检 | check_h265_fix.py：**161 checks passed, 0 failed, RESULT: PASS** |
| 门禁 | gate.py：**[C] 出包 PASS / RESULT: PASS (fail 0, warn 1)** |
| 旧版包（对照） | port/h265_fix/out/h265_fix.v3.eg.bin，eg sha256 `3103032a32a0b85b49a863ef99980ff4b940d6ee0b0c20cb8d2b670e5355c61e` |

结论：可以交给 lead 跑 qemu 冷启动验证（判据见 §7）。

> §9（追加）给出两个**探针包**：在桩里把码率钩子实际用到的档位、以及提交桥实际写入的值
> 留在 DDR 的 0xA0FFFD310 / 0xA0FFFD314，lead 可在 guest 里直接读回。

---

## 1. 上一版为什么冷启动即死

### 1.1 真正死因：S_RATE 是尾进入，却没有保存 x30

站点 0x402F2174 在 stock 里的上下文（objdump 实测）：

```
0x402f216c  mov  x0, x1
0x402f2170  mov  x1, x8
0x402f2174  143e35c3  b  0x4127f880     <-- 尾跳（b），不是 bl
```

尾跳意味着：进入我们的桩时 x30 仍是**调用者的返回地址**（0x402F2078 附近的 lr），
memcpy 返回后必须回到那里。旧桩（见 §1.4 反汇编）的 prologue 只有

```
0x40b70100  a9be53f3  stp x19, x20, [sp, #-32]!
0x40b70104  a9015bf5  stp x21, x22, [sp, #0x10]
...
0x40b70164  a8c253f3  ldp x19, x20, [sp], #32
0x40b70168  141c3dc6  b  0x4127f880
```

—— 帧只有 0x20，**完全没有保存 x29/x30**。而它内部有两次 `bl` 到 getter 0x403E74A8，
第二次在 0x40b7012c，于是 x30 被写成 0x40b70130；随后 `b 0x4127f880` 就把这个桩内地址
当成"调用者 lr"交给了 memcpy。memcpy 干完活 `ret` 到 0x40b70130（桩中间：`sub w0,w0,#1`），
又从头算表地址、再次 `b 0x4127f880` —— 死循环，而且此时 x0 已被 memcpy 改掉。

码率选择器在启动路径上就会被调用，所以表现是**冷启动即挂**（selector=7、lines≈4870），
与 lead 的实测现象一致。

修复：帧 0x20 → 0x30，prologue 加 `stp x29, x30, [sp, #0x20]`，
epilogue 加 `ldp x29, x30, [sp, #0x20]`（见 §2.3 的 0x40b70108 / 0x40b70168）。

### 1.2 第二个缺陷：S_SUB 漏掉了被它替换掉的那条 ldr（功能级，会静默改坏格式）

站点 0x40564F80 在 stock 里是提交函数的关键一条（objdump 实测）：

```
0x40564f40  f9400288  ldr  x8, [x20]              ; x8 = 选中的行记录
0x40564f44  d2828fa1  movz x21, #0xc7d4
0x40564f48  f2a83f01  movk x21, #0x41ff, lsl #16 ; x21 = item->value 表 0x41ffc7d4
0x40564f54  ldr  x9, [x8, #0x50]
0x40564f5c  ldrh w10, [x8, #0x58]
0x40564f60  52800141  mov  w1, #0xa               ; count = 10
0x40564f64  ldrh w8, [x8, #0x32]
0x40564f78  mov  w10, #0x2c
0x40564f7c  madd x8, x8, x10, x9
0x40564f80  b9401902  ldr  w2, [x8, #0x18]        ; w2 = key（行记录 f6）
0x40564f84  97fa060e  bl   0x403e67bc            ; 有界线性查找
0x40564f88  cmn  w0, #1
0x40564f8c  b.eq 0x40564f9c
0x40564f90  add  x8, x21, w0, uxtw #3
0x40564f94  ldr  w21, [x8, #4]
0x40564f9c  321f03f5  orr  w21, wzr, #2           ; 未命中回退值 2
```

旧 S_SUB 用 `b S_SUB` 把 0x40564F80 换掉、再 `b 0x40564f84` 回到 +4，但它自己
**没有执行那条 ldr**（旧桩第一条就是 `mov w10, #0x30c4`）。于是查找拿到的是调用者
残留的 w2，几乎必然未命中，value 恒为 2（H.265 8-bit）。

旧自检没抓到，是因为 unicorn 的 C1 用 `run_sub(key)` 直接预置了 w2=key。新自检把 key 写进
行记录 ROW+0x18，并故意把 w2 预置成垃圾值 0xDEAD，加了一条 stale-w2 回归测试（§4 C1 最后一行）。

### 1.3 对 lead 诊断的更正：0x97E1DCE4 不是 imm26 越界

0x97E1DCE4 出现在旧桩 0x40b70118。imm26 = 0x3E1DCE4。
**imm26 是有符号 26 位**：bit25 = 1，符号扩展后 0x3E1DCE4 − 0x4000000 = −0x1E231C = −1,975,068，
×4 = −7,900,272，0x40b70118 − 7,900,272 = **0x403E74A8 = getter**。编码是对的。
把它当无符号数读成 0x3E1DCE4×4 = 260 MB，才会得出"越界"的结论。

evidence：objdump 对旧桩给的注解就是 `bl 0x403e74a8`，不是越界（§1.4）。
所以死机根因是 §1.1（x30）和 §1.2（漏 ldr），不是分支越界。

但这不改变处理方式：手写编码无论对错都不可审计，本次把**全部**分支/立即数交给汇编器，
imm26 由链接器按真实 VA 求解，并由 mk.audit() + check B1 双向复核。

### 1.4 上一版桩的反汇编（对照，来自 h265_fix.v3.eg.bin）

```
=== OLD S_SUB @ 0x40b70000 (23 words) ===
40b70000: 5286188a  mov  w10, #0x30c4     <-- 缺 ldr w2,[x8,#0x18]
40b70004: 4b0a004a  sub  w10, w2, w10
40b70008: 7100155f  cmp  w10, #0x5
40b7000c: 54000103  b.cc 0x40b7002c
40b70010: 5285fe6b  mov  w11, #0x2ff3
40b70014: 6b0b005f  cmp  w2, w11
40b70018: 540000e0  b.eq 0x40b70034
40b7001c: 528616eb  mov  w11, #0x30b7
40b70020: 6b0b005f  cmp  w2, w11
40b70024: 54000080  b.eq 0x40b70034
40b70028: 17e7d3d7  b    0x40564f84
40b7002c: 1100054a  add  w10, w10, #0x1
40b70030: 14000002  b    0x40b70038
40b70034: 5280002a  mov  w10, #0x1
40b70038: a9bf7bf6  stp  x22, x30, [sp, #-16]!
40b7003c: 29be0be1  stp  w1, w2, [sp, #-16]!
40b70040: 2a0a03e1  mov  w1, w10
40b70044: 5281e1c0  mov  w0, #0xf0e
40b70048: 72a0c000  movk w0, #0x600, lsl #16
40b7004c: 97e1dd18  bl   0x403e74ac
40b70050: 28c20be1  ldp  w1, w2, [sp], #16
40b70054: a8c17bf6  ldp  x22, x30, [sp], #16
40b70058: 17e7d3cb  b    0x40564f84

=== OLD S_RATE @ 0x40b70100 (27 words) ===
40b70100: a9be53f3  stp  x19, x20, [sp, #-32]!   <-- 帧 0x20，无 x29/x30
40b70104: a9015bf5  stp  x21, x22, [sp, #0x10]
40b70108: aa0003f3  mov  x19, x0
40b7010c: aa0903f4  mov  x20, x9
40b70110: 5281e0c0  mov  w0, #0xf06
40b70114: 72a0c000  movk w0, #0x600, lsl #16
40b70118: 97e1dce4  bl   0x403e74a8          <-- 编码正确，不是越界
40b7011c: 71000c1f  cmp  w0, #0x3
40b70120: 540000e1  b.ne 0x40b7013c
40b70124: 5281e1c0  mov  w0, #0xf0e
40b70128: 72a0c000  movk w0, #0x600, lsl #16
40b7012c: 97e1dcdf  bl   0x403e74a8          <-- 这里把 x30 写成 0x40b70130
40b70130: 51000400  sub  w0, w0, #0x1
40b70134: 7100141f  cmp  w0, #0x5
40b70138: 54000043  b.cc 0x40b70140
40b7013c: 52800000  mov  w0, #0x0
40b70140: d2840008  mov  x8, #0x2000
40b70144: f2a816e8  movk x8, #0x40b7, lsl #16
40b70148: 53155000  lsl  w0, w0, #11
40b7014c: 8b204108  add  x8, x8, w0, uxtw
40b70150: 52800489  mov  w9, #0x24
40b70154: 9b092281  madd x1, x20, x9, x8
40b70158: aa1303e0  mov  x0, x19
40b7015c: 52800482  mov  w2, #0x24
40b70160: a9415bf5  ldp  x21, x22, [sp, #0x10]
40b70164: a8c253f3  ldp  x19, x20, [sp], #32 <-- 没恢复 x30
40b70168: 141c3dc6  b    0x4127f880         <-- x30 = 0x40b70130 交给 memcpy
```

---

## 2. 新的桩（全部由 clang + ld 生成）

### 2.1 生成链

- **不复用 port/asmkit.py**：它的 assemble/abs 走 `subprocess wsl.exe`，只在 Windows 侧 python 里能用；
  本线脚本本身就在 WSL 里跑，再套一层 wsl 会失败。因此新增 port/h265_fix/asm64.py，
  接口与 asmkit 对齐并足够本线使用：
  - `assemble(src, org=None, defs=None, label=None, n_insn=None) -> (bytes, syms)`
  - `branch(site_va, target_va)`（单条 b，n_insn=1）
  - `disasm(code, va)`（objdump 文本，报告和排查用）
- 工具链：`clang 18.1.3 --target=aarch64-linux-gnu -c` → `aarch64-linux-gnu-ld -e 0 -Ttext=<org> --defsym K=V`
  → `aarch64-linux-gnu-objcopy -O binary -j .text`，符号表用 `aarch64-linux-gnu-nm` 读。
- **三道守卫**（缺一不可，见 §2.6 的坑）：
  1. 产物字节数必须等于 `n_insn*4`；
  2. `nm` 里不允许出现 `*veneer` 符号；
  3. 不允许未定义符号。
- mk_h265_fix.py 里另有两层校验：
  - `branch_targets(code, va)`：**独立**解 b/bl/b.cond 的 imm，不复用 capstone；
  - `audit(code, va, allowed)`：每个分支必须落在 [va, va+len) 内或白名单 VA 上，否则断言失败。

### 2.2 桩清单

| 桩 | 位置 | 大小 | 起跳站点（补丁） | 返回 / 尾跳 | 外部调用 |
| --- | --- | --- | --- | --- | --- |
| S_SUB | 0x40B70000 | 96 B = 24 words | 0x40564F80：`ldr w2,[x8,#0x18]` → `b S_SUB` | 0x40564F84（站点 +4，两条路径） | setter 0x403E74AC |
| S_RATE | 0x40B70100 | 116 B = 29 words | 0x402F2174：`b 0x4127F880` → `b S_RATE` | 尾跳 0x4127F880（memcpy） | getter 0x403E74A8 ×2 |

cave code blob = 0x100（间距）+ 116 = **372 B**，eg+0xA10000，VA 0x40B70000..0x40B70174。
其余数据区：0x40B71000 值表 17 条 / 0x40B71100 标签表 8 条 / 0x40B71200 行记录 17×44 B /
0x40B71500 指针 17×8 / 0x40B72000 五张码率表（0x800 步长）。

### 2.3 S_SUB @ 0x40B70000（objdump，从出包后的 eg 里抽出来的）

```
40b70000: b9401902  ldr  w2, [x8, #24]        ; 补回被替换的 key 读取
40b70004: 5286188a  mov  w10, #0x30c4         ; 首档 key
40b70008: 4b0a004a  sub  w10, w2, w10
40b7000c: 7100155f  cmp  w10, #0x5
40b70010: 54000103  b.cc 0x40b70030          ; 0x30c4..0x30c8 -> .Ltier
40b70014: 5285fe6b  mov  w11, #0x2ff3
40b70018: 6b0b005f  cmp  w2, w11
40b7001c: 540000e0  b.eq 0x40b70038          ; stock H.265 10-bit row -> tier 1
40b70020: 528616eb  mov  w11, #0x30b7
40b70024: 6b0b005f  cmp  w2, w11
40b70028: 54000080  b.eq 0x40b70038          ; stock H.265 10-bit MOV row -> tier 1
40b7002c: 17e7d3d6  b    0x40564f84          ; 其余 key：直通
40b70030: 1100054a  add  w10, w10, #0x1     ; tier = key-0x30c4+1 = 1..5
40b70034: 14000002  b    0x40b7003c
40b70038: 5280002a  mov  w10, #0x1           ; tier = 1
40b7003c: a9bf7bf6  stp  x22, x30, [sp, #-16]!
40b70040: 29be0be1  stp  w1, w2, [sp, #-16]! ; 保住 count / key
40b70044: 2a0a03e1  mov  w1, w10            ; 值 = tier
40b70048: 5281e1c0  mov  w0, #0xf0e
40b7004c: 72a0c000  movk w0, #0x600, lsl #16 ; setting 0x06000f0e
40b70050: 97e1dd17  bl   0x403e74ac         ; setter
40b70054: 28c20be1  ldp  w1, w2, [sp], #16
40b70058: a8c17bf6  ldp  x22, x30, [sp], #16
40b7005c: 17e7d3ca  b    0x40564f84         ; 回到 stock +4
```

跳转依据：

| 站点 | 指令 | 目标 | 依据 |
| --- | --- | --- | --- |
| 0x40b7002c | b | 0x40564f84 | S_SUB 是 0x40564F80 的替换者，必须回到下一条 stock 指令；两条退出口一致 |
| 0x40b70050 | bl | 0x403e74ac | settings setter（stock 0x40564FA8 调的就是它，arg0=0x06000F0E） |
| 0x40b7005c | b | 0x40564f84 | 同上 |
| 0x40b70010/1c/28/34 | b.cc / b.eq / b.eq / b | 桩内 .Ltier/.Lone/.Lwrite | 局部标签，汇编器求解 |

### 2.4 S_RATE @ 0x40B70100（objdump）

```
40b70100: a9bd53f3  stp  x19, x20, [sp, #-48]!
40b70104: a9015bf5  stp  x21, x22, [sp, #16]
40b70108: a9027bfd  stp  x29, x30, [sp, #32]  ; 尾进入：x30 是调用者 lr，必须存
40b7010c: aa0003f3  mov  x19, x0            ; dst
40b70110: aa0903f4  mov  x20, x9            ; 行号
40b70114: 5281e0c0  mov  w0, #0xf06
40b70118: 72a0c000  movk w0, #0x600, lsl #16
40b7011c: 97e1dce3  bl   0x403e74a8         ; getter(0x06000f06) = 当前格式
40b70120: 71000c1f  cmp  w0, #0x3
40b70124: 540000e1  b.ne 0x40b70140         ; 不是 H.265 10-bit -> tier 0
40b70128: 5281e1c0  mov  w0, #0xf0e
40b7012c: 72a0c000  movk w0, #0x600, lsl #16
40b70130: 97e1dcde  bl   0x403e74a8         ; getter(0x06000f0e) = 档位
40b70134: 51000400  sub  w0, w0, #0x1
40b70138: 7100141f  cmp  w0, #0x5
40b7013c: 54000043  b.cc 0x40b70144         ; 1..5 -> .Lgo
40b70140: 52800000  mov  w0, #0x0           ; 否则 tier 0 = stock 表
40b70144: d2840008  mov  x8, #0x2000
40b70148: f2a816e8  movk x8, #0x40b7, lsl #16 ; 0x40b72000
40b7014c: 53155000  lsl  w0, w0, #11        ; * 0x800
40b70150: 8b204108  add  x8, x8, w0, uxtw
40b70154: 52800489  mov  w9, #0x24          ; 36 B/行
40b70158: 9b092281  madd x1, x20, x9, x8
40b7015c: aa1303e0  mov  x0, x19
40b70160: 52800482  mov  w2, #0x24
40b70164: a9415bf5  ldp  x21, x22, [sp, #16]
40b70168: a9427bfd  ldp  x29, x30, [sp, #32] ; 恢复调用者帧指针与 lr
40b7016c: a8c353f3  ldp  x19, x20, [sp], #48
40b70170: 141c3dc4  b    0x4127f880         ; 尾跳 memcpy(dst, row, 0x24)
```

跳转依据：

| 站点 | 指令 | 目标 | 依据 |
| --- | --- | --- | --- |
| 0x40b7011c | bl | 0x403e74a8 | getter，arg0 = 0x06000F06（格式值），stock 同址函数即用它 |
| 0x40b70130 | bl | 0x403e74a8 | getter，arg0 = 0x06000F0E（档位） |
| 0x40b70124 | b.ne | 0x40b70140 | 桩内 .Lzero |
| 0x40b7013c | b.cc | 0x40b70144 | 桩内 .Lgo |
| 0x40b70170 | b | 0x4127f880 | 站点被替换的就是 `b 0x4127f880`，尾跳必须原样交还 x30 |

### 2.5 全部跳转的距离（都远在 ±128 MB 内）

| 位置 | 指令 | 目标 | 位移 | 是否在范围 |
| --- | --- | --- | --- | --- |
| 0x40b7002c | b | 0x40564f84 | −6,336,680 (−6.04 MiB) | OK |
| 0x40b70050 | bl | 0x403e74ac | −7,900,068 (−7.53 MiB) | OK |
| 0x40b7005c | b | 0x40564f84 | −6,336,728 (−6.04 MiB) | OK |
| 0x40b7011c | bl | 0x403e74a8 | −7,900,276 (−7.53 MiB) | OK |
| 0x40b70130 | bl | 0x403e74a8 | −7,900,296 (−7.53 MiB) | OK |
| 0x40b70170 | b | 0x4127f880 | +7,403,280 (+7.06 MiB) | OK |
| 0x40564f80 | b | 0x40b70000 | +6,336,640 (+6.04 MiB) | OK |
| 0x402f2174 | b | 0x40b70100 | +8,904,588 (+8.49 MiB) | OK |

### 2.6 关于 ld 的一个坑（为什么必须防 veneer）

如果某个分支真的超范围，**ld / ld.lld 都不会报错**，而是静默生成 long-branch veneer 并改动布局。
实测（把 `b FAR` 链到 0x5127F880，距 0x40b70100 约 260 MB）：

```
$ aarch64-linux-gnu-ld ... --defsym FAR=0x5127F880   # exit 0，无任何警告
40b70100: 14000004  b    0x40b70110
40b70104: d503201f  nop
40b70108: 14000008  b    0x40b70128
40b7010c: d503201f  nop
40b70110: f0083870  adrp x16, 0x5127f000
40b70114: 91220210  add  x16, x16, #0x880
40b70118: d61f0200  br   x16
```

.text 从 4 字节涨到 40 字节，还多了 `__FAR_veneer` 符号。所以"链接器过了就等于分支没错"
这个假设不成立；asm64.assemble 因此对字节数和 `*veneer` 符号都做硬断言
（本线试跑时它会抛 `RuntimeError: linker synthesised a long branch veneer`）。

### 2.7 站点补丁（6 处，出包后从 eg 里读出来的）

| VA | 旧 | 新 | 反汇编 | 依据 |
| --- | --- | --- | --- | --- |
| 0x40564F44/48 | `movz/movk x21, 0x41FFC7D4` | d2820015 / f2a816f5 | `mov x21, #0x1000` + `movk x21, #0x40b7` | 值表搬到 0x40B71000；由汇编器生成 |
| 0x40564F60 | 52800141 `mov w1, #0xa` | 52800221 | `mov w1, #0x11`（17） | 值表 17 条 |
| 0x40564F80 | b9401902 `ldr w2,[x8,#0x18]` | 14182c20 | `b 0x40b70000` | 进 S_SUB；桩自己补回 ldr |
| 0x4056428C/90 | `movz/movk x26, 0x41FFBE88` | d282201a / f2a816fa | `mov x26, #0x1100` + `movk x26, #0x40b7` | 标签表搬到 0x40B71100 |
| 0x4056429C | 321F07E1 `orr w1, wzr, #6` | 52800101 | `mov w1, #8` | 标签表 8 条（值 7/8 = ProRes LT/Proxy） |
| 0x402F2174 | 143E35C3 `b 0x4127f880` | 1421f7e3 | `b 0x40b70100` | 进 S_RATE |

值表/标签表基址、count 三处立即数由 asm64.assemble 生成（n_insn=2 / 1），两条站点 b 由
asm64.branch 生成；没有任何一处是手写编码。

---

## 3. 与上一版的差异（逐 patch 比对）

```
patch 比对（old = _work/h265_fix_handcoded.json，new = features/h265_fix.json）：
  cave code                     CHANGED   364 -> 372 B
  item->format 表 17 条          same      136
  value->label 表 8 条           same       64
  17 行记录                      same      748
  17 个 item 指针                same      136
  5 张码率表                     same    10240
  页记录 0x44D1CE30              same       20
  站点 0x40564F44 (8 B)          same        8
  站点 0x40564F60 (4 B)          same        4
  站点 0x40564F80 (4 B)          same        4
  站点 0x4056428C (8 B)          same        8
  站点 0x4056429C (4 B)          same        4
  站点 0x402F2174 (4 B)          same        4
```

也就是说：**只有 cave 里的 372 字节代码块变了**，站点 hook 编码、表内容、行顺序、语义全部不变
（旧桩的站点 b 本来就编码正确：0x40564F80 处的 0x14182C20、0x402F2174 处的 0x1421F7E3
在新旧两版里逐字节相同，因为这两条是"一个桩地址 → 一个 cave 地址"，手写时恰好没算错）。两处语义修正（补 ldr、存 x29/x30）只发生在
桩内部。出包后 cave 区间与旧包相比有 192 字节不同，正是这两个桩的代码 + 填充。

---

## 4. 自检输出（check_h265_fix.py）

段结构：
- **A** 结构：13 个 patch 的落点/重叠/禁写窗口、cave 在 stock 里全零、17 行顺序、值表/标签表/指针、
  6 个站点旧字、5 张码率表逐字节缩放、冷启动拷贝上界（含 v3_strings_append 合包后 0x408CF900 → 0x40C00000）。
- **B** 反汇编：条数、整段被 capstone 吃完、每个分支目标、±128 MB、非 sp 访存。
- **C** unicorn：S_SUB 五档 + 两个 stock key + 三个直通 + stale-w2 回归；S_RATE 五档 + 四个门控，含
  x29/x30/sp/x19..x22 复原。
- **D** 来源：JSON 里的桩字节必须等于现场重新 clang+ld 的产物（含两条站点 b），防手写编码回流。

关键行（全文见 port/h265_fix/out/check.txt）：

```
PASS  A1 cave 0x40b70000..0x40b74800 is all zero in stock v3  [18432 bytes]
PASS  A1 the two stubs live in one blob: S_SUB at +0x00, S_RATE at +0x100
PASS  A7 combined cold start copy bound covers the whole cave  [bound=0x40c00000 cave_hi=0x40b74800]
PASS  A5 the hooked instruction is ldr w2,[x8,#0x18] (key) -> S_SUB must reload it
PASS  B1 S_SUB decodes as 24 instructions  [24]
PASS  B1 S_RATE decodes as 29 instructions  [29]
PASS  B1 capstone consumes the whole blob (no data word decoded as code)
PASS  B1 S_SUB has exactly one bl -> setter 0x403e74ac (linker resolved)  [0x40b70030]
PASS  B1 S_SUB plain b -> 0x40564f84 twice (fall-through site) + one internal label  [0x40564f84 0x40b7003c 0x40564f84]
PASS  B1 S_RATE has exactly two bl -> getter 0x403e74a8 (linker resolved)
PASS  B1 S_RATE tail b -> the real memcpy 0x4127f880 (linker resolved)  [0x4127f880]
PASS  B1 S_SUB b @0x40b7002c -> 0x40564f84 inside +-128 MB  [6188 KiB]
PASS  B1 S_SUB bl @0x40b70050 -> 0x403e74ac inside +-128 MB  [7714 KiB]
PASS  B1 S_RATE bl @0x40b70130 -> 0x403e74a8 inside +-128 MB  [7715 KiB]
PASS  B1 S_RATE b @0x40b70170 -> 0x4127f880 inside +-128 MB  [7229 KiB]
PASS  B1 site branch S_SUB @0x40564f80 -> 0x40b70000 inside +-128 MB  [6188 KiB]
PASS  B1 site branch S_RATE @0x402f2174 -> 0x40b70100 inside +-128 MB  [8695 KiB]
PASS  B2 no store through a payload address (RAM safety)  [[]]
PASS  B2 only non-sp load is the replaced ldr w2,[x8,#0x18] at 0x40b70000
PASS  C1 S_SUB f6=0x30c4 -> setter(0x06000f0e, 1)  [[(100667150, 1)]]
PASS  C1 f6=0x30c4 continues stock with w2=key/x8/w1/x21/sp/x30 intact  [pc=40564f84 sp=7f008000 w1=10 w2=30c4 x30=bacc0000]
PASS  C1 stock H.265-10bit key 0x2ff3 resets tier to 1  [[(100667150, 1)]]
PASS  C1 key 0x1234 is a pure pass through (no setter call)  [[]]
PASS  C1 the stub reloads w2 from the row record (stale-w2 regression test)
PASS  C2 tier 1: memcpy src = cave + 0*0x800 + 43*0x24  [x1=0x40b7260c]
PASS  C2 tier 1: x29/x30 restored for the caller (tail entry, x30 carried into memcpy)  [x30=bacc0bad]
PASS  C2 tier 1: getter called with 0x06000f06 then 0x06000f0e  [['0x6000f06', '0x6000f0e']]
PASS  C2 tier 1: row 43 would copy bps 56000000 (100 %)
PASS  D1 S_SUB in the json == fresh clang+ld output (96 B)
PASS  D1 S_RATE in the json == fresh clang+ld output (116 B)
PASS  D1 re-assembling the sources reproduces the bytes stored in the payload  [[]]

161 checks passed, 0 failed
RESULT: PASS
```

（C2 的 tier 2..5 与四个门控同理全 PASS，输出在 check.txt 里。）

---

## 5. gate 输出

```
base: /mnt/d/z9proj/nikon-fw/port/base/v3.bin
features: 2  stamp=False
[A] 字符串 id
  ids 占用 41 个: [3205, 3206, 3207, 3208, 3209, 3210, 3211, 3212, 3213, ... 3245]
  WARN  id [...] 落在登记表预留区（确认归属）
[B] 合包 dry-run
  PASS  dry-run 0 冲突
  feature v3_strings_append        5 entries   247560 bytes changed
  feature h265_fix                13 entries     4311 bytes changed
  total writes 18, bytes changed vs base 251871
  regions: battery=11696, stock=292, string_pool=376652, string_text=1078
  dry run, nothing written
[C] 出包 port/out_gate/h265_fix2.bin
  size 101846611  container sha256 86fcd5d5182397ec054e37c8b9b7a4093afa5ad5279117a877bf182a23cc8723
  eg payload sha256 cf56e0cc1535ef1692a45075aadfe00477a837a25490325145da02394ddfa586
  PASS  模块 CRC 全通过 (6 模块)
  PASS  版本串 Ver.05.32.00 x3
  PASS  header SHA-1 2b3a7c7a5a324efd5aed65c7bc9e593fa9b8734c

RESULT: PASS  (fail 0, warn 1)
```

唯一 WARN 是 [A] 段的"id 落在登记表预留区"——因为本包必须带 port/v3strings/features/v3_strings_append.json
（它就是我们自己的串池），它的 41 个 id 自然在预留区里，属于预期提示，不是冲突。

**关于 `--stamp`**：v3 底座本身已经打好 05.32.00 戳（eg 里 Ver.05.32.00 三处，模块名已是
eg1990_053200 / li1990_053200），而 gate 的 stamp 分支是去找 `Ver.05.31.00` 再替换。对 v3.bin
加 `--stamp` 会直接停在 `FAIL 底座版本串命中 0 处（expect 3）`。所以本包用
`--base port/base/v3.bin`（不加 --stamp）；版本串 ×3、模块名 _053200、header SHA-1 三项仍由 gate [C] 校验并通过。

---

## 6. 复现命令（WSL）

```bash
cd /mnt/d/z9proj/nikon-fw
# 1) 生成 feature（--asm 会顺带打印两个桩的 objdump）
python3 port/h265_fix/mk_h265_fix.py --asm
# 2) 自检（161 项）
python3 port/h265_fix/check_h265_fix.py
# 3) 出包（必须带 v3_strings_append，否则冷启动拷贝上界 0x408CF900 会截掉 cave）
python3 port/gate.py --base port/base/v3.bin --out port/out_gate/h265_fix2.bin \
    port/v3strings/features/v3_strings_append.json port/h265_fix/features/h265_fix.json
```

单独反汇编核对：

```bash
aarch64-linux-gnu-objdump -D -b binary -m aarch64 --adjust-vma=0x40b70000 /tmp/_sub.bin
aarch64-linux-gnu-objdump -D -b binary -m aarch64 --adjust-vma=0x40b70100 /tmp/_rate.bin
```

（桩字节从 port/h265_fix/out/h265_fix2.eg.bin 的 VA−0x40160000 处截出。）

---

## 7. 交给 lead 的验证点（qemu 由 lead 跑，本线未启动任何模拟器）

1. 包：port/out_gate/h265_fix2.bin（eg sha256 cf56e0cc…）。
2. 冷启动判据：qfast 的 selector 应为 **27**、lines **> 83k**；若仍是 selector=7 / lines≈4870，说明还有
   别的启动路径问题（本线已排除 x30 与 imm26 两个已定位原因）。
3. 页面行为：H.265 那五档（100/60/45/30/20 %）应能选、按 OK 后格式不再回退；档位写入 0x06000F0E；
   码率表按 56/33.6/25.2/16.8/11.2 Mbps（1080p30 10-bit 行）缩放。
4. 互斥：不要把本包与 port/prores_select/features/prores_lt2.json、
   port/features/video_file_type_13e/13f 的页面补丁混在同一个包里（同一页记录/站点）。

## 8. 遗留风险 / 未验证项

- **真机/模拟器的语义未验证**：setter/getter(0x06000F06/0x06000F0E) 的读写行为按设计假设
  （F06 = 当前格式值，F0E 空闲可写）。unicorn 里 hook 掉了这两个函数，不能证明真机 setter 不崩。
- 值 3 与 stock "H.265 10-bit MOV" 共用（继承 13e 的设计），所以五档在格式页上都显示成 H.265 10-bit，
  差异只在码率上体现。
- 站点 0x405657D4 上的第二个表消费者仍按 count 10 走；我们的 key 在更早的链就返回，所以不改它
  （A5 有断言守着这条 stock 字未被改动）。
- 五张码率表复制成 5×0x800 = 10240 B，其中实际数据 45×36 = 1620 B/张，其余是零填充（占位，不参与拷贝）。

---

## 9. 探针包（追加）：h265_probe / h265_probe2

### 9.1 用途与地址选择

§7 的冷启动判据只能回答"包能不能起来"。要回答"码率钩子到底选中了哪一档""提交桥到底有没有写进去"，
最直接的办法是让桩自己把值留在内存里，lead 在 guest 里读：

- `0xA0FFFD310`：S_RATE 算出最终档位（表索引 0..4）之后、选表之前，把该索引写进这个字。
- `0xA0FFFD314`：S_SUB 在调 setter 之前，把"即将提交的 value"（1..5）写进这个字。

两个地址都落在 `0xA0FFFD3xx` 这块 DDR 区（log 线的 0xA0FFFD300 已实测可写）。地址**必须按 9 位十六进制**
装进寄存器：写成 8 位的 `0xA0FFD310` 会落进 IO 区，guest 一读就是 strict device fault。

探针 store 只在对应路径真的走到时才执行：

- S_SUB 对不在"五档 key + 0x2FF3 + 0x30B7"里的 f6 直接尾跳回 0x40564F84，探针字保持 0 → 0 表示"提交路径没走到"。
- S_RATE 的门控（非 H.265 10-bit、档位为 0 或 >5）会把索引清 0 再写 → 0 表示"用的是 stock 码率表"。

除此以外，三份 feature 的站点 hook、17 行页、值表、标签表、指针表、5 张码率表**逐字节相同**（见 §9.2 的 patch 差异）。

### 9.2 三个变体

| 变体 | feature | S_SUB | S_RATE | cave blob | 探针字 |
| --- | --- | --- | --- | --- | --- |
| fix（已交付） | port/h265_fix/features/h265_fix.json | 24 条 / 96 B | 29 条 / 116 B | 372 B | 无 |
| probe | port/h265_fix/features/h265_fix_probe.json | 24 条 / 96 B（同 fix） | 33 条 / 132 B | 388 B | 0xA0FFFD310（S_RATE） |
| probe2 | port/h265_fix/features/h265_fix_probe2.json | 28 条 / 112 B | 33 条 / 132 B | 388 B | 0xA0FFFD310 + 0xA0FFFD314 |

- 三份 feature 都是 13 个 patch；两两比较**只有 `eg_offset = 0xA10000`（cave code）不同**，其余 12 个 patch
  的 `new` 字段逐字节一致（脚本比对，见 §9.7）。
- probe2 在 probe 的基础上只多了 S_SUB 的 4 条探针序列（movz + 2×movk + str，16 B），选表逻辑没动。
- 因为写的是同一个 cave，probe2 是自包含的"两个探针字"版本，不要把它和 probe 同时喂给 gate。

### 9.3 S_RATE 探针桩反汇编（probe 包，取自出包后的 eg payload）

S_RATE 起点 0x40B70100，共 33 条。探针序列在 0x40B70144..0x40B70150：

```text
40b70100: a9bd53f3 stp x19, x20, [sp, #-48]!
40b70104: a9015bf5 stp x21, x22, [sp, #16]
40b70108: a9027bfd stp x29, x30, [sp, #32]
40b7010c: aa0003f3 mov x19, x0
40b70110: aa0903f4 mov x20, x9
40b70114: 5281e0c0 mov w0, #0xf06 // #3846
40b70118: 72a0c000 movk w0, #0x600, lsl #16
40b7011c: 97e1dce3 bl 0x403e74a8
40b70120: 71000c1f cmp w0, #0x3
40b70124: 540000e1 b.ne 0x40b70140 // b.any
40b70128: 5281e1c0 mov w0, #0xf0e // #3854
40b7012c: 72a0c000 movk w0, #0x600, lsl #16
40b70130: 97e1dcde bl 0x403e74a8
40b70134: 51000400 sub w0, w0, #0x1
40b70138: 7100141f cmp w0, #0x5
40b7013c: 54000043 b.cc 0x40b70144 // b.lo, b.ul, b.last
40b70140: 52800000 mov w0, #0x0 // #0
40b70144: d29a6210 mov x16, #0xd310 // #54032
40b70148: f2a1fff0 movk x16, #0xfff, lsl #16
40b7014c: f2c00150 movk x16, #0xa, lsl #32
40b70150: b9000200 str w0, [x16]
40b70154: d2840008 mov x8, #0x2000 // #8192
40b70158: f2a816e8 movk x8, #0x40b7, lsl #16
40b7015c: 53155000 lsl w0, w0, #11
40b70160: 8b204108 add x8, x8, w0, uxtw
40b70164: 52800489 mov w9, #0x24 // #36
40b70168: 9b092281 madd x1, x20, x9, x8
40b7016c: aa1303e0 mov x0, x19
40b70170: 52800482 mov w2, #0x24 // #36
40b70174: a9415bf5 ldp x21, x22, [sp, #16]
40b70178: a9427bfd ldp x29, x30, [sp, #32]
40b7017c: a8c353f3 ldp x19, x20, [sp], #48
40b70180: 141c3dc0 b 0x4127f880
40b70184: 00000000 udf #0
```

- `0x40b70144` `d29a6210` = `movz x16, #0xd310`
- `0x40b70148` `f2a1fff0` = `movk x16, #0xfff, lsl #16`
- `0x40b7014c` `f2c00150` = `movk x16, #0xa, lsl #32`  → x16 = 0x00000000A0FFFD310（9 位十六进制）
- `0x40b70150` `b9000200` = `str w0, [x16]`（w0 = 刚刚算出的表索引 0..4）

写入点在 `.Lgo`（0x40B70144）上：不论走"取到档位 1..5"还是走"门控清 0"，都会先写索引再选表，
所以探针字永远和接下来 `madd` 用的索引一致。probe2 的 S_RATE 与上表**逐字节相同**。

### 9.4 S_SUB 探针桩反汇编（probe2 包）

S_SUB 起点 0x40B70000，共 28 条。探针序列在 0x40B70048..0x40B70054：

```text
40b70000: b9401902 ldr w2, [x8, #24]
40b70004: 5286188a mov w10, #0x30c4 // #12484
40b70008: 4b0a004a sub w10, w2, w10
40b7000c: 7100155f cmp w10, #0x5
40b70010: 54000103 b.cc 0x40b70030 // b.lo, b.ul, b.last
40b70014: 5285fe6b mov w11, #0x2ff3 // #12275
40b70018: 6b0b005f cmp w2, w11
40b7001c: 540000e0 b.eq 0x40b70038 // b.none
40b70020: 528616eb mov w11, #0x30b7 // #12471
40b70024: 6b0b005f cmp w2, w11
40b70028: 54000080 b.eq 0x40b70038 // b.none
40b7002c: 17e7d3d6 b 0x40564f84
40b70030: 1100054a add w10, w10, #0x1
40b70034: 14000002 b 0x40b7003c
40b70038: 5280002a mov w10, #0x1 // #1
40b7003c: a9bf7bf6 stp x22, x30, [sp, #-16]!
40b70040: 29be0be1 stp w1, w2, [sp, #-16]!
40b70044: 2a0a03e1 mov w1, w10
40b70048: d29a6290 mov x16, #0xd314 // #54036
40b7004c: f2a1fff0 movk x16, #0xfff, lsl #16
40b70050: f2c00150 movk x16, #0xa, lsl #32
40b70054: b9000201 str w1, [x16]
40b70058: 5281e1c0 mov w0, #0xf0e // #3854
40b7005c: 72a0c000 movk w0, #0x600, lsl #16
40b70060: 97e1dd13 bl 0x403e74ac
40b70064: 28c20be1 ldp w1, w2, [sp], #16
40b70068: a8c17bf6 ldp x22, x30, [sp], #16
40b7006c: 17e7d3c6 b 0x40564f84
```

- `0x40b70048` `d29a6290` = `movz x16, #0xd314`
- `0x40b70054` `b9000201` = `str w1, [x16]` → 0x00000000A0FFFD314
- 探针 store 在 `mov w1, w10`（把档位 1..5 放进 w1）之后、`bl 0x403e74ac` 之前执行，写的正是要提交给
  setter(0x06000F0E) 的那个值；随后原有的 `ldp w1, w2` 把调用者的 w1/w2 原样恢复。

probe 包的 S_SUB 没有探针（24 条），与 §2 里 fix 版 S_SUB 逐字节相同。

### 9.5 跳转依据（objdump 注解的目标地址，直接抄自出包后的 payload）

| 包 | 站点 | 机器字 | 指令 | 目标 | 判定 | Δ (MB) |
| --- | --- | --- | --- | --- | --- | --- |
| probe | 0x40b70010 | `54000103` | b.cc | 0x40b70030 | OK b.lo .Ltier（五档 key 命中） | +0.00 |
| probe | 0x40b7001c | `540000e0` | b.eq | 0x40b70038 | OK b.eq .Lone（stock key 0x2FF3） | +0.00 |
| probe | 0x40b70028 | `54000080` | b.eq | 0x40b70038 | OK b.eq .Lone（stock key 0x30B7） | +0.00 |
| probe | 0x40b7002c | `17e7d3d6` | b | 0x40564f84 | OK 尾跳回被替换的 ldr 之后（直通） | -6.34 |
| probe | 0x40b70034 | `14000002` | b | 0x40b7003c | OK b .Lwrite（tier = key - 0x30C4 + 1） | +0.00 |
| probe | 0x40b70050 | `97e1dd17` | bl | 0x403e74ac | OK bl 格式 setter（probe 变体） | -7.90 |
| probe | 0x40b7005c | `17e7d3ca` | b | 0x40564f84 | OK 尾跳回站点 +4（probe 变体） | -6.34 |
| probe | 0x40b7011c | `97e1dce3` | bl | 0x403e74a8 | OK bl getter(0x06000F06) 取当前格式 | -7.90 |
| probe | 0x40b70124 | `540000e1` | b.ne | 0x40b70140 | OK b.ne .Lzero（不是 H.265 10-bit） | +0.00 |
| probe | 0x40b70130 | `97e1dcde` | bl | 0x403e74a8 | OK bl getter(0x06000F0E) 取档位 | -7.90 |
| probe | 0x40b7013c | `54000043` | b.cc | 0x40b70144 | OK b.lo .Lgo（档位 1..5） | +0.00 |
| probe | 0x40b70180 | `141c3dc0` | b | 0x4127f880 | OK 尾跳 memcpy 0x4127F880 | +7.40 |
| probe2 | 0x40b70010 | `54000103` | b.cc | 0x40b70030 | OK b.lo .Ltier（五档 key 命中） | +0.00 |
| probe2 | 0x40b7001c | `540000e0` | b.eq | 0x40b70038 | OK b.eq .Lone（stock key 0x2FF3） | +0.00 |
| probe2 | 0x40b70028 | `54000080` | b.eq | 0x40b70038 | OK b.eq .Lone（stock key 0x30B7） | +0.00 |
| probe2 | 0x40b7002c | `17e7d3d6` | b | 0x40564f84 | OK 尾跳回被替换的 ldr 之后（直通） | -6.34 |
| probe2 | 0x40b70034 | `14000002` | b | 0x40b7003c | OK b .Lwrite（tier = key - 0x30C4 + 1） | +0.00 |
| probe2 | 0x40b70060 | `97e1dd13` | bl | 0x403e74ac | OK bl 格式 setter（probe2 变体） | -7.90 |
| probe2 | 0x40b7006c | `17e7d3c6` | b | 0x40564f84 | OK 尾跳回站点 +4（probe2 变体） | -6.34 |
| probe2 | 0x40b7011c | `97e1dce3` | bl | 0x403e74a8 | OK bl getter(0x06000F06) 取当前格式 | -7.90 |
| probe2 | 0x40b70124 | `540000e1` | b.ne | 0x40b70140 | OK b.ne .Lzero（不是 H.265 10-bit） | +0.00 |
| probe2 | 0x40b70130 | `97e1dcde` | bl | 0x403e74a8 | OK bl getter(0x06000F0E) 取档位 | -7.90 |
| probe2 | 0x40b7013c | `54000043` | b.cc | 0x40b70144 | OK b.lo .Lgo（档位 1..5） | +0.00 |
| probe2 | 0x40b70180 | `141c3dc0` | b | 0x4127f880 | OK 尾跳 memcpy 0x4127F880 | +7.40 |

全部 12 类跳转：桩内标签（0x40B70030 / 0x40B70038 / 0x40B7003C / 0x40B70140 / 0x40B70144）落在指令边界，
外部目标只有 4 个（0x40564F84 回跳、0x403E74A8 getter、0x403E74AC setter、0x4127F880 memcpy），
最大距离 7.90 MB，远小于 ±128 MB。**没有任何 imm26 越界，也没有链接器 veneer**——
这正是上一版死机的根因，现在由 clang + ld 生成并由 asm64.assemble 的三道断言守住（字节数 = n_insn*4、
nm 里不得出现 `*veneer`、不得有未定义符号）。

### 9.6 读数对照

| guest 读到 | 含义 |
| --- | --- |
| `0xA0FFFD310` = 0 | 码率钩子走了 stock 表（门控没过：非 H.265 10-bit / 档位 0 / 档位 >5） |
| `0xA0FFFD310` = 1..4 | 选中第 2..5 档（索引 = 档位-1；表 = 0x40B72000 + 索引*0x800） |
| `0xA0FFFD314` = 1..5 | 提交桥真的把该档位写进了 setter(0x06000F0E) |
| `0xA0FFFD314` = 0 / 原值 | 提交桥没走到（f6 不在五档 + 两个 stock key 里） |

用 probe2 时两个字的组合就能区分三种故障：
"两字都 0"＝页面上根本没选到 H.265 10-bit 的码率行；"310 有值、314 为 0"＝码率钩子取到了档位但提交路径没走到；
"两字一致"＝提交与取档同一档（正常）。

### 9.7 自检（三段全部 PASS）

```text
check_h265_fix.py                                    188 checks passed, 0 failed   RESULT: PASS
check_h265_fix.py --json .../h265_fix_probe.json     188 checks passed, 0 failed   RESULT: PASS
check_h265_fix.py --json .../h265_fix_probe2.json    188 checks passed, 0 failed   RESULT: PASS
```

新增的探针相关断言（摘录）：

```text
PASS  B2 probe words are 9 hex digit DDR addresses  [0xa0fffd310]
PASS  B2 exactly the probe stores hit DDR 0xA0FFFD3xx  [0x40b70150 <- 0xa0fffd310 w0, [x16]]
PASS  C1 f6=0x30c4 mirrors the submitted value 1 to 0x0  [probe=None]
PASS  C1 f6=0x30c8 mirrors the submitted value 5 to 0x0  [probe=None]
PASS  C2 tier 1: probe word 0xA0FFFD310 holds the table index 0  [probe=0]
PASS  C2 tier 5: probe word 0xA0FFFD310 holds the table index 4  [probe=4]
PASS  C2 tier unset: probe word holds 0 (stock table)  [probe=0]
PASS  C2 format is H.265 8-bit: probe word holds 0 (stock table)  [probe=0]
```

probe2 的 S_SUB 侧（提交值镜像 + 直通不打探针）：

```text
PASS  B2 probe words are 9 hex digit DDR addresses  [0xa0fffd310 0xa0fffd314]
PASS  B2 exactly the probe stores hit DDR 0xA0FFFD3xx  [0x40b70054 <- 0xa0fffd314 w1, [x16]; 0x40b70150 <- 0xa0fffd310 w0, [x16]]
PASS  C1 f6=0x30c4 mirrors the submitted value 1 to 0xA0FFFD314  [probe=1]
PASS  C1 f6=0x30c8 mirrors the submitted value 5 to 0xA0FFFD314  [probe=5]
PASS  C1 key 0x1234 leaves the probe word untouched (0 = submit path not reached)  [probe=0]
PASS  C2 tier 1: probe word 0xA0FFFD310 holds the table index 0  [probe=0]
PASS  C2 tier 5: probe word 0xA0FFFD310 holds the table index 4  [probe=4]
```

另外几类断言与变体无关、每份 check 都跑：A1..A13（patch 落点 / 17 行 / 值表 / 指针表 / 站点旧字 / 5 张码率表缩放 /
冷启动上界 0x40C00000 含 og_slots_labels 的串池）、B1..B3（capstone 反汇编 + 双向目标复核 + RAM 安全：
除探针外不允许任何非 sp 的 store）、C1/C2（unicorn 跑 S_SUB / S_RATE，含 x29/x30/sp/x19..x22 复原与 stale-w2 回归）、
D1（json 里的桩字节 == 现场 clang+ld 重新汇编的产物）。

### 9.8 gate 出包

```text
base: /mnt/d/z9proj/nikon-fw/port/base/v3.bin
features: 2  stamp=False
[A] 字符串 id
  ids 占用 3 个: [3263, 3264, 3265]
  WARN  id [3263, 3264, 3265] 落在登记表预留区（确认归属）
[B] 合包 dry-run
  PASS  dry-run 0 冲突
  feature og_slots_labels          5 entries   249370 bytes changed
  feature h265_fix_probe          13 entries     4325 bytes changed
  total writes 18, bytes changed vs base 253695
  regions: battery=11712, stock=292, string_pool=378972, string_text=1226
  dry run, nothing written
[C] 出包 port/out_gate/h265_probe.bin
  size 101846611  container sha256 6186b929e2778499f4315c2339dfdfdfdde6edfa14071532d3fd0a78ffc84017
  eg payload sha256 f71f3fa16674f0d4d803c0bfb7c40a07d8c194ca5ea04383201d48aad538e1c1
  PASS  模块 CRC 全通过 (6 模块)
  PASS  版本串 Ver.05.32.00 x3
  PASS  header SHA-1 8c3055da42d978d9498808ad29bb803d431a21ff

RESULT: PASS  (fail 0, warn 1)
```

```text
base: /mnt/d/z9proj/nikon-fw/port/base/v3.bin
features: 2  stamp=False
[A] 字符串 id
  ids 占用 3 个: [3263, 3264, 3265]
  WARN  id [3263, 3264, 3265] 落在登记表预留区（确认归属）
[B] 合包 dry-run
  PASS  dry-run 0 冲突
  feature og_slots_labels          5 entries   249370 bytes changed
  feature h265_fix_probe2         13 entries     4340 bytes changed
  total writes 18, bytes changed vs base 253710
  regions: battery=11712, stock=292, string_pool=378972, string_text=1226
  dry run, nothing written
[C] 出包 port/out_gate/h265_probe2.bin
  size 101846611  container sha256 572ab3919f8db44354391fbf3e821c368331110db5c64c829646e85607b3ebf9
  eg payload sha256 2bfeb7786a030c34c24e832d555835878714bf9f86cffd61f02191c09460980a
  PASS  模块 CRC 全通过 (6 模块)
  PASS  版本串 Ver.05.32.00 x3
  PASS  header SHA-1 7a1a29367d36cf225b82eabd0e70cb4741c6a5bf

RESULT: PASS  (fail 0, warn 1)
```

两个包都带 `port/og_slots/features/og_slots_labels.json` 当串池（它的 `uses_ids` 覆盖 3205..3245，
含 17 行要用的 3206/3207/3208..3212），**没有**再喂 v3_strings_append（两者对同一 5 个 eg 偏移互斥）。
warn 只有一条：og_slots_labels 的 3263..3265 落在登记表预留区（该 feature 的既有声明，与本次改动无关）。

### 9.9 文件与 sha256

| 文件 | 大小 | sha256 |
| --- | --- | --- |
| port/out_gate/h265_probe.bin | 101,846,611 B | `6186b929e2778499f4315c2339dfdfdfdde6edfa14071532d3fd0a78ffc84017` |
| port/out_gate/h265_probe2.bin | 101,846,611 B | `572ab3919f8db44354391fbf3e821c368331110db5c64c829646e85607b3ebf9` |
| port/h265_fix/out/h265_probe.eg.bin | 81,823,629 B | `f71f3fa16674f0d4d803c0bfb7c40a07d8c194ca5ea04383201d48aad538e1c1` |
| port/h265_fix/out/h265_probe2.eg.bin | 81,823,629 B | `2bfeb7786a030c34c24e832d555835878714bf9f86cffd61f02191c09460980a` |
| port/h265_fix/features/h265_fix_probe.json | 25,050 B | `71c9768bfbb182898bf7d308ba58ea8fba26827c87a84b486be9e7cc117a6cf9` |
| port/h265_fix/features/h265_fix_probe2.json | 25,051 B | `84b5cc21f3c348e32af992372d2e0e5961d5b772ca1da955e3744537b13a3472` |

header SHA-1：probe 包 `8c3055da42d978d9498808ad29bb803d431a21ff`，probe2 包 `7a1a29367d36cf225b82eabd0e70cb4741c6a5bf`。
三份 feature 均纯 ASCII（生成脚本里有断言，gate 的 GBK 解码不会炸）。
反汇编原文：port/h265_fix/out/disasm_probe.txt、port/h265_fix/out/disasm_probe2.txt；
自检日志：port/h265_fix/out/check_probe.txt、port/h265_fix/out/check_probe2.txt；gate 日志：port/h265_fix/out/gate_probe.txt、gate_probe2.txt。

### 9.10 交给 lead 的验证步骤

1. 先跑 probe2（自包含两个探针字），冷启动判据与 §7 相同：selector=27、lines > 83k。
2. 在 guest 里读两个探针字：

```text
   --probe 'T=0xA0FFFD310'    # 码率钩子实际用的表索引 0..4
   --probe 'T=0xA0FFFD314'    # 提交桥实际写入 setter 的档位 1..5
```

3. 进 H.265 10-bit 的格式设置页，把码率从 56 Mbps 一档档往下拨，每次读 0xA0FFFD310：
   期望依次出现 0,1,2,3,4（对应 56/33.6/25.2/16.8/11.2 Mbps）；同时 0xA0FFFD314 应该出现 1..5。
4. 若 0xA0FFFD310 恒为 0 而页面档位在变：说明门控（getter 0x06000F06 / 0x06000F0E）取到的值不对，
   问题在钩子取档而不是表；若 314 恒为 0：提交桥没走到，问题在 f6 链路。
5. probe 包（只有 310）留给"只想看码率钩子"的单点验证；probe2 用于二选一定位。

### 9.11 风险与边界

- 探针 store 是唯一新增的写操作，目标只有 0xA0FFFD310 / 0xA0FFFD314 两个字，**不碰 payload、不碰栈外的任何结构**；
  B2 段落对"非 sp 的 store"逐条断言（地址必须由紧邻的 movz/movk x16 拼出且落在 0xA0FFFD3xx）。
- 这两个字在 guest 里属于 DDR 空闲区（log 线用 0xA0FFFD300 写过），但**未在真机上验证过 310/314 是否被别的子系统复用**；
  如果 lead 读到的是异常大值/固定非 0 值，说明该地址被复用，可把 mk_h265_fix.py 里的 RATE_PROBE / SUB_PROBE 换到同区的别的字并重出包。
- 探针会额外写一次内存，理论上略微改变时序；S_RATE 在启动路径上会跑，但 store 在同一 cacheline 内、
  无同步语义，不应影响冷启动判据（仍需 lead 实测确认）。
- probe2 与 probe 是同一个 cave 的两个版本，**不要与 prores_select / video_file_type_13e/13f 同包**（同页记录互斥）。

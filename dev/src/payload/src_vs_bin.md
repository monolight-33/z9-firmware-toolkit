# 源码重编 vs 现成二进制 — 交叉验证

**一句话回答**：现成二进制（`z9_payload.bin`）的调用/指针面与「用正确 Z9 地址编出来的源码」**绝大多数一致，但不是全部一致**：
83 个可对齐的常量点里 78 个相同；代码指针 40 个里 39 个重叠；RAM 只有 14 个重叠、4 个**仍是 Z8 地址**。
不一致项数量很小（合计 9 处、涉及 5 个宏），逐条列在 §4。

---

## 1. 输入（注意：分析过程中输入被改写过）

| 文件 | 大小 | sha256 | 说明 |
|---|---|---|---|
| `port/z9_payload.bin` | 33,661 | `ba84be5b770032ef…` | 现成二进制（Z8 厂商 payload 手工重定位产物） |
| `agents/firmware_z9_v2.c` | 98,200 B | — | d8f3a9b6 的 v2 源码（22:17 生成） |
| → 编译链接产物 | **33,821** | `0e8292d277b1b51a…` | 记为 **v2 build** |
| `agents/src_vs_bin/firmware_z9_local.c` | — | — | 我用**当前**两张 map 自建的副本（64 处替换 / 19 处 UNRESOLVED） |
| → 编译链接产物 | **33,693** | `74adce0c94d3b1ac…` | 记为 **newmap build** |

⚠️ 两张 map（`z9_ptr_map_rebase.json`、`z9_ram_map.json`）在 **22:18:31** 被改写，比 v2（22:17）晚一分钟：
v2 用的是旧 map（39/50 code、23/31 RAM），新 map 把 **G_RAWREC、G_218C** 补上了（G_RAWREC 由 G_QTYPE+0x10 推出，与厂商二进制一致）。
所以下面**两个 build 都报**：v2 是交付物，newmap 才是与当前 map 自洽的版本。**要交付就用 newmap 重编一次**。

编译/链接方式与上一轮相同（zig 0.13.0，`-target aarch64-freestanding`，no-FP 变体，
`z8patch.linker.link(cave=0x409F0000, limit=0x40A00000, entry='precapture_history_entry')`），两者都是 46 个重定位、入口 0x409F0000，无断言触发。

---

## 2. 方法：为什么不能直接比 `bl`

上游 payload **不直接调用固件**：所有固件入口都是函数指针
（`#define SUBMIT ((u64(*)(...))0x40f93098ul)`），运行时用 `blr` 间接调用。

实测：两个 blob 里**指向 blob 外的直接 `bl` 都是 0 条**（`bl` 88 条全部是内部调用）。
所以「bl 到 blob 外」这个集合在两边都是空集——它无法回答问题，只能当作一个结论记录下来。

真正的调用面是**被物化的常量**：
- `movz/movk` 或 `adrp+add` 构造出的 `0x40160000–0x41600000`（代码指针）
- 同法构造出的 `0xa00000000–0xb00000000`（RAM 全局）

capstone 5.0.7 做了寄存器值传播（`movz` 的别名 `mov` 也要认，否则一个常量都抓不到），
只保留**落在 blob 之外**的常量（blob 内部的字符串/表指针会随布局漂移，与固件无关）。

**逐点对齐**而不是按 VA 对齐：两个 blob 来自 clang 18 与 Apple clang 21，同一常量不在同一地址。
把每条指令归一化成 `助记符 + 寄存器`（立即数掩码成 `#`），用 `difflib` 对齐两条指令流，
只在**对齐到的指令对**上比较常量。13,000 条指令里 8,093 vs 8,101 条可对齐。

---

## 3. 结果

### 3.1 调用目标
- 指向 blob 外的直接 `bl`：**vendor 0 / source 0** → 完全一致（空集）。
- 唯一的「外部 blr」是伪命中：`0x4f5453455250385a` = ASCII `"Z8PREST"`，是
  `copy(raw,(const u8 *)"Z8PRESTOP",9)` 的字符串立即数被误当寄存器值，两边相同，不是调用。
- 结论：**调用目标集合两边都为空**，要比较只能比指针常量（即 `blr` 的来源）。

### 3.2 指针常量集合

| 类别 | vendor | v2 build | 重叠 | 仅 vendor | 仅 source |
|---|---|---|---|---|---|
| 代码指针 | 40 | 44 | 38 | 2 | 6 |
| RAM | 18 | 21 | 14 | 4 | 7 |
| **合计** | | | **52** | **6** | **13** |

| 类别 | vendor | newmap build | 重叠 | 仅 vendor | 仅 source |
|---|---|---|---|---|---|
| 代码指针 | 40 | 44 | **39** | **1** | **5** |
| RAM | 18 | 19 | **14** | **4** | **5** |
| **合计** | | | **53** | **5** | **10** |

newmap build 收敛得更好（v2 的 2 个多余差异来自被旧 map 漏掉的 G_RAWREC/G_218C）。

### 3.3 指令级对齐

newmap build：**83 个常量点对齐，78 相同、5 不同**，5 处全是 RAM，且全部是同一件事
（G_REQ 3 处 + REC_TABLE 2 处，见 §4.1）。

---

## 4. 不一致清单（按宏归并）

### 4.1 vendor 二进制**没有重定位**的 3 个 RAM 宏 ← 最需要处理

vendor 里这些常量是**精确的 Z8 地址**（不是近似），我们的源码则给了 Z9 地址：

| 宏 | Z8 基址 + 偏移 | vendor 实际值 | 源码值（Z9） | 站点数 |
|---|---|---|---|---|
| `G_REQ` | 0xa03b703b8 **+0xb8** | `0xa03b70470` | `0xa03d4ae10` | 3 |
| `REC_TABLE` | 0xa0295c558 **+0x2df8** | `0xa0295f350` | `0xa02967498` | 1 |
| `REC_TABLE` | 0xa0295c558 **+0x2f30** | `0xa0295f488` | `0xa029675d0` | 1 |
| `G_JPEG_STATS` | 0xa03b88c18 **+0x20** | `0xa03b88c38` | `0xa03d635d8` | 1 |

反汇编证据（vendor `0x409f0ca0` vs 源码同位置）：

```
vendor:  mov x8,#0x470 ; movk x8,#0x3b7,lsl16 ; movk x8,#0xa,lsl32 ; ldr w9,[x8] ; cmp w9,#2
         -> 0xa03b70470  = Z8 G_REQ+0xb8
source:  movk x8,#0xa,lsl32 ; ldr w9,[x8] ; cmp w9,#2
         -> 0xa03d4ae10  = Z9 G_REQ+0xb8   (常量在更早的对齐块里构造)
```

**含义**：现用的 `z9_payload.bin` 在 Z9 上会去读 **Z8 的 RAM 地址**。G_REQ+0xb8 是 Tenc 的预算选择器
（2=HE / 4=HE★），读错会静默改变 HE/HE★ 的分配路径，不会崩，只会拍出错的格式——
这是本次最值得优先修的一类问题。

### 4.2 源码仍是 Z8 的 5 个代码指针（map 缺项）

`PROP_GET` `0x406a6e24`、`DCF_PUT` `0x4085aa7c`、`UNLOCK` `0x408758b4`、
`ALLOC` `0x40d2c408`、`CH_UNLOCK` `0x40eb88a4` —— 两张 map 都没有条目，源码原样保留 Z8 值。
其中 `PROP_GET` 有 3 个站点、`DCF_PUT` 有 2 个站点，都是真调用路径。

### 4.3 唯一的代码地址分歧：`0x406a62c8`

- vendor 有 `0x406a62c8`（1 个站点，`0x409f1310`），我们的源码**从不产生**这个值；
- 我们的源码在该区域产生 `0x406a6e24` = Z8 `PROP_GET`（3 个站点：`0x409f11e4 / 0x409f127c / 0x409f1304`）；
- 而 rebase map 把 `0x406a62c8` 记在 **`CB_MODE`**（Z8 `0x406a90bc`，sim 0.935，11 votes）名下。

`CB_MODE` 只在 `firmware.c:606` 用一次，`PROP_GET` 在 `firmware.c:584` 用一次——两者都是「GUI 属性读」，
极可能是**同一条被重定位的记录**：vendor 的搬运把 CB_MODE 的映射用到了 PROP_GET 的站点上（或反过来）。
两个候选相差 `-0xB5C`（相对 Z8 PROP_GET），而该区域其它已确认条目的位移都在 `+0x100` 量级，
所以 `0x406a62c8` 本身也可疑。**在确认之前，PROP_GET 用哪个地址都不能算验证过。**

### 4.4 两个 build 之间的差异（map 版本导致）

v2（旧 map）在 `G_RAWREC`、`G_218C` 两处仍是 Z8：
- `G_218C` 0xa03d7c94c：vendor 用 `0xa03f52474`（= map 的 G_RELMODE）再 `ldr w9,[x8,#0x1a8]`，
  即 **G_218C = G_RELMODE + 0x1a8 = 0xA03F5261C**（vendor 把这种偏移关系显式编了出来）；
- `G_RAWREC` 0xa03d482d8：vendor 用 `0xa04a81248`（= map 的 G_QTYPE 基址），
  新 map 已把 `G_RAWREC` 推成 `G_QTYPE+0x10`。

newmap build 已消除这两处（33,693 vs 33,821 字节）。**交付请用 newmap 重编的版本。**

---

## 5. 最可疑的几条（按优先级）

1. **`z9_payload.bin` 里 G_REQ / REC_TABLE / G_JPEG_STATS 还是 Z8 地址**（§4.1，5 个站点）。
   在 Z9 上等于读野指针；G_REQ+0xb8 直接决定 HE/HE★ 预算。优先修这个。
2. **`0x406a62c8` 的归属**（§4.3）：vendor 独有、源码不产生，map 记为 `CB_MODE` 而现场看更像 `PROP_GET`。
   两个宏在源码里各只用一次、语义都是 GUI 属性读，很像搬错格子。
3. **`G_QTYPE/G_QGRADE/G_QSTAR` 的 map 位移 +13,864,832**：比第二大的位移（+2,815,296）大近 5 倍，
   confidence 是 `derived`。而 vendor 恰好与新 map 一致——**这组值没有被本次交叉验证检验过**，
   两边同错也看不出来。建议单独用 Z9 镜像的 DS 0x06000604/605/606 反查。
4. **5 个未解析代码指针**（§4.2）：PROP_GET / DCF_PUT / UNLOCK / ALLOC / CH_UNLOCK，全是真调用路径。
5. **map 在分析途中被改写**（22:17 v2 → 22:18 map）：交付前必须用同一快照重编一次，否则 v2 与 map 不自洽。

---

## 6. 复现

```bash
export ZIG_GLOBAL_CACHE_DIR="$PWD/tools-zig/cache-global"
export ZIG_LOCAL_CACHE_DIR="$PWD/tools-zig/cache-local"
ZIG=tools-zig/zig-wheel/ziglang/zig.exe

# 1) 用当前 map 生成源码（v2 是旧 map，仅作对照）
python nikon-fw/port/agents/make_z9_source.py

# 2) 编译 + 链接（no-FP 变体，理由见 toolchain_report.md）
$ZIG cc -target aarch64-freestanding -Wno-invalid-command-line-argument \
  -O2 -ffreestanding -fno-builtin -fno-stack-protector -fno-unwind-tables \
  -fno-asynchronous-unwind-tables -mstrict-align -Wall -Wextra -Werror \
  -Xclang -target-feature -Xclang -fp-armv8 -Xclang -target-feature -Xclang -neon \
  -I nikon-fw/nfp/NikonFirmwarePatch-main/z8precapture \
  -c nikon-fw/port/agents/src_vs_bin/firmware_z9_local.c \
  -o nikon-fw/port/agents/src_vs_bin/firmware_z9_local.o

# 3) 比较（集合级 + 指令对齐）
python nikon-fw/port/agents/compare_sets.py nikon-fw/port/agents/src_vs_bin/z9_from_source_newmap.bin
python nikon-fw/port/agents/align_compare.py nikon-fw/port/z9_payload.bin \
       nikon-fw/port/agents/src_vs_bin/z9_from_source_newmap.bin
```

脚本：`make_z9_source.py`（按 map 重写 #define）、`compare_sets.py`（集合 + 归属）、
`align_compare.py`（指令对齐）、`diff_targets.py`（capstone 值传播）、`analyze_targets.py`。

---

## 7. 方法学限制（读结论前请先看）

- **只做静态分析**：`blr` 的目标若来自 `ldr`（指针表、结构体字段），无法静态解析。
  8,093 条指令里只有 1 个 `blr` 目标可解析且是伪命中，说明绝大多数调用是「从内存取指针」，
  本报告的「调用面」实际是**被物化的指针常量**，不是真实调用图。
- **对齐是启发式的**：`difflib` 对齐 8,093 条指令，结构差异处（32 个 vendor / 41 个 source 常量点）
  落不进对齐块，只作为「未配对」列出，不参与结论；未配对 ≠ 不一致。
- **`0xa00000004` 是伪值**：值传播把 `movz ... lsl #32` 的部分链当成了 `0xa0000000`+4，
  两个 build 都有，与固件无关，不要当成 RAM 指针。
- **常量归属是「最近宏」推断**：同一地址可能有两种解释（§4.3 就是例子），
  归并结果用于排序，不当作定论；定论只来自 §4.1 那种「算术精确相等」。

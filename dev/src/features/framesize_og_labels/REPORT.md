# 帧尺寸/帧率页：8K 30p/25p/24p 文案 → 真 Open Gate 尺寸（8256×5504）

任务：把视频「帧尺寸/帧率」页里 8K 那三行（30p/25p/24p）的菜单文案从原厂
`[FX] 8256×4644; …` 改成 `[FX] 8256×5504; …`，与 features/opengate_3254.json 的
3:2 全高像素表（有效 8256×5504、记录 8268×5512 含 padding）对齐。

底座：官方 Z9 **C5.31** 容器 `fw/Z_9_0531.bin`（eg 模块 eg1990_053100，payload 81,823,629 B，
sha256 `537d22f6c50d50221e584bb5c541fb141eb065c853e6532dcefff1041364b8ac`）。
改动只落 eg 模块（VA = 0x40160000 + eg_offset）。

---

## 0. 结论（先看这里）

- **产物**：`port/out_gate/Z_9_0532_fs_og_labels.bin`（101,846,611 B，
  container sha256 `0e838abd76b92a27f263118b66ac467bd4868acbe500b0a9d0c038a1f137b9ef`，
  eg payload sha256 `29bd2ab739216d327646014fff035a2b5c1501cbe4629a0d9f68e02bf7d00ce9`，
  header SHA-1 `ab77362940b7645d61a3fbe44dea8f54207e0b1f`）。
- `python port/gate.py`：**PASS（fail 0 / warn 1）**；warn = id **3236** 落在登记表预留区，
  那是 agent-10（卡内 WAV 第 6 行）的已实占 id，本包是整条链一起重建，属预期。
- `port/framesize_og_labels/selfcheck.py`：**PASS**（对成品容器独立复算，见 §4）。
- 串池 id 按 `port/STRING_IDS.md`（2026-12-07 定案）落在 **3237 / 3238 / 3239**。
- **未上机**：屏上是否真的换成 8256×5504 需要 lead 排期走查（§6），本报告不宣称已见屏。

---

## 1. 页与行表的定位（已证：静态，逐字节核对）

| 项 | 值 |
|---|---|
| 页记录（state 237 → slot 501） | **0x44D1CEC0**（= 页数组锚点 0x44D13230 + 0x50×501） |
| 页记录字段 | flags 0x80001000 / layout 0x4301C250 / **rows 0x4301C3A4** / ptrs 0x4301D168 / **count 80** / geom (76,116,708,480) |
| 行表 | **rows[i] 的 VA = 0x4301C3A4 + 44·i**（80 行 × 44 B） |
| 行字段 | 11×u32：f0 标题串 id、f1 帮助 id、f2、f3、f4、f5、f6、f7…（本页所有行 f2 = 0xFFFF） |
| 8.3K 五行 | rows 51/52/53/54/55 = 0x4301CC68 / CC94 / **CCC0** / CCEC / **CD18** |

全库扫描（0x44D13230 + 0x50k，k=0..4000，共 1544 张页）：**只有这一张页**的行表引用
0x82C..0x830 这批 8.3K 串 ⇒ 没有第二处需要改。

**文案来源判定 = 行内指针（串池 id），不是行内文本**：rows[i].f0 就是串池 id，
证据见 §2；因此走 strbuild_pool.py 追加串池 id 的路线（不是 cave 内联文本路线）。

---

## 2. 「f0 就是文案」的三条判据（已证）

1. `port/MENU_LABEL_MECHANISM.md:291`：标题 id = rows[i].f0(+0x00)；同文档 :127 记
   「eg 里没有任何代码以 44 B 步长读 f0/f2（只读 f5/f6/f4/f3）」，即 f0 由别处按页表驱动。
2. `port/MENU_PAGE_REGISTRY.md:193`（5.32 **上机 + 像素 sha**）：实验 6 只把 stock 页
   rows[0].f0/f2 改成 355 ⇒ 首行立刻显示 "Storage folder" ⇒ **对 stock 行，f0 就是文案来源**。
   :198 补充「对我们新增/复用的行，写 f0 不生效」——本改动改的是 **stock 行**，属生效的那一类。
3. stock 屏序与 rows 序逐行吻合（同文档 D/E/F 实验，插行后旧标题整体后移且都正确）。

`port/OPENGATE_BITRATE.md:340` 早就写明「菜单文案仍显示 8256x4644：帧尺寸行的文案由串池
label 决定」，与本判定一致。

---

## 3. 变更表：哪几行文案变成什么

| row | 行 VA | f0 旧值 | 旧文案（stock 串） | f0 新值 | 新文案（新串） | 写在哪 |
|---|---|---|---|---|---|---|
| 53 | 0x4301CCC0 | 0x082E | `[FX] 8256×4644;   30p` | **3237** | `[FX] 8256×5504;   30p` | eg+0x2EBCCC0: `2e080000 → a50c0000` |
| 54 | 0x4301CCEC | 0x082F | `[FX] 8256×4644;   25p` | **3238** | `[FX] 8256×5504;   25p` | eg+0x2EBCCEC: `2f080000 → a60c0000` |
| 55 | 0x4301CD18 | 0x0830 | `[FX] 8256×4644;   24p` | **3239** | `[FX] 8256×5504;   24p` | eg+0x2EBCD18: `30080000 → a70c0000` |

**刻意不动**：

- rows 51 / 52（60p / 50p，f0 = 0x082C / 0x082D）保持 `[FX] 8256×4644;   60p/50p`——
  opengate_3254 只把 30p/25p/24p 做成 3:2 全高，60p/50p 仍是 16:9；文案若改动会与像素表矛盾。
- 每行其余 40 B（f1..f10）与 stock **逐字节相同**（f5/f6/f4 是 dispatch/帮助槽，一碰就走未知分支）。
- 库存串 0x82C..0x830 的**文本本身不改**（它们在 0x41FE61E8 连续块、0x44D11E08 连续块、
  0x44CE5838/0x44CE5860、0x42EBBDC0/0x42ED0088/0x42ED934C 等十几处 id 列表里也被引用，
  改文本会连带影响别处）——本方案只把这三行的 **引用** 改指向新 id。

> 关于 8256×5504 vs 8268×5512：记录表（N-RAW 6 条，features/opengate_3254.json）存的是
> **含 padding 的 8268×5512**；菜单显示的是**有效像素 8256×5504**（宽 12、高 8 是传感器 padding）。
> 两者是同一件事的两种口径，不冲突。

---

## 4. 串池（已证：走 port/strbuild_pool.py，未手写）

- 链 = `port/features/string_pool_stageb_spec.json` 的 11 个 feature（stock 9 条 3205..3233
  → heif_labels 3234/3235 → card_wav_row6 3236）+ 本任务的 `fs_og_labels` 3 条 ⇒
  **ids 3205..3239，本任务 = 3237/3238/3239**，nnew 3241，stride 3241×4 = 12,964 B/语言。
- tables cave：0x40900000 .. 0x4095BC94（29 语言 × 3241 int32 = 375,956 B，原本全零）。
- text cave：0x434320B8 .. 0x43432438（896 B，UTF-16LE，29 语言各自写全，原本全零）。
- tabdir（0x42752600，29×u64）从 stock 表簇搬到 cave，指向新 tables。
- 新 id 文本（英语；其余 28 语言按 fallback_lang=1 写同串）：
  `[FX] 8256×5504;   30p` / `[FX] 8256×5504;   25p` / `[FX] 8256×5504;   24p`。
- 库存串未被改写：selfcheck 对 0x82C/0x82D/0x82E/0x82F/0x830 在 lang1 上逐字节对比 stock，全部相同。

---

## 5. 自检（已证：静态，可复跑）

`python port/framesize_og_labels/selfcheck.py`（默认读 out_gate 里那个包）做的事：

1. 解密容器 → 取 eg payload（81,823,629 B，长度不变）。
2. **字节级 diff vs stock eg，并把每一处差异归类**（白名单）：
   changed bytes 246,995 / 94,938 段，全部落在
   `COLD-START COPY BOUND`（0x41189CA0..CA8，build_all.py 无条件把拷贝上界抬到 0x40C00000，
   见 port/COPY_BOUND.md）· 串池三区 · 3 处版本戳 · 6 条 N-RAW 记录 · rows 53/54/55 的 f0。
   **没有一处越界写**（脚本对任何越界差异会打 `*** UNEXPLAINED ***` 并 FAIL）。
3. rows[53/54/55].f0 == 3237/3238/3239；这三行 f1..f10 与 stock 逐字节相同；rows[51/52].f0 未动。
4. 新 id 在**全部 29 种语言**里解码 == 新文案；链邻居 3234/3235/3236 仍 == HEIF / HEIF (SDR) / Load WAV from card。
5. 引用 census（排除串池自身区间）：0x82E/0x82F/0x830 各**恰好少 1 处**引用（就是被重指的那行），
   0x82C/0x82D 不变。
6. 与 opengate_3254 共存：6 条 N-RAW 记录 h 全 5512、Mbps 全对；版本串 Ver.05.32.00 ×3。
7. 输出 `SELFCHECK: PASS`（当前实测 PASS，全 32 项）。

出包证据（gate.py，可复跑）：模块 CRC 6/6 通过、Ver.05.32.00 ×3、eg/li 模块名 `_053200`、
header SHA-1 与 sha1(body+k8) 一致；两次独立运行给出**同一个 container sha256**（可复现）。

---

## 6. 复现命令（4 步，全部可重跑）

```bash
cd nikon-fw
PY=C:/Users/csp_9/.dsh/dsh-runtimes/dsh-primary-runtime/dependencies/python/python.exe
# 1) 生成串池 spec（链 = stageb 11 个 feature + 本任务 3 条）-> 2) 出串池 json
$PY port/framesize_og_labels/make_spec.py
$PY port/strbuild_pool.py port/framesize_og_labels/spec_fs_og.json
# 3) 生成行表 patch（自带 stock 字节 assert）+ 合并成一个可直接喂 gate 的 feature json
$PY port/framesize_og_labels/build_feature.py
$PY port/framesize_og_labels/make_gate_json.py
# 4) 出包 + 自检
$PY port/gate.py --stamp --out port/out_gate/Z_9_0532_fs_og_labels.bin     port/framesize_og_labels/features/fs_og_gate.json port/features/opengate_3254.json
$PY port/framesize_og_labels/selfcheck.py
```

> 也可以拆成两个 feature 文件喂 gate：
> `…gate.py --stamp --out … port/framesize_og_labels/strings_fs_og.json port/framesize_og_labels/features/fs_og_labels.json port/features/opengate_3254.json`。
> ⚠ 只有这样才安全：`gate.py [A]` 把**每个** feature json 的 `ids` 键都当占用声明并跨文件查重，
> 所以 `fs_og_labels.json` 里**故意不写 `ids`**（只写 `uses_ids`），否则会报
> 「id 3237 被 ×× 与 ×× 同时使用」而 FAIL。合并版 `fs_og_gate.json` 没这个问题。

---

## 7. 交付文件

| 文件 | 作用 |
|---|---|
| `port/out_gate/Z_9_0532_fs_og_labels.bin` | 成品容器（PASS） |
| `port/framesize_og_labels/features/fs_og_gate.json` | **可直接喂 gate.py 的合并 feature**（35 ids + 6 patches） |
| `port/framesize_og_labels/features/fs_og_labels.json` | 只含行表 3 条 patch（拆开用时配 strings_fs_og.json） |
| `port/framesize_og_labels/strings_fs_og.json` | 串池产物（tabdir + tables + text 三个 patch） |
| `port/framesize_og_labels/spec_fs_og.json` | 串池 spec（strbuild_pool 输入） |
| `port/framesize_og_labels/make_spec.py` / `build_feature.py` / `make_gate_json.py` | 三步生成脚本 |
| `port/framesize_og_labels/selfcheck.py` | 独立自检（字节级 diff 白名单 + 语义断言） |

---

## 8. 模拟器走查步骤（交 lead 排期；本鱼**没有**起 qemu/qmenu）

前置：用 `port/out_gate/Z_9_0532_fs_og_labels.bin` 起机；对照组 = 官方 `fw/Z_9_0531.bin`（同机同流程）。
判据全部是**屏上可见文字**，不依赖内存采样。

1. 进视频菜单，向下移 **6 次**（实测：down×5 → `Video file type`，down×6 → `Frame size/frame rate`），
   按 **OK** 进入帧尺寸/帧率页。
   - 进入判据：页面首行是 `3840×2160;   60p`（stock 页第 0 行，f0=0x710）。
2. 在页内逐行向下（每次 down 移 1 行）。目标行是**第 51..55 行**（0 基），可见时屏上应是：
   | 可见行 | 期望文案 |
   |---|---|
   | 第 51 行 | `[FX] 8256×4644;   60p`（**不变**） |
   | 第 52 行 | `[FX] 8256×4644;   50p`（**不变**） |
   | **第 53 行** | **`[FX] 8256×5504;   30p`**（本次要验的） |
   | **第 54 行** | **`[FX] 8256×5504;   25p`** |
   | **第 55 行** | **`[FX] 8256×5504;   24p`** |
   - 不需要数页面行数上限：以「屏上出现 `[FX] 8256×` 那组」为锚，逐帧截图 + OCR 比对即可。
3. 选中第 53 行按 **OK**：父菜单该行值栏必须变成与像素表一致的值，且**页面不冻结、无红字、无空值、无黑屏**。
4. 回退到视频菜单，再进一次：确认选择被保存（不跳回 stock 项）。
5. 与对照组逐帧对比：除 rows 53/54/55 的文案像素外**其它区域应完全一致**（含 60p/50p 两行）。
6. 若第 53..55 行仍显示 `8256×4644`：说明 5.31 上 f0 不是文案来源，**立即回报**（见 §9 的未证点），
   不要继续改 f5/f6。

---

## 9. 已证 / 未证

**已证（静态，本机可复跑）**
- 页记录 0x44D1CEC0（state 237 / slot 501）、rows 0x4301C3A4、count 80、44 B/行、5 个 8.3K 行的 f0 值。
- 全库只有这一张页引用 0x82C..0x830 → 改这一处即可，无第二处。
- 串池 id 分配：3205..3239 连续、3237/3238/3239 属于本任务、0x82C..0x830 文本未被改。
- 字节级 diff 白名单：成品容器除预期区域外**零差异**（含 COPY_BOUND 那 8 B 也能解释）。
- gate.py PASS（CRC / 版本戳 / 模块改名 / header SHA-1 / N-RAW 共存），selfcheck PASS。

**未证（不写成结论）**
- **5.31 实机/模拟器屏上换字**：f0 ⇒ 文案 的直接上机证据来自 5.32（MENU_PAGE_REGISTRY 实验 6）；
  5.31 只是同一段行循环反汇编形态相同（VA 0x403AEA44..0x403AEBB0），**没有 5.31 上机像素证据**。
- **f5 → 0x41FA0E70 dispatch 的语义**仍未解：按 rows[53].f5 = 0x1642 算出的条目
  （0x41FC2510）的 +0x10/+0x14 = 0x06D109EF / 0x000015D3，都不是合法串 id（合法域 0..3203）；
  rows[0].f5 = 0x1348 的条目也全指向 0x21。与 MENU_LABEL_MECHANISM.md 的「值槽→串 id」说法矛盾。
  ⇒ 本方案**刻意不碰 f5/f6/f1/f2**，因此不依赖这条未解路径；若走查发现文案没变，第一嫌疑就是它。
- 页面行数与选取行为在 5.31 上未逐行核对（只静态确认 count=80 与 rows 内容）。

---

## 10. 给 lead 的合并注意事项

1. **id 归属以 `port/STRING_IDS.md` 为准**：本任务 = **3237–3239**（2026-12-07 定案；
   早前「3236–3238」的预留已作废）。若按 task-3 → task-6 → task-7 → task-2 重排整条链，
   本任务的 3 条 id 会**整体平移**，重跑 `make_spec.py` 即可自动跟着走
   （`spec_fs_og.json` 里的 feature 顺序决定 id），再跑 `build_feature.py` 与 `make_gate_json.py`，
   行表 patch 的 `new` 值会自动变成新 id（`build_feature.py` 的 TARGETS 常量里写死了 3237/3238/3239，
   重排时改那 3 个数字即可）。
2. **串池只能有 ONE 个 lang_tables patch**：本包已经带了完整的 35 条链（含 heif 2 条、card WAV 1 条），
   合并别的 agent 时**不要**再追加同区段的池 patch，否则 gate `[B]` 会报 region 冲突。
3. 本包**已经包含** `features/opengate_3254.json` 与 `--stamp` 版本戳，重复叠加会被 gate 判冲突。

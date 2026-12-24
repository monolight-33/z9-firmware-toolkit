# Z9 C5.32 固件开发流程与源码索引

本文面向想继续修改/复现 Nikon Z9 C5.32 社区固件的开发者，说明从官方固件到成品镜像的完整流程、源码位置、验证方法与踩过的坑。
本文与 `dev/docs/HANDOFF_2026-12-22.md`（历史交接快照）、`dev/README.md`（快速开始）配套阅读。

> 本仓库**不包含尼康官方固件**，也不分发尼康代码；所有补丁都是相对官方 Z9 C5.32 的字节差异。
> 你需要自备官方 `Z_9_0532.bin`（101,846,611 字节，SHA-256 `2f13e75d38cd5b65da5b1f21a7828bc8a65ab17dc4c1b435b040ee62d2ed1d81`）。
> 刷机有风险；真机测试必须由用户明确确认，刷机文件名必须是 `Z_9_0532.bin`，并保留官方固件回退。

---

## 0. 当前状态一览

| 版本 | 定位 | 说明 |
|---|---|---|
| FINAL35 | **唯一稳定版 / release v2.1.0** | 已真机测试；工具与 README 只指向这一版 |
| FINAL40_OGTEST | **开发实验版**（仅在 `dev/features/final40_ogtest`） | 修复 Open Gate 3:2 菜单不保持；qemu 已验证，**真机未测**；不随稳定工具分发 |

已验证（截止 2026-12-23）：
- 真机：VFT 页不卡、H.265 10-bit 录制、H.265 60%/20% 码率（225.41 / 77.70 Mbps）、Log 三档画面（N-Log / S-Log3 / Log3G10，曲线+色域矩阵有 7 段真机样本）、五类 AF 优化模型（5/5）、C15/C30 RAW 预拍（v3 底座）。
- 真机未完全生效：ProRes LT/Proxy 仅封装标签（码率仍约 910 Mbps）；FINAL35 的 Open Gate 3:2 菜单可见但选择写入了错误参数（FINAL40_OGTEST 修复，待真机复测）。
- 仅离线：HN35 缓冲满续拍、HN48 Detection 60/s、744 变体等不在稳定工具内。

---

## 1. 仓库结构

```text
README.md                 稳定版说明与真机结果（面向使用者）
使用说明.md               刷机步骤、回退说明
build.py / gui.py         稳定版 CLI / Tkinter GUI（只打 FINAL35 补丁）
Z9_Toolkit_GUI.ps1        Windows Forms GUI（无需 Python）
z9patch.py / tools/z9patch.ps1  稳定版补丁核心
patches/final35.patch.gz  官方 C5.32 -> FINAL35 差异补丁
docs/                     交付说明、公开进度表、状态
DEVELOPMENT.md            本文件

dev/
  README.md               快速开始 + 关键地址
  docs/                   构建报告、历史交接、Open Gate 修复报告、索引
  features/final35/       FINAL35 的 14 个 feature JSON（字节补丁，唯一事实来源）
  features/final40_ogtest/ FINAL40_OGTEST 的 2 个覆盖 feature（05 覆盖 + 15_og_scan）
  patches/base_v3.patch.gz 官方 C5.32 -> v3 底座（C15/C30 预拍）差异补丁
  tools/                  构建/合并/门禁/验证/逆向辅助脚本（Python 标准库）
  maps/                   符号映射、指针表、RAM 地址表、预拍摄映射
  nikon_key.json / sig_z9.json  容器 XOR 表与签名 K8
  src/                    **功能源码与生成器**（C、Python 生成脚本、qmenu、报告；见 dev/src/README.md）
```

稳定工具只带 `patches/final35.patch.gz`；`dev/` 里的 JSON 与源码用于复现/继续开发，不需要随使用者分发。

---

## 2. 环境准备

- Python 3.10+，标准库即可运行所有构建/验证脚本；Windows/Linux/macOS 均可。
- 重新编译预拍摄 payload 需要 zig 0.13 或 clang（aarch64 freestanding）；完整编译参数见 `dev/src/payload/toolchain_build.json`。
- 运行 qmenu 仿真验证需要 WSL/Linux、构建好的 z9-qemu、官方 C5.32、tesseract/PIL（见 `dev/src/qmenu/README.md`）。
- 逆向用 Ghidra 12.2 + pyghidra 或 capstone；加载器为 `ghidra.app.util.opinion.BinaryLoader`，基址按现场分析脚本设置（本仓库镜像的 VA 基准为 `0x40160000`）。

## 3. 镜像格式与内存模型（必读）

### 3.1 容器

- 0x00：20 字节 SHA-1，随后 12 字节保留；body 从 0x20 开始。
- 加密：`plain[i] = cipher[i] ^ T1[i & 0xFF] ^ T2[(i >> 8) & 0xFF] ^ T3[(i >> 16) & 0xFF]`；XOR 表在 `dev/nikon_key.json`。
- body = `[BE32 模块数][BE32 目录长度]` + 每个 32 字节表项（16B 名称、BE32 偏移、BE32 长度、8B 零）+ 模块数据 + 末尾 CRC16（poly 0x1021, init 0, 无反射）。
- 签名：`header[0:20] == SHA1(body || K8)`；Z9 K8 = `aebe03fc95065d70`（Z8 为 `6c12037e6fcec19a`），K8 是模型对称密钥，文件 signed 机制仅用于校验，不防篡改。
- 模块：`ex1990`（boot）、`_tpj01`、`eg1990`（主应用，约 81.8 MB，所有修改都在这里）、`vr1990`、`_gst00`、`li1990`。
- 模块名带版本，例如 `eg1990_053200.bi`、`li1990_053200.bi`。

### 3.2 地址

- `eg_offset` 是相对于 **eg 模块起点** 的偏移，没有额外 32 字节模块头。
- **VA = 0x40160000 + eg_offset**（不是 0x40000000；z9-qemu 与 Fenestra 文档均以 0x40160000 加载 MAIN payload）。
- 只写 eg 模块；`ex` 保持原厂。

### 3.3 可用 cave / 禁止区

`dev/tools/build_all.py --list` 打印 cave 分配与禁止区。关键点：
- 禁止写 `0x40C00000..0x412A817C`（冷启动第二缓冲区/拷贝目标）。
- 冷启动拷贝上界补丁：`eg+0x1029CA8` 与 `eg+0x1029CAC`（两条 mov 改为 `0x40C00000` 上界），`build_all.py` 默认自动补。
- 常用 cave：`0x408D0000`（变形宽银幕）、`0x408E0000`（Log 色彩）、`0x40900000`（字符串池语言表）、`0x409E0000`（H.265）、`0x409F0000`（预拍摄 v2）、`0x40A00000`（像素偏移）、`0x40A80000`（Open Gate）、`0x40B80000`（视频）等。
- 字符串池：语言表 `0x42752600`（29 种语言，步长 0x3214），blob 指针 `0x42DF4AC0`；追加文本必须放在各语言 blob 的最高地址之上（`0x434320B8+`，偏移是 signed int32，不能低于原 blob）。**`0x43E3C48C` 一带是冷启动活内存，写它必挂**。
- 页面/菜单：状态表 VA `0x44D519B0`（1396 项 × 96B），页描述符数组 `0x44D13230`（0x50 步长）；页由 state 项 +0x50 关联。详细机制与工具 `dev/tools/z9pages.py`、`z9strings.py` 见 `dev/docs/HANDOFF_2026-12-22.md`。

---

## 4. 从官方固件到成品：标准构建流程

```bash
# 1) 官方 C5.32 -> base v3 底座（C15/C30 RAW 预拍；历史真机验证）
python3 dev/tools/apply_patch.py /path/Z_9_0532.bin dev/patches/base_v3.patch.gz /tmp/base_v3.bin \
  --expect-sha256 34ada2fefc7d0e3f311d08ab4695168b24457eaddd1a7b211d0954056246edc2

# 2) base v3 + 有序 feature JSON -> FINAL35
python3 dev/tools/build_dev.py /path/Z_9_0532.bin --variant final35 --out /tmp/Z_9_0532.bin
# 期望 SHA-256: d4db760c7bb625fadbe06952b614380f720d4049b3b57b96ce0309d9f1a275d3

# 3) 结构审计（可选但推荐）
python3 dev/tools/verify_image.py --image /tmp/Z_9_0532.bin
```

- `build_dev.py` 会自动应用 base v3 补丁，再调用 `gate.py` 合并 feature、做静态门禁、写出镜像，并校验输出 SHA-256。
- 变体：`--variant final35`（稳定版）；`--variant final40_ogtest`（实验版，输出 `9598a1830ff14d1bc65b02946e9fb0f7203c98ef3ce7fe68f0b7ca91bf5b27f6`）。
- 直接合并任意特征组合：

```bash
# 只检查/合并，不写出：
python3 dev/tools/build_all.py --base /tmp/base_v3.bin --dry-run feature1.json feature2.json
# 写出（报告记录 old/new 字节与 cave 分类）：
python3 dev/tools/build_all.py --base /tmp/base_v3.bin --out /tmp/out.bin --report /tmp/report.json feature1.json feature2.json
```

- `gate.py` 的检查：字符串 id 冲突/登记、build_all dry-run（越界/禁区位/同字节冲突）、出包后版本串 3 次 `Ver.05.32.00`、模块名 `_053200.bi`、header SHA-1、模块 CRC。若从 5.31 底座起步，可加 `--stamp` 把 `Ver.05.31.00` 改为 `Ver.05.32.00`；本仓库以官方 C5.32 为输入，已自带 5.32 版本串，不需要 stamp。

### feature JSON 格式

```json
{
  "name": "feature_name",
  "patch": [
    {"eg_offset": "0x40a94c", "new": "08a086d2", "name": "what_this_byte_does"},
    {"eg_offset": "0x123456", "new": "aabbccdd", "name": "another_site"}
  ]
}
```

- `eg_offset` 为相对 eg 模块起点的十六进制偏移；`new` 为等长替换字节（小端机器码或数据）。
- 每个 feature 内不要重复同一偏移；不同 feature 写同一位置时必须字节相同，否则 `build_all.py` 报冲突。
- 如需要「旧值/理由」可加字段，但构建只读取 `eg_offset`、`new`、`name`。
- 写分支跳转时优先用 `dev/tools/asm64.py` 生成/检查指令编码；不要手写错 `movn` 立即数（曾把 `-0x50` 错写成 `-0x4d`）。

---

## 5. 功能实现地图（FINAL35 / FINAL40_OGTEST）

| 功能 | feature JSON（`dev/features/final35/`） | 源码/生成器（`dev/src/`） | 机制与备注 |
|---|---|---|---|
| Open Gate N-RAW 菜单行 | 01–05 | `features/og_slots/`、`features/framesize_og_labels/` | 克隆 Frame size 页（行 80 行→83 行），行 80–82 追加 8.3K 3:2；参数表在 cave `0x40AF3500`，页记录 `0x40AF3400`；FINAL35 的参数/摘要扫描有 bug，见第 6 节 |
| H.265 五档 | 06（`h265_prores_vft34`+H.265 相关） | `features/h265_fix/` | VFT 17 行；新行 item 0x30C4..0x30C8 → tier 1..5；S_SUB `0x40B70000` 写设置 0x06000F0E；S_RATE `0x40B70100` 按 tier 在 cave 0x40B72000 的 5 张 45×36 码率表选表（220/147/102/45 缩放）；stock H.265 10-bit 行强制 tier=0 |
| ProRes 422 LT/Proxy | 06 / 08 / 09 | `features/prores_select/` | VFT 新增行 item 0x30CA/0x30CB；S_SUB 写 grade 设置 0x06000F0D（3=LT，4=Proxy），format 仍 4；prores_ui_row 修复当前行高亮；prores_core 改封装 fourcc（apcs/apco）、sample entry、码率表、解析器；**编码核心未改，真机实际码率仍约 910 Mbps（HQ）** |
| Log 三档 | 07 | `features/logtone/` | 设置 0x06000F32 + RAM 状态字节 0xA0FFFD300（1=N-Log，2=S-Log3，3=Log3G10）；5 个成像钩子接管曲线/矩阵；**仅当次开机有效**（持久化导致冻结已停用）；容器元数据仍 bt709 |
| 五类 AF 优化模型 | 13 / 14 | `features/af_models/` | 7 组等长替换模型数据（人物/动物/鸟/车/飞机 + 2 个 QDATA），不改推理代码；真机 5/5 出框 |
| 4.1K 3:2 标签 / 几何 | 11 / 12 | `features/nraw41k32/`、`features/k41_32/` | N-RAW / ProRes RAW 的 4.1K 3:2 行标签与码率表修改；真机未验证 |
| 预拍摄闪存修复 | 10 | `features/precap_flash/` | 抑制预拍 604/605/606/6F10 通知、commit#1 门控；必须与整套特征同包 |
| v3 底座（C15/C30 预拍） | `dev/patches/base_v3.patch.gz`（非 features JSON） | `payload/` | 由 Z8 预拍摄 payload 重定位到 Z9 并链到 `0x408C2570` 一带（见 base 补丁与 payload 报告）；FINAL35 的 build_all 已扩展 copy bound 至 0x40C00000 |

各功能的详细报告在对应 `dev/src/features/*/REPORT.md` 或 `dev/src/payload/`。

---

## 6. 案例：FINAL40_OGTEST Open Gate 修复（完整流程）

1. **真机症状**：选 `[FX] 8256×5504 30p` 退出重进跳回 `8256×4644 30p`；NEV 仍 16:9。
2. **确认写入哪个设置**：反汇编 handler `0x40567d78`：
   - 读 format 设置 0x06000F06，按跳表 `0x41FFB920[fmt-1]` 选择设置 ID 数组；
   - N-RAW 是 **format=6**，使用 `0x05000F5A`（frame size，RAM `0xA03F31D5C`）和 `0x05000F5C`（frame rate，RAM `0xA03F31D64`）；
   - 从参数表取 `param+12` 作为 size，`param+8` 作为 fps。
3. **发现参数错误**：新增行 80–82（3:2 30/25/24p）的参数是 `(format=7, fps=4/5/6, size=6)`；`format=7` 错（N-RAW 为 6），`size=6` 与 16:9 8.3K 相同。
4. **验证 setter 接受 size=7**：先只改 size=7，qemu 探针看到 `nsize=7`；但摘要/页高亮不认可，说明还有第二个扫描参数表的逻辑。
5. **定位两个摘要函数**：
   - `0x4056a8a0`（Frame size 行摘要）扫描 `0x41FFBEB8` 的 80 条参数表；
   - `0x40564220`（VFT 摘要）同样扫描该表 80 条；
   - 他们需要把参数表基址从 `0x41FFBEB8` 改到 cave `0x40AF3500`，条数 80→83。
6. **修复**：
   - `dev/features/final40_ogtest/05_og_slots_menu.json`：行 80–82 的 `format=7→6`、`size=6→7`；
   - `dev/features/final40_ogtest/15_og_scan.json`（6 个立即数，VA 对应 eg_offset）：
     `0x40a94c/0x40a954`、`0x40a980`、`0x4042c0/0x4042c4`、`0x4043a8`；
   - 生成器：`dev/src/features/ogfix/mk_ogfix.py`（`--check` 校验与已存 feature 一致）。
7. **qemu 验证**：`ogfix3` 运行中，选择后 `nsize=7, nfps=4`，返回视频菜单摘要显示 `8.3K 30p`，重开 Frame size 页高亮停在 `[FX] 8256×5504 30p`（摘要不区分 3:2/16:9）。
8. **真机待验证**：设置是否保持、NEV 是否 3:2 8256×5504、16:9 8.3K 30p 是否仍可用；若失败需继续移植 Z8 的 Open Gate 取景/编码路径。

完整报告见 `dev/docs/OPEN_GATE_OGFIX_2026-12-23.md`。

---

## 7. 验证方法

### 7.1 静态验证（每版必做）

```bash
python3 dev/tools/build_dev.py <official> --variant final35 --out /tmp/Z_9_0532.bin
python3 dev/tools/verify_image.py --image /tmp/Z_9_0532.bin
```

- `build_dev` 会做 gate.py 全部门禁并对照 EXPECT 哈希；`verify_image` 做容器/CRC/签名/版本串检查。
- 用 `--payload`、`--report` 可进一步比对预拍 payload 与分支落点（见脚本帮助）。
- 不要只看源码；**最终以 JSON 字节补丁 + 输出哈希为准**。

### 7.2 仿真验证（qmenu + z9-qemu）

- 环境：WSL/Linux；`dev/src/qmenu/` 是原开发机的 qmenu 副本，路径为硬编码，按 README 调整；需要已构建的 z9-qemu 与官方 C5.32/带补丁镜像。
- 运行基本用法：

```bash
python3 qmenu/qmenu.py run --image <z9_image.bin> --out <new_dir> \
  --actions 'menu,menu,menu,left,left,down,right,down*5,ok' \
  --ocr --gap-seconds 0.6 --probe 'format=0xA03F31AFC,grade=0xA03F31B18,tier=0xA03F31B1C'
```

- 导航配方（在 1024×682 菜单上）：
  - 视频菜单：`menu,menu,menu,left,left,down,right`；
  - 打开 Video file type：再 `down*5,ok`；
  - 打开 Frame size/frame rate：`down*6,ok`（VFT 内需先 left 回视频菜单，或直接在主菜单进入）；
  - 选择后按 OK 会弹原厂确认框，需再 OK 确认；返回 VFT 按 left 回视频菜单。
- 探针：`--probe NAME=0xADDR,...`，值写入 `run/menu_dump.json` 的 `steps[].observation.values`。地址必须落在已映射 RAM，否则 guest 的 Z9_UNKNOWN 会毒化整次运行；常用：0xA03F31AFC(format)、0xA03F31B18(grade)、0xA03F31B1C(tier)、0xA03F31D5C(N-RAW size)、0xA03F31D64(N-RAW fps)、0xA03F31AEC/0xA03F31AF0/0xA03F31C10..(其它格式)。
- qmenu 边界：无法进入 movie 录制模式/写卡调度/连拍张数；释放模式字基本写不了；只适合验证菜单、设置槽、页面跳转与显示；不要用它证明「录制生效」。
- 真机结论必须另外采集：录制文件 fourcc/尺寸/码率、崩溃/冻结现象、冷启动/重进菜单截图。

### 7.3 证据标准

- 汇报时明确标注：**真机已验证 / 仅 qemu / 仅静态 / 未验证**。
- 记录输入、输出 SHA-256 与关键截图/日志路径；失败尝试也要记录（见第 8 节）。
- 真机刷写前必须得到用户明确确认；不要擅自让用户当小白鼠。

---

## 8. 失败教训（不要再踩）

1. **S_LABEL 破坏 caller x0**（FINAL29）：VFT/Frame size 页真机冻结；必须保存/恢复所有 caller-saved 寄存器，不能只恢复自己用的。
2. **ProRes 自建子页 + 关闭/刷新序列**（FINAL28–33）：写 format=4 并走 stock 的关闭/刷新会导致录制规格冻结/重启；FINAL35 只写 grade 侧信道 + 用 stock 行，避免合成 format 变化；代价是 LT/Proxy 不是真编码档位。
3. **Log 持久化 text_w 占位地址未替换**：空指针读导致 VFT 冻结；FINAL35 停用持久化，Log 仅当次开机有效。
4. **S_ROWLBL 运行时改行表**：确认框后挂死；不要动态改行标题/行表，改静态标签或摘要钩子。
5. **S_ENTRY 当前行高亮**：VFT 重开时光标按 special entry（S_ENTRY/format/grade）决定；仅改 format 或 item 不够，FINAL35 增加了 prores_ui_row。
6. **字符串池**：冷启动 arena 不是随便可写的零区；`0x43E3C48C` 附近写必挂；文本放 blob 之上，语言表指向新偏移。
7. **cold-start copy bound**：不放开 0x40C00000 上界，cave 0x40A8+ 的补丁代码不会被拷贝，表现为代码不生效或花屏；但不要写 0x40C00000..0x412A817C 本身。
8. **地址基准**：VA 基准是 0x40160000；不要把 Z8 地址或 0x40000000 当基准；不确定的 Z9 槽位保持 Z9 原值，不要用 Z8 语义猜。
9. **movn 立即数**：手写 ARM64 时检查 `movn/sub/cmp` 编码（如 `-0x50` 是 `0x928009F5`，`-0x53` 是 `0x92800A55`）。
10. **设置槽位混淆**：0x06000F0E 的 RAM 单元是 0xA03F31B1C（item 14），不是 0xA03F31B14（item 12）；写错槽位会得到「像生效但实际无效」的假结论。
11. **qemu/真机差异**：qemu 能验证设置写入与页面高亮，但无法证明录制编码/文件尺寸/稳定性；Open Gate size=7 必须真机录 NEV 才能确认。

---

## 9. GitHub 发布与版本管理

- 稳定仓库只保留一个工具版本（当前 v2.1.0 / FINAL35）；**不要**把实验版（FINAL40_OGTEST / HN35 / HN48 / 744 变体）混进稳定工具或 release。
- 发布包只带补丁/脚本/文档，不带官方固件，不带 `.bin`（dev 中也只有`precapture_z9.bin`这类自研 payload）。
- 更新顺序（原维护者流程）：
  1. 本地跑 `build_dev.py`/`gate.py`/`verify_image.py` 并核对 SHA-256；
  2. 同步 JSON、源码、docs、README/manifest、patch 与哈希；
  3. 通过 GitHub API（token 保存在本地，不入库）用 Git Data API 提交 main（树中含 55+ blobs；旧版直接 push 常超时）；发布 release 用 API 创建 tag/release，再用 `curl.exe` 上传 zip 资产（资产名/说明保持该 release 一致）；
  4. 校验 GitHub 上 README/tree/资产哈希与本地一致；
  5. 若只更新文档/源码，不改 release 资产、不改稳定工具输出哈希。
- Token/密钥不入库；官方固件不提交；发布前检查 `git status`/文件列表无大文件（`.bin` 与 `__pycache__` 不入库）。

---

## 10. 文件索引（常用）

| 路径 | 用途 |
|---|---|
| `dev/tools/build_dev.py` | 官方 C5.32 → FINAL35 / FINAL40_OGTEST 一键复现（含哈希断言） |
| `dev/tools/build_all.py` | 合并 feature、cave 分类、copy-bound、禁区位/冲突检查 |
| `dev/tools/gate.py` | 字符串 id / dry-run / 出包后断言门禁 |
| `dev/tools/apply_patch.py` | 应用 base_v3.patch.gz |
| `dev/tools/verify_image.py` | 容器/CRC/签名/版本串结构审计 |
| `dev/tools/decrypt_firmware.py` / `repack_firmware.py` | 容器加解密/重打包/签名（工具内部依赖） |
| `dev/tools/asm64.py`、`z9pages.py`、`z9strings.py` | ARM64 编码辅助、页面/字符串分析 |
| `dev/src/payload/` | 预拍摄 payload C 源码与编译/重定位脚本 |
| `dev/src/features/*/` | 各功能生成脚本与报告 |
| `dev/src/qmenu/` | qemu 菜单自动化测试 |
| `dev/features/final35/` | FINAL35 字节补丁（01–14） |
| `dev/features/final40_ogtest/` | FINAL40_OGTEST 覆盖补丁（05 + 15） |
| `dev/maps/` | 符号/指针/RAM 映射 |
| `dev/docs/HANDOFF_2026-12-22.md` | 2026-12-22 历史交接（地址/结构/失败记录最全） |
| `dev/docs/OPEN_GATE_OGFIX_2026-12-23.md` | FINAL40_OGTEST Open Gate 修复报告 |

---

## 11. 给下一任开发者的最短路径

1. 先读 `dev/docs/HANDOFF_2026-12-22.md` 第 2/4/5/6/10 节，了解 FINAL35 哪些真机通过、哪些失败。
2. 跑一次 `build_dev.py ... --variant final35` 与 `verify_image.py`，确认环境与哈希。
3. 想改功能：先找对应 feature JSON 与 `dev/src/features/*` 报告，理解机制和失败边界；用 `build_all.py --dry-run` + `gate.py` 检查；必要时用 `asm64.py` 生成机器码。
4. 改完先在 qmenu 验证菜单/设置行为；需要真机时把镜像、变更说明、回退方案、待测项写清楚，交给用户确认后再刷。
5. 只有用户确认的真机结论才写进 README 的「真机测试结果」；未验证的只放 dev 文档/实验版。

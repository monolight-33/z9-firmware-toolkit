# FINAL40_OGTEST — Open Gate 3:2 菜单保持修复

状态：**实验测试版**，未合并进 GitHub 稳定发布（稳定版仍为 FINAL35）。

## 问题

FINAL35 真机上，Video file type = N-RAW → Frame size/frame rate 里可以选中
`[FX] 8256×5504 30p`，但退出再进会跳回 `[FX] 8256×4644 30p`，录出的 NEV 仍为 16:9。

## 根因

N-RAW 采用独立的 frame-size / frame-rate 设置：
- frame-size 设置：`0x05000F5A`（RAM 0xA03F31D5C）
- frame-rate 设置：`0x05000F5C`（RAM 0xA03F31D64）

菜单 handler `0x40567d78` 在 N-RAW (format=6) 下从参数表读取 `param+12` 作为 size、`param+8` 作为 fps。
FINAL35 新增的 3:2 行（行 80–82）参数写成了：

```
(key=12480, format=7, fps=4, size=6, D=0, f5=5698)   // 30p
```

- `format=7` 不是 N-RAW；N-RAW 是 `format=6`。
- `size=6` 与 16:9 8.3K 30p 完全相同，因此选中 3:2 行写进去的设置等价于 16:9 30p；
  退出重进自然回到 `8256×4644 30p`。

同时，两个扫描参数表的摘要函数只扫描原厂 80 条并指向旧参数表（`0x41FFBEB8`）：

- `0x4056a8a0`（Frame size 行摘要）在 `0x4056a94c/0x4056a954` 取 base，在 `0x4056a980` 设循环计数（原 `-0x50`）。
- `0x40564220`（VFT 摘要）在 `0x405642c0/0x405642c4` 取 base，在 `0x405643a8` 比较上界（原 `0x790`）。

## 修复

1. `dev/features/final40_ogtest/05_og_slots_menu.json`：
   - `cave_menu_params_83` 的索引 80–82：`format 7→6`、`size 6→7`；
   - 其余行与 FINAL35 相同。
2. `dev/features/final40_ogtest/15_og_scan.json`（6 个立即数）：
   - `0x40a94c <- 08a086d2`、`0x40a954 <- e815a8f2`（base → 0x40AF3500）
   - `0x40a980 <- 550a8092`（循环计数 `-0x50 → -0x53`）
   - `0x4042c0 <- 1aa086d2`、`0x4042c4 <- fa15a8f2`（base → 0x40AF3500）
   - `0x4043a8 <- ff621ff1`（上界 `0x790 → 0x7D8`）

## 构建

```bash
python3 dev/tools/build_dev.py /path/Z_9_0532.bin --variant final40_ogtest --out /tmp/Z_9_0532.bin
# 期望 SHA-256: 9598a1830ff14d1bc65b02946e9fb0f7203c98ef3ce7fe68f0b7ca91bf5b27f6
```

或直接使用 release 目录里的 `Z_9_0532.bin`（`D:\z9proj\release_FINAL40_OGTEST`）。

## qemu 验证结果

`ogfix3` 运行（44 步，actions: menu×3,left×2,down,right,down×5,ok,up×6,ok,ok,down,ok,down×19,ok,ok）：

- step 42 ok 后：`nsize=7, nfps=4`；
- 返回视频菜单：Frame size 行摘要显示 `8.3K 30p`；
- step 43 重开 Frame size 页：黄色高亮停在 `[FX] 8256×5504 30p`。

摘要不区分 3:2/16:9（仍显示 8.3K 30p），判断是否选中 3:2 要看 Frame size 页的高亮行。

## 真机待验证

1. 选 `[FX] 8256×5504 30p` → 退出重进是否高亮保持；
2. 录一段 N-RAW，NEV 是否真正 3:2 8256×5504（此前写入的是 size=6，本次第一次真正写 size=7）；
3. 16:9 8.3K 30p 是否仍正常；
4. 若真机仍跳回或文件仍 16:9，说明 Z9 真机设置服务拒绝 size=7 或缺少 3:2 录制路径，需要继续移植 Z8 Open Gate 的取景/编码钩子。

# FINAL40_OGTEST — Open Gate 3:2 菜单保持修复（2026-12-23）

状态：实验版；**未真机测试**；稳定工具仍为 FINAL35（release v2.1.0）。

## 1. 真机症状

- 真机（FINAL35）Video file type = N-RAW；Frame size/frame rate 页可选 `[FX] 8256×5504 30p`。
- 退出重进 Frame size 页跳回 `[FX] 8256×4644 30p`。
- 录出的 NEV 为 16:9（8268×4652），不是 3:2。

## 2. 根因

N-RAW 使用独立设置：
- frame size：设置 0x05000F5A → RAM `0xA03F31D5C`
- frame rate：设置 0x05000F5C → RAM `0xA03F31D64`

菜单 handler `0x40567d78` 按 format 从 `0x41FFB920[fmt-1]` 选设置 ID 数组；N-RAW 是 **format=6**，使用上面的 0F5A/0F5C；并取 param+12 为 size、param+8 为 fps。

FINAL35 新增的 3:2 行（行 80–82）的参数为：

```
(key=12480, format=7, fps=4, size=6, D=0, f5=5698)  # 30p
(key=12481, format=7, fps=5, size=6, D=0, f5=5697)  # 25p
(key=12482, format=7, fps=6, size=6, D=0, f5=5696)  # 24p
```

- `format=7` 不是 N-RAW（format=6）；
- `size=6` 与 16:9 8.3K 相同，所以写入设置后等价于 16:9 30p，退出重进回 `8256×4644 30p`。

第二个问题：两个摘要函数仍扫描旧参数表基址 `0x41FFBEB8` 的 80 条：
- `0x4056a8a0`（Frame size 行摘要）：
  - `0x4056a94c/0x4056a954`：base `0x41FFBEB8`；
  - `0x4056a980`：`mov x21,#-0x50`（80 条）。
- `0x40564220`（VFT 摘要）：
  - `0x405642c0/0x405642c4`：base `0x41FFBEB8`；
  - `0x405643a8`：`cmp x23,#0x790`（80 条）。

## 3. 修复（feature 字节）

`dev/features/final40_ogtest/05_og_slots_menu.json`（相对 FINAL35 覆盖）：
- `cave_menu_params_83` 参数表 83×24 B 的索引 80–82：`format 7→6`、`size 6→7`。

`dev/features/final40_ogtest/15_og_scan.json`（6 条）：

| eg_offset | 新字节 | 含义 |
|---|---|---|
| 0x40a94c | `08a086d2` | size 摘要 base 低指令（→0x40AF3500） |
| 0x40a954 | `e815a8f2` | size 摘要 base 高指令 |
| 0x40a980 | `550a8092` | `mov x21,#-0x53`（83 条） |
| 0x4042c0 | `1aa086d2` | VFT 摘要 base 低指令 |
| 0x4042c4 | `fa15a8f2` | VFT 摘要 base 高指令 |
| 0x4043a8 | `ff621ff1` | `cmp x23,#0x7d8`（上界 83 条） |

生成器：`dev/src/features/ogfix/mk_ogfix.py`；`--check` 结果：
`OK: final40_ogtest feature files match the transformation`。

## 4. 构造与哈希

```bash
python3 dev/tools/build_dev.py <official_Z_9_0532.bin> --variant final40_ogtest --out /tmp/Z_9_0532.bin
# gate PASS；输出 SHA-256:
# 9598a1830ff14d1bc65b02946e9fb0f7203c98ef3ce7fe68f0b7ca91bf5b27f6
# eg payload SHA-256:
# 94a5e8bfd843f7687f3e5434e94de9e2c6afe8a3852508e2c06d578ffb726852
```

verify_image.py 通过：41 patches（25 branch + 25 land payload），3×Ver.05.32.00。

## 5. qemu 验证

运行：`/root/qmenu/runs/ogfix3`，44 步：
`menu,menu,menu,left,left,down,right,down*5,ok,up*6,ok,ok,down,ok,down*19,ok,ok`
（VFT 选 N-RAW → 确认 → 打开 Frame size → 下到第 20 个可见项 = 行 80 → OK 选择 → OK 返回 → 再 OK 重开）。

结果：
- step 42 ok 后：`fmt=6, nsize=7, nfps=4`；
- 视频菜单 Frame size 摘要显示 `8.3K 30p`；
- step 43 重开 Frame size 页高亮停在 `[FX] 8256×5504 30p`。

摘要只显示 8.3K 30p，不区分 3:2/16:9；要确认是否选中 3:2 需看 Frame size 页高亮行。

## 6. 真机待测清单

1. 选择 `[FX] 8256×5504 30p` → 退出重进是否保持高亮；
2. 录 N-RAW：NEV 是否真正 3:2 8256×5504（此前写 size=6，本次是第一次写 size=7）；
3. 16:9 8.3K 30p 是否仍正常；
4. 若仍跳回/仍 16:9：说明真机设置服务拒绝 size=7，或 Z9 缺少 3:2 N-RAW 录制/取景路径，需继续移植 Z8 Open Gate 的取景与编码相关钩子。

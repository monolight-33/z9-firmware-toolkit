# FINAL38 — HN48 Detection 60/s（半按门控版，实验）

**日期**: 2026-12-18  
**底座**: FINAL37（FINAL36 + HN48 always-on），本次把 HN48 selector 桩替换为带 session 门控的版本。  
**性质**: 实验版，真机未验证；替换 FINAL37 的主包（FINAL37 的 always-on 版建议不再刷）。

## 1. 为什么改门控

- FINAL37 的 HN48 是 always-on：开机第一次 selector 调用就会替换状态。Z8 上游 q6/q7 在同样无门控的情况下出现过启动后崩溃，q8 才加入 session 门控。
- Z9 没有 Z8 的 RAW extras 设置字节 0xA03D732A6 bit3/bit7，也没有 Z8 的持久 RAM alias 0x40A32F00。本版用最小自包含门控：
  - RT 结构放在 DDR 暂存区 `0xA0FFFD320`（32 B，与已验证可读写的 log 状态 `0xA0FFFD300` 同页；magic `0x38344e48`='HN48'，active 在 +4，seen(u64) 在 +8）。
  - cave `0x409F8800` 336 B；hook 仍在 eg 偏移 `0xF9FD98`（VA `0x410FFD98`），原 selector 调用 `bl #0x410FFAA0` 改为 `bl #0x409F8800`。
  - 每次调用先转调原厂 selector `0x410FFAA0` 取得状态 st：
    - 未激活：原样返回 st；只有 st 属于半按/连拍状态 `0x206/0x207/0x218/0x21C/0x20B/0x20C` 时置 active=1、记录 cntvct，该次仍返回原厂状态，下一次开始替换。**取景状态 0x209 不会触发激活**。
    - 已激活：检查计数器未回退且距上次调用 ≤ 2 秒（`cntfrq_el0 × 2`）；不满足则清 active 并回到原厂；满足则更新 seen 并按映射表替换状态。
    - 映射表与 FINAL37 相同：`0x206/0x207/0x20B/0x20C→0x208`、`0x209→0x20A`、`0x218/0x21C→0x219`、`0x210→0x211`，其余不变。
  - 进入菜单/回放超过 2 秒没有 selector 调用，或计数器回退（重新上电）后自动回到原厂；下一次半按/连拍状态再激活。

## 2. 与 Z8 正式版的差异

- Z8 用 CSC 半按事件 `0x0408001A` 激活；Z9 本版没有改 CSC handler，而是从 selector 返回的半按/连拍状态推断激活。好处是不用冒险改事件分发/注册；代价是半按触发比 CSC 事件略晚（首个状态调用仍为原厂），且若 Z9 存在非半按路径也返回这些状态，会提前激活。
- 无菜单开关（Z9 没有等价设置位），默认启用；要关闭只能用不含 `hn48_det60_gated` 的构建。
- 不保留 Z8 的 RT 持久 alias；RT 清零由 magic 校验保证，计数器回退也会清 active。

## 3. 离线验证

- Unicorn 桩逻辑测试（`port/af_opt/hn48_gate_test.py`，模拟 selector 与计数器）：PASS——冷启动 inactive、首次 arm、完整 swap 表、2 秒超时、计数器回退、超时后重新 arm、x19–x28/SP/x29/x30 保持。
- `port/gate.py`：PASS（FINAL38 主包；仅字符串 id 3263–3265 warning）。
- `port/verify_image.py`：PASS，41 patches（25 branch + 16 immediate），3×`Ver.05.32.00`。
- qemu 启动（`/root/qmenu/runs/f38-boot`，menu×3，gap 2.0）：3 步 ok，正常进入 PHOTO SHOOTING MENU。
- qemu ProRes 回归（`/root/qmenu/runs/f38-prores`，19 步 ok，动作 menu,menu,menu,left,left,down,right,down*5,ok,up*3,ok,ok,ok）：选 ProRes 422 LT 后 step16 `format=4`、`grade=3`；重开 VFT 黄条在 ProRes 422 LT；不卡。
- **HN48 的 60/s 效果与门控在真机上是否按预期激活，qemu 无法验证**（qemu 不能触发真实主体检测/AF）。

## 4. 产物与 SHA256

| 文件 | 说明 | container sha256 |
|---|---|---|
| `Z_9_0532.bin` | **FINAL38 主包**（FINAL36 + HN48 门控版） | `0b90858664207ca70aa23c05fccf75d30dbc7855bf2018044cac7c6d760d753c` |
| `Z_9_0532_det60_gated_744v3cal.bin` | FINAL38 + 744 V3_CAL 模型（备选） | `e2ec07a8952f5366d157436299c98f0be93e5f77c317ef705f0e5bd10d0f3e41` |
| `Z_9_0532_det60_gated_744v3.bin` | FINAL38 + 744 V3 模型（备选） | `931d47f45b6b8195ef8b45ae86994cb11510977b275953c2489caf16f8d576cf` |

- 主包 eg payload sha256：`aa6a8afb02e258486d5ea550c9f75478a15f030a3344a223280d5b3f1decfe80`；header SHA-1 `2a4570ce0291f623d6b0b98b8117c8aee9ec1cde`。
- 源码/脚本：`port/af_opt/hn48_gate.S`、`hn48_gate.bin`、`hn48_gate_test.py`、`mk_hn48_gated_feature.py`；feature `port/af_opt/features/hn48_det60_gated.json`。
- FINAL37 已上传 NAS（releases/FINAL37_DET60_2026-12-18）；本 FINAL38 另行归档并上传。

## 5. 风险与回退

- 仍是实验版：门控只保证“开机未半按前不改状态、菜单/回放 >2s 回原厂”；不能证明 half-press 状态集完备、cntvct 访问在真机各路径安全、或 60/s 下 AF/追焦/发热稳定。
- 仍影响 C30/C60/C120、无半按 viewfinder（激活后 2 秒内/持续 live view 期间）、S 单张与 CH/C20 拍照前帧、未知 `0x210/0x211`。
- 如果真机出现启动异常、AF 异常或发热，回退：
  - `D:\Z9_firmware\01_推荐刷机_FINAL27_AF\Z_9_0532.bin`
  - `D:\Z9_official_5.32\Z_9_0532.bin`（sha256 `2f13e75d38cd5b65da5b1f21a7828bc8a65ab17dc4c1b435b040ee62d2ed1d81`）
- ProRes LT/Proxy 实机码流、HN35 缓冲续拍、Log 持久化仍未真机验证。

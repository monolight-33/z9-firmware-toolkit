# FINAL35 交付说明（2026-12-16）

## 为什么有这一版
用户刷 FINAL34 后确认：Log 持久化确实是之前一进 Video file type 卡死的原因（已搁置，不再持久化）；但选 ProRes 422 LT 时「按 OK 后自动返回 HQ」。
根因：原厂 VFT 进入时的当前行函数 0x40564628 只按 format 值映射行（format=4 → item 0x30B6 = 原厂 ProRes HQ 行），不看 grade。所以选择 LT 其实已写入 format=4、grade=3，但重新打开 VFT 页时高亮回到 HQ 行，看起来像没选中。

## 改动（相对 FINAL34 只加一组）
- 新增 `port/prores_select/features/prores_ui_row.json`（3 patches）：
  1. 0x40564628（eg 0x404628）`bl getter` 改为 `bl 0x40B70200`（S_ENTRY 168 B）；
  2. 0x4056462C（eg 0x40462c）`sub w8,w0,#1` 改为 `b 0x40564654`（跳过原厂只按 format 的行映射）；
  3. cave `0x40B70200`：读 format 0x06000F06；
     - format==3：读 tier 0x06000F0E，1..5 → item 0x30C4..0x30C8（H.265 100/60/45/30/20%），否则回原厂表；
     - format==4：读 grade 0x06000F0D 低 3 位，3 → item 0x30CA（ProRes 422 LT 行），4 → item 0x30CB（Proxy 行），其余回原厂表（HQ 行 0x30B6）；
     - 其它 format 回原厂表 0x41FFE510。
- 保留 FINAL34 全部其它内容：VFT 17 行（stock 10 + ProRes LT/Proxy + H.265 五档）、prores_core（S_FOURCC/S_RATE/S_PARSE 钩子）、h265_prores_vft34（S_SUB 264 B、S_RATE @0x40B70800）、非持久化 log_tone、Open Gate、4.1K 3:2、AF 模型等。
- 不包含 log_tone_persist（Log 持久化搁置）。

## 产物
- 文件：**Z_9_0532.bin**（101,846,611 B，= `port/af_models/Z_9_0532_final35.bin`）
- container sha256：`d4db760c7bb625fadbe06952b614380f720d4049b3b57b96ce0309d9f1a275d3`
- eg payload sha256：`9cfbd759cccdb1fa5a0505790c04bf89e3afaca8c17f48032e96645700c3eeb4`
- header SHA-1：`413aea37da117c8eb8c62e99374e75832229a722`
- 底座：port/base/v3.bin

## 离线验证（qemu）
- verify_image PASS：41 patches=25 branch+16 immediate，25 branches land in payload，3×Ver.05.32.00。
- `f35-lt-reopen`（19 步 ok，actions menu,menu,menu,left,left,down,right,down*5,ok,up*3,ok,ok,ok）：step16 选 LT → format=4、grade=3；17 确认回视频菜单；18 重开 VFT → 黄条停在 **ProRes 422 LT** 行。
- `f35-proxy2`（18 步 ok，actions 同上但 up*2 选 Proxy）：step15 → format=4、grade=4；17 重开 VFT → 黄条停在 **ProRes 422 Proxy** 行。
- `f35-h265-60`（19 步 ok，actions down*3 选 60%）：step16 → format=3、tier=2；18 重开 VFT → 黄条停在 **H.265 60%** 行。
- （继承 FINAL34）Frame size 页在 ProRes/H.265 10-bit 下正常打开；Log settings 子页正常。

## 已知限制/未证
- 真机未验：本版只修「选中后重开跳回 HQ」的 UI 当前行；S_FOURCC/S_RATE/S_PARSE 钩子是否让编码器真正录出 LT/Proxy 码流仍需真机录一段验证。
- 视频菜单摘要仍是 format 级（显示 ProRes，不显示 LT/Proxy）；VFT 页行本身与重开高亮已正确。
- 如果真机仍录出 HQ 编码的 LT 文件，下一步要查编码器档位（Z8 原厂有 [x23,#0x68] 类型字段一类的入口，Z9 原厂没有），不属于本版。
- Log 持久化放弃；Log 三档仍可本次开机内选择使用，元数据/View Assist 未做。
- 回退：D:\Z9_official_5.31\Z_9_0531.bin 或 D:\Z9_firmware\01_推荐刷机_FINAL27_AF\Z_9_0532.bin。
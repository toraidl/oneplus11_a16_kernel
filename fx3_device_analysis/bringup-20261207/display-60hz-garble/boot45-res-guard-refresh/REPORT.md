# Find X3 boot-45：分辨率切换保护 + 60/120 Hz 全 modeset 合并候选

Boot-44 只修复了**同分辨率**的 60 ↔ 120 Hz 切换。实机复测（2026-12-08）
确认另一条路径仍有问题：FHD+ ↔ QHD+ 换分辨率时出现不到 1 秒花屏。

本候选把两条修复合入同一个 `msm_drm.ko`，基线仍是 boot-41：

| 补丁 | 作用 |
|---|---|
| `0010-dms-fps-idle-and-te1-fix.patch` | boot-41 的 TE1/空闲 DMS 修复（基线已含） |
| `0012-s6e3hc3-resolution-switch-guard.patch` | 分辨率变化时，在第一条 panel 命令前 `usleep_range(8000, 8100)`，复刻 SM8250 4.19 的 `udelay(8000)` 保护 |
| `0013-s6e3hc3-60-120-full-modeset.patch` | 同分辨率 60/120 走标准关屏/开屏，不再原地改时序 |

两个补丁改的是不同文件不同函数（`dsi_display.c` 与 `dsi_drm.c`），无冲突。

## 构建

```sh
bash build-module.sh .
python3 pack-boot45.py --candidate-dir .
sha256sum -c SHA256SUMS
```

`build-module.sh` 复用 boot-43 的构建流程（`ref-baseline` + 0004/0005/0006/0007
+ 0010），额外顺序应用 0012、0013。

## 离线校验（validation.json）

| 门 | 结果 |
|---|---|
| vermagic / depends / name | 全部匹配 |
| exports / export CRCs | 与 boot-41 一致 |
| imports / import CRCs | 与 boot-41 一致 |
| 未解析符号 / CRC 失配 | 0 / 0 |
| CFI (`__cfi_check`) / 已 strip | 是 / 是 |
| 标记 `resolution switch to` | 存在，且基线不含 |
| 标记 `full modeset for` | 存在，且基线不含 |
| ramdisk 变动条目 | 仅 `lib/modules/5.15/msm_drm.ko` |

| 项 | 值 |
|---|---|
| 镜像 | `boot-integrated-45-res-guard-refresh.img` |
| SHA-256 | `e706f0f91db140dfced0bef11d91786d4cacdeb9237d6d7e812a5156c5606788` |
| 大小 / 页数 | 91,033,600 B / 22,225 × 4096 |
| 模块 SHA-256 | `6ecc42821b3a732732edc77557ddc6c586be1c55beca057f14ae420f4a139dcc` |
| 分区余量 | 9,629,696 B |

## 实机验收步骤

1. 备份当前 boot（boot-44）后按 22,225 页写入并回读校验。
2. 固定 FHD+，来回切 60 ↔ 120 Hz 3–5 轮：应只有短暂黑屏，无花屏。
3. 固定 60 Hz，来回切 FHD+ ↔ QHD+ 3–5 轮：应无花屏、无残留条纹。
4. 60 Hz + QHD+ 下再切 120 Hz 组合各 1–2 轮。
5. 首次异常（花屏/卡死黑屏/`fifo_first`/`Command transfer failed`/`PANEL_DEAD`）
   立即停手并保留日志。

期望日志：

- 分辨率变化：`FX3 S6E3HC3 resolution switch to <w>x<h>: wait 8 ms`
- 同分辨率 60/120：`FX3 S6E3HC3 full modeset for <a> -> <b> Hz`

## 回滚

```sh
dd if=/data/local/tmp/fx3/boot44-backup.img of=/dev/block/by-name/boot bs=4096 conv=fsync
```

（boot-44 备份哈希 `9e3e5a224db4c4bfbc4f7d68658cb92a263ca4e7af8c44d8dc2278fbb6c8b08f`；
更早的 boot-41 全量备份为 `7ade2a45…`。）

## 实机结果（2026-12-08）

刷写：boot-44 全量备份 `9e3e5a22…` → 22,225 页写入 → 回读哈希
`e706f0f9…` 一致 → 重启，`5.15.197-o-g5f6c469e916c-dirty` 正常启动。

### 60/120 Hz（0013 生效）

与 boot-44 一致：走全 modeset（关屏/开屏），黑屏约 407–487 ms，
无花屏。此路径未被 boot-45 改变。

### 分辨率切换（0012 生效，但仍不完整）

两次切换（1080×2412 → 1440×3216 → 1080×2412）都命中了保护：

```
[357.506860] dsi_display_enable: FX3 S6E3HC3 resolution switch to 1440x3216: wait 8 ms
[469.952618] dsi_display_enable: FX3 S6E3HC3 resolution switch to 1080x2412: wait 8 ms
```

- DSI 错误（`PANEL_DEAD` / `Command transfer failed` / `fifo_first` /
  `dsi timeout`）= **0**。
- 面板**没有被关闭**：全程无 `mdss-dsi-off-command` / `dsi_panel_power_off`，
  背光 `708 -> 708`。即换分辨率是"不关屏原地重编程"。
- 升分辨率时 SDE 报出唯一一条实质错误：

```
[357.500611] sde_format_check_modified_format: *ERROR*
  buffers total size too small 10592256 expected 19042304
```

FHD+ 帧缓冲 10,592,256 B，而 QHD+ 扫描需要 19,042,304 B。切换瞬间显示
控制器仍在扫旧尺寸缓冲，第一帧前会露出越界/旧数据 —— 这就是操作者看到的
"分辨率切换还是有点"。

### 结论

- `0012` 的 8 ms 等待只解决链路稳定，**不能**解决"缓冲尺寸没跟上"的瞬时脏画面。
- 剩余可见异常不是 DSI 时序问题，所以无法用等待时间或时序参数消除。
- 可选修法：分辨率变化也走全 modeset（把脏画面换成一次短黑屏），或由
  SDE/合成器在模式切换前完成缓冲重新分配。前者只改内核，后者涉及显示栈上层。

## 相册 Live Photo 黑屏（2026-12-08，同一根因）

在 boot-45 上播放相册 Live Photo，实际抓到的 6 次全 modeset 与播放开始/结束
一一对应：

| 指标 | 值 |
|---|---|
| 全 modeset 次数 | 6（全部 120 ↔ 60） |
| 每次黑屏 | 375 / 385 / 375 / 385 / 392 / 387 ms |
| 显示错误 | 0（无 DMA 超时、`PANEL_DEAD`、`fifo_first`） |
| 花屏 | 无 |

结论：Live Photo 播放会驱动 60 ↔ 120 切换，boot-45 的全 modeset 因此让屏幕
断电重开，这不是相册或解码器的问题，随 boot-46 无缝切换一并解决。

附加观察：同一次切换的 `full modeset` 日志会连续打印两次
（如 `880.431` 与 `880.434`），但只发生一次断电重开；说明该 fixup 在某条
提交路径上被调用两次。无缝实现必须对重复调用幂等，避免重复发切换命令。

证据：[boot45-live-photo-display.txt](../logs/boot45-live-photo-display.txt)。

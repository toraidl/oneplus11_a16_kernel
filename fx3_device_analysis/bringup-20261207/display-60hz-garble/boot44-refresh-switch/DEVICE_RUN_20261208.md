# Boot-44 实机验证记录（2026-12-08）

## 结论

**通过。** 同分辨率 FHD+ 1080×2412 下反复 60 ↔ 120 Hz 切换不再花屏，
只剩每次全 modeset 的预期短暂黑屏（实测 407–487 ms，平均 451 ms）。
操作者目视确认："连续切换只有黑屏了，没有花屏。"

## 访问方式

- 目标：`192.168.2.169:5555`（Wi-Fi adb，KernelSU root），型号 `PEDM00` / `OP4E5D`。
- 刷写后重启，USB 侧也恢复了枚举（`7f95dee9`，`product:PEDM00`）。重启前
  主机侧完全看不到该设备（手机侧 UDC 状态 `configured`、`pc_port online=1`），
  说明先前是手机侧 USB gadget 状态卡死，不是线材问题。

## 刷写前状态

| 项 | 值 |
|---|---|
| 当前 boot 分区头 91,033,600 B 哈希 | `9811758fe33fec9169d21341397bf87bb4656f07c95f648727457ad566e8ea6d` = boot-41 |
| 与 `validation.json.base_sha256` 比对 | 一致 |
| 分区 | `/dev/block/by-name/boot` → `/dev/block/sde11`，100,663,296 B |
| 全量备份 | `/data/local/tmp/fx3/boot41-backup.img`，96 MiB，`7ade2a45b184a01afa7e67bda075faa7533db54e5ebc9fd56a8cc69ce91eaa30` |

## 写入

```sh
# 设备端
dd if=/data/local/tmp/fx3/boot44.img of=/dev/block/by-name/boot bs=4096 count=22224 conv=fsync
```

- 推送镜像设备端哈希 `c004099dd6655a38af1454b4b0a392918d0d2ee9afce7944b0b533bbc963eb6b`
  （= 本地镜像 = `validation.json.image_sha256`），91,029,504 B = 22,224 × 4096。
- 回读 22,224 页哈希 `c004099d…`，与写入源**逐字节一致**。
- 写入仅覆盖镜像长度，分区尾部 9,633,792 B 保留原内容（与 boot-41 做法一致）。

## 启动后验证

- `uname -r` = `5.15.197-o-g5f6c469e916c-dirty`，`sys.boot_completed=1`。
- 修复代码执行证据（`dmesg`）：

```
[drm:_dsi_bridge_mode_validate_and_fixup [msm_drm]] FX3 S6E3HC3 full modeset for 60 -> 120 Hz
  backlight 708 -> 0
  dsi_cmd: qcom,mdss-dsi-pre-off-command / off-command / post-off-command
  dsi_panel_post_unprepare, power off (vddr off)
  dsi_panel_power_on, pre-on / on / cmd-on / loading-effect / post-panel-on
  backlight 0 -> 708, adfr-fakeframe ×3
```

即：seamless 标志被清除，走标准关屏/开屏全 modeset，不再在点亮屏上原地改时序。

- 切换次数：日志窗口内 **16 次** 60 ↔ 120 全 modeset，全部走完整关/开屏序列。
- 黑屏时长（fixup 行 → 背光恢复）：

| 指标 | 值 |
|---|---|
| 最小 | 407 ms |
| 最大 | 487 ms |
| 平均 | 451 ms |
| 样本 | 15 |

- DSI 错误计数：`PANEL_DEAD|Command transfer failed|fifo_first|dsi.*timeout` = **0**。
- 模式表（SurfaceFlinger）：modeId 0 = 1080×2412 @120，2 = @60，5 = @90；
  60 与 120 均实际到达并记录在 `activeMode`。

## 目视验收

操作者在设置中连续手动切换 60/120：无花屏、无撕裂、无卡死，仅每次切换
出现上述短黑屏。

## 回滚

刷回已校验的 boot-41 全量备份：

```sh
dd if=/data/local/tmp/fx3/boot41-backup.img of=/dev/block/by-name/boot bs=4096 conv=fsync
```

## 未覆盖

- QHD+ 分辨率切换（FHD+ ↔ QHD+）未测，属 boot-43 候选（8 ms 分辨率切换保护）范围。
- 长期稳定性（数十轮以上、息屏/亮屏穿插）未测。

## 证据文件

- [dmesg](../logs/boot44-refresh-verify.txt)
- [SurfaceFlinger 模式转储](../logs/boot44-refresh-sf.txt)

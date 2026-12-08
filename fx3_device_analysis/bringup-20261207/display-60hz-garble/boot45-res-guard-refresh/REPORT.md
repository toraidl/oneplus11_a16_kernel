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

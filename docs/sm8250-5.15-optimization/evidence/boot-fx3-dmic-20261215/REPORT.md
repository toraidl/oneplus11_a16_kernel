# Find X3 DMIC 修复 boot 刷入与新基线记录（2026-12-15）

- **设备**: OPPO Find X3 `PEDM00` (`7f95dee9`, WiFi ADB `192.168.144.247:5555`)
- **新 boot 基线**: `out/fx3-dmic-20261215/boot-fx3-active-dmic.img` (`50,999,296 B`)
- **SHA-256**: `ae7e05e4bdae51d59e0753611927eacc1fb5fddbaa81f89ae952f83fb1619b4b`
- **Vendor 基线（未重刷）**: `out/sm8250-515opt-baseline-20261215/vendor-fx3-5.15-noksu-opt-baseline-20261215.img` (`a557580a...`)
- **源提交**: `17f5e46c2 fix(fx3): restore boot53 DMIC routing in pinned unified boot candidates`
- **结论等级**: DD 写入/回读、DMIC 静态路由、新 machine Build ID `VERIFIED`；通话中动态路由/对端听感待验证；**P0 暖重启卡死仍复现（`VERIFIED`）**。

## 1. 刷写与回滚

- 刷前设备状态：`boot_id=c2111dd6-36f3-4c5c-aefc-771b21e22cd3`，`sys.boot_completed=1`，电量 63%，温度 22.1°C，`Enforcing`，`machine_dlkm` 旧 Build ID `b5756aa7...`。
- 刷前 boot 分区前 `50,999,296 B` SHA-256 = `84408c6faa0e61ef641166ed540a4c6426009f5e02d8333d6654346a9ee344ac`，与旧统一 boot 一致。
- 刷前完整 boot 分区备份（`100,663,296 B`）：
  `out/fx3-dmic-20261215/boot-fx3-pre-dmic-partition-backup.img`
  SHA-256 `0d3b6f8a26b5c2484207415617343a170fb8c8a018acf14a08230ca6edb98c72`。
- `dd` 写入 `/dev/block/by-name/boot` -> `/dev/block/sde11`：
  `12451+0 records in/out`，`50999296 bytes copied`，`dd_rc=0`。
- 写入后立即回读前 `12451` 块 SHA-256 = `ae7e05e4bdae51d59e0753611927eacc1fb5fddbaa81f89ae952f83fb1619b4b`，与新镜像完全一致。
- 原始记录：`preflash_status.txt`、`pre_partition_hash.txt`、`dd_flash_and_readback.txt`、`reboot_wait.txt`。

## 2. 重启行为与 P0 复核

- `21:32:28` 执行 `adb reboot`（rc=0）后设备未自动回到系统/网络，约 4 分钟后由用户强制重启进入系统。
- 强制重启后抓取到上一启动槽快照：
  `slots/20261215-213650.slot.bin`（`bootcount=2431 previous_slot=6`，SHA-256 `09da1255a8ef40a9d34a9c9fae39e64621dd93774d3c2f51a3a5b1555128ea3e`），
  原始时间线解析：`slots/20261215-213650.timeline.txt`。
- 槽位证据（内核时间）：
  - `9803.535` `sys.powerctl='reboot,shell'`，`9803.545` 进入 shutdown，命中 `init.fx3-5.15.rc:115` 的 `on shutdown` 门控动作。
  - `9803.551` `exec 869` 启动，上下文 `u:r:vendor_qti_init_shell:s0`，对 cpu0–cpu7 写 `cpuidle/state1/disable=1`。
  - `9803.558` `exec 869` **`exited with status 0 waiting took 0.007000 seconds`**；随后 `shutdown_done`、`Reboot start, reason: reboot,shell`、`RebootMonitorThread` 300s。
  - `9803.573` 开始 `Stopping 806 services by sending SIGTERM`；日志在 `9803.748`（SIGTERM 列表中途）**戛然而止**，无 `start umount` / `end umount` / reboot 完成记录，无 panic/hung_task 输出。
- **判定**：关机门控本身已正确执行并成功退出；但设备仍然在后续 service SIGTERM/关机阶段无 panic 卡死，必须强制重启。**P0 暖重启/关机卡死没有因当前 state1 门控而修复**；根因不限于“`state1` 未禁用”，需继续定位 SIGTERM/服务停止阶段或 PSCI/驱动关机竞态。日志量很少，目前不能归因到单个服务/driver；建议保留此槽并在下一次破坏性测试前先做离线分析。

## 3. 强制重启后的新 boot 验证（只读）

- 当前 `boot_id=dc4ac833-d0e1-49e0-b61e-85f950b14528`，`sys.boot_completed=1`，`bootreason=reboot,shell`。
- `machine_dlkm` Build ID = `ce55238e7f1fbe02ec03105abddb23b72c5545a4`（新模块，含 `reverse_supply_rewire`）。
- 音频服务：`init.svc.vendor.audio-hal=running`，`init.svc.audioserver=running`。
- DAPM 静态路由（挂断后 `Off` 属正常）：
  - `Digital Mic1: Off in 1 out 0`，`in "static" "MIC BIAS1"`，`out "static" "TX DMIC1"`；
  - `TX DMIC1: Off in 1 out 0`，`in "static" "Digital Mic1"`；
  - DMIC2 同样为 `Digital Mic2 -> TX DMIC2`。
- 基带/系统：`gsm.version.baseband=Q_V1_P14,Q_V1_P14`，`gsm.sim.state=LOADED,ABSENT`，`gsm.network.type=NR_SA,Unknown`，`vendor.radio.sm8250_modem_state=radio_ready`，`vendor.radio.qcril_pre_init_lock_held=0`。
- 记录：`post_force_reboot_status.txt`、`post_force_reboot_readonly.txt`。
- 仍待验证：实际来电/去电期间 `Digital Mic1` / `TX DMIC1` 是否 `On`、LPI DMIC pinctrl 是否切到 func1、对端是否听到上行声音；挂断后路由释放、媒体播放、显示、休眠唤醒。

## 4. 回滚

- 当前新 boot 作为新基线保留；若新 boot 需要回退，可用：
  - `out/fx3-dmic-20261215/boot-fx3-pre-dmic-partition-backup.img`（完整 96 MiB 分区备份，SHA-256 `0d3b6f8a...`），或
  - 旧统一 boot `out/sm8250-boot-unified-20261214/boot-fx3-5.15-unified-ksulkm-mhir7-20261214.img`（`84408c6f...`）。
- 不需要重刷 vendor；回滚 boot 后需按 `DEVICE_AUTHORIZATION.md` 用已测试路径，避免在线 `rmmod` 和未批准操作。

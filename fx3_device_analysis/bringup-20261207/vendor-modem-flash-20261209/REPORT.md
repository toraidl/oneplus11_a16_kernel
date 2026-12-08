# vendor-modem.img 实机刷写与基带验证（2026-12-08）

## 1. 刷写结果：成功

| 项 | 值 |
|---|---|
| 方式 | `fastbootd`（`adb reboot fastboot` → `fastboot flash vendor`） |
| 镜像 | `vendor-modem.img`，384,393,216 B，SHA-256 `c9ea28a74c04f76ace2578b76080e7d71a4329f764df951a6f1f08eb647f5468` |
| 分区调整 | `Resizing 'vendor'` OK（逻辑分区从 747,280 扇区扩到 751,158 扇区） |
| 写入 | 2 段 sparse 全部 OKAY，总耗时 11.9 s |
| 刷后回读 | `dd /dev/block/dm-1` → `c9ea28a7…`，与源镜像**逐字节一致** |
| super 余量 | 刷前空闲约 522 MB（布局用到 20,835,312 / 21,856,256 扇区） |

刷前已备份原 vendor：`/data/local/tmp/fx3/vendor-current.img`，
`b0fd5a8b5e0655ea6f489295e73bf2ca9913ca9fa594ff1fdcc80f6080f71792`，
与 host 上 `coloros_port/build/portrom/images/vendor.img` 一致，可直接回滚。

## 2. 刷后 vendor 内容确认

- `/vendor/lib/modules/5.15/`：`qcom_esoc.ko`、`fx3_esoc_subsys_shim.ko`、
  `mhi_dev_uci.ko`、`mhi_pci_generic.ko`、`fx3_rmnet_ctl.ko`、`fx3_mhi_net.ko`
  （另含 `qrtr_mhi.ko`）。
- `/vendor/etc/init/hw/init.fx3-5.15.rc`、`/vendor/bin/fx3-modem-bringup.sh` 存在。

## 3. 基带：仍未就绪（Sahara 阶段失败）

设备属性：`gsm.version.baseband` 空、`gsm.sim.state` = `Unknown,Unknown`、
`vendor.radio.fx3_modem_stage` / `_ready` 均空。`ro.baseband = mdm`。

驱动侧已到位：

```
/sys/class/remoteproc/remoteproc3 → soc:qcom,mdm0/esoc0/remoteproc
/dev/esoc-0 存在；qcom_esoc、fx3_esoc_subsys_shim、mhi_dev_uci、
mhi_pci_generic、fx3_rmnet_ctl、fx3_mhi_net 均已加载
/sys/bus/pci/devices/0002:01:00.0  vendor=0x17cb device=0x0306 enable=1
/sys/bus/mhi/devices/: mhi0(+DIAG/IPCR/LOOPBACK)、mhi1
```

但 modem 处理器始终停在 `offline`，内核报：

```
remoteproc remoteproc3: powering up esoc0
mhi_uci mhi1_SAHARA: 2: Failed to receive START channel command completion
mdm-4x esoc0: boot fail action PANIC requested; suppressed (allow_panic=0)
mdm-4x esoc0: booting failed
remoteproc remoteproc3: can't start rproc esoc0: -5
```

`mdm_helper` 对应时序（1.07 s 即失败）：

```
Recieved request to transfer images → SAHARA → Beginning sahara image transfer
wake_lock → wake_unlock → SAHARA op returned exception → FAIL 状态
```

## 4. 已排除项

- **不是崩溃循环进程干扰**：停掉 `vendor.ss_ramdump`（当时为 `restarting`）、
  `vendor.qcrild`、`vendor.qcrild2`、`vendor.ims_rtp_daemon` 后重试，Sahara
  仍在 1 s 内失败。
- **不是模块缺失**：6 个模块全部加载，MHI 组也已加载并 reachable。
- **不是 ESOC 未注册**：`esoc0`、`/dev/esoc-0`、remoteproc3 都存在。
- **不是固件缺失**：`/vendor/firmware_mnt/image/sdx55m/` 含 `apps.mbn`、
  `devcfg.mbn`、`modemr.jsn` 等。

## 5. 新发现的问题：rproc 启动会卡死

一次 `echo start > /sys/class/remoteproc/remoteproc3/state` 卡在
`mdm_rproc_powerup+0x2f0/0x748 [qcom_esoc]`（进程 D 状态）**不返回**，
直到重启才释放；期间所有后续启动尝试都被阻塞。多次 Sahara 失败后
容易出现该状态。

## 6. 与 S10 成功记录的差异（待查）

S10（2026-12-07）曾达到 `remoteproc3=running`、Node 3 全部 QMI 服务注册、
`gsm.version.baseband = Q_V1_P14,Q_V1_P14`。当时的操作是纯手动：
停 qcrild → 依次 `insmod` esoc/shim/uci/pci/rmnet_ctl/mhi_net → 重启
`vendor.mdm_helper` → 写 rproc start。当前自动 rc 流程在
`post-fs` 即尝试启动，且 MHI 组要等 `pci_ready` 才加载；首个失败尝试
可能把 modem/MHI 置于无法恢复的状态。

## 7. 回滚

```sh
adb reboot fastboot
fastboot flash vendor /home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/vendor-modem-pack/../../../.. # 见下
```

实际回滚源：`/data/local/tmp/fx3/vendor-current.img`（`b0fd5a8b…`）或
host 上 `/home/bruce/coloros_port/build/portrom/images/vendor.img`。

## 8. 证据文件

- `mdm_helper-sahara-failure.log`（按 tag 过滤的 mdm_helper 时序）
- `modem-diag-20261208.txt`（dmesg + lsmod + rproc 状态）
- `modem-state-20261208.txt`（属性 + PCI/MHI 设备列表）
- `lpdump-before.txt`（刷前 super 布局）

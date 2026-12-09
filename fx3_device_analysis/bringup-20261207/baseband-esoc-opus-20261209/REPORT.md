# SDX55M `esoc0` 启动失败 -5：根因与恢复方案（2026-12-09，只读取证）

- 设备：PEDM00 `7f95dee9`，USB adb 在线（`adb devices` = device，`fastboot devices` 为空），
  内核 `5.15.197-o-g5f6c469e916c-dirty #18`，SELinux Enforcing，bootcount 2210，取证时 uptime 约 700 s。
- 本次只做了只读操作：`dmesg`/`logcat`/`getprop`/sysfs 读取，`dd` 读出 opporeserve5 的 8 个槽到
  `/data/local/tmp/fx3_esoc_opus/`，以及对 `dm-1`（vendor）做 sha256 回读。没有刷机、重启、
  改设置，也没有重试 rproc/CNSS powerup。
- 限制：`su` 落在 `u:r:ksu:s0` 域，读 debugfs 被拒；本线程没有改 SELinux。esoc-mdm ipc_log
  由同目录 `e1-esoc-ipclog.txt` 提供（10:37 由别的进程写入，内容和本次 boot 一致，下面已引用）。

## 0. 结论

**这是镜像/软件回归，不是 modem 硬件故障，也不是 CNSS 实验留下的持久副作用。**

被当成"已知可用"的 `vendor-modem.img c9ea28a7` 是 12-07 打的旧包。它的
`fx3-modem-bringup.sh` 和 `init.fx3-5.15.rc` 在 SELinux Enforcing 下不能工作，这个缺陷
12-08 已经定位并修好（[modem-sahara-20261208/REPORT.md](../modem-sahara-20261208/REPORT.md) Cause 1，
修复进了合并 vendor `vroot2`，即 `e627c937…`/`f5112a3b…`）。

今天 10:19 刷的 `repack12` 是从 c9ea28a7 解包改出来的，10:30 又回滚到 c9ea28a7，两次都把
Enforcing 已修好的 rc 和脚本换回了旧版本。所以两次都失败，断电重启也没用。

VENDOR-IMAGE.txt 认为 c9ea28a7 "matches the running device"，依据只有 `fx3_rmnet_ctl.ko`
的 stub hash `b2c35591…`。但新旧两个 vendor 里这个 stub 是同一个文件，所以这条依据成立不了。

证据强度：**高**。下面 6 条证据互相独立，而且都指向同一处。

## 1. -5 的具体含义，powerup 停在哪一步

本次 boot 的 esoc-mdm ipc_log（`e1-esoc-ipclog.txt`）：

```
12.591 mdm_rproc_powerup: Powerup request from SSR            <- per_mgr/per_proxy 打开 /dev/subsys_esoc0 (fx3_ss_open)
12.591 sdx55m_toggle_soft_reset: Warm reset using SPMI ... done   <- PMIC/SPMI 正常
12.749 mdm4x_do_first_power_on: AP2MDM_STATUS=1; Queueing ESOC_REQ_IMG
12.749 Modem turned-on. Waiting for pon_done notification..
12.749 ESOC_WAIT_FOR_REQ: Event arrived: 1                    <- mdm_helper 收到"传镜像"请求
113.080 ESOC_NOTIFY cmd 5 = ESOC_IMG_XFER_FAIL -> PON_FAIL     <- mdm_helper 约 100 s 超时，Sahara 没跑成
113.080 mdm_rproc_powerup: booting failed -> rproc_start -EIO(-5)
```

`-5` 就是 `-EIO`。mdm_helper 上报 `ESOC_IMG_XFER_FAIL` 后，`pon_done` 以 PON_FAIL 完成，
`mdm_rproc_powerup` 把它转成 -EIO，经 `rproc_boot` 往上返回。

逐项对照问题里列的环节：

| 环节 | 状态 | 证据 |
|---|---|---|
| PDC/servreg、SSR 通知 | 与可用 boot 2201 一样（`failed to receive ... ssr event result 1` 这些噪声在成功 boot 里也有） | SLOT-ESOC-EXTRACT.txt |
| PMIC/SPMI 暖复位 | 正常 | ipc_log `Warm reset done using SPMI` |
| PCIe RC2 链路 | 正常：`0002:01:00.0` 17cb:**0306**，8.0 GT/s x2 | LIVE-STATE.txt |
| modem PBL | 活着（能枚举，class 0xff0000） | 同上 |
| **MHI 驱动绑定** | **缺失**：`0002:01:00.0 drv=`（空）；`mhi_pci_generic`、`mhi_dev_uci`、`fx3_mhi_net`、`fx3_rmnet_ctl` 都没加载；只有 `mhi0`（WLAN） | LIVE-STATE.txt `lsmod` / pci |
| Sahara/BHI | 没有 `/dev/mhi_0306_02.01.00_pipe_2`，ks/mdm_helper 没有通道可用，等满 100 s 后失败 | ipc_log 113.08 |
| 固件加载 | 没走到。sbl1.mbn 存在，hash 也和历史一致（见 §2） | — |

结论：**powerup 卡在"Sahara 镜像传输"这一步。原因是没有 MHI PCI 驱动绑定 modem，不是电源、PCIe 或固件的问题。**

## 2. 固件来源与完整性；CNSS 实验会不会留下持久影响

- 加载路径：`firmware_class.path=/vendor/firmware,/vendor/firmware_mnt/image,/odm/firmware`。
  `remoteproc3` 的 fw 为 `sdx55m/sbl1.mbn`，实际文件是 `/vendor/firmware_mnt/image/sdx55m/sbl1.mbn`，
  位于 `/dev/block/sde4`（by-name `modem`），vfat、只读挂载。BHI 阶段由 `mhi_pci_generic` 发 sbl1，
  其余镜像（qdsp6sw.mbn、apps.mbn、tz、efs 等）由 mdm_helper/ks 通过 Sahara 从同一目录发出。
- 完整性：sbl1.mbn 547,904 B，sha256 `a938e2e8…`，和 boot 2201 dmesg 里的 `Booting fw image
  sdx55m/sbl1.mbn, size 547904` 一致。`verinfo` 显示 MPSS.HI.2.5.1-00821 / BOOT.SBL.4.1-00247。
  全部 18 个 sdx55m 文件的 sha256 见 LIVE-STATE.txt，可作为基线。sde4 是只读挂载，今天的流程里
  也没有任何操作写过 `modem` 分区。
  - 如何验证：`sha256sum /vendor/firmware_mnt/image/sdx55m/*`，与本报告的基线比对；要比 stock
    就和 #155 包里的 `NON-HLOS.bin` 解出来的同名文件比对。
- CNSS debugfs `dev_boot` 的影响面：CNSS/QCA6390 在 RC0（`1c00000`，`0000:01:00.0`），SDX55M 在
  RC2（`1c10000`），两边没有共用的 PCIe 控制器、mhi 控制器或 esoc 路径。PDC、servreg、PMIC
  暖复位的状态在冷启动时都会被重新初始化。实测本次 boot 的 SPMI 暖复位、RC2 训练、PBL
  枚举都正常，说明没有残留的 PMIC 或 PCIe 损伤。按问题描述，故障出现在 CNSS 实验"之后"，
  这只是时间上的巧合：真正的切换点是 10:19 刷入 repack12（见 §5 的时间线）。

## 3. 为什么 `vendor.fx3_modem_bringup` 是 stopped，stage/ready 为空

当前 vendor（dm-1 回读 sha256 = **`c9ea28a7…`**，见 POLICY-AND-VENDOR-READBACK.txt）里的脚本第 6 行是：

```
read -r linux label release rest < /proc/version || exit 0
```

服务的 seclabel 是 `u:r:vendor_qti_init_shell:s0`，而 `/proc/version` 的标签是 `u:object_r:proc_version:s0`。
在设备上的策略里查到：`vendor_qti_init_shell` 到 `proc_version` 的 allow 规则数为 **0**
（`vendor_sepolicy.cil` 和 `plat_sepolicy.cil` 都查过）；`vendor_modprobe` 有这条规则。

所以在 Enforcing 下 `read` 收到 EACCES，脚本走 `|| exit 0` **静默退出**：不 setprop，服务直接变成 stopped。
旧 rc 只在 `vendor.radio.fx3_modem_stage=pci_ready` 时才 `start fx3_modem_mhi`，stage 永远不会被设置，
于是 MHI 模块组永远不加载。另一边 per_mgr/per_proxy 照常在 12.59 s 打开 `/dev/subsys_esoc0`
把 modem 上电，等 100 s 后得到 -5。

所以不是 ESOC 失败之后脚本才退出，而是**脚本在 ESOC 之前就退出了**。

- 怎么拿脚本日志：脚本本身不写日志。可以看 init 记录的服务时间：
  `getprop ro.boottime.vendor.fx3_modem_bringup`（本次 10.86 s）和 `init.svc.vendor.fx3_modem_bringup`。
  AVC 记录在开机最早的 logcat/dmesg 里，本次已被冲掉（dmesg 从 472 s 开始，reserve5 当前槽从 38.9 s
  开始，被 qrtr 日志刷满）。下次开机可以在约 15 s 内执行
  `adb shell su -c 'dmesg | grep -E "avc.*proc_version|fx3_modem"'`，应能看到
  `avc: denied { read } ... scontext=u:r:vendor_qti_init_shell:s0 tcontext=u:object_r:proc_version:s0`。
  修复版脚本已经改为探测 `/sys/module/fx3_esoc_subsys_shim`（标签 sysfs），可以正常读取。

## 4. 新旧 vendor 的直接对照（关键证据）

| 项 | 最后成功的 boot 2201（09:08） | 现在（c9ea28a7） |
|---|---|---|
| reserve5 里 rc 的 action 行号 | `:40 post-fs-data`, `:61 boot_completed`, `:65 wlan`, `:68 mdm_helper=running`, `:76 fx3_modem_stage=waiting_amss`, `:80 fx3_modem_start=1`, `:84 fx3_modem_ready=1` | 只有 62 行，`:50 mdm_helper`、`:53 pci_ready`、`:59 ready`；没有 `waiting_amss`/`fx3_modem_start` |
| `vroot2` 源树 rc（`0d4e1096…`） | 上面这些行号**逐行吻合** | — |
| post-fs 是否加载 MHI 组 | 是（8.33 s 的模块列表里有 `mhi_pci_generic fx3_mhi_net fx3_rmnet_ctl mhi_dev_uci rmnet`） | 否（只有 pci_ready 才加载，而 pci_ready 永远不会来） |
| `rmnet.ko` / 相机 `.ko` | 有 | `/vendor/lib/modules/5.15` 里没有 rmnet、没有 camera，相机能力也一起回退了 |
| 结果 | 67.5 s `remote processor esoc0 is now up`，`fx3_modem_ready=1` | 113 s 得到 -5 |

## 5. 开机时间线（来自 reserve5 槽位与 /data/local/tmp/fx3_crash 快照）

| bootcount/槽 | 时间 | vendor | modem |
|---|---|---|---|
| 2201/s1 | 09:08 | vroot2（修复版） | 开机正常，67.5 s up |
| 2202/s2 | 09:19–09:47 | 同上 | 尾段无 esoc 异常（前段已被覆盖） |
| 2203/s3 | 09:47–10:03 | 同上 | 761.9 s live-swap 时 RMNET_CTL 通道 reset 失败；762 s 重新上电，862 s 得到 -5（运行时 SSR 后的二次上电失败，冷启动可以恢复） |
| 2204/s4 | 10:02–10:11 | 同上 | **冷启动成功**（mhi1、rmnet_data2 正常，见 POST-REBOOT-STATE）。439.8 s `power-up vote dropped by Binder:1036_1`，modem 下电后立即重新上电，接着 `PCIe link is down for RC2`、`mhi-pci-generic Device died`、`Recovery failed: -25`，540 s 得到 -5。日志在 560 s 断开（强制重启） |
| 2205/s5 | ~10:19 | fastbootd（4.19） | 刷 **repack12**（从 c9ea28a7 派生） |
| 2206/s6 | 10:20 | repack12 | 开机 113.1 s 得到 -5 |
| 2207/s7 | — | repack12 | 日志只到 8.56 s（这次开机被中断） |
| 2208/s0 | 10:26 | repack12 | 断电冷启动后 112.9 s 仍然 -5 |
| 2209/s1 | ~10:30 | fastbootd | 回滚 **c9ea28a7** |
| 2210/s2 | 10:30 | c9ea28a7 | 113.1 s 得到 -5（本次） |

**开机失败恰好从第一次用 c9ea28a7 派生镜像的 boot 2206 开始。** 前面 2203/2204 的 -5 是另一类问题：
运行时下电后二次上电失败，冷启动可以恢复。

附带发现（不是本次根因，但会再次触发）：2204 里某个 per_mgr 客户端（binder 线程所在进程 pid 1036，
很可能是有人 stop/restart 了 qcrild）撤掉了投票，modem 下电后立即重新上电。flashless 的 SDX55M
加上 `mhi_pci_generic`，这种运行时 SSR 恢复不了（链路掉线，`mhi_sync_power_up` 期望 AMSS）。
今后 bring-up 期间**不要 stop qcrild 或 per_mgr**，否则只能靠冷启动恢复。

## 6. 恢复方案（从轻到重）

| # | 动作 | 是否需要用户批准 | 预期 |
|---|---|---|---|
| 0 | 只读确认（下面的命令） | 否 | — |
| 1 | **fastbootd 刷回最后一个可用的合并 vendor**：`vroot2/vendor.img`，`f5112a3b…`，388,218,880 B，12-08 14:37 生成，rc/脚本与 boot 2201 逐行一致。如果有 `e627c937…` 的原文件就优先用它（PROGRESS 记录里刷的是它；当前这个路径的文件已经是 f5112a3b，两者的差别需要协调线程确认）。命令：`adb reboot fastboot` → `fastboot flash vendor <img>` → `fastboot reboot` | **是**（属于刷机；按 AGENTS 规定，一个镜像只跑一次复核） | 冷启动约 15 s PON_SUCCESS，约 67 s `esoc0 is now up`，`fx3_modem_ready=1`，同时恢复 rmnet 和相机 |
| 2 | 要验证 QMAP ACK：**以 vroot2 为基线**只替换 `fx3_rmnet_ctl.ko`（`7f3b1923…`），用 lz4hc,12 打包，确认不超过 388,218,880 B 后再刷，并保留 vroot2 镜像用于回滚。**以后不要再用 c9ea28a7 当基线** | 是 | 和 #1 一样，另外加载新的 rmnet_ctl |
| 3 | 不刷机的临时验证（可选，只用来确认根因）：以 root 依次 `insmod` mhi_dev_uci、mhi_pci_generic、fx3_rmnet_ctl、fx3_mhi_net，再重启 mdm_helper/触发上电。**不推荐**：modem 现在停在 PBL，状态已经很乱，再执行一次 ESOC_PWR_ON 可能复现 Dec-8 Cause 2（START channel 失败） | 是（会改变运行时状态） | 不如 #1 干净 |
| 4 | PDC/servreg 复位、PMIC 电源轨操作 | — | **没有必要**：SPMI 暖复位、RC2 训练、PBL 枚举都正常 |
| 5 | modem 固件重刷（NON-HLOS/sde4）、EDL/QDL、电池断电、联系硬件 | 是（EDL 和分区写入必须单独批准） | **没有依据**：sde4 是只读的，hash 也一致，PBL 可以枚举 |

### 只读诊断命令与预期证据（刷完 #1 后）

```
adb -s 7f95dee9 shell su -c 'head -c 388218880 /dev/block/dm-1 | sha256sum'           # = 刷入镜像 hash
adb -s 7f95dee9 shell su -c 'grep -n waiting_amss /vendor/etc/init/hw/init.fx3-5.15.rc' # 76: 存在
adb -s 7f95dee9 shell su -c 'lsmod | grep -E "mhi_pci_generic|fx3_mhi_net|fx3_rmnet_ctl|^rmnet"'  # 全部加载
adb -s 7f95dee9 shell su -c 'ls /sys/bus/mhi/devices; ls -l /sys/bus/pci/devices/0002:01:00.0/driver'  # mhi1_* ; mhi-pci-generic
adb -s 7f95dee9 shell su -c 'cat /sys/class/remoteproc/remoteproc3/state; getprop vendor.radio.fx3_modem_stage; getprop vendor.radio.fx3_modem_ready'  # running / amss_ready / 1
adb -s 7f95dee9 shell su -c 'dmesg | grep -E "esoc0 is now up|rproc_boot failed"'      # 只有 is now up
adb -s 7f95dee9 shell getprop gsm.version.baseband                                     # Q_V1_P14
```

失败时的判别：如果 `0002:01:00.0` 仍然没有绑定驱动，查 `fx3_modem_mhi` 有没有运行
（`getprop ro.boottime.fx3_modem_mhi`）。如果驱动已绑定但 Sahara 失败，就是 Dec-8 Cause 2
（二次 PWR_ON），这时再看 ipc_log。

## 7. 证据强度与下一步

- 强：dm-1 = c9ea28a7；策略里 vendor_qti_init_shell 读 proc_version 的规则为 0；脚本第 6 行 `|| exit 0`；
  rc 没有在 post-fs 加载 MHI；`0002:01:00.0` 已枚举但未绑定驱动；ipc_log 为 IMG_XFER_FAIL；
  boot 2201 的 rc 行号和 vroot2 逐行一致；失败从第一个 c9ea28a7 派生 boot（2206）开始；
  12-08 报告已经写过同一个故障特征。
- 弱/未证实：本次 boot 的 AVC 原文（已被日志冲掉）；12-09 早上设备上的 vendor 到底是
  `e627c937` 还是 `f5112a3b`（两者 rc 和脚本相同，对本结论没有影响）。
- 下一步：请用户批准方案 #1。由协调线程刷一次 `vroot2/vendor.img`（或 e627c937），然后按上面的
  命令做只读核对。之后 QMAP ACK 一律用方案 #2，以 vroot2 为基线重新打包。

## 文件

- [LIVE-STATE.txt](LIVE-STATE.txt)：本次 boot 的 PCI、MHI、lsmod、remoteproc、props、firmware_mnt hash
- [POLICY-AND-VENDOR-READBACK.txt](POLICY-AND-VENDOR-READBACK.txt)：SELinux 规则计数与 dm-1 sha256
- [SLOT-ESOC-EXTRACT.txt](SLOT-ESOC-EXTRACT.txt)：各 reserve5 槽里与 esoc/rc 相关的行
- [SLOT-SHA256SUMS.txt](SLOT-SHA256SUMS.txt)：槽位 bin 的 hash（bin 文件在 `work/`，已加入 .gitignore，不入 git）
- `e1-esoc-ipclog.txt`、`e2-…`、`e3-…`：同目录已有的 esoc ipc_log/logcat/dmesg 采集
- 设备端临时文件：`/data/local/tmp/fx3_esoc_opus/`、`/data/local/tmp/fx3_esoc_opus_*.sh`（只读产物，可删）

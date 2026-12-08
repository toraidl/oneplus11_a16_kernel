# 相机 + 基带合并镜像：首次实机刷写与开机失败定位（2026-12-08）

**设备**：OPPO Find X3 `PEDM00` (OP4E5D)，序列号 `7f95dee9`，kernel 5.15.197，
SELinux Enforcing，`ro.baseband=mdm`。

## 1. 做了什么

合并基线由相机线程提供：`/home/bruce/vendor-build-20261208/vroot`（745 MB，
从设备当前 vendor 用 `extract.erofs` 解包，已含 modem 6 模块组），相机 6 个
`.ko` 由其追加进 `lib/modules/5.15/` 与 `modules.load`。

本线程在该树上就地打了 3 个 modem 补丁（见
[modem-sahara-20261208/REPORT.md](../modem-sahara-20261208/REPORT.md)）：

| 文件 | 改动 |
|---|---|
| `etc/init/hw/init.fx3-5.15.rc` | `on post-fs` 追加 `exec_start fx3_modem_mhi`；`pci_ready` 触发改为 `waiting_amss` 并删除 `start fx3_modem_mhi` |
| `bin/fx3-modem-bringup.sh` | 重写：`[ -d /sys/module/fx3_esoc_subsys_shim ]` 判 5.15；AMSS 就绪改用 `/sys/bus/mhi/devices/mhi1_*`；不再写 `remoteproc3/state` |
| `bin/init.class_main.sh` | `/proc/version` 判定换成同一 sysfs 探针 |

改因：`vendor_qti_init_shell` 在 Enforcing 下读不到 `proc_version`，也读不到
`vendor_sysfs_esoc`（`remoteproc3/state` 实测标签为 `u:object_r:vendor_sysfs_esoc:s0`，
策略中仅 `base_typeattr_608_30_0` 有读权限，`vendor_qti_init_shell` 不在其中，
`runcon` 实测亦被 entrypoint 拒绝）。`/sys/module/*` 与 `/sys/bus/mhi/*` 标签为
`sysfs`，同域可读（`fx3-wlan-ready.sh` 已有先例）。

打包：

```
cd /home/bruce/coloros_port && bash mk_erofs.sh vendor /home/bruce/vendor-build-20261208/vroot
```

产物 `vroot/vendor.img` = 387,325,952 B，
SHA-256 `1b084cae68f5cd54c8e998452a4ec0d71cc4d7dae36135ed1d9b104f949d5c48`。

离线核对（`extract.erofs -p`）：13 个目标模块全部在位，`fsConfig 0 0 0644` /
`u:object_r:vendor_file:s0`；三个补丁文件 fsConfig 分别为
`(0 2000 0750)`、`(0 2000 0750)`、`(0 0 0644)`，内容 SHA-256 与源树一致。

## 2. 刷写结果：写盘正确

`fastbootd`：`Resizing 'vendor'` OK，2 段 sparse 全部 OKAY（12.9 s）。
刷后回读：`/dev/block/dm-1` SHA-256 = `1b084cae…`，与源镜像逐字节一致；
逻辑分区大小 756,496 扇区 = 387,325,952 B。TWRP 中 `mount -t erofs` 成功，
`/bin/fx3-modem-bringup.sh`、`/etc/init/hw/init.fx3-5.15.rc`、`/lib/modules/5.15/camera.ko`
均在位。

## 3. 结果：开机失败，且没有任何内核日志

`fastboot reboot` 回系统后，设备 120 s 后出现在 **bootloader fastboot**
（USB `18d1:d00d`），未进内核。

取证（TWRP recovery，只读）：

| 分区 | 结果 |
|---|---|
| `oplusreserve5` (`sde17`)，bootcount=2139 | 8 个槽全部是旧 4.19/TWRP 残留，见 [RESERVE5-SLOT-SURVEY.md](RESERVE5-SLOT-SURVEY.md) |
| `logfs` (`sde37`, 8 MiB) | 前 4 MiB 全零 |
| `logdump` (`sde38`, 64 MiB) | 前 4 MiB 全零 |
| `misc` / `devinfo` | 全零 |
| `oplusreserve1` / `oplusreserve4` | 无文本内容 |

`oplus_kmsg_wb` 位于 boot ramdisk（第一段 init 即加载，见
[SM8250_UNIFIED_PORTING_ARCHITECTURE.md](../SM8250_UNIFIED_PORTING_ARCHITECTURE.md) 第 122 行），
因此“8 个槽里没有任何一次新的 5.15 启动”等价于**内核没有运行**，失败发生在
bootloader → kernel 的交接之前或极早期。

## 4. 恢复

回刷 `vendor-modem.img`（`c9ea28a7…`，即刷入前设备上的镜像）：`fastboot flash vendor`
OK，重启后 20 s 进 adb，`sys.boot_completed=1`，`/dev/block/dm-1` 回读
`c9ea28a7…`。设备恢复正常。

同一刷写链路刷旧镜像立刻能开机 → 打包/刷写流程本身无问题，问题在新镜像内容。

## 5. 结论与下一步

合并镜像里有两组新内容，需要二分：

1. **相机 6 个 `.ko` 进 `modules.load`**（`qcom-i2c-pmic`、`qcom_pm8008-regulator`、
   `pm8008-pinctrl-gpio`、`camcc-sm8250`、`leds-qpnp-flash-v2`、`camera`）。
   这 6 个此前只在**系统完全启动后手动 insmod** 成功过，从未在开机自动加载阶段
   运行；`camera.ko` 10.8 MB。
2. 本线程的 3 个 modem 文本文件（风险低，纯 shell/rc 逻辑）。

建议：

- 先把相机 6 个 `.ko` 从 `modules.load` 移出（文件与 fs_config 保留），改由 rc
  service 在 `post-fs-data` 之后延迟加载，与 modem 模块组同法；这样即使某个 `.ko`
  初始化有问题也不会卡死开机，且能看到日志。
- 若要保留自动加载，则二分：只带 modem 补丁刷一次、只带相机刷一次。
- 若要覆盖“内核未运行”这类黑盒失败，需要 **ramoops/pstore**（DTB
  `reserved-memory` + `CONFIG_PSTORE_RAM`/`CONFIG_PSTORE_CONSOLE`）或 UART 串口；
  本设备当前 pstore 为空、ABL `logfs` 未启用，无软件途径可取。

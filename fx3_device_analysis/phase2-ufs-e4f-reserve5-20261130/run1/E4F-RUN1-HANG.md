# E4f run1：设备 hang，等待物理恢复

日期：2026-11-30  
标签：`ufs-e4f-run1`  
镜像：`phase2-ufs-e4f-reserve5-20261130/candidate/phase2-ufs-e4f.img`  
SHA256：`27a2eb7ac140265ade26f62aaaed5df9f25b2dc0e5fc0f677810b80b2545bcf0`

## 1. 实际时间线（主机时间）

- 22:06:23 stock 4.19 preflight 通过，preimage `2f07fb4e…` 与冻结 preimage 完全一致。
- 22:06:43 `fastboot boot` 成功：
  `Sending 'boot.img' (52372 KB) OKAY`，`Booting OKAY`。
- 22:06:45 仍看到 fastboot；22:06:47 fastboot 消失。
- 22:06:47 之后没有任何 ADB、fastboot、EDL、FFS 或 USB 设备出现。
- 22:14:45 harness 到达 bounded window 终点，结果 `PARTIAL`，写入
  `STOP_ALL_TESTS`（tag/reason），没有执行 flash/erase/format。
- 之后 `lsusb` 只有主机 root hub/蓝牙，没有任何 `05c6/22d9/18d1` 手机设备；
  `adb devices`、`fastboot devices` 均为空。

## 2. 结论

E4f 与 E4/E4d 不同：**没有自动回 stock**。设备在 5.15/stock-init
路径上 hang，USB 完全消失，主机无法远程恢复。当前不能判断 hang 发生在
模块加载、UFS、metadata/super 还是 switch_root；也不能判断 logger 是否
已建立 reserve5 通道。

唯一的恢复方式是**物理强制重启**（长按电源约 10–15 秒），然后让设备
正常启动 stock 4.19。不要尝试 EDL、fastboot flash、分区写入或清 STOP。

## 3. 恢复后的只读采集

设备回到 stock Android 且 ADB 可用后，执行（只读）：

```sh
RUN=/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130/run1
mkdir -p "$RUN"

adb -s 7f95dee9 shell 'uname -r; uname -v; getprop sys.boot_completed; getprop ro.product.model; getprop ro.build.version.incremental'
adb -s 7f95dee9 exec-out su -c 'cat /dev/block/sdf17' > "$RUN/oplusreserve5-post.img"
adb -s 7f95dee9 exec-out su -c 'cat /proc/boot_dmesg' > "$RUN/proc-boot_dmesg-post.raw"
stat -c '%s' "$RUN/oplusreserve5-post.img"
sha256sum "$RUN/oplusreserve5-post.img" "$RUN/proc-boot_dmesg-post.raw"
```

post 必须是 67,108,864 bytes。若 bootcount 不是预期的 1651/slot3
（E4f hang 可能让 bootloader 多计一次），不要套用固定 1651；
用 `reserve5_analyze.py` 读取实际 post slot/bootcount，并记录原因。
tail 解析仍以 `[62,64) MiB` 的 `FX3E4LG1`/`FX3BLK01` 为准。

## 4. 判定边界

- 有有效 tail header/blocks 且含 `LOGGER_READY`/`SDF17_SEEN`/`RESV5_OPEN_OK`：
  可分析 stock init 失败阶段。
- 无 `FX3E4LG1` 或没有 `RESV5_OPEN_OK`：只能判定“无 reserve5 持久通道”，
  不能判定“没有错误”。
- 若 postimage 不是在 stock 启动前采集，header/slot 的区外变化需用
  `review-reserve5-ownership-20261130/FOLLOWUP.md` 的收窄规则归因；
  不能声称严格 tail-only。
- STOP 仍存在；清除 STOP 必须由用户明确决定。

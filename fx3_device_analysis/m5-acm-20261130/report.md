# M5 构建报告：S2 + 设备侧 ttyGS0 ACM echo + 主机侧 ACM 探针

日期：2026-11-30
任务目录：`/home/bruce/kernel_build/fx3_device_analysis/m5-acm-20261130/`
组件：`msm-dwc3-m5-acm`
基线：S2 `msm-dwc3-s2-iommus`（镜像 `3aacacb2…`，M4 实机已验证主机枚举）
性质：**纯离线构建/审计**。未执行 adb、fastboot、su、刷写或启动；未读写任何设备分区。

---

## 0. 结论

M5 离线构建成功，**120/120 项静态/ABI/主机探针自检全部通过**。

| 项目 | 结果 |
|---|---|
| 镜像 | `/home/bruce/kernel_build/fx3_device_analysis/m5-acm-20261130/m5_acm/m5-acm.img` |
| 镜像 SHA256 | `10cc2b2ff5aaa220aeb1155ea0d95f51d79afb4504ee975b359dcad998f80a83` |
| 镜像大小 | 77,504,512 B |
| DTB | d1e `33e261e6…`（与 S2 逐字节相同） |
| 内核 | Arm-B `5e97d120…`（与 S2 相同） |
| 模块 | 39 个（与 S2 完全相同；无 `dwc3-no-pullup.ko`） |
| ABI | 2067 imports = 1973 kernel + 94 peer，0 mismatch，0 untracked，`module_layout 0x0222dd63` 39/39 |
| 静态检查 | 120/120 通过 |
| 可复现 | 连续两次构建，镜像/init/cpio.gz/provenance 哈希完全一致 |
| 主机探针 | `acm_probe.py`（仅标准库），pty 自测 pass；无设备时 JSON skip、退出码 2 |

M5 只在 S2 上增加两件事：

1. 设备侧：`write_UDC` 成功后，用 `mknodat` 从
   `/sys/class/tty/ttyGS0/dev` 创建 `/dev/ttyGS0`，fork 一个 30 秒 echo 子进程，
   回写 `FX3ACM:<主机数据>`；父进程同时观察 30 秒。
2. 主机侧：`acm_probe.py` 等待 `1d6b:0104`，打开 `/dev/ttyACM*`，发
   `FX3-ACM-PING\n`，5 秒内期望读到 `FX3ACM:FX3-ACM-PING`。

S2 的 SMMU/DT/iommus/pullup/SCM/SSPHY/GDSC 逻辑**逐字节保留**。唯一被删除的 S2
源码行是 `\tnsleep(6);` 和旧的 S2 phase banner；其余 S2 init 行全部原样保留
（由 `s2_source_delta_only_nsleep_and_banner` 检查强制证明）。

---

## 1. 交付物与路径

```
m5-acm-20261130/
├── acm_probe.py                       # 主机侧 ACM 探针（stdlib only）
├── report.md                          # 本文件
├── REBUILD.md                         # 复现说明
├── builder/
│   ├── build_m5_acm.py                # 派生自 build_s2_iommus.py
│   ├── audit_m5.py                    # 独立离线审计
│   ├── repro_check.py                 # 两次构建一致性
│   ├── test_acm_probe_pty.py          # 主机探针 pty 自测
│   ├── m5_insert.c                    # S2 insert，仅 banner 一行不同
│   ├── m5_acm_helpers.c               # 设备侧 ACM/IOMMU 增量片段
│   └── fdt_probe.py                   # 只读 FDT 解析（与 S2 相同）
├── dtb/
│   └── m5_source.dtb                  # d1e 原始字节副本
└── m5_acm/
    ├── m5-acm.img                     # 最终 boot 镜像
    ├── kernel.Image
    ├── dtb-v3e.dtb
    ├── initramfs-kcap.cpio(.gz)
    ├── init_kexecfull(.c)
    ├── m5_gadget_helpers.c            # 派生后的 helper 全文
    ├── cmdline.txt
    ├── modules.dep
    ├── build-provenance.json
    ├── evidence.json
    ├── SHA256SUMS.txt
    ├── evidence/
    │   ├── static-checks.json         # 120 项逐条结果
    │   ├── module-abi-audit.json
    │   ├── repro-build.json
    │   ├── acm-probe-self-test.json
    │   ├── acm-probe-pty.json
    │   └── acm-probe-no-device.json
    └── logs/
```

镜像绝对路径：

```
/home/bruce/kernel_build/fx3_device_analysis/m5-acm-20261130/m5_acm/m5-acm.img
SHA256 10cc2b2ff5aaa220aeb1155ea0d95f51d79afb4504ee975b359dcad998f80a83
```

---

## 2. 相对 S2 的差异（刻意最小化）

| 项 | S2 | M5 |
|---|---|---|
| 内核 | Arm-B `5e97d120…` | 相同 |
| DTB | d1e `33e261e6…` | 相同 |
| cmdline | `91fce6a3…` | 相同 |
| 模块集 | 39 | 相同 |
| early arm_smmu 块 | `3d94affd…` | **相同** |
| SCM gate / SSPHY / GDSC / pullup | S2 | **未改** |
| init insert | `s2_insert.c` | `m5_insert.c`，只改最后 banner 一行 |
| gadget helper | `d3_gadget_helpers.c` | 追加 `m5_acm_helpers.c`，仅把 `nsleep(6)` 替换为带 `bind_ok` 的 ACM window |
| `_start` | — | sysfs mount 之后新增一行 `m5_dev_early();` |
| 镜像 | `s2-iommus.img` | `m5-acm.img` |
| package | `msm-dwc3-s2-iommus` | `msm-dwc3-m5-acm` |

### 2.1 init 最小增量证明

构建脚本读取 S2 已生成的 `s2_iommus/init_kexecfull.c`（钉住
`493af7fc…`），对 M5 源码做逐行集合差：

```
S2 行缺失集合 = {
  "\tnsleep(6);",
  "\tklog(\"FX3ISO: phase=msm-dwc3-s2-iommus; …\");"
}
```

只有这两行。`init_source_snapshot_before_open`、`early_block_identical_to_s2`、
`dtb_nodes_identical_to_s1` 等检查进一步保证没有其它语义变化。

### 2.2 新增的设备侧日志锚点

```
FX3DIAG: DEV mount_devtmpfs rc=<n> kmsg=<0|1> fallback=mknodat
FX3DIAG: ACM-TTY wait_s=<i> dev=<major:minor> mknod_rc=<n> node=<0|1>
FX3DIAG: ACM-DEBUGFS mount_rc=<n> debug_root=<0|1> iommu_dir=<0|1>
FX3DIAG: ACM-IOMMU group0_devices=<...>
FX3DIAG: ACM-ECHO ready tty=/dev/ttyGS0 duration_s=30 tty_wait_limit_s=10
FX3DIAG: ACM-ECHO child=start duration_s=30 termios_rc=<n>
FX3DIAG: ACM-ECHO bytes=<n> tx=<n> write_rc=<n>
FX3DIAG: ACM-ECHO bytes=<n> tx=<n> wait_s=<5|10|15|20|25|30>
FX3DIAG: ACM-IOMMU phase=start|end dmesg_bytes=<n> faults=<n> smmu_lines=<n>
         anchor_group0=<n> anchor_dwc3_domain_missing=<n> smmu_bound=<0|1>
FX3DIAG: ACM-IOMMU phase=end fault_line=<...>      # 若有 fault
FX3DIAG: ACM-ECHO verdict=<...> rx=<n> tx=<n> errors=<n> fault_delta=<n>
FX3DIAG: ACM-ECHO child=exit rx=<n> tx=<n> errors=<n>
FX3DIAG: ACM-ECHO parent=done wait_s=30
FX3ISO: phase=msm-dwc3-m5-acm; … acm_echo=ttygs0 acm_window_s=30
```

`GADGET step=write_UDC rc=13`、`verify_UDC rc=0`、`GADGET result=BOUND` 保持原顺序，
只是 30 秒窗口位于 `write_UDC` 与 `verify_UDC` 之间（`verify_UDC` 在窗口结束后执行，
仍读取同一个 configfs UDC 字符串）。

---

## 3. 设备侧实现

### 3.1 受控内核的 DEVTMPFS 事实

从 Arm-B `kernel.Image` 用内核自带 `scripts/extract-ikconfig` 提取到的配置：

```
# CONFIG_DEVTMPFS is not set
CONFIG_USB_CONFIGFS_ACM=y
CONFIG_USB_F_ACM=y
CONFIG_USB_U_SERIAL=y
# CONFIG_IOMMU_DEBUGFS is not set
# CONFIG_ARM_SMMU_SELFTEST is not set（配置中不存在）
# CONFIG_MSM_TZ_SMMU is not set（配置中不存在）
CONFIG_LOG_BUF_SHIFT=17
```

因此 M5 **不依赖 devtmpfs**：

- `_start` 在 `mount sysfs` 之后、`init-alive` 之前调用 `m5_dev_early()`，
  尝试 `mount("devtmpfs","/dev","devtmpfs",0,0)`；
- 在本内核上该调用预期返回 `-ENODEV`（-19），只记录 rc，不改变 `/dev`；
- 若未来内核启用 DEVTMPFS 且 mount 成功但 `/dev/kmsg` 缺失，`m5_dev_early()`
  会用 `mknodat(1,11)` 重新创建 kmsg 节点，保证 `klog()` 继续可用；
- ttyGS0 节点由 `m5_ttygs_node()` 从 `/sys/class/tty/ttyGS0/dev` 读取
  `major:minor`，再 `mknodat("/dev/ttyGS0", S_IFCHR|0666, makedev(major,minor))`。

`dev/kmsg` 在 initramfs 中本来就存在（`dev/kmsg` 条目），审计再次确认。
整份源码中没有 `umount`、没有 `SYS_unlink`、没有第二处 mknod；tty 的 mknod
只创建 `/dev/ttyGS0`，kmsg 的 mknod 只在 `/dev/kmsg` 缺失时执行。

**静态结论：devtmpfs 尝试/mknod 路径不会破坏 `/dev/kmsg`。**

### 3.2 ttyGS0 的创建时机与等待

`acm.usb0` 实例在 `mkdir functions/acm.usb0` 时由 `gserial_alloc_line()`
注册 tty 设备，因此 `write_UDC` 之后 `/sys/class/tty/ttyGS0/dev` 通常已经存在。
M5 仍然按要求在 `write_UDC` 成功后等待，最多 10 秒：

```c
for(i=0;i<M5_TTY_WAIT_S;i++){
    if(read_text_value("/sys/class/tty/ttyGS0/dev",...) == 1 &&
       m5_parse_major_minor(...)){
        mknodat("/dev/ttyGS0", S_IFCHR|0666, makedev(maj,min));
        if(exists("/dev/ttyGS0")) return 1;
    }
    nsleep(1);
}
```

超时后打印 `ACM-TTY result=TIMEOUT wait_limit_s=10 node=0`，不启动 echo，
不额外阻塞 30 秒，继续 `verify_UDC`/banner/handoff。

### 3.3 echo 子进程与父进程窗口

`configure_acm_gadget()` 中：

```c
bind_ok = gadget_write_step("write_UDC", GADGET_ROOT "/UDC", "a600000.dwc3\n");
if(bind_ok) m5_acm_run();
else klog("FX3DIAG: ACM-ECHO skipped reason=write_UDC_failed\n");
if(!gadget_verify_udc()) ok=0;
...
```

`m5_acm_run()` 的顺序：

1. `m5_ttygs_node()`（≤10 s）；
2. `m5_iommu_prepare()` + `m5_iommu_snapshot("start")`——**在 open 之前**，
   这样 `gs_open()` 首次 queue DMA 产生的 fault 会落进 end-start delta；
3. `open("/dev/ttyGS0", O_RDWR|O_NOCTTY|O_NONBLOCK)`；
4. `mmap(MAP_SHARED|MAP_ANONYMOUS)` 共享计数；失败则 static fallback 并打印
   `shared=static reason=mmap_failed`；
5. `klog("ACM-ECHO ready …")`；
6. `clone(SIGCHLD)` 子进程；
7. 父进程关闭自己的 fd，`nsleep(1)` ×30，每 5 秒打印共享 `rx/tx`；
8. `m5_iommu_snapshot("end")`、verdict、`wait4(WNOHANG)`、`parent=done`。

子进程：

- `m5_tty_raw(fd)`：`iflag=oflag=lflag=0`，`cflag=B115200|CS8|CREAD|CLOCAL`，
  `VTIME=0/VMIN=1`；
- 循环 30 次，每次 `poll(fd, POLLIN, 1000ms)`；
- 读到数据后写 `FX3ACM:<原始字节>`；写失败最多立即重试 3 次；
- 每次成功 echo 打印 `FX3DIAG: ACM-ECHO bytes=<rx> tx=<tx> write_rc=<n>`；
- 30 次后打印 `child=exit`，`exit_group(0)`。

`FX3ACM:` 前缀是设备侧加的，主机期望的完整子串为
`FX3ACM:FX3-ACM-PING`（主机发送 `FX3-ACM-PING\n`，设备回写
`FX3ACM:FX3-ACM-PING\n`）。

### 3.4 时间预算（≤45 s）

| 段 | 上限 |
|---|---|
| ttyGS0 sysfs 等待 | 10 s |
| echo/父进程窗口 | 30 s |
| **M5 ACM 增量合计** | **40 s** |
| 原 S2 `nsleep(6)` | 被上述窗口替换，不叠加 |
| 原 S2 handoff 前 15 s 取证等待 | 保留，不计入 ACM 增量 |

因此 ACM 逻辑对 kexec 的额外阻塞最坏 40 s < 45 s。子进程 30 次 poll 每次 1 s，
父进程 30 次 `nsleep(1)`，`wait4` 使用 `WNOHANG`，没有无界等待。

### 3.5 主机发送了但 ttyGS0 没读到：tty/ACM vs SMMU DMA

`m5_iommu_snapshot()` 在窗口两端读取 `syslog(READ_ALL)` 的 128 KiB 快照，
扫描 `arm-smmu`/`iommu` 行中的整词 `fault`（避免把 `default` 当 fault），并统计：

- `Adding to iommu group 0`；
- `dwc3 msm iommu domain not available`；
- `/sys/kernel/iommu_groups/0/devices`；
- `/sys/kernel/debug/devices_deferred`；
- `smmu_bound=`（`/sys/bus/platform/drivers/arm-smmu/15000000.apps-smmu`
  或 `arm_smmu` 变体）。

`CONFIG_IOMMU_DEBUGFS=n`，所以 `/sys/kernel/debug/iommu` **不会存在**；
init 会挂 debugfs 到内核预创建的 `/sys/kernel/debug` mount point 并打印
`iommu_dir=0`，然后依靠 dmesg 快照与 sysfs group0 作为回退。这一点在
`evidence.json` 的 `iommu_observation` 中明确记录。

verdict 规则：

| 设备侧结果 | 含义 |
|---|---|
| `rx=0, fault_delta=0` | 主机没发、主机 ACM 未绑定，或 tty 层没把数据送到 ttyGS0；**不是** SMMU DMA fault |
| `rx=0, fault_delta>0` | 窗口内出现 arm-smmu/iommu fault；优先判 SMMU DMA |
| `rx>0, tx=0` | tty 输出或 IN-DMA 问题 |
| `rx>0, tx>0` | echo 数据面已走通（仍需主机侧 match 确认） |

注意：skip-init 下硬件保留 bootloader 的 SMR/S2CR/CB 配置，但软件
`smrs[]`/`context_map` 为空，`smr_mask_test` 会把 SMR[0] VALID 写成 0，
`CONFIG_ARM_SMMU_SELFTEST` 未开使 interrupt selftest 为空。因此 M5 **不假设**
SMR0 或 handoff SMR 仍然有效；上面的 fault 观测就是为这种失败准备的。

---

## 4. 主机侧：`acm_probe.py`

仅使用 Python 标准库（`termios`/`fcntl`/`select`/`subprocess`/`json`），不依赖
pyserial。

### 4.1 用法

```bash
python3 /home/bruce/kernel_build/fx3_device_analysis/m5-acm-20261130/acm_probe.py
```

常用参数：

```bash
# 等待更久（默认 120 s；设备从启动到 1d6b:0104 约 50-60 s）
python3 acm_probe.py --wait 150

# 指定 VID:PID / 读超时
python3 acm_probe.py --vidpid 1d6b:0104 --read-timeout 5

# 同时保存 JSON
python3 acm_probe.py --json-out /tmp/m5-acm.json

# 离线 pty 自测（不需要设备）
python3 acm_probe.py --tty /dev/pts/N --read-timeout 3
```

默认值：

| 参数 | 默认 | 说明 |
|---|---|---|
| `--wait` | 120 s | 等待 `1d6b:0104` 出现 |
| `--tty-wait` | 15 s | 出现后等待 `/dev/ttyACM*` |
| `--read-timeout` | 5 s | 发送后读取 echo |
| `--poll-interval` | 0.25 s | USB/tty 重扫间隔 |
| 打开重试 | 2 s（内置，无参数） | EBUSY/ENODEV 重试 |
| `--vidpid` | `1d6b:0104` | gadget ID |

24 秒枚举窗口内的最坏主机耗时：`--tty-wait 15 + 内置 open 重试 2 + --read-timeout 5 = 22 s < 24 s`（open 通常立即成功，典型为 20 s）。
M5 设备窗口约 45–50 s（write_UDC 后 30 s echo + 15 s 取证等待 + diag），因此实际有充足余量。

### 4.2 选择 tty 的规则

1. 启动时记录已有 `/dev/ttyACM*` 作为 baseline；
2. `lsusb`（缺失则 sysfs）轮询 `1d6b:0104`；
3. 优先选择 **sysfs VID/PID 匹配**的 ttyACM；
4. 其次选择 baseline 中不存在的 **新出现**节点；
5. 不会使用 baseline 中已存在且不匹配的旧 ACM 节点（避免打到无关调制解调器）。

`/sys/class/tty/ttyACM*/device` 向上走到 USB 设备节点读取
`idVendor`/`idProduct`，因此即使 `/dev/ttyACM0` 是上次残留也能正确排除。

### 4.3 打开与 termios

```python
fd = os.open(tty, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
# iflag=oflag=lflag=0
# cflag = CS8|CREAD|CLOCAL（清除 CSIZE/PARENB/CSTOPB/CRTSCTS）
# ispeed=ospeed=B115200, VMIN=1, VTIME=0
# TIOCMBIS DTR|RTS（best effort）
# tcflush(TCIOFLUSH)
```

随后 `write_all(fd, b"FX3-ACM-PING\n")`，`select` 循环读取最多 5 秒，
直到收到 `FX3ACM:FX3-ACM-PING`。

### 4.4 输出与退出码

输出一个 JSON 对象（示例为 pass）：

```json
{
  "schema": "fx3-m5-acm-probe/1",
  "status": "pass",
  "reason": "echo_match",
  "match": true,
  "mode": "usb-wait",
  "gadget": {
    "vidpid": "1d6b:0104",
    "seen": true,
    "line": "Bus 005 Device 009: ID 1d6b:0104 Linux Foundation Multifunction Composite Gadget",
    "source": "lsusb",
    "after_s": 52.31
  },
  "tty": {
    "path": "/dev/ttyACM0",
    "dev": "239:0",
    "usb_ids": ["1d6b", "0104"],
    "raw_115200": true,
    "termios_ok": true
  },
  "sent_ascii": "FX3-ACM-PING",
  "received_ascii": "FX3ACM:FX3-ACM-PING",
  "expected": "FX3ACM:FX3-ACM-PING",
  "timings": {"send_s": 0.001, "read_s": 0.012, "total_s": 53.02}
}
```

退出码：

| 码 | 含义 |
|---|---|
| 0 | pass，echo 匹配 |
| 1 | 设备已见、tty 已开，但 echo 不匹配 |
| 2 | `--wait` 内未见 `1d6b:0104` |
| 3 | 设备已见，但没有可用的 `/dev/ttyACM*` |
| 4 | open/termios 失败（含权限） |
| 5 | 读取错误或设备断开 |

`/dev/ttyACM*` 不存在时的 skip JSON 会带 `reason=no_ttyacm_dev_node`、
`sysfs_acm` 列表和提示（检查 `dmesg | grep cdc_acm`；若 sysfs 有 `dev`
major:minor，可用 root `mknod` 手动创建）。权限不足会明确提示 dialout 组，
而不是误报为 ACM 数据失败。

### 4.5 主机脚本自测（离线）

`builder/test_acm_probe_pty.py` 用 pty 对模拟设备：

- pty 自测：`status=pass`、`match=true`、收到 `FX3ACM:FX3-ACM-PING`、退出 0；
- 无设备路径：`--vidpid ffff:ffff --wait 0.5` → `status=skip`、
  `reason=gadget_not_seen`、退出 2。

审计实际运行了该自测，结果在
`m5_acm/evidence/acm-probe-self-test.json`，`all_pass=true`。

---

## 5. 构建结果

| 产物 | SHA256 | 大小 |
|---|---|---|
| `m5_acm/m5-acm.img` | `10cc2b2ff5aaa220aeb1155ea0d95f51d79afb4504ee975b359dcad998f80a83` | 77,504,512 |
| `kernel.Image` | `5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4` | 41,875,968 |
| `dtb-v3e.dtb` | `33e261e6895cb986a9edaceb751f7eb707c3bfde2d73e063bf57a4e547c1132d` | 572,341 |
| `initramfs-kcap.cpio.gz` | `d4e416de439968dd0f925280c8a42d6818312be67ae70e81be9ea15ad5defbab` | 35,047,047 |
| `initramfs-kcap.cpio` | `b99a48371182499eed507d624d4c3ef7b15d06d624d1578c51538d8a336b7c8f` | 101,157,860 |
| `init_kexecfull` | `906e8f8f06c23ff1310d8e6eebfa765bb96932514ff1cd245a16ce8793b65541` | 168,048 |
| `init_kexecfull.c` | `eabe620ac7c0b1ecdd1a41dbbe729a42da4a9ea08bbee81549133373edf7768b` | 135,376 |
| `cmdline.txt` | `91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27` | 344 |
| `m5_gadget_helpers.c` | `abc522d17355fb61181ac69399babe74d0b0df9200bfadf9cf9d6764336f459b` | 23,230 |
| `acm_probe.py` | `bb6d6f72e9251815c1f56b80978ccf2889f29d1ed6c8a83ad482be17915f9b61` | 14,822 |

镜像比 S2 大 16,384 B：init 代码/字符串增加，cpio.gz 增大，按页对齐后净增。

boot header v2 回读：`kernel_size/ramdisk_size/dtb_size` 与文件一致，三段
SHA256 分别等于 `kernel.Image`、`cpio.gz`、`dtb-v3e.dtb`，cmdline 与
`cmdline.txt` 一致，header_version=2。

复现性（`evidence/repro-build.json`）：连续两次构建以下哈希完全一致：

```
m5-acm.img             10cc2b2f…
init_kexecfull         906e8f8f…
initramfs-kcap.cpio.gz d4e416de…
initramfs-kcap.cpio    b99a4837…
dtb-v3e.dtb            33e261e6…
build-provenance.json  (两次一致)
```

---

## 6. 模块与 ABI

模块集：**39 个**，与 S2 完全相同（Stage-A 34 + dist 5：`phy-generic.ko`、
`redriver.ko`、`eud.ko`、`dwc3-msm.ko`、`arm_smmu.ko`）；没有
`dwc3-no-pullup.ko`。

| 指标 | M5 |
|---|---|
| module_count | 39 |
| total_imports | 2067 |
| kernel imports | 1973 |
| peer imports | 94 |
| mismatches | **0** |
| untracked imports | **0** |
| `module_layout` | **`0x0222dd63`** |
| module_layout 覆盖 | 39/39 |
| kernel Module.symvers | `b728e000…` |
| peer Module.symvers | `925ddca2…` |

`arm_smmu.ko` 仍是钉住的 skip-init 模块（`92618390…`），二进制含
`qcom,skip-init`；`qcom-scm.ko` 仍是 SCM r1 overlay（`8eefb6e0…`）。

---

## 7. 静态检查（120 项，全部通过）

关键项：

| 检查 | 结果 |
|---|---|
| cpio.gz / cpio / init / 镜像哈希与 provenance 一致 | PASS |
| module_count=39、模块列表与 provenance 一致 | PASS |
| `arm_smmu.ko` = 钉住 skip-init 模块，含 `qcom,skip-init` | PASS |
| `dwc3-no-pullup.ko` 不在 cpio；无 `dwc3_no_pullup` 符号 | PASS |
| `qcom-scm.ko` = SCM r1 overlay | PASS |
| `dev/kmsg` 在 initramfs 中 | PASS |
| init 二进制含 early SMMU / S2 DT probe / M5 banner / ACM markers | PASS |
| init 源码 early 块唯一、早于 `gcc-sm8250`、内部顺序正确 | PASS |
| S2 SCM gate / Stage-A IOMMU / SSPHY / write_UDC / verify_UDC 全在 | PASS |
| `nsleep(6)` 已消失；`if(bind_ok)m5_acm_run();` 唯一 | PASS |
| `m5_dev_early()` 在 sysfs mount 之后、`init-alive` 之前 | PASS |
| devtmpfs mount + `/dev/kmsg` 安全网 + `mknodat` ttyGS0 全在 | PASS |
| snapshot 在 ttyGS0 open 之前 | PASS |
| `M5_TTY_WAIT_S 10`、`M5_ACM_SECONDS 30`、合计 40 ≤ 45 | PASS |
| 子进程 poll 1 s、exit_group、echo 前缀 `FX3ACM:` | PASS |
| dmesg fault 整词扫描、group0 sysfs、debugfs 准备 | PASS |
| `Adding to iommu group 0` / `dwc3 msm iommu domain not available` 锚点 | PASS |
| S2 源码缺失行只有 `nsleep(6)` 与旧 banner | PASS |
| m5_insert 相对 s2_insert 只改 banner 一行 | PASS |
| DT：iommus 存在、phandle→apps-smmu、`#iommu-cells=2`、skip-init、dr_mode=otg、qcom_scm 节点 | PASS |
| DT：节点集与 S1 相同，diff 只有 `+/soc/ssusb@a600000/iommus` | PASS |
| boot image：sizes 自洽、三段 SHA256、cmdline、header v2 | PASS |
| 受控内核：DEVTMPFS=n、ACM/U_SERIAL=y、IOMMU_DEBUGFS=n、selftest/TZ off | PASS |
| ABI：0 mismatch、0 untracked、`0x0222dd63` 39/39、symvers 钉住 | PASS |
| 两次构建哈希一致 | PASS |
| 主机脚本语法、无 pyserial、token、默认值 22 s < 24 s（典型 20 s） | PASS |
| 主机脚本 pty 自测 pass + 无设备 skip | PASS |
| S2 回退镜像哈希钉住 | PASS |

完整逐条结果：`m5_acm/evidence/static-checks.json`（120 项，0 失败）。

---

## 8. S1/Luna 审计结论的纳入

M5 的设计没有改动 S2 的 SMMU/DT，只增加数据面与观测。报告中明确记录：

1. **arm_smmu 成功 probe 在 gcc-sm8250/GDSC 之后**；early 加载只让前两次 probe
   在 TBU 处 `-517` defer。GCC 前裸读 `ID0=00240406/ID1=ID2=0` 不能当作
   SMMU 已就绪的证据。M5 保留原 early 块（哈希 `3d94affd…` 与 S2 相同），
   并在 ACM 窗口记录 `smmu_bound=`。
2. **`qcom,skip-init` 的代价**：硬件保留 bootloader 的 SMR/S2CR/CB，
   但软件 `smrs[]`/`context_map` 为空（无 `CONFIG_MSM_TZ_SMMU`、无
   `qcom,handoff-smrs`）；`smr_mask_test` 会把 SMR[0] VALID 写成 0；
   `CONFIG_ARM_SMMU_SELFTEST` 未开，interrupt selftest 为空。
   因此 M5 的 ACM 数据面**不假设** SMR0/handoff SMR 仍有效。
3. **Luna MAX 结论**：`dwc3 msm iommu domain not available` 是
   `dwc3_msm_iommu_get_domain()` 查询 DWC3 子设备 `a600000.dwc3`，而
   iommus/group 在父设备 `a600000.ssusb`；`linux,sysdev_is_parent` 让 DMA
   走父设备。**它不是 DMA 没有 domain 的证据**，M5 不为它改 SMMU/DT。
4. **`disabling translation`** 是 kexec handoff 的 apps-SMMU shutdown，
   不是运行期 S2CR 变化。
5. M5 先做 ACM tty 双向数据；若数据面失败，再考虑 ICC/私有 domain。

---

## 9. 设备运行计划（本任务未执行）

> 以下全部是设备操作，必须由外层明确授权后执行；本报告不构成授权。

### 9.1 运行前

1. 校验镜像：
   `sha256(m5-acm.img) == 10cc2b2ff5aaa220aeb1155ea0d95f51d79afb4504ee975b359dcad998f80a83`，
   大小 77,504,512 B。
2. 主机脚本已就位：`acm_probe.py`，sha256
   `bb6d6f72e9251815c1f56b80978ccf2889f29d1ed6c8a83ad482be17915f9b61`。
3. 回退镜像 S2：
   `/home/bruce/kernel_build/fx3_device_analysis/s2-iommus-20261130/s2_iommus/s2-iommus.img`
   `3aacacb2c6323a596da96300d505ba1e3ad4520a82ed44ca138782eade901a6d`
   （M4 实机已验证枚举）。
4. 确认 FFS/reader 通道可用；确认设备 stock 可恢复。
5. 在主机上先启动 `acm_probe.py`（可 `--wait 150`），再启动设备/刷入镜像。

### 9.2 设备日志观察点（按顺序）

| # | 锚点 | 含义 |
|---|---|---|
| 1 | `FX3S2: dt_ssusb_iommus=000000470000000000000000 … arm_smmu_module=PRESENT` | 新 DT 生效、arm_smmu 模块已加载 |
| 2 | `FX3S1: early_arm_smmu before_gcc=1` | early 块跑完，没有挂死 |
| 3 | `SMMU-PROBE-BREADCRUMB … probe_success_exit ret=0` | apps-SMMU probe 成功 |
| 4 | `IOMMU-STAGEA-BOUNDARY … apps_smmu_driver=…/arm-smmu` | apps-smmu 绑定 |
| 5 | `SSPHY-WAIT result=BOUND`、`SMB5-WAIT result=BOUND` | PHY/充电器链 |
| 6 | `DWC3-PROBE … udc=PRESENT` | DWC3 绑定并创建 UDC |
| 7 | `GADGET step=write_UDC rc=13` | 真实 pullup 已发出 |
| 8 | `FX3DIAG: DEV mount_devtmpfs rc=-19 kmsg=1 fallback=mknodat` | DEVTMPFS 不可用，走 mknod 回退且 kmsg 仍在 |
| 9 | `FX3DIAG: ACM-TTY wait_s=… dev=<maj:min> mknod_rc=… node=1` | ttyGS0 节点创建成功 |
| 10 | `FX3DIAG: ACM-ECHO ready …` | echo 子进程启动 |
| 11 | `FX3DIAG: ACM-ECHO bytes=… tx=…`（主机 ping 后） | ttyGS0 收到/回写数据 |
| 12 | `FX3DIAG: ACM-IOMMU phase=start/end … faults=… fault_delta=…` | SMMU/IOMMU 观测 |
| 13 | `FX3DIAG: ACM-ECHO verdict=ECHO-DATA-SEEN …` | 设备侧数据面判据 |
| 14 | `verify_UDC rc=0`、`GADGET result=BOUND` | 30 s 窗口后 UDC 仍绑定 |
| 15 | `FX3ISO: phase=msm-dwc3-m5-acm; … acm_echo=ttygs0` | M5 banner，进入原 handoff |
| 16 | 原 S2 的 `FX3ISO: kexec_file_load_rc=0`、`final=normal capture_ok=1 diagnostic_chain_ok=1` | 取证完成并回 stock |

主机侧预期：`acm_probe.py` 输出 `status=pass`、`match=true`、
`received_ascii` 包含 `FX3ACM:FX3-ACM-PING`，退出码 0。

### 9.3 失败定位表

| 现象 | 判断 | 下一步 |
|---|---|---|
| 无 `mount_devtmpfs rc=-19` 行 | init 没走到 M5 代码/镜像不对 | 校验镜像与 boot header，不回退 S2 |
| `ACM-TTY result=TIMEOUT` | ttyGS0 未注册或 sysfs dev 不可读 | 看 `mkdir_functions_acm_usb0`/`symlink_acm_usb0` 的 rc；确认 f_acm/u_serial 已 built-in |
| `ACM-ECHO result=OPEN-FAIL` | mknod 权限/节点问题 | 看 `mknod_rc`；确认 `/dev` 可写；本内核无 devtmpfs，节点必须由 init 创建 |
| `ACM-ECHO result=NO-TTYGS0` | 同上 | 同上 |
| 主机 `no_ttyacm_dev_node` | 主机 cdc_acm 未绑定或 udev 未建节点 | 主机 `dmesg | grep cdc_acm`；按 JSON 提示用 sysfs `dev` mknod |
| 设备 `rx=0, fault_delta=0` | tty/ACM 层或主机没发 | 主机脚本 JSON 的 `sent_*`、`tty.usb_ids`；检查主机是否打开正确 ttyACM |
| 设备 `rx=0, fault_delta>0` | **SMMU DMA fault**（skip-init SMR0 失效的典型表现） | 保留 dmesg `fault_line`；不要把 `dwc3 msm iommu domain not available` 当作唯一证据；考虑 ICC/私有 domain 的下一实验 |
| 设备 `rx>0, tx=0` | tty 输出或 IN-DMA | 看 `write_rc` 与 `fault_line`；区分 tty 缓冲满与 IN 方向 DMA |
| 主机 `echo_mismatch` 但设备 `tx>0` | 主机读路径/线路编码/tty 选错 | 检查 `termios_ok`、`raw_115200`、`tty.usb_ids`；重跑脚本 |
| `disabling translation` 出现在 handoff 前后 | kexec shutdown 的正常日志，不是运行期 S2CR 变化 | 不作为失败依据 |

### 9.4 回退

**任何异常立即回 S2，不在 M5 上自动重试。**

| 级别 | 镜像 | SHA256 | 说明 |
|---|---|---|---|
| 0（当前实验） | `m5_acm/m5-acm.img` | `10cc2b2f…` | 未上机 |
| 1（首选回退） | `s2_iommus/s2-iommus.img` | `3aacacb2…` | M4 实机已验证：主机连续 24 s 看到 `1d6b:0104`，`capture_ok=1` |
| 2（安全基线） | `d3/d3np-no-pullup.img` | `bd81d603…` | M1：configfs/composite/UDC start 稳定，无 pullup |
| 3（最终兜底） | 设备 stock boot 分区原镜像 | — | 由外层授权会话按其流程恢复 |

---

## 10. 风险与未证明

按可能性/影响排序：

1. **skip-init 下 SMR0 失效导致 ACM bulk DMA fault（最高）**。枚举成功只证明
   EP0/描述符路径可用；bulk OUT/IN 是第一次真正搬运数据。M5 已加入
   `fault_delta`/`fault_line` 判据，但不能离线证明数据面可用。
2. **主机 cdc_acm/udev 未创建 `/dev/ttyACM0`**。脚本会给出 skip JSON 和
   sysfs `dev` 提示；这属于主机环境，不是设备 ACM 失败。
3. **30 秒窗口对慢主机/慢 udev 不够**。默认 `--tty-wait 15 + 内置 open 重试 2 + read 5 = 22 s`
   （open 通常立即成功，典型 20 s），在 24 s 窗口内；若主机枚举明显更慢，可增大 `--read-timeout`/`--tty-wait`，
   但不要超过设备窗口（约 45–50 s）。
4. **`CONFIG_IOMMU_DEBUGFS=n`**，无法直接读 `/sys/kernel/debug/iommu/*`；
   设备侧回退到 dmesg 快照 + `/sys/kernel/iommu_groups/0/devices`。
   dmesg 可能因 `dmesg_restrict` 不可读；此时 verdict 为 `UNKNOWN`，
   只能依赖主机侧结果与已有锚点。
5. **mmap 失败时的计数回退**。若 `MAP_SHARED|MAP_ANONYMOUS` 失败（极不可能），
   父进程看到的 `rx/tx` 为 0，子进程日志仍准确；verdict 可能误判为
   `NO-HOST-DATA`。设备日志会打印 `shared=static reason=mmap_failed`。
6. **`disabling translation` 与 `dwc3 msm iommu domain not available` 容易被误读**。
   前者是 kexec shutdown；后者是子设备查询/父设备 DMA 的差异，不是
   “没有 DMA domain”。报告与 JSON 均已标注。
7. **M5 未改变 S2 的 SMMU/DT/pullup**，因此 S2 的 R1（attach 挂死）、
   R2（首个翻译 DMA）风险仍然存在；M5 只是把 R2 的观测推进到 bulk 数据面。

未证明：

- 设备上 ACM 双向数据实际可用（未做设备操作）；
- ttyGS0 在 skip-init apps-SMMU 下的 bulk DMA 行为；
- 主机 cdc_acm 绑定与 `/dev/ttyACM` 创建（取决于测试主机）；
- 30 秒窗口对任意主机都足够。

---

## 11. 复现

```bash
cd /home/bruce/kernel_build/fx3_device_analysis/m5-acm-20261130
python3 builder/build_m5_acm.py      # 单次构建
python3 builder/repro_check.py       # 两次构建 + 哈希一致性
python3 builder/test_acm_probe_pty.py # 主机探针 pty 自测
python3 builder/audit_m5.py          # 120 项审计 + evidence/SHA256SUMS
```

详见 `REBUILD.md`。

---

## 12. 中文总结（约 200 字）

M5 离线构建成功：`m5-acm.img`（`10cc2b2f…`，77,504,512 B），39 个模块 ABI
全通过（2067 imports、0 mismatch、`module_layout 0x0222dd63`），120 项静态/
主机自检全过，两次构建哈希一致。设备侧在 S2 的真实 pullup 后，从
`/sys/class/tty/ttyGS0/dev` 用 mknodat 建节点（内核 DEVTMPFS=n），fork 30 秒
echo 子进程，回写 `FX3ACM:<主机数据>`，父进程并行等 30 秒并打印
ready/bytes/verdict；tty 等待 ≤10 s，ACM 增量 ≤40 s，`/dev/kmsg` 有安全网。
主机 `acm_probe.py` 等 `1d6b:0104`、开 ttyACM、发 `FX3-ACM-PING`，期望
`FX3ACM:FX3-ACM-PING`，正常输出 `status=pass` 并退出 0。窗口内还扫描
arm-smmu/IOMMU fault，用 `fault_delta` 区分 tty/ACM 层与 SMMU DMA。
最大风险是 skip-init 下 SMR0 失效导致 bulk DMA fault；异常立即回 S2
（`3aacacb2…`）。

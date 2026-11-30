# Phase2 ADB R1 报告：S2 + FunctionFS ADB gadget + 最小用户态 ADB server

日期：2026-11-30  
任务目录：`/home/bruce/kernel_build/fx3_device_analysis/phase2-adb-20261130/`  
组件：`msm-dwc3-phase2-adb`（R1 离线候选）  
基线：S2 `msm-dwc3-s2-iommus`（M4 实机已验证：apps-SMMU + DWC3 iommus + 真实 pullup，主机枚举 `1d6b:0104`）  
性质：**纯离线构建/审计**。本任务未执行 adb、fastboot、su、刷写或启动；未读写任何设备分区。

---

## 0. 结论

| 项目 | 结果 | 状态 |
|---|---|---|
| 5.15 受控内核是否支持 FunctionFS | `CONFIG_USB_F_FS=y`、`CONFIG_USB_CONFIGFS_F_FS=y`，f_fs 内建（非模块） | **CONFIRMED** |
| 是否需要重编内核 | **不需要**；只改 initramfs 中的 `init` | **CONFIRMED** |
| 推荐最小 ADB 路径 | 自写极简 userspace ADB server + FunctionFS（路径 b） | **CONFIRMED（设计）/ HYPOTHESIS（运行时）** |
| 镜像 | `adb_r1/phase2-adb.img`，77,500,416 B | 构建完成 |
| 镜像 SHA256 | `77bba92b4b6c2c522d71f1dfca8d1561c8546c789f9a93d0df37cb3f25632a3a` | — |
| init | `2af3be73ccee27c4555a60bea6ccdc163f361486b7807932b97e6d39b4a111db`，160,480 B | — |
| initramfs.cpio.gz | `1ca36a54a6d7428f9677bdfa48f2abc80d046633d2293bcb6d9f188283d8bfed` | — |
| 静态/ABI/主机协议审计 | **83/83 通过** | CONFIRMED（离线） |
| 主机协议单元测试 | 10 组场景 PASS（CRC/CNXN/OPEN/OKAY/WRTE/CLSE/拒绝/退出/坏包/重连） | CONFIRMED（主机 x86-64） |
| 模块 | 39 个，与 S2 逐字节相同 | CONFIRMED |
| 5.15 FFS 数据面 | 未在设备上验证 | **UNKNOWN** |

**一句话**：内核已经内建 f_fs，唯一缺的是“谁来写 FFS 描述符、谁来讲 ADB 协议”。R1 把这部分做成
freestanding init 内的一个最小 ADB server（无 libc、无 fork/exec、无 adbd），只替换 S2 的
`configure_acm_gadget()` 调用点，保留 S2 全部 SMMU/DT/PHY/GDSC/SCM 逻辑与 ACM 回退函数。
最大风险是 5.15 上 f_fs 的 bulk 数据面（与 ACM 同一条 DWC3→父设备 SMMU DMA 路径）尚未实机验证。

---

## 1. Q1：5.15 受控内核的 FunctionFS 支持

### 1.1 配置（两处独立证据）

受控 `.config`（`usb-phy-core-controlled-pair-20261129/builds/patched-artifacts/.config`）
与 Arm-B `kernel.Image` 内嵌 IKCONFIG（`extract-ikconfig`，6998 行）一致：

```
CONFIG_USB_GADGET=y
CONFIG_USB_CONFIGFS=y
CONFIG_USB_CONFIGFS_F_FS=y
CONFIG_USB_F_FS=y
CONFIG_USB_LIBCOMPOSITE=y
CONFIG_CONFIGFS_FS=y
CONFIG_USB_CONFIGFS_UEVENT=y
CONFIG_USB_DWC3=y
CONFIG_USB_DWC3_DUAL_ROLE=y
```

- `.config` SHA256：`2fd02f997518680e6bb585bb2f04d22d438e38e14a8dda4abfac7b2225d01a1a`；
  `System.map`：`cbfbf10926d07eedb5ac774ca4ab5ccee2f23b21640ceaa6a34f6919a85828bd`；
  `modules.builtin`：`faa710a5f2c8115e6924944728c84027f52c07466ec5e2d4202e75529f26cb94`
  （见 `adb_r1/build-provenance.json` 的 `kernel_ffs` 段）
- 内嵌 config 抽取成功且包含 `CONFIG_USB_F_FS=y`（审计项 `embedded_config_extract`）
- 结论：**CONFIRMED**，内核原生支持 FunctionFS，无需重编。

### 1.2 是内建还是模块

| 证据 | 结果 |
|---|---|
| `modules.builtin` | 含 `kernel/drivers/usb/gadget/function/usb_f_fs.ko`（builtin 条目） |
| `System.map` | `ffs_fs_type`、`ffs_alloc_inst`、`ffs_func_bind`、`ffs_fs_get_tree`、`ffs_ep0_write`、`ffs_epfile_io` 全部存在 |
| `kernel.Image` 字符串 | `functionfs`、`FFS_ACTIVE`、`FFS_DEACTIVATED`、`drivers/usb/gadget/function/f_fs.c` |
| 内核版本 | `5.15.197-o-g5f6c469e916c-dirty`，AArch64 |

**CONFIRMED：f_fs 是内建（=y），不是 `f_fs.ko`。** S2/D3 的 initramfs 里本来就没有 f_fs 模块，
也不需要；S2 只是没有创建 `functions/ffs.*`。`usb_f_fs.ko` 出现在 `modules.builtin`
只是因为该配置把 function 编进了内核（builtin 列表同样会列出）。

### 1.3 如果未包含（假设性，最小方案）

R1 不需要。若未来换内核且 f_fs 缺失，最小方案按代价排序：

1. **内核重编（推荐，如果必须）**：在原 Arm-B 配置上打开
   `CONFIG_USB_CONFIGFS_F_FS=y`、`CONFIG_USB_F_FS=y`（依赖已满足：`CONFIG_USB_CONFIGFS=y`、
   `CONFIG_USB_LIBCOMPOSITE=y`、`CONFIG_CONFIGFS_FS=y`）。代价：Image 哈希变化 → 必须重跑
   39 个模块的 ABI/vermagic 审计与 S2 的静态门禁；SMMU/DT 不变。
2. **模块化**：用 `iommu-cma-provider-stage-a-r1-20261129/source/kernel` 的
   `Module.symvers` 构建 `usb_f_fs.ko`（+ 必要时 `libcomposite.ko`、`configfs.ko`）并放进
   initramfs。代价：f_fs 依赖 libcomposite 的 `usb_add_function`/`usb_interface_id`/
   `config_ep_by_speed` 等导出符号，且模块 ABI/vermagic/加载顺序都要重新验证；比路径 b 本身更复杂。
3. 本任务选择：**不重编内核**，把复杂度留在 userspace（路径 b）。

---

## 2. Q2：三条最小 ADB 路径逐条评估

### 2.1 (a) stock Android `adbd` + FunctionFS

| 检查 | 结果 | 状态 |
|---|---|---|
| 诊断 initramfs 里是否有 adbd | 51 个 cpio 条目：`init` + 39 个 `.ko` + `/rkernel` + `/rinitrd` + dev 节点；**无 adbd** | CONFIRMED |
| stock 侧 `/rinitrd` 是否有 adbd | 9 条目：`init`(4 KB) + `fx3roops.ko` + dev/proc/sys/config/tmp；**无 adbd** | CONFIRMED |
| 工作区是否有 stock system/super 镜像可提取 adbd | 只有 `images/boot.img`、`images/dtbo.img`；无 `system.img`/`super.img`/`vendor_boot.img` | CONFIRMED（缺失） |
| adbd 的 ABI/依赖 | Android 12/13 adbd 动态链接 bionic（`linker64`、`libc.so`、`libbase`、`libcutils`、`liblog`、`libselinux`、`libcrypto`、`libprotobuf_lite` 等），并依赖 property service（`/dev/__properties__`）、SELinux 策略、`/data/misc/adb/adb_keys`（或 `ro.adb.secure=0`） | **HYPOTHESIS（基于 Android 通用结构；本工作区无二进制可直接验证）** |
| 本 initramfs 是否有 libc/property service | 无；init 是 freestanding（无 libc） | CONFIRMED |

**判断**：路径 (a) 在这个最小 initramfs 里**不可行**：既没有 adbd 二进制，也没有 bionic 运行时、
property service 和 key 存储；即便从 stock 分区拷出整套 `/system/lib64`，还要处理 SELinux 与
property 初始化，远超“最小 ADB”。若未来要在 stock 4.19 的 reader 阶段跑 adbd，那是另一条
（与 stock USB gadget 竞争 UDC 的）路线，不属于本阶段。**不推荐。**

### 2.2 (b) 自写极简 userspace ADB server（推荐）

- 载体：已有的 freestanding `init`（AArch64、静态、无 libc、无 fork/exec）。
- 传输：FunctionFS（内核内建），`ep0` 写描述符/字符串，`ep1`=IN，`ep2`=OUT。
- 协议：CNXN / OPEN / OKAY / WRTE / CLSE；CRC32；不请求 AUTH；不宣告 `shell_v2`
  （让主机走 legacy `shell:<cmd>`）。
- 命令：`echo`、`uname`、`id`、`cat <绝对路径>`、`dmesg`、`help`、`phase2-exit`。
- 优点：无新增二进制依赖；代码可离线单元测试；与 S2 的差异只有一个调用点 + 一个代码块。
- 代价：只支持最小命令集，不是完整 adbd；60 秒窗口。

### 2.3 (c) 继续用 ACM 承载自定义协议

- 与 adb 不兼容（`adb devices` 不会识别）。
- 但它是**已验证/在建的已知可用回退**：S2 的 configfs ACM 枚举（M4），M5 的 `ttyGS0` echo。
- 结论：保留为诊断/回退路径，不作为 ADB 方案。

### 2.4 USB 描述符/字符串与主机期望（方案 b）

| 项 | 值 |
|---|---|
| VID:PID | **`18d1:4ee7`**（Google “adb only”；主机 `51-android.rules` 命中 `MODE=0660 GROUP=plugdev`，当前用户 `bruce` 在 `plugdev` 组） |
| 备选 VID:PID | `22d9:2767`（Oppo debug，也有 udev 规则；与 stock `22d9:2769` 区分） |
| bcdUSB / bcdDevice | `0x0200` / `0x0100` |
| max_speed | `high-speed`（显式限制 HS；ffs 无 SS 描述符，SSPHY/USB3 不在本里程碑） |
| bDeviceClass | 0（per-interface） |
| 接口 0 | class **0xff**, subclass **0x42**, protocol **0x01**, `bNumEndpoints=2`, `iInterface=1` |
| 端点 | `0x81` bulk IN（FS 64 / HS 512）、`0x02` bulk OUT（FS 64 / HS 512） |
| 设备字符串 | manufacturer `fx3`、product `FX3 Phase2 ADB`、serial **`FX3ADB0001`** |
| FFS 字符串 1 | `FX3 ADB`（modern strings 格式：magic 2、len 26、str_count 1、lang_count 1、lang 0x0409） |
| 描述符块 | 66 B：`magic=3, len=66, flags=3, fs_count=3, hs_count=3` |
| 配置 | 1 个配置，`MaxPower=500` |
| AUTH | 从不发送 `AUTH_TOKEN` → 主机不做 RSA 认证，直接 `device` |
| features | 不宣告（特别是没有 `shell_v2`） |

主机侧期望（本机 platform-tools `37.0.1-15733141`，adb 1.0.41）：

```text
$ lsusb -d 18d1:4ee7
Bus 00x Device 0yy: ID 18d1:4ee7 Google Inc. FX3 Phase2 ADB

$ adb devices -l
List of devices attached
FX3ADB0001             device usb:1-2 transport_id:1

$ adb -s FX3ADB0001 shell echo hello
hello

$ adb -s FX3ADB0001 shell uname
Linux 5.15.197-o-g5f6c469e916c-dirty aarch64
```

- `adb devices` 的匹配只看接口 `0xff/0x42/0x01` + 两个 bulk 端点；VID/PID 只影响 udev 权限。
- 由于设备不宣告 `shell_v2`，AOSP 客户端走 legacy 分支：
  `use_shell_protocol=false` → `shell:<command>`（已对照 AOSP `commandline.cpp` 确认）。
- 未授权/授权失败不会发生：认证是设备主动发 `AUTH_TOKEN` 才开始的，我们不发。

---

## 3. Q3：方案 b 的实现清单与状态机

### 3.1 FunctionFS 侧（kernel ABI）

| 步骤 | 期望 | 说明 |
|---|---|---|
| `mkdir functions/ffs.adb` | configfs 创建 ffs 实例，实例名 `adb` | `configfs.c:634` 以 `.` 分割 FUNC.INSTANCE；`f_fs.c:ffs_set_inst_name` 记录 `adb` |
| `mount -t functionfs adb /dev/usb-ffs/adb` | `ffs_acquire_dev("adb")` 成功 | mount source 必须等于实例名；顺序必须是先 mkdir 再 mount |
| `open("/dev/usb-ffs/adb/ep0", O_RDWR|O_NONBLOCK)` | — | ep0 既写描述符也读事件 |
| `write(ep0, descs, 66)` | 返回 66；状态 `FFS_READ_DESCRIPTORS → FFS_READ_STRINGS` | `f_fs.c:331` |
| `write(ep0, strings, 26)` | 返回 26；`ffs_epfiles_create()`；状态 `FFS_ACTIVE`；`ffs_ready()` 置 `desc_ready` | `f_fs.c:376-390`、`3806-3825` |
| `open(ep1)`, `open(ep2)` | 成功（只有 ACTIVE 后才有 ep 文件） | ep1=第一个端点描述符（IN），ep2=第二个（OUT）；`ffs_epfiles_create` 用 `ep%u` 顺序命名 |
| `symlink functions/ffs.adb → configs/c.1/ffs.adb` | — | configfs link |
| `write(UDC, "a600000.dwc3")` | ≥0；`/UDC` 回读等于 UDC 名 | `ffs_func_bind` 要求 `desc_ready=1` |
| 主机 SET_CONFIGURATION | `ffs_func_set_alt(0,0)` → `ffs_func_eps_enable()` → `FUNCTIONFS_ENABLE` 事件 | `f_fs.c:3327-3365` |
| ep0 事件 | `struct usb_functionfs_event` 12 B；类型 0..6：BIND/UNBIND/**ENABLE**/DISABLE/SETUP/SUSPEND/RESUME | 只读不写；标准请求由 f_fs/composite 内部处理，不需要用户态 ACK |

**同源证据（4.19，非 5.15）**：项目内已在实机工作过的 FFS reader
（`exp-boot1/init_ffsexfil.c`，`22d9:2767`，见 `ffs_blobs.h`）使用完全相同形状的
66 B 描述符（class 0xff/0x42/0x01、两个 bulk 端点）和同格式 strings 表（magic 2、
str_count/lang_count、lang 0x0409、NUL 结尾字符串，只是字符串内容为 `fx3`），
并在 stock 4.19 上完成枚举与 bulk 传输。这证明**该描述符/字符串格式与主机侧行为可行**，
但**不**证明 5.15 的 f_fs/DWC3/SMMU 组合可行。

**关键修正（已写入 R1）**：f_fs 的 `epfile` file_operations **没有 `.poll`**（只有 ep0 有
`ffs_ep0_poll`）。因此不能对 ep2 做 `ppoll(POLLIN)`（会立刻返回默认掩码，把 60 s 窗口变成
300 s 并让看门狗先重启）。R1 只 poll ep0（100 ms 超时），ep2 用非阻塞读 + 累积式收包状态机，
窗口用 `clock_gettime(CLOCK_MONOTONIC)` 的绝对 deadline 控制。审计项
`ffs_epfile_has_no_poll` / `source_ep0_only_poll_pump` 固定了这一点。

### 3.2 ADB 协议状态机

报文：24 B 小端头 `{command, arg0, arg1, data_length, data_check, magic}`，
`magic = command ^ 0xffffffff`，`data_check = CRC-32/IEEE(payload)`。

| 收到 | 动作 | 回复 |
|---|---|---|
| `CNXN(version, maxdata, "host::…")` | 记录 version/maxdata；忽略 features | `CNXN(0x01000000, 4096, "device::\0")` |
| `OPEN(host_id, 0, "shell:<cmd>")` | 分配 dev_id（从 1 递增） | `OKAY(dev_id, host_id)` → `WRTE(dev_id, host_id, out)` → `CLSE(dev_id, host_id)` |
| `OPEN(host_id, 0, "shell:")` | 进入交互模式 | `OKAY(dev_id, host_id)`；之后按行执行 |
| `OPEN(host_id, 0, 其它)` | 拒绝 | `CLSE(0, host_id)` |
| `WRTE(host_id, dev_id, data)` | 先 ACK；交互流按行执行 | `OKAY(dev_id, host_id)`；输出再发 `WRTE(dev_id, host_id, out)` |
| `OKAY(...)` | 忽略（本实现每流最多一个未确认 WRTE） | — |
| `CLSE(host_id, dev_id)` | 释放流 | `CLSE(dev_id, host_id)` 一次 |
| `AUTH(...)` | 忽略（从不主动要求认证） | — |
| 坏 magic / 超长 | 丢弃并记 `FX3ADB: bad_magic|bad_length` | — |

- `shell:` 的 legacy 语义由主机在“设备没有 shell_v2 feature”时选择（见 §2.4）。
- 单次输出上限 3000 B（`ADB_OUT_MAX`），超过截断；不做多 WRTE 窗口，降低流控复杂度。
- 交互 shell 支持退格、CR/LF、`exit`。
- `phase2-exit` 让服务器提前结束窗口，init 立刻走 kexec。

### 3.3 最小命令实现

| 命令 | 行为 |
|---|---|
| `echo ARG…` | 回显 + `\n` |
| `uname` / `uname -a` | `Linux 5.15.197-o-g5f6c469e916c-dirty aarch64` |
| `id` | `uid=0(root) gid=0(root) groups=0(root)` |
| `cat /abs/path` | 只读打开，最多 ~2900 B，超出追加 `[truncated]` |
| `dmesg` | 非阻塞读 `/dev/kmsg` 最多 40 条记录 |
| `help` | 列出内建命令 |
| `phase2-exit` | 返回 -1 → 服务器置 `want_exit`，关闭窗口 |
| 其它 | `sh: <cmd>: not found` |

### 3.4 风险（方案 b 特有）

1. **描述符/字符串被 f_fs 拒绝**：`write(descs)` ≠ 66 或 `write(strings)` ≠ 26，日志会给出
   `FX3ADB: setup_failed 4/5`。R1 的格式与 5.15 `f_fs.c` 解析器逐行对照过（审计项
   `ffs_strings_parser_modern_format`），且与项目里已验证可工作的 4.19 FFS reader 同源。
2. **epfile 没有 poll**：已修正（见上）。
3. **ADB 37 的主机行为**：不宣告 features → legacy shell（AOSP 源码确认）；但若未来 adb 版本
   改变 fallback，`adb shell` 可能失败而 `adb devices` 仍正常。回退：在 CNXN banner 里补
   `features=` 并实现 shell_v2（不在 R1）。
4. **60 秒窗口**：从 UDC bind 起算；必须提前启动主机侧轮询。`phase2-exit` 可提前结束。
5. **无认证**：任何能打开该 USB 设备的本机进程都可拿到 root 最小 shell；只在实验台、60 秒窗口内。

---

## 4. Q4：离线构建、ABI 审计、主机测试

### 4.1 产物

| 产物 | SHA256 | 大小 |
|---|---|---|
| `adb_r1/phase2-adb.img` | `77bba92b4b6c2c522d71f1dfca8d1561c8546c789f9a93d0df37cb3f25632a3a` | 77,500,416 |
| `adb_r1/kernel.Image` | `5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4` | 41,875,968 |
| `adb_r1/dtb-v3e.dtb` | `33e261e6895cb986a9edaceb751f7eb707c3bfde2d73e063bf57a4e547c1132d` | 572,341 |
| `adb_r1/initramfs-kcap.cpio.gz` | `1ca36a54a6d7428f9677bdfa48f2abc80d046633d2293bcb6d9f188283d8bfed` | 35,041,387 |
| `adb_r1/initramfs-kcap.cpio` | `ca9228fa37aa439d6b70f9cf7acd817ed684c9c34908e059efab139939d1284a` | 101,150,292 |
| `adb_r1/init_kexecfull` | `2af3be73ccee27c4555a60bea6ccdc163f361486b7807932b97e6d39b4a111db` | 160,480 |
| `adb_r1/init_kexecfull.c` | 见 `SHA256SUMS.txt` | 142,885 |
| `adb_r1/cmdline.txt` | `91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27` | 344 |

构建脚本连续执行两次，镜像/init/cpio.gz/init 源码哈希完全一致（`SHA256SUMS.txt` 可复核）。

### 4.2 相对 S2 的最小差异（脚本强制）

| 维度 | S2 | R1 |
|---|---|---|
| 内核 Image | `5e97d120…` | **逐字节相同** |
| DTB | d1e `33e261e6…` | **逐字节相同** |
| cmdline | `91fce6a3…` | **逐字节相同** |
| 模块集 | 39 | **39，逐字节相同**（cpio 中除 `init` 外全部条目哈希相同） |
| `/rkernel`、`/rinitrd` | — | **逐字节相同** |
| init 源码 | `493af7fc…`（1908 个换行） | 删除的**唯一**源码行是 S2 banner；`_start` 中 `configure_acm_gadget();` 改为 `phase2_adb_start();`，新增 608 条去重源码行（ADB core/FFS glue、新调用点与新 banner） |
| ACM helper | `configure_acm_gadget()` | **原样保留**，仅作为 setup 失败时的回退调用 |
| early arm_smmu / SCM / SSPHY / GDSC / pullup | — | **未改** |

审计项 `source_only_banner_removed`、`source_acm_helper_kept`、`source_early_arm_smmu`、
`cpio_only_init_changed` 等固定上述断言。

### 4.3 ABI

- 39 个模块与 S2 逐字节相同；S2 的 `module-abi-audit.json`：2067 imports（1973 kernel + 94 peer）、
  0 mismatch、0 untracked、`module_layout 0x0222dd63` 39/39。
- `vermagic` 前缀不同（模块构建于 `msm-kernel` HEAD `g8b939bbf6d30`，Image 来自
  `common` `g5f6c469e916c`），但 `CONFIG_MODVERSIONS=y` 时内核 `same_magic()` 在有 CRC 的情况下
  只比较第一个空格之后的部分（`kernel/module.c:1317-1324`）；后缀
  `SMP preempt mod_unload modversions aarch64` 39/39 一致。
- 实机证据：S2 运行日志 `module_load_rc` 39 项全部为 `0` 或 `-17`（EEXIST，已加载），
  见 `exp-boot1/device-logs/usbfix-msm-dwc3-s2-iommus-20261130/ffs-validation.json`。
- init：AArch64、静态、无未定义符号（仅 ELF 的空 UND 符号）。

### 4.4 离线协议测试（主机 x86-64）

`builder/test_adb_core.c` 直接编译同一份 `builder/adb_core.c`，用内存 sink 重放：

- CRC-32 标准校验值 `crc32("123456789") == 0xCBF43926`
- `host CNXN(features=cmd,shell_v2,stat_v2)` → `device CNXN(0x01000000, 4096, "device::")`
- `OPEN shell:echo hello` → `OKAY(1,7)` → `WRTE(1,7,"hello\n")` → `CLSE(1,7)`
- 交互 `OPEN shell:` → `OKAY(2,9)`；`WRTE(9,2,"echo world\n")` → `OKAY(2,9)` →
  `WRTE(2,9,"world\n")`；Host `CLSE(9,2)` → `CLSE(2,9)`
- `OPEN tcp:1234` → `CLSE(0,11)`
- Host `OKAY` 被忽略
- `shell:phase2-exit` → `OKAY` + `CLSE`，并置 `want_exit`
- 重连：第二个 CNXN 清空旧流，dev_id 从 1 重新开始
- 坏 magic 不产生任何回复

结果：`RESULT PASS`（`evidence/host-protocol-test.log`）。

> 注意：这是**协议层**测试，不证明 5.15 FFS 端点/数据面在实机上可用。后者是 R1 的
> 最大 UNKNOWN。

### 4.5 构建/审计命令

```bash
cd /home/bruce/kernel_build/fx3_device_analysis/phase2-adb-20261130
python3 builder/build_phase2_adb.py
python3 builder/audit_phase2_adb.py
```

审计输出 `evidence/static-checks.json`（83 项）、`evidence/audit-summary.json`、
`evidence/host-protocol-test.{json,log}`、`SHA256SUMS.txt`。

---

## 5. Q5：与 SMMU/ACM 的共存

### 5.1 f_fs 端点是否需要 DWC3 SMMU DMA

**需要，而且与 ACM 完全同一条路径**（CONFIRMED，源码级）：

- `dwc->sysdev_is_parent = device_property_read_bool(dev, "linux,sysdev_is_parent")`；
  为真时 `dwc->sysdev = dwc->dev->parent`（`drivers/usb/dwc3/core.c:1397-1402`）。
- 所有 gadget 请求映射走 `usb_gadget_map_request_by_dev(dwc->sysdev, …)`
  （`drivers/usb/dwc3/gadget.c:1583`）；TRB 池/EP0 TRB 走
  `dma_alloc_coherent(dwc->sysdev, …)`（`gadget.c:503, 4516`）。
- DT 里 `dwc3@a600000` 的 `linux,sysdev_is_parent` 与 `ssusb@a600000/iommus = <0x47 0 0>`
  在 S2 中已固定；父设备就是 apps-SMMU 的消费者（`qcom,iommu-dma="atomic"`，SID 0）。
- 因此 f_fs 的 ep1/ep2 缓冲区和 TRB 与 ACM 的 bulk 端点使用同一个 IOMMU domain、
  同一组 S2CR/CB；**不需要**为 f_fs 增加新的 SMMU 配置或 DT 属性。
- `dwc3 msm iommu domain not available`（`dwc3-msm-core.c:6899`）是 dwc3-msm 私有
  domain 查询未命中，不是 DMA 映射路径；S2 在该打印存在时仍完成 EP0 枚举。

### 5.2 是否需要 ICC

- **R1 不改 ICC。** S2 仍有 `No interconnects found` / `Using default bus votes`，
  但 UDC pullup、EP0 枚举、ACM 复合描述符均已通过；没有证据表明缺 ICC 会阻断 bulk。
- bulk 与 EP0 走同一条 usb-ddr NoC 路径；若 ACM 数据面（M5）能过而 f_fs 不过，
  优先怀疑 f_fs 用户态/端点映射，而不是 ICC。
- 只有在“EP0 正常、ACM 与 f_fs bulk 都失败、且能抓到 NoC/SN7 证据”时，才进入 ICC 专项。

### 5.3 失败分层（数据面失败时怎么区分）

| 现象 | 最可能层 | 证据/检查 |
|---|---|---|
| 日志停在 `FX3ADB: step=mount_functionfs rc<0` | FFS 用户态/挂载 | 实例名、configfs 是否挂载、`ffs_acquire_dev` 失败 |
| `write_descs` ≠ 66 或 `write_strings` ≠ 26 | FFS 描述符/字符串格式 | `setup_failed 4/5`；对照 §3.1 的 66/26 字节 |
| `open_ep1_in/ep2_out` <0 | FFS 未到 ACTIVE（strings 被拒） | 先看 `write_strings` rc；ep 文件只有 ACTIVE 后才存在 |
| UDC 绑定成功，主机看不到 18d1:4ee7 | 描述符/枚举 | 主机 `lsusb`；内核 `config_ep_by_speed` / `usb_ep_enable` 错误；bMaxPacket/接口指纹 |
| 主机看到 18d1:4ee7，`adb devices` 为空/offline | ADB 传输层 | CNXN version/banner；`FX3ADB: cnxn_*`；`ADB_TRACE=usb,transport,packets` |
| `adb devices` 有 serial，`shell` 卡住 | 端点方向/流控 | ep1 必须 IN、ep2 必须 OUT；WRTE 后是否 OKAY；`wrte_unknown_id` |
| 设备复位/PS_HOLD，或 `Unhandled arm-smmu context fault from …` | SMMU/NoC 数据面 | `drivers/iommu/arm/arm-smmu/arm-smmu.c:743`；对照 ACM 是否同样失败 |

日志采集：`FX3ADB:` 行走 `/dev/kmsg`，与 S2 的 `FX3DIAG:` 一样进入 console/ramoops；
窗口结束后照常 kexec 到 stock reader，由 FFS reader 抓取 pstore。

---

## 6. Q6：回退

| 级别 | 镜像 | SHA256 | 说明 |
|---|---|---|---|
| 0（本次候选） | `adb_r1/phase2-adb.img` | `77bba92b…` | 未上机 |
| 1（首选回退） | `s2-iommus-20261130/s2_iommus/s2-iommus.img` | `3aacacb2…` | M4 实机已验证：SMMU + 真实 pullup + 主机枚举 `1d6b:0104` |
| 2（ACM 数据面） | `m5-acm-20261130/m5_acm/m5-acm.img` | `10cc2b2f…` | 已构建、**未上机**（M5 报告：`ttyGS0` echo） |
| 3（最终兜底） | 设备 stock boot 分区原镜像 | — | 由外层授权会话按其流程恢复 |

- 本镜像本身**总是**在 60 s 窗口后 kexec 到 stock（`/rkernel` + `/rinitrd` 原样保留），
  即使 ADB 完全失败，S2 的取证链仍在。
- 镜像内回退：FFS **setup 或 UDC 绑定**失败会调用原样的 `configure_acm_gadget()`，
  同一镜像仍可作为 `1d6b:0104` ACM 枚举，日志 `FX3ADB: gadget result=FAIL fallback=configfs-acm`。
- 若 FFS 绑定成功但 ADB 协议失败：不做镜像内二次绑定（避免半状态），窗口结束 → kexec；
  下次直接回 S2。
- `fastboot boot` 是临时启动，不写分区；异常时按既有硬件恢复流程回 stock。

---

## 7. 设备运行前检查清单（供外层授权会话执行；本任务不执行）

> 以下全部是设备操作，必须由外层明确授权。本报告不构成授权。

1. 校验镜像：`sha256(phase2-adb.img) == 77bba92b…`，大小 77,500,416 B。
2. 回退镜像就位并可校验：S2 `3aacacb2…`、M5 `10cc2b2f…`。
3. 主机侧确认 `adb` 可用、用户属于 `plugdev`、`51-android.rules` 覆盖 `18d1:4ee7`。
4. 预先启动主机轮询（推荐）：
   `while true; do lsusb -d 18d1:4ee7 && break; sleep 0.5; done`
5. 授权 `fastboot boot adb_r1/phase2-adb.img`，随后在 60 s 窗口内运行
   `host/adb_phase2_check.sh`（或手动 `adb devices -l` + `adb -s FX3ADB0001 shell echo hello`）。
6. 记录日志锚点：
   - `FX3ADB: step=write_descs rc=66`
   - `FX3ADB: step=write_strings rc=26`
   - `FX3ADB: step=write_UDC rc=…` → `verify_UDC rc=0`
   - `FX3ADB: gadget result=BOUND` → `FX3ADB: serve start`
   - `FX3ADB: ffs_enabled val=1` → `FX3ADB: cnxn_version val=16777216`
   - 主机 `adb devices -l` 出现 `FX3ADB0001 device`
   - `FX3ADB: shell_cmd` / `shell_interactive`
   - `FX3ADB: window result=closed`（或 `window exit=requested`）
   - 之后 `FX3ISO: kexec_file_load_rc=0`、stock reader 出现、`capture_ok=1`
7. 失败定位：按 §5.3 表；任何挂死/复位立即按 §6 回 S2，不自动重试。

---

## 8. 风险排序

| # | 风险 | 可能性 | 影响 | 缓解 |
|---|---|---|---|---|
| R1 | 5.15 f_fs bulk 数据面首次触发 SMMU/NoC 问题（context fault 或 PS_HOLD） | 中 | 高 | S2/M5 回退；窗口结束自动 kexec；先看 ACM 数据面结果 |
| R2 | f_fs 描述符/字符串在 5.15 被拒，ADB 不出现 | 低-中 | 中 | 66/26 字节格式已与 5.15 解析器逐行核对；日志 `setup_failed 4/5`；自动回退 ACM |
| R3 | 主机 adb 37 的 legacy/feature 行为与预期不同 | 低 | 中 | 不宣告 features（AOSP 源码确认 legacy）；`ADB_TRACE` 可诊断 |
| R4 | 60 s 窗口太短，操作员没来得及 | 中 | 低 | 主机预轮询；`phase2-exit` 提前结束；需要更长可改为 90 s（会压缩看门狗余量） |
| R5 | udev 权限/串口被 stock 设备占用 | 低 | 低 | `18d1:4ee7` 命中规则；`adb devices -l` 区分 serial |
| R6 | 看门狗 170 s 与窗口叠加 | 低 | 中 | 窗口 60 s，预计 kexec ~110–120 s，余量 ~50 s |
| R7 | 无认证的 root 最小 shell | 确定（设计） | 低（实验台） | 仅 60 s、仅本机 USB；不暴露网络 |

---

## 9. 未证明事项

- 5.15 上 f_fs 能否接受本描述符/字符串并创建 ep1/ep2（**UNKNOWN**；解析器与已工作的 4.19
  FFS reader 同源，**HYPOTHESIS 可行**）。
- f_fs bulk 在 apps-SMMU SID 0 上的首次翻译（**UNKNOWN**；与 ACM 同路径，**HYPOTHESIS 可行**）。
- 主机 adb 37 对“无 features banner”的具体表现（AOSP 源码确认 legacy 分支，**HYPOTHESIS 低风险**）。
- UDC 在 `max_speed=high-speed` 下的枚举速度/稳定性（**UNKNOWN**；S2 已以 USB 2.0 枚举）。
- 任何启动/运行时行为（本任务未做设备操作）。

---

## 10. 复现

```bash
cd /home/bruce/kernel_build/fx3_device_analysis/phase2-adb-20261130
python3 builder/build_phase2_adb.py     # 约 16 s
python3 builder/audit_phase2_adb.py     # 83 项 + 主机协议测试
```

详见 `REBUILD.md` 与 `SHA256SUMS.txt`。

---

## 11. 中文总结（约 200 字）

5.15 受控内核本身已内建 FunctionFS（`CONFIG_USB_F_FS=y`、`CONFIG_USB_CONFIGFS_F_FS=y`，
System.map/内嵌 config/modules.builtin 三重确认），**不需要重编内核**。三条路径中，stock `adbd`
在最小 initramfs 里缺二进制、bionic、property service 与 key 存储，不可行；ACM 自定义协议不兼容
adb；因此选“自写极简 userspace ADB server + FFS”（CNXN/OPEN/OKAY/WRTE/CLSE，`18d1:4ee7`，
接口 ff/42/01，ep1 IN/ep2 OUT，legacy `shell:`），只替换 S2 的一个调用点并保留 ACM 回退。
R1 镜像已离线构建（`77bba92b…`，77,500,416 B），83/83 审计与主机协议测试通过，39 模块 ABI 不变。
最大风险是 5.15 FFS bulk 首次走 apps-SMMU DMA：若 context fault 或挂死，立即回 S2（`3aacacb2…`）。

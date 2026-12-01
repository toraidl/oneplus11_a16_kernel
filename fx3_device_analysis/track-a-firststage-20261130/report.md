# Track A：Android 17 first-stage 集成审计与 E4 计划

日期：2026-11-30  
性质：**只读静态审计 + 既有实机日志复核**。不实现、不构建、不操作设备、不刷写、
不提交、不修改任何既有文件。本目录是唯一写入点。  
标注：**CONFIRMED** = 输入文件/二进制/既有日志直接可见；**HYPOTHESIS** = 由代码或
间接证据推断、尚未在同一启动内验证；**UNKNOWN** = 缺证据。

路径均相对 `fx3_device_analysis/`（下称 `FX3/`）；`EVID/` =
`track-a-firststage-20261130/evidence/`。

---

## 0. 结论摘要

1. **CONFIRMED**：stock ramdisk 的 `/init` 是 **first-stage-only 变体**
   （ELF64 static aarch64，2,263,824 B，sha256 `8773fd85…`）。它含
   `first_stage_mount.cpp`、`switch_root.cpp`、`libmodprobe`、`libfs_mgr`、
   `libavb`，但**不含** `mount_all` builtin，也不含 `init second stage started!`。
   第二阶段由 `exec("/system/bin/init","selinux_setup")` 接续。
2. **CONFIRMED（实机日志）**：4.19 stock userspace 的第一阶段顺序是
   `init first stage started!` → `Unable to open /lib/modules, skipping module loading.`
   → DT fstab 被跳过 → 读 `/fstab.qcom` → 挂 `/metadata`(sda7) →
   建 dm-linear `/dev/block/dm-0..dm-12` → 挂 erofs → `SwitchRoot("/system")`
   →（新 init）`init second stage started!` → 加载 SELinux policy。
3. **CONFIRMED（关键机制）**：镜像内的 DTB 里
   `firmware/android/fstab/vendor/status = "ok"`（stock 与所有候选 DTB 都是），
   但**运行时**被 bootloader 改成 `disabled`（机制 HYPOTHESIS；5.15 候选 DTB 尚未实测），所以 `ReadFstabFromDt()` 失败、
   回落到文件 fstab。4.19 实机 DT dump（`live-dt/`）与 4.19 stock 启动日志证明这一点；
   5.15 候选 DTB 行为待 E4-pre 复核。
   **E4 必须在同一次启动内复核该值**；若为 `ok`，stock init 会只读 DT fstab，
   `/fstab.qcom` 被忽略，first-stage 必失败。
4. **CONFIRMED**：`ro.boot.fstab_suffix=default` 不会阻断 `/fstab.qcom`：
   `GetFstabPath()` 先试 `/fstab.default`（不存在），再按 `hardware=qcom`
   命中 `/fstab.qcom`。日志里的 `Warning: unknown flag: fscompress` 证明
   `/fstab.qcom` 确实被解析。
5. **CONFIRMED**：`/oplus.fstab` 在 ramdisk 根目录，但该 `/init` 二进制内
   **没有** 字符串 `oplus.fstab`。first-stage 不按文件名打开它；它的
   `avb_keys=/vendor/etc/oplus_avb.pubkey` 单点风险**只在**“被第二阶段或
   OPPO patch 读取”时成立（HYPOTHESIS，用 E4 A/B 实测）。
6. **CONFIRMED**：stock 与 5.15 **都没有** `CONFIG_DEVTMPFS`。first-stage
   的 `/dev` 是 init 挂的 tmpfs，块设备节点与 `/dev/block/by-name/*` 由
   init 内建 `DeviceHandler`（`devices.cpp`）从 uevent 创建；
   `by-name` 只对 `androidboot.boot_devices` 里的平台设备建立。
   **不需要 ueventd.rc**。
7. **CONFIRMED（配置）**：5.15 有 `BLK_DEV_DM=y`、`DM_VERITY=y`、`DM_CRYPT=y`、
   `BLK_DEV_LOOP=y`、`EFI_PARTITION=y`；UFS host/PHY/crypto 是 `=m`
   （stock 4.19 是 `=y`）。所以**唯一新增的集成变量是模块装载**。
8. **CONFIRMED（实机）**：AVB 状态证据冲突的根源是**时间差**：冻结 getprop
   （14:38）是 locked/green/enforcing；5.15 clockfix 启动 cmdline（16:16）是
   `vbmeta.device_state=unlocked`、`verifiedbootstate=orange`（veritymode 因
   cmdline 截断不可判）。4.19 stock userspace 日志里
   bootloader 报 `HASH_MISMATCH` 后仍然全部挂载成功，且 first-stage 没有任何
   `[libfs_avb]` 输出、没有 dm-verity 设备 → 本次启动实际是 permissive。
   **不得把 unlocked 当长期前提，也不得假设 locked。**
9. **UNKNOWN**：super LP metadata、metadata ext4 内容、vbmeta 描述符仍未采样
   （E2/E3）。E4 之前必须只读补齐，尤其 `metadata` 的 `check,formattable`
   可能触发 e2fsck/格式化写路径。
10. **UNKNOWN**：5.15 下 `by-name` 建立所需的 DEVPATH 是否恰为
    `/devices/platform/soc/1d84000.ufshc/...`（DTB 用 `soc`，逻辑上成立），
    以及 UFS SCSI scan 是否能在 init 的 10 s 轮询内完成（自定义 init 的
    3 s 观测是 `block_count=0`）。

---

## 1. 证据基线

| 证据 | 路径 | sha256 / 行 |
|---|---|---|
| stock first-stage ramdisk | `boot-unpack/ramdisk` | `9a1c9875e9d90678be053c5638713fbbd702324dec002694a87fc74de345631a` |
| ramdisk `/init` | 解包后 `EVID/init` | `8773fd85c7cabc2172622a4afb8b4a7bc99da604c7338abf75bd33ce54b51285` |
| ramdisk `/fstab.qcom` | 解包后 | `00fd600f86112220346fbb3b68002143aba752e24f60c2abf0e987337fb395d6` |
| ramdisk `/oplus.fstab` | 解包后 | `e971c3c2ca930d39398b3caf3748720451e81af8666458360878a0964d3c9c57` |
| ramdisk `/avb/{q,r,s}-gsi.avbpubkey` | 解包后 | `07b37325…` / `4706b8d2…` / `ec60e13d…` |
| 5.15 合并 config | `oneplus11_a16/kernel_platform/out/kona-thinlto/msm-kernel/.config` | `1be9c51b…` |
| stock 4.19 config | `android-firststage-inputs-20261130/configs/stock-config.gz` | 4.19.325 |
| 5.15 clockfix DTB | `phase2-ufs-clockfix-20261130/candidate/dtb-v3e-clockfix.dtb` | 见 `EVID/dtb-status.txt` |
| stock dtbo | `images/dtbo.img` | 1 个 overlay，657,822 B |
| 实机 DT dump | `live-dt/` | Nov-27 18:56；bootargs 含 stock DTB chosen 串与 `androidboot.boot_devices`（内核版本不能确认） |
| 5.15 clockfix 启动 cmdline | `exp-boot1/device-logs/usbfix-msm-dwc3-ufs-clockfix-20261130/proc-boot_dmesg-post.raw:924` | `vbmeta.device_state=unlocked`、`verifiedbootstate=orange` |
| stock userspace 启动日志 | `exp-boot1/device-logs/reserve-snapshot-stock-20261128-2340/proc-boot_dmesg.raw` | 4.19.325 + KernelSU；first-stage 行见 `EVID/first-stage-stock-log.txt` |
| UFS PARTNAME | `review-ufs-avb-20261130/E1-PARTNAME-RESULT.md` | sda7=metadata，sda10=super，sde11=boot，sde16/17/18=vbmeta* |
| 9 个 UFS 模块 | `ufs-firststage-20261130/out/modules/` | 10 个文件（含 boot_mode.ko，未用） |
| R3 模块闭包 cpio | `phase2-ufs-firststage-20261130/candidate/initramfs-kcap.cpio.gz` | 50 个 `.ko` |

本报告新增的派生证据（均在 `EVID/`）：

- `cpio-list.txt`：stock ramdisk 的 12 条目 `cpio -itv`；
- `init.strings.txt`：`strings -a init`（9,351 行），下文 `init.strings.txt:NNN` 指此文件行号；
- `first-stage-stock-log.txt`：stock 启动日志中 first-stage 段（76 行）；
- `dtb-status.txt`：三个 DTB 的 `firmware/android/fstab/vendor/status`；
- `dtb-fstab-status.txt`：live DT / dtbo overlay / bootargs 对照；
- `config-lines.txt`：5.15 与 stock 4.19 的关键 config 行。

---

## 2. 任务 1：stock first-stage init 实际流程

### 2.1 二进制身份

```
$ file init
ELF 64-bit LSB executable, ARM aarch64, statically linked, for Android 30, stripped
$ readelf -n init
.note.android.ident  Android 30 (0x1e)
```

`init.strings.txt` 中的源码路径（CONFIRMED）：

- `system/core/init/first_stage_init.cpp`（:2454）
- `system/core/init/first_stage_mount.cpp`（:2699）
- `system/core/init/switch_root.cpp`（:1571）
- `system/core/init/block_dev_initializer.cpp`（:3127）
- `system/core/init/devices.cpp`（:240）
- `system/core/init/uevent_listener.cpp`（:138）
- `system/core/libmodprobe/libmodprobe*.cpp`（:840, :2402）
- `system/core/fs_mgr/fs_mgr_fstab.cpp`（:694）、`external/avb/libavb/*`
- `vendor/oplus/system/core_common/oplus_fs_mgr/oplus_fs_mgr.cpp`（:2374）

判据：

- **CONFIRMED**：有 `init first stage started!`（1 处）但**没有**
  `init second stage started!`，也**没有** `mount_all` builtin；
  说明这是 AOSP 的 `init_first_stage` 静态变体，不是 `/system/bin/init` 全量。
- **CONFIRMED**：有 `first_stage_mount`（:1695）、`switch_root`（:1571）、
  `avb_slot_verify`（:1123）、`/dev/block/by-name`（:2268）、
  `modules.load`（:2354）。
- **UNKNOWN**：具体 AOSP 分支。行为与 R～A16 的 `first_stage_mount` 一致
  （DT 优先 + `ReadDefaultFstab` 合并），但本报告不依赖版本号结论。

### 2.2 启动序列（按实机顺序）

#### S0 bootloader → kernel

- **CONFIRMED（5.15 实机）**：clockfix 启动 cmdline
  （`proc-boot_dmesg-post.raw:924`）含 `androidboot.vbmeta.device_state=unlocked`、
  `androidboot.verifiedbootstate=orange`；该行在 `androidboot.bootdevice=` 处被
  printk 截断，`veritymode` 未出现但也不能据此判定为空。
- **CONFIRMED（4.19 实机）**：`live-dt/chosen/bootargs` 含
  `androidboot.hardware=qcom`、`androidboot.boot_devices=soc/1d84000.ufshc`、
  `androidboot.fstab_suffix=default`、`androidboot.verifiedbootstate=orange`；
  `ro.boot.boot_devices` 亦见 getprop:1028。
- **HYPOTHESIS**：同一 ABL 在 5.15 启动时仍传 `boot_devices`/`fstab_suffix`
  （dmesg 截断，未直接看到）；E4-pre 用 `/proc/cmdline` 复核。
- **CONFIRMED**：4.19 stock userspace 日志里 bootloader 报
  `avb_vbmeta_image.c:206: ERROR: Hash does not match!` ×6、
  `avb_slot_verify.c:612: ERROR: vbmeta: ... HASH_MISMATCH`
  （`proc-boot_dmesg.raw:494-500`）。
- **CONFIRMED**：5.15 config `CONFIG_CMDLINE_EXTEND=y`（:568），
  bootloader cmdline 不被覆盖。

#### S1 `/init` 首阶段基础挂载

`FirstStageMain()`：

- `mount("tmpfs","/dev","tmpfs",MS_NOSUID,"mode=0755")`（`init.strings.txt:1339`）；
- `/dev/pts` devpts、`/proc`、`/sys` sysfs、`/sys/fs/selinux` selinuxfs；
- `mknod /dev/kmsg|kmsg_debug|random|urandom|ptmx|null`；
- `mount tmpfs /mnt`、`mkdir /mnt/vendor`、`/mnt/product`、
  `mount tmpfs /debug_ramdisk`（:3348, :2571）。

实机日志：`init: init first stage started!`（2.190966 s）。

#### S2 模块装载（`LoadKernelModules`）

- `MODULE_BASE_DIR "/lib/modules"`（:561）；
- 遍历 `/lib/modules/<major>.<minor>/`，读 `modules.load`
  （recovery 时优先 `modules.load.recovery`，:1111/:2250）；
- 每模块 `insmod`（`Failed to insmod '` :1978）。

**实机日志（决定性）**：

```
init: Unable to open /lib/modules, skipping module loading.
```

→ 装载器存在且在 fstab 之前执行；stock ramdisk 只是没有 `/lib/modules`。
这是 E4 的唯一插入点（见 §3）。

#### S3 读取 fstab（DT 优先，失败回落文件）

`ReadFirstStageFstab()`（AOSP R～A16 一致）：

```
if (!ReadFstabFromDt(&fstab)) {
    if (ReadDefaultFstab(&fstab))
        fstab.erase(... !first_stage_mount ...);
}
```

`ReadDefaultFstab()` 再把 DT fstab 与文件 fstab **合并**，文件路径由
`GetFstabPath()` 决定：

```
for prop in {"fstab_suffix","hardware","hardware.platform"}:
  for prefix in {"/odm/etc/fstab.","/vendor/etc/fstab.","/fstab."}:
      if access(prefix+prop) == 0: return it
```

证据：

- `init.strings.txt:2267` `/fstab.`、`:1236` `/odm/etc/fstab.`、
  `:3146` `/vendor/etc/fstab.`、`:458` `fstab_suffix`、
  `:354` `android,fstab`、`:2253` first-stage-skip 文案。
- getprop：`ro.boot.fstab_suffix=default`（:1039）、`ro.boot.hardware=qcom`
  （:1040）。
- ramdisk 根目录只有 `/fstab.qcom`，没有 `/fstab.default`。

**实机日志（决定性）**：

```
init: [libfs_mgr]dt_fstab: Skip disabled entry for partition vendor
init: [libfs_mgr]ReadFstabFromDt(): failed to read fstab from dt
init: [libfs_mgr]dt_fstab: Skip disabled entry for partition vendor
init: [libfs_mgr]Warning: unknown flag: fscompress
```

- 运行时 DT 的 `firmware/android/fstab/vendor/status = "disabled"`
  （`live-dt/firmware/android/fstab/vendor/status`；该 dump 的内核版本不能确认，
  4.19 实机日志同样显示 disabled，CONFIRMED；5.15 上为 HYPOTHESIS）；
- 镜像 DTB 内是 `status = "ok"`（stock 与候选全部，见
  `EVID/dtb-status.txt`）；stock `images/dtbo.img` 的唯一 overlay
  **不含** `fstab` 字样（`EVID/dtb-fstab-status.txt`）→
  该改写来自 bootloader 的 DT fixup（机制 HYPOTHESIS，效果 CONFIRMED）。
- `fscompress` 只出现在 `/fstab.qcom:89` → 证明文件 fstab 被解析。

#### S4 fstab 内容（ramdisk `/fstab.qcom`，38–122 行）

| 行 | 条目 | 关键 flags |
|---|---|---|
| 38-43 | system / system_ext / product（ext4+erofs 各一行） | `wait,logical,first_stage_mount`，**无 avb** |
| 44-45 | vendor（ext4+erofs） | `wait,avb=vbmeta_vendor,logical,first_stage_mount` |
| 46-47 | odm（ext4+erofs） | `wait,logical,first_stage_mount`，**无 avb** |
| 50-69 | my_product…my_manifest（10 个，各 ext4+erofs） | `...first_stage_mount,nofail`，**无 avb** |
| 71-80 | /mnt/vendor/my_* → /my_* bind | `first_stage_mount,nofail` |
| 82 | `/dev/block/by-name/metadata /metadata ext4` | `wait,check,formattable,first_stage_mount` |
| 119-120 | `/dev/block/by-name/oplusreserve2` | `wait,check,first_stage_mount,nofail` |

`oplus.fstab` 是另一份文件：odm 在第 4-5 行且带
`avb_keys=/vendor/etc/oplus_avb.pubkey`，10 个 my_* 同样（8-27 行），
**没有** vendor 条目。详见 §6。

#### S5 by-name 与设备节点

`BlockDevInitializer` 用 `boot_devices`（`androidboot.boot_devices`）构造
`DeviceHandler`，对 `/sys` 重新生成 uevent 并创建节点：

- 分区链接：`/dev/block/<type>/<device>/by-name/<PARTNAME>`
  以及 **仅当 `device ∈ boot_devices`** 时的 `/dev/block/by-name/<PARTNAME>`
  （AOSP R `devices.cpp::GetBlockDeviceSymlinks`）；
- `by-name` 目录与 `/dev/block` 由 init `mkdir`（`init.strings.txt:1564, :3017`）；
- 读 `uevent` 的 `DEVPATH`/`PARTNAME`（:1824, :2248, :2794）；
- 未找到时轮询 10 s：
  `partition(s) not found in /sys, waiting for their uevent(s):`（:2688）。

**CONFIRMED**：E1 已证明 5.15 下 `PARTNAME=metadata/super/vbmeta*` 存在。
**CONFIRMED**：4.19 实机把 `/dev/block/by-name/metadata` 成功解析为 sda7。
**HYPOTHESIS**：5.15 下 DEVPATH 为
`/devices/platform/soc/1d84000.ufshc/...`（自定义 DTB 用 `soc` 而非 `soc@0`，
见 `dtb-v3e-clockfix.dtb` 字符串 `soc\0`），从而 `device="soc/1d84000.ufshc"`
与 boot_devices 精确匹配。E4 用只读命令复核（§7）。

#### S6 metadata → super → dm-linear

`FirstStageMount::MountPartitions()` 的真实顺序：

1. 先找 `/metadata` 条目并挂载（`erase_same_mounts=true`），随后
   `CopyDsuAvbKeys()`；
2. `CreateLogicalPartitions()`：读 super LP metadata（`super_partition` :2366，
   默认名 `super`），创建 dm-linear → `/dev/block/mapper/<name>`、
   `/dev/block/dm-N`（:263 `Created logical partition`，:1801）；
3. `TrySwitchSystemAsRoot()`；
4. 其余 entry 逐个 `MountPartition`（ext4 失败后试 erofs；`nofail` 容错）。

**实机日志（决定性）**：

```
init: [libfs_mgr]superblock s_max_mnt_count:65535,/dev/block/by-name/metadata
EXT4-fs (sda7): mounted filesystem ... Opts: errors=remount-ro,nomblk_io_submit
EXT4-fs (sda7): mounted filesystem ... Opts: discard
device-mapper: table: 252:4: adding target device ... alignment inconsistency
EXT4-fs (dm-0): VFS: Can't find ext4 filesystem
erofs: (device dm-0): mounted ... root inode @ nid 59
... dm-1..dm-12 同样 ext4→erofs
EXT4-fs (sdf14): VFS: Can't find ext4 filesystem   # oplusreserve2, nofail
```

→ metadata 挂载两次（`check` 路径一次、正式一次），然后 13 个逻辑分区。
`dm-0` 按 fstab 顺序应为 system（HYPOTHESIS；日志只给 dm 号），
`TrySwitchSystemAsRoot` 之后
`SwitchRoot("/system")`。

#### S7 AVB 与 switch_root

- `IsDtVbmetaCompatible()` 为真（fstab 有 `avb=`）→ `FirstStageMountVBootV2`；
- 每条 `avb=vbmeta_vendor` 走 libavb（`LoadAndVerifyVbmeta`、
  `avb_slot_verify`，:1122/:1123/:884）；
- AOSP R `IsAvbPermissive()`：`unlocked` → `allow_verification_error=true`，
  除非存在 `/metadata/gsi/dsu/avb/avb_enforce`；此时会打印
  `Enforcing AVB verification when the device is unlocked`；
- `TrySwitchSystemAsRoot()` 挂 `/system` 后 `SwitchRoot("/system")`
  （`init.strings.txt:1571, :684`）；
- 末尾 `exec("/system/bin/init","selinux_setup")`（`selinux_setup` 字符串存在）。

**实机日志**：

- first-stage **没有任何** `[libfs_avb]` 行，也没有 dm-verity 设备；
- 只有 dm-linear（252:x）；
- `apexd: File-backed mount is disabled: ro.boot.veritymode=`（veritymode 为空）；
- 2.51 s `init second stage started!`，随后 `Opening/Loading SELinux policy`。

→ **CONFIRMED**：本次启动 AVB 未强制执行（与 unlocked/veritymode 空一致）。
`secValue = 1`、`[libfstab] mgs test solvit` 是 OPPO 在挂载之后的私有 patch
（`oplus_fs_mgr.cpp`），不在 first-stage 关键路径上。

### 2.3 哪些可直接复用、哪些依赖 4.19

| 步骤 | 5.15 + 当前 DTB | 依据 |
|---|---|---|
| `/init` ELF 执行、tmpfs /dev、mknod | **可直接复用** | 用户态二进制，无 4.19 依赖 |
| `/lib/modules` 模块装载 | **可直接复用，但必须放模块** | 日志证明装载器在跑；stock 4.19 是 `SCSI_UFS_QCOM=y/PHY=y`，5.15 是 `=m` |
| `/fstab.qcom` 解析、`fscompress` 告警 | **可直接复用** | 实机日志逐字相同 |
| DT fstab 回落 | **可复用，但依赖 bootloader 把 vendor 置 disabled** | 镜像 DTB 是 ok；运行时 disabled |
| by-name 建链 | **可复用，依赖 DEVPATH 与 boot_devices 匹配** | E1 PARTNAME + `soc` 路径；需同启动复核 |
| metadata ext4 挂载 | **可复用** | 4.19 日志 sda7；5.15 E1 sda7=metadata |
| super → dm-linear | **可复用** | `BLK_DEV_DM=y`、`EFI_PARTITION=y` |
| AVB / dm-verity | **逻辑可复用，结果取决于锁状态** | 本次 permissive；locked 时 HASH_MISMATCH 会致命 |
| switch_root / SELinux 交接 | **可复用** | 只依赖 /system 成功挂载 |
| oplusreserve2（sdf14） | **4.19 布局；5.15 上未必同址** | stock 日志 sdf14；E1 的 sdf 无分区；`nofail` 可容忍 |
| /data f2fs 私有参数 | **4.19/OPPO 私有，第二阶段问题** | `fscompress`/`reservedsize`/`checkpoint=fs` |
| `oplus.fstab` | **first-stage 不读**（无字符串） | 见 §6 |

---

## 3. 任务 2：最小 E4 集成设计（9 个 UFS 模块 + 保持 stock init/fstab/AVB）

### 3.1 结论：用 stock init 自己的 `LoadKernelModules`，不要 wrapper、不要 built-in

**CONFIRMED**：stock init 在 fstab 之前执行
`Unable to open /lib/modules, skipping module loading.`。只要在 ramdisk 里
提供 `/lib/modules/5.15/{*.ko,modules.load,modules.dep}`，同一段代码就会
按 `modules.load` 顺序 `insmod`，**无需替换 `/init`、`/fstab.qcom`、
`/oplus.fstab`、`/avb/*`**，也无需 rc 文件。

- 目录名必须是 `<major>.<minor>` = `5.15`（内核 release
  `5.15.197-o-g5f6c469e916c-dirty`）；`modules.load` 里写**模块名**（不带 `.ko`）。
- 也可用扁平 `/lib/modules/*.ko + modules.load`（代码的 fallback 分支），
  但推荐 `5.15/` 子目录，避免与其他目录混淆。

### 3.2 装载集合：9 个 UFS 模块**不够**

**CONFIRMED**：`gcc-sm8250`、`clk-rpmh`、`rpmh-regulator`、`icc-rpmh`、
`qnoc-*`、`qcom-scm`、`arm_smmu` 在 5.15 都是 `=m`。UFS probe 需要
GCC/clock/GDSC/regulator；只放 9 个 UFS 模块预期会得到
`-EPROBE_DEFER`/`-16`（HYPOTHESIS，按 provider 依赖推断）。

因此 E4 的 ramdisk 必须携带**已经在上机镜像里证明可用的 50 个 `.ko` 闭包**
（`phase2-ufs-firststage-20261130/candidate/initramfs-kcap.cpio.gz` 内的
`modules/*.ko`），只是把“自定义 init 逐个 `loadrep()`”换成
“`modules.load` 顺序表”。模块字节、kernel、DTB、cmdline 全部不变。

推荐 `modules.load`（沿用自定义 init 的依赖序，
`candidate/init_kexecfull.c:2992-3210`）：

```
qcom_ipc_logging
regmap-spmi
spmi-pmic-arb
qti-regmap-debugfs
qcom-spmi-pmic
rtc-pm8xxx
qcom-vadc-common
qcom-spmi-adc5
pinctrl-spmi-gpio
qcom_hwspinlock
smem
cmd-db
qcom_rpmh
clk-rpmh
gdsc-regulator
rpmh-regulator
clk-qcom
secure_buffer
iommu-logger
qcom_iommu_util
gcc-sm8250
qcom-scm
qcom-pdc
device_info
minidump
crypto-qti-tz
crypto-qti-common
ufshcd-crypto-qti
phy-qcom-ufs
phy-qcom-ufs-qmp-v4
phy-qcom-ufs-qmp-v4-kona
ufs_qcom
socinfo
icc-debug
icc-bcm-voter
icc-rpmh
pinctrl-msm
pinctrl-kona
arm_smmu
qnoc-qos
qnoc-kona
```

（其余 USB/充电模块可保留在 cpio，但不写入 `modules.load`，减少无关 probe。）
`modules.dep` 用现成文件；`boot_mode.ko` 不打包、不装载。

### 3.3 单变量定义

E4 相对 `phase2-ufs-clockfix.img`（`c501ac04…`，UFS 枚举成功）的**唯一变量**：

> ramdisk 的用户态内容：`175 KB 自定义 init` → `stock first-stage init +
> /fstab.qcom + /oplus.fstab + /avb/* + /lib/modules/5.15/* + modules.load`。

kernel Image、DTB（`dtb-v3e-clockfix.dtb`）、cmdline、50 个模块字节、
`/modules/*` 路径全部逐字节保持。若失败，日志能直接区分“模块没加载”
（无 `Loading module`/`Failed to insmod`）与“fstab/AVB 失败”
（有模块日志、无 mount）。

### 3.4 失败回退（按顺序，均不改分区）

- **A（首选）**：`/lib/modules/5.15/` + `modules.load` + `modules.dep`。
- **构建注意（必做）**：现有 `candidate/modules.dep` 的路径是
  `modules/xxx.ko`（相对 `/modules`）。放进 `/lib/modules/5.15/` 时必须把
  前缀改写成该目录内的相对路径（`xxx.ko: ...`）或重新生成 `modules.dep`，
  否则 libmodprobe 会去找 `/lib/modules/5.15/modules/xxx.ko`。`modules.load`
  用模块名（不带 `.ko`），顺序按 §3.2。
- **A'**：若 `modprobe` 解析失败（缺 dep/softdep），改扁平
  `/lib/modules/*.ko + modules.load`（AOSP fallback 分支）。
- **B**：wrapper pre-init：`/init` = 极小静态程序，按同一顺序 `insmod`
  后 `execve("/init.stock")`；stock init 原样改名。保留 fstab/AVB 逻辑，
  但新增一个自定义二进制 = 第二个变量，且 locked 启动会破 AVB。**仅 A/A' 失败后使用。**
- **C**：把 `SCSI_UFS_QCOM`/`PHY_QCOM_UFS`/`SM_GCC_8250` 等改为 `=y` 内置。
  变量最大、构建最重，最后手段。
- **禁止**：把 ramdisk `/init` 换回 175 KB 自定义 init（已证明不 mount），
  或修改 stock `/fstab.qcom` 去“绕过”问题。

---

## 4. 任务 3：ueventd / devtmpfs / by-name

### 4.1 事实

- **CONFIRMED**：5.15 `.config:1833` `# CONFIG_DEVTMPFS is not set`；
  stock 4.19 `stock.config:1540` 同样是 not set。
- **CONFIRMED**：init 用 `mount("tmpfs","/dev",...)`（:1339），只 `mknod`
  `kmsg/kmsg_debug/random/urandom/ptmx/null` 和 `loop0..loop9`。
- **CONFIRMED**：first-stage 不启动独立 `ueventd` 服务；它用
  `UeventListener` + `DeviceHandler`（`devices.cpp`）在 `BlockDevInitializer`
  里直接建节点。二进制里只有一处 `ueventd` 字样
  （`Detected ueventd incompatibility...`，:1691），没有 `ueventd.rc` 路径。
- **CONFIRMED**：`/dev/block/by-name/<name>` 只在
  `device ∈ androidboot.boot_devices` 时创建；否则只有
  `/dev/block/platform/<device>/by-name/<name>`。
- **CONFIRMED**：4.19 stock 启动日志里 `metadata` 通过 by-name 成功挂载
  → 该机制在 DEVTMPFS=off 下确实工作。

### 4.2 E4 需要的“文件/节点”

| 需要 | 由谁创建 | E4 是否要额外文件 |
|---|---|---|
| `/dev` tmpfs | init | 否 |
| `/dev/block/by-name/metadata` | init DeviceHandler（boot_devices） | 否 |
| `/dev/block/by-name/super` | 同上（super 名来自 LP/默认） | 否 |
| `/dev/block/platform/soc/1d84000.ufshc/by-name/*` | 同上 | 否 |
| `/dev/device-mapper`、`/dev/block/dm-*`、`/dev/block/mapper/*` | init/libdm | 否 |
| `/dev/block/loop*` | init mknod + loop-control | 否 |
| `ueventd.rc` / `ueventd.qcom.rc` | 第二阶段 `/system/bin/init` | **first-stage 不需要** |

### 4.3 唯一风险与观测

1. `ro.boot.boot_devices=soc/1d84000.ufshc` 必须存在（5.15 实机 cmdline
   **CONFIRMED**）；
2. 5.15 的 uevent `DEVPATH` 必须是 `/devices/platform/soc/1d84000.ufshc/...`
   （自定义 DTB 用 `soc`，HYPOTHESIS）；
3. SCSI scan 必须在 init 的 10 s 轮询内完成。自定义 init 的 3 s 观测是
   `block_count=0`（`UFS-ENUM-PASS.md`），说明 5.15 枚举偏慢；
   若日志出现 `partition(s) not found ... polling timeout`，E4 停止，
   下一变量是“模块更早加载/内置”，不是改 fstab。

只读观测（在已有 ADB 的 clockfix 镜像上即可做，不需要 E4）：

```
cat /proc/cmdline | tr ' ' '\n' | grep androidboot
cat /sys/class/block/sda7/uevent          # DEVPATH / PARTNAME
cat /proc/device-tree/firmware/android/fstab/vendor/status
cat /proc/device-tree/firmware/android/compatible
```

---

## 5. 任务 4：AVB 状态冲突与“一次启动内”的验证方法

### 5.1 冲突证据（同一台设备、不同时刻）

| 来源 | device_state | verifiedbootstate | veritymode |
|---|---|---|---|
| 冻结 getprop（11-30 14:38） | locked（:1065） | green（:1070） | enforcing（:1071） |
| 5.15 clockfix cmdline（11-30 16:16） | **unlocked**（:924） | **orange**（:924） | 未显示（cmdline 被截断） |
| 4.19 stock userspace 日志 | — | — | `ro.boot.veritymode=` 空（CONFIRMED） |
| bootloader AVB | — | — | `HASH_MISMATCH`（:494-500） |
| 4.19 first-stage 结果 | — | — | 全部挂载成功、无 dm-verity |

**CONFIRMED**：这不是“两份静态证据谁对”的问题，而是设备在 14:38 之后被
解锁/改状态。**UNKNOWN**：E4 启动瞬间的真实状态。

### 5.2 代码层行为（AOSP R，作为判读依据）

`fs_mgr/libfs_avb/fs_avb.cpp`：

```cpp
static bool IsAvbPermissive() {
    if (IsDeviceUnlocked()) {
        if (!access(DSU_METADATA_PREFIX "avb_enforce", F_OK)) {
            LINFO << "Enforcing AVB verification when the device is unlocked";
            return false;
        }
        return true;
    }
    return false;
}
bool allow_verification_error = IsAvbPermissive();
bool rollback_protection = !allow_verification_error;
```

→ unlocked 时校验错误被容忍；locked 时任何 HASH_MISMATCH 都是硬失败。
（HYPOTHESIS：本机 init 若被 OPPO patch，行为可能不同；以实测为准。）

### 5.3 一次启动内的验证清单（不假设 locked）

在 E4 启动后、**同一次启动**内按顺序取：

1. `/proc/cmdline`：`androidboot.vbmeta.device_state`、
   `androidboot.verifiedbootstate`、`androidboot.veritymode`、
   `androidboot.flash.locked`；空值也要记录。
2. `dmesg` 的 first-stage 段：`[libfs_avb] Returning avb_handle with status:`
   （`kSuccess` / `kVerificationError` / `kVerificationDisabled`）、
   `Enforcing AVB verification when the device is unlocked`、
   `Found unknown public key used to sign /vendor`、
   `Expected public key path doesn't exist`。
3. `ls -l /sys/block/dm-*`、`dmesg | grep -i verity`：
   是否出现 `system-verity`/`vendor-verity`；本次 4.19 日志没有。
4. 挂载结果：`/system` 是否 erofs/ext4 挂上、是否 `SwitchRoot`、
   第二阶段是否启动。
5. 只读对照：`getprop ro.boot.vbmeta.digest` 与 E3 采到的 vbmeta
   主机侧 `avbtool` 摘要。

判定：

- cmdline=locked 或 veritymode=enforcing → 预期 HASH_MISMATCH 致命，
  出现即停，不做“关 verity”尝试；
- cmdline=unlocked/orange 且 veritymode 空 → 与本次 4.19 观测一致，
  校验错误应被容忍，但仍要看 `[libfs_avb]` 实际输出；
- 两者矛盾（例如 cmdline=orange 但日志 `Enforcing`）→ 检查
  `/metadata/gsi/dsu/avb/avb_enforce` 是否存在。

---

## 6. 任务 5：`oplus.fstab` 的 `avb_keys=/vendor/etc/oplus_avb.pubkey` 单点风险

### 6.1 关键事实

- **CONFIRMED**：`oplus.fstab:4-27` 对 odm 和 10 个 my_* 指定
  `avb_keys=/vendor/etc/oplus_avb.pubkey`；**odm 是第一条**，且该文件里
  **没有 vendor 条目**。
- **CONFIRMED**：ramdisk `/init` 二进制内没有字符串 `oplus.fstab`
  （`grep -aob` 无命中；`init.strings.txt` 无该串）。first-stage 的
  `ReadFirstStageFstab/ReadDefaultFstab` 只读 `/fstab.<suffix>`。
- **CONFIRMED**：`/fstab.qcom:46-47` 的 odm **没有** `avb=`/`avb_keys`；
  first-stage 对 odm 不做 AVB 绑定。
- **HYPOTHESIS**：`oplus_fs_mgr.cpp`（编译进 init）可能在某个 OPPO patch
  路径里读取 `oplus.fstab`（路径由拼接产生，故无字面量），或由第二阶段
  `/system/bin/init` 读取。**UNKNOWN** 其真实读取点。

### 6.2 风险成立时的失败链

`fs_avb.cpp::LoadAndVerifyVbmeta(const FstabEntry&, ...)`：

1. 先 `access(fstab_entry.avb_keys)`；若 `/vendor` 尚未挂载 →
   `Expected public key path doesn't exist: /vendor/etc/oplus_avb.pubkey`
   → 返回 nullptr；
2. 若 key 存在但公钥不匹配 → `Found unknown public key used to sign /odm`；
3. unlocked → 仅 WARNING，继续；locked → `Unknown public key is not allowed`
   → 硬失败。

即：**odm 在 oplus.fstab 中排在 vendor 之前**，若这份 fstab 被当作
first-stage 的唯一输入，`/vendor` 还没挂载，key 必然读不到。这是真正的
单点风险。

### 6.3 为什么 first-stage 大概率不受影响

- 若 `oplus.fstab` 不被 first-stage 读取（当前证据），风险为 0；
- 即使被“合并”进 `ReadDefaultFstab`，它是在文件 fstab 之后追加；
  而 `/fstab.qcom` 的 vendor（44-45 行）排在 odm（46-47）之前，
  vendor 先挂载 → key 可读；
- 若作为独立 fstab 传入（`mount_all /oplus.fstab` 之类），odm 在前 →
  风险成立。

### 6.4 观测点与替代顺序

观测（E4 dmesg）：

```
Expected public key path doesn't exist: /vendor/etc/oplus_avb.pubkey
avb_keys=/path/to/key(s) is missing for /odm
Found unknown public key used to sign /odm
```

替代顺序（按侵入性排序，均需单独评审/单独变量）：

1. 确认 `/vendor/etc/oplus_avb.pubkey` 在 stock `/vendor` 中真实存在
   （E3 只读取 `/vendor` 或从 super 解包）；
2. 若必须用 oplus.fstab，把 odm/my_* 排到 vendor 之后（只改顺序）；
3. 把 key 放进 ramdisk（如 `/avb/oplus_avb.pubkey`）并改 `avb_keys=` 路径；
4. 去掉 odm 的 `avb_keys`（弱化校验，需明确批准）；
5. **不要**通过 `setenforce 0` 或关 verity 来“解决”。

E4 的 A/B：先带 `oplus.fstab` 启动一次，再移除它启动一次，
比较 `[libfstab]`/mount 结果——这是确认“谁读它”的最小实验。

---

## 7. 任务 6：E4 最小实验顺序、预期日志、停止条件

### 7.1 前置门（全部只读，未过不做 E4）

- **G1**：E2 须先确认 `metadata`(sda7) 偏移 1024 是 ext4 magic `53 ef`。
  因为 `/fstab.qcom:82` 有 `check,formattable`，mount 失败可能触发
  e2fsck 甚至 mkfs —— **这是唯一可能写 metadata 的路径**。
- **G2**：E3 须先确认 `vbmeta/vbmeta_system/vbmeta_vendor` 偏移 0 是 `AVB0`，
  并记录描述符；`super`(sda10) 偏移 0 是 LP magic `67 44 6c 61`。
- **G3**：同启动复核
  `/proc/device-tree/firmware/android/fstab/vendor/status = disabled`；
  该值在 4.19 实机为 disabled，但 5.15 候选 DTB 尚未实测（镜像内是 ok）。
  若为 `ok`，先做独立的 DTB 变量（把该 status 置 disabled），
  否则 stock init 不会读 `/fstab.qcom`。
- **G4**：`ro.boot.boot_devices` 与 `sda7` 的 `DEVPATH` 匹配。

### 7.2 实验步骤（每次只改一个变量）

| 步骤 | 变量 | 目的 | 失败即停 |
|---|---|---|---|
| E4-pre | 无（复用 clockfix 镜像） | ADB 只读：cmdline、DT status、DEVPATH、`/sys/class/block` | 读不到→先解决可观测性 |
| E4-a | ramdisk 负载：custom init → stock init+fstab+avb+`/lib/modules/5.15` | 验证模块装载 + by-name + metadata + dm-linear + AVB + switch_root | 见 7.4 |
| E4-b | 仅当 E4-a 在 AVB key 处失败：移除 `oplus.fstab` | 证明谁读 oplus.fstab | 见 7.4 |
| E4-c | 仅当 E4-a 在 DT fstab 处失败：DTB `status=disabled` | 证明 DT 优先级 | 见 7.4 |

构建约束：`/fstab.qcom`、`/oplus.fstab`、`/avb/*`、`/init` 字节不改；
kernel/DTB/cmdline/模块字节不改；只新增 `/lib/modules/5.15/*` 与
`modules.load`。

### 7.3 预期日志（success path，按顺序）

```
init: init first stage started!
Loading module <name> ...                  # libmodprobe（:2310）；不再出现
                                            # "Unable to open /lib/modules"
init: [libfs_mgr]dt_fstab: Skip disabled entry for partition vendor
init: [libfs_mgr]ReadFstabFromDt(): failed to read fstab from dt
init: [libfs_mgr]Using Android DT directory /proc/device-tree/firmware/android/
init: [libfs_mgr]superblock s_max_mnt_count:65535,/dev/block/by-name/metadata
EXT4-fs (sda7): mounted filesystem ...
init: [libfs_mgr]Created logical partition system on device /dev/block/dm-0
...
init: [libfs_avb]Returning avb_handle with status: kSuccess  # 若 locked
erofs: (device dm-0): mounted ...
erofs: (device dm-1..dm-12): mounted ...
init: init second stage started!            # /system/bin/init
init: Loading SELinux policy
```

失败侧关键行（出现即分类）：

```
Failed to insmod '<mod>'                     → 模块/依赖/vermagic
partition(s) not found ... polling timeout    → UFS 太慢或 DEVPATH 不匹配
Failed to mount required partitions early     → fstab/AVB/挂载失败（致命）
Init encountered errors starting first stage  → 同上
Expected public key path doesn't exist        → oplus.fstab avb_keys
avb_slot_verify failed / HASH_MISMATCH        → locked + AVB
```

### 7.4 停止条件（任一命中立即停止、保留日志、回退）

- kernel panic/oops、SMMU context/global fault、UFS probe `-16/-517`；
- `Failed to mount required partitions early`、
  `Init encountered errors starting first stage`；
- 任何 `Formatted`/`mkfs`/`e2fsck` 写入迹象（尤其 metadata）；
- bootloop、ADB 丢失、串口无输出；
- 需要写 `userdata`/`metadata`/`super`/`vbmeta*`/`dtbo` 才能继续。

### 7.5 明确不做

- 不 `fastboot flash/erase` 任何 userdata/metadata/super/vbmeta/dtbo；
- 不 `mkfs`/`resize`/`fsck -y`；不改 GPT；不关 dm-verity；不 `setenforce 0`；
- 不改 stock DTBO（UFS 已由它在运行时置 ok）；
- 不自动重试；失败回退到 `c501ac04…`，再退到 R3 `2c75576b…`，
  最终 stock `images/boot.img`（重刷需另行授权）。

### 7.6 回退链

```
E4 失败 → phase2-ufs-clockfix c501ac04…（UFS 枚举成功、无 mount）
        → phase2-icc-r3 2c75576b…
        → stock boot edc59e6a…（需授权）
```

---

## 8. 风险表（Track A 视角）

| # | 风险 | 触发 | 影响 | 缓解 |
|---|---|---|---|---|
| R1 | 运行时 DT fstab 仍为 `ok` | bootloader fixup 未生效/换 DTB | first-stage 只读 DT fstab，忽略 `/fstab.qcom`，`/system` 不存在 → 致命 | E4-pre 同启动 `cat status`；必要时独立 DTB 变量 |
| R2 | UFS scan > 10 s | 5.15 probe 慢 | by-name 超时 → 挂载失败 | 观测 `Wait for partitions returned after`；下一变量是更早加载/内置 |
| R3 | DEVPATH 不是 `soc/1d84000.ufshc` | DTB 节点名/层级 | 不建 `/dev/block/by-name` | `cat sda7/uevent` 预检 |
| R4 | metadata 非 ext4 / mount 失败 | 内容未知 | `check,formattable` 可能 e2fsck/mkfs 写 metadata | E2 门禁；不通过不进 E4 |
| R5 | locked + vbmeta HASH_MISMATCH | 设备被重新上锁 | AVB 硬失败 | 同启动判读；不假设 unlocked |
| R6 | `oplus.fstab` avb_keys 在 /vendor 前 | 该文件被独立使用 | odm/my_* 挂载失败 | A/B 实验；key 预置/顺序调整 |
| R7 | 模块闭包不全 | 只放 9 个 UFS 模块 | clock/GDSC/regulator 缺失，probe defer | 携带 50 模块闭包（§3.2） |
| R8 | 把“UFS 枚举”当“first-stage 可用” | 口径 | 错误决策 | 以 mount/switch_root 日志为准 |

---

## 9. 边界声明

- 本报告未运行设备、未构建、未刷写、未提交；所有写入仅限本目录。
- 引用的 4.19 日志来自“stock userspace + 修改内核（KernelSU）”的启动，
  用于证明 **userspace/init 行为**；其内核侧 UFS/LUN 细节不代表 5.15。
- 5.15 的 first-stage mount/AVB/switch_root 仍为 **UNKNOWN**；
  “UFS 枚举成功”不等于“可挂载”。
- `oplus.fstab` 的真实读取点、`metadata`/`super`/`vbmeta` 内容、
  锁定状态均为 UNKNOWN/HYPOTHESIS，已给出同启动验证方法。

---

## 10. 200 字中文总结

stock first-stage init 是 2.26 MB 的 first-stage-only 变体：先挂 tmpfs /dev，
从 /lib/modules 装模块（stock 没放，日志明说 skip），再读 fstab；镜像 DTB 的
android,fstab/vendor 是 ok，但 bootloader 运行时改成 disabled，所以回落
/fstab.qcom，挂 metadata(sda7)、建 dm-linear dm-0..12、挂 erofs，再
SwitchRoot("/system") 交给 /system/bin/init。5.15 与 4.19 都不开 DEVTMPFS，
/dev 节点与 by-name 由 init 内建 DeviceHandler 按 boot_devices 创建，不需要
ueventd.rc。UFS 在 5.15 是模块，最小 E4 就是把已证明的 50 个模块放进
/lib/modules/5.15 加 modules.load，让 stock init 自己装，不动 init/fstab/AVB。
oplus.fstab 在二进制里无字面量，first-stage 大概率不读，其 avb_keys 风险留待
A/B 实测。AVB 不能假设 locked：同一次启动读 cmdline、libfs_avb 日志和挂载
结果；本次 4.19 实测是 orange、无 veritymode、HASH_MISMATCH 仍全部挂载。
E4 前必须先只读确认 metadata ext4、super LP、vbmeta AVB0，避免 check/formattable
写 metadata；全程不格式化、不写 userdata/metadata/super。

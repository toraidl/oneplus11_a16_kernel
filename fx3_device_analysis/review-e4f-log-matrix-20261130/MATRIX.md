# E4f reserve5 日志：stock first-stage 失败分类矩阵

日期：2026-11-30  
目录：`/home/bruce/kernel_build/fx3_device_analysis/review-e4f-log-matrix-20261130/`  
性质：纯离线判读矩阵。未运行 adb/fastboot，未启动/刷写/挂载设备，未执行 git commit。  
机读表：`matrix.tsv`（列：`stage, expected_log, pass, partial, fail, note`）。

## 0. 证据边界与 AOSP 版本

本矩阵使用 Android 12.1 AOSP 标签 `android-12.1.0_r27`；为可复核，相关源码已只读镜像到本目录 `aosp-src/`。行号均指该标签的本地副本，例如 `aosp-src/system-core/init/first_stage_init.cpp:201`。stock `/init` 是 OPPO 二进制，可能含私有补丁；AOSP 行号是判读骨架，实机日志优先。

关键输入：

- `phase2-ufs-e4-20261130/REPORT.md` + `tools/build.py`：E4 镜像、cmdline、50 模块精确顺序；kernel SHA256 `5e97d120…aebf4`，DTB SHA256 `76686b73…a07b`，`modules.load` 50 行且首行 `qcom-scm.ko`。
- `phase2-ufs-e4-run-20261130/RUN2-INCONCLUSIVE.md`：E4 run2 无 5.15 日志；fastboot 消失后约 28 s 回 stock，ramoops 地址冲突使 pstore 为空不可解释为“未 panic”。
- `track-a-firststage-20261130/report.md` 与 stock first-stage 日志：stock 顺序、DT fstab 回落、metadata→dm-linear→erofs→二阶段实机样本。
- `review-ufs-avb-20261130/E1-PARTNAME-RESULT.md`：`sda7=metadata`、`sda10=super`、`sde11=boot`、`sde16/17/18=vbmeta_system/vbmeta_vendor/vbmeta`、`sde19=dtbo`；并记录 5.15 下 `sdf` 当时无分区。
- `phase2-ufs-e4-backup-20261130/E3-AVB-BACKUP.md` 与 `review-e3-verify-20261130/VERIFY.md`：metadata ext4 有效；super LP 结构自洽、13 个 logical partition、2 个 group；三个 vbmeta 都是 flags=3，唯一改动是 header flags 0→3 未重签，OEM auth 签名对 flags=0 内容仍有效。
- `phase2-ufs-e4f-reserve5-20261130/source/init_e4f.c`：E4f logger 的真实实现。它不预载 50 个模块；parent 只写 `FX3E4: LOGGER_ARMED` / `FX3E4: EXEC_STOCK_INIT` 后 exec `/init.stock`，child drain `/dev/kmsg`，轮询 `/proc/partitions` 的 `sdf17`，然后写 reserve5 尾部 62–64 MiB。

## 1. reserve5 记录形态与总判读规则

E4f 记录区：`oplusreserve5`/`sdf17` 内 offset `[62 MiB, 64 MiB)`。实现常量见 `init_e4f.c:46-58`；header 为 `FX3E4LG1`，数据块为 `FX3BLK01`，见 `init_e4f.c:571-584` 和 `609-627`。文本事件有两种：

```text
FX3E4P EV=<event> ERR=<signed errno> OFF=<hex> AUX=<decimal>   # parent/包装器
FX3E4L EV=<event> ERR=<signed errno> OFF=<hex> AUX=<decimal>   # logger child
```

另有裸标记 `FX3E4: LOGGER_ARMED`、`FX3E4: EXEC_STOCK_INIT`。raw kmsg 记录保持 `/dev/kmsg` 原格式。关键 logger 事件：

- `LOGGER_READY`：child 已进入循环；
- `SDF17_SEEN`：`/proc/partitions` 中首次看到 `sdf17`；
- `RESV5_OPEN_OK`：reserve5 打开且容量至少 64 MiB，持久通道建立；
- `KMSG_SEQ_GAP`/`KMSG_EPIPE`：kernel ring 已丢记录；
- `RESV5_OPEN`、`RESV5_PWRITE_*`、`RESV5_FSYNC_*`、`RESV5_GEOMETRY`：持久化通道故障；
- `SDF17_TIMEOUT`：只有 logger 存活超过 120 s 才会出现；run2 约 28 s 回 stock，因此**不能要求它出现**。

**铁律：没有 reserve5 记录只表示“无持久通道或通道未建立/未存活”，不表示“没有错误”。** 若失败发生在 UFS/SCSI/sdf17 可见之前，logger 只有内存 backlog，复位后丢失。相反，若 stock init 已成功走到后面但 `sdf17` 从未出现，也可能完全没有盘后日志；这属于观测失败，不是 first-stage 失败证据。

## 2. E4/stock fstab 精确行

`fstab.qcom` first-stage 关键行（原文行号）：

```text
38 system      /system      ext4  ro,barrier=1,discard  wait,logical,first_stage_mount
39 system      /system      erofs ro                    wait,logical,first_stage_mount
40 system_ext  /system_ext  ext4  ro,barrier=1,discard  wait,logical,first_stage_mount
41 system_ext  /system_ext  erofs ro                    wait,logical,first_stage_mount
42 product     /product     ext4  ro,barrier=1,discard  wait,logical,first_stage_mount
43 product     /product     erofs ro                    wait,logical,first_stage_mount
44 vendor      /vendor      ext4  ro,barrier=1,discard  wait,avb=vbmeta_vendor,logical,first_stage_mount
45 vendor      /vendor      erofs ro                    wait,avb=vbmeta_vendor,logical,first_stage_mount
46 odm         /odm         ext4  ro,barrier=1           wait,logical,first_stage_mount
47 odm         /odm         erofs ro                     wait,logical,first_stage_mount
82 /dev/block/by-name/metadata /metadata ext4 noatime,nosuid,nodev,discard wait,check,formattable,first_stage_mount
119-120 /dev/block/by-name/oplusreserve2 ... wait,check,first_stage_mount,nofail
```

`oplus.fstab`：

- 第 4–5 行 `odm` 带 `avb_keys=/vendor/etc/oplus_avb.pubkey`；
- 第 8–27 行 10 个 `my_*` 也带同一 key；
- 第 47 行 `oplusreserve2` 为 `wait,check,first_stage_mount,nofail`。

stock `/init` 二进制没有 `oplus.fstab` 字符串，first-stage 大概率不直接按该文件名读取；若日志出现 `oplus_avb.pubkey`、`Expected public key path doesn't exist` 或 `avb_keys ... missing for /odm`，说明存在 OPPO patch/合并路径，必须单独分类，不能套用纯 AOSP 结论。

## 3. 阶段矩阵（详版）

### 01 kernel/5.15 banner 与 DTB

- PASS：`Linux version 5.15.197-o-g5f6c469e916c-dirty`，通常还有 `Machine model: Qualcomm Technologies, Inc. kona MTP`，随后出现 `1d84000.ufshc`/UFS 线索。
- PARTIAL：只有 banner/model；可能 ring 截断，不能反推后续无发生。
- FAIL：本 run 起点是 `4.19.325-perf+`；或已有 `FX3E4` 标记但完全没有 5.15 banner。
- DTB 不在 kmsg 打印哈希。离线预期 DTB SHA256 是 `76686b73d53d0820764db9fabea657c5cf82be22fa9be2ab33d65176d200a07b`。base DTB 的 UFS 节点 disabled 不是问题；stock DTBO 在运行时启用 UFS，已由既有 R4P/live evidence 确认。仅凭 banner 不能证明 clockfix DTB 或 DTBO 被正确应用。
- reserve5 预期：区域最前通常应是 kernel raw kmsg；`FX3E4` 标记在 kernel 已跑一段后才出现。

### 02 stock init start 与 `/proc` `/dev` `/sys`

AOSP 行为：

- `/dev` tmpfs、`/dev/pts`、`/proc`、`/sys`、selinuxfs：`first_stage_init.cpp:201-220`；
- `/dev/kmsg/random/urandom/ptmx/null`：`first_stage_init.cpp:222-233`；
- `/mnt`、 `/debug_ramdisk`、 `/second_stage_resources`：`first_stage_init.cpp:240-256`；
- 任一 CHECKCALL 错误汇总后 fatal：`first_stage_init.cpp:264-269`；
- 成功打印 `init first stage started!`：`first_stage_init.cpp:271`；
- 最后 exec `/system/bin/init`：`first_stage_init.cpp:379-389`。

判读：成功 mount 没有逐行日志，因此看到 `init first stage started!` 即说明基本 mount/mknod 阶段未 fatal。PASS 还要求先看到 `LOGGER_ARMED`/`EXEC_STOCK_INIT`。只有包装器标记而无 init started 时，优先怀疑 exec 后极早期死亡、stdout/kmsg 缺口或 logger 缺口；看到 `EXEC_FAIL` 或 `Init encountered errors starting first stage, aborting` 才是明确 FAIL。

### 03 libmodprobe / 50 模块 strict list

E4 `modules.load` 精确顺序见 `matrix.tsv` 的 note 与 `phase2-ufs-e4-20261130/candidate/modules.load`：50 行，首行 `qcom-scm.ko`，尾部为 `phy-qcom-ufs.ko`、`phy-qcom-ufs-qmp-v4.ko`、`phy-qcom-ufs-qmp-v4-kona.ko`、`ufs_qcom.ko`。

AOSP 行为：

- `/lib/modules/<major>.<minor>` 匹配 kernel release；找不到目录才打印 `Unable to open /lib/modules, skipping module loading.`：`first_stage_init.cpp:126-180`。
- `-` 与 `_` canonicalize：`libmodprobe.cpp:34-52`；所以 `qcom-scm.ko` 对应 `qcom_scm`。
- cmdline 模块参数解析：`libmodprobe.cpp:254-314`。E4 预期首条形如：
  `Loading module /lib/modules/5.15/qcom-scm.ko with args 'download_mode=0 diag_skip_dload_query=1 diag_skip_kexec_poweroff_actions=1'`
- `modules.load` 解析与 constructor：`libmodprobe.cpp:148-157,316-342`；strict list 任一失败即中断：`libmodprobe.cpp:440-449`。
- `finit_module` 日志、失败和 EEXIST：`libmodprobe_ext.cpp:52-67`。`EEXIST` 被视为成功，不打印 failure，但不增加 `module_count_`；因此计数少于 50 不一定是失败，必须看是否出现真实 `Failed to insmod` 以及流程是否继续。
- first-stage 调 strict loader 并 fatal：`first_stage_init.cpp:166-168,288-294`；成功计数日志在 `296-301`。

PASS：qcom-scm 首条参数正确，50 项无真实失败并进入 fstab。FAIL 模式：`Could not open module`、`Module ... not in dependency file`、`Failed to insmod '...'`、`LoadWithAliases was unable to load ...`、随后 `Failed to load kernel modules`。strict FAIL 后不应再期待 fstab/UFS/mount。

### 04 UFS host/PHY、SCSI、by-name、sdf17

预期 kernel 线索包括：`ufshcd-qcom 1d84000.ufshc`、`ufs_qcom_phy_qmp_v4 1d87000.ufsphy_mem`、`scsi host0: ufshcd`、LUN/`sd` 枚举、`sda: sda1 ... sda11`、`sde:` 分区行。E1 已证实 first-stage 所需名字存在：`metadata=sda7`、`super=sda10`、`vbmeta*=sde16/17/18`。

by-name 不是 devtmpfs 自动生成，而是 init `DeviceHandler` 从 uevent 创建：boot device 来源 `fs_mgr_fstab.cpp:881-924`；`/dev/block/by-name/<PARTNAME>` 只在平台设备属于 `androidboot.boot_devices` 时创建，见 `devices.cpp:324-384`。等待窗口为 10 s：`block_dev_initializer.cpp:100-120`；`super` realpath 失败路径在 `first_stage_mount.cpp:287-305`。

PASS：UFS + `sda/sde` by-name 可用，并且 `sdf17` 可见使 `RESV5_OPEN_OK` 可能出现。PARTIAL：`sda/sde` 可用但 `sdf17` 不可见；stock first-stage 仍可 PASS，只是 logger 无持久通道。E1 曾记录 5.15 下 `sdf` 无分区，而 stock 4.19 样本有 `sdf1..sdf18`，所以 `sdf17` 是 E4f 独立观测风险。FAIL：无 host/scsi/required 分区，或 `partition(s) not found after polling timeout`、`realpath failed: /dev/block/by-name/super`、持久 `-16/-517`、SMMU fault。

### 05 super LP parse 与 13 个 dm-linear

顺序：metadata 先尝试挂载，然后创建 logical partitions：`first_stage_mount.cpp:253-270`。读取 LP：`first_stage_mount.cpp:374-383`；逐个创建：`fs_mgr_dm_linear.cpp:154-177`；成功日志 `Created logical partition <name> on device /dev/block/dm-N` 在 `fs_mgr_dm_linear.cpp:234-248`。

E3 LP 表有 13 个分区：`system, vendor, product, system_ext, my_product, my_bigball, my_carrier, my_heytap, my_manifest, my_region, my_stock, my_engineering, odm`；2 个 group 是 `default` 与 `qti_dynamic_partitions`。PASS 是 13 个非零/未禁用 LP 均有创建记录或等价 dm 节点。`fstab.qcom` 还列 `my_company/my_preload`，但 LP 表无这两项；它们带 `nofail`，失败应被容忍，不可反推 super 坏。FAIL 字符串：`Could not read logical partition metadata from`、`Could not create logical partition`、`Could not locate logical partition tables`。

### 06 metadata mount / e2fsck / formattable

`fstab.qcom:82` 精确行见 §2。AOSP 在 `fs_mgr_do_mount_one` 中先 `prepare_fs_for_mount` 再 `mount`：`fs_mgr.cpp:1874-1890`；`check` 触发 `check_fs`：`fs_mgr.cpp:741-743`；ext4 superblock 读取和 `superblock s_max_mnt_count` 日志在 `fs_mgr.cpp:298-332`；`check_fs` 先以 `errors=remount-ro,nomblk_io_submit` 临时挂载/卸载，再视情况执行 `/system/bin/e2fsck -y`：`fs_mgr.cpp:173-260`。

stock 样本中的 PASS 形状：两次 `superblock s_max_mnt_count:65535,/dev/block/by-name/metadata`，随后 `EXT4-fs (sda7): mounted filesystem ... Opts: errors=remount-ro,nomblk_io_submit` 和 `Opts: discard`，再进入 dm-linear。`formattable` 使失败在 `MountPartitions()` 中可被忽略（`first_stage_mount.cpp:563-574`），但这并不表示格式化发生；一旦出现 `Format`/`mkfs` 类痕迹，应立即停止并按写风险取证。E3 已确认 metadata 是 clean ext4（magic `53ef`、4096 块），所以正常路径不应需要格式化。

### 07 AVB flags=3 基线与 libavb 行为

E3 精确事实：三个 vbmeta header flags 都是 3（HASHTREE_DISABLED|VERIFICATION_DISABLED）；当前 `SHA256(header||aux)` 不等于存储 hash，因为 flags 被事后 0→3 就地改动；但 auth block 仍是 OEM 原始签名，对 flags=0 内容有效。因此任何“avb 验证通过”的说法都错误；正确说法是“在既有 flags=3/unlocked 基线下被跳过或容忍”。

AOSP 行为：

- unlocked 时 `IsAvbPermissive()` 默认允许 verification error，除非 `/metadata/gsi/dsu/avb/avb_enforce`：`fs_avb.cpp:270-280`。
- `AvbHandle::Open()` 用 `ALLOW_VERIFICATION_ERROR`，只容忍 `ERROR_VERIFICATION`/`PUBLIC_KEY_REJECTED`；其他错误 fatal：`fs_avb.cpp:387-430`。
- 顶层 flags 的 disabled 状态：`fs_avb.cpp:446-469`；hashtree/verification disabled 时直接返回 `kDisabled`，打印 `AVB HASHTREE disabled on: <mount>`：`fs_avb.cpp:482-490`。
- standalone/avb_keys 的 key 缺失/不匹配：`fs_avb.cpp:184-205,282-372`。
- libavb 见到 `VERIFICATION_DISABLED` 后不再做完整 crypto 验证，但仍加载 requested partitions：`avb_slot_verify.c:919-927`。

PASS：`Returning avb_handle with status: kVerificationDisabled` 或 `AVB HASHTREE disabled on: /vendor` 后继续挂载；也可能 OPPO 二进制不打印 libfs_avb 行但直接挂载。PARTIAL：`kVerificationError` 在 unlocked 下被容忍。FAIL：locked/enforcing 下 `ERROR_VERIFICATION / PUBLIC_KEY_REJECTED isn't allowed`、`Unknown public key is not allowed`、`avb_slot_verify failed`，或 mount 因 AVB 中止。

### 08 system/system_ext/product/vendor/odm 挂载与 avb_keys

first-stage 对同一 mountpoint 的连续条目按顺序尝试，ext4 失败后试 erofs：`first_stage_mount.cpp:416-459`。非 `nofail`/非 `formattable` 失败返回 false：`first_stage_mount.cpp:537-577`。stock 样本常见形态是 `EXT4-fs (dm-N): VFS: Can't find ext4 filesystem` 紧接 `erofs: (device dm-N): mounted ...`；这不是失败，而是 ext4 首选失败后的正常 fallback。

PASS：`/system` `/system_ext` `/product` `/vendor` `/odm` 均挂载成功；`my_*` 中 LP 不存在的项因 `nofail` 打印忽略可以接受。FAIL：五个关键 mountpoint 任一非 nofail 失败、或出现 `Failed to mount /system`/`/vendor`/`/odm` 后无 fallback。`fstab.qcom` 的 odm 没有 `avb=`/`avb_keys`；若日志出现 `/vendor/etc/oplus_avb.pubkey`，说明 `oplus.fstab` 或 OPPO patch 参与了，按 §2 单独分类。

### 09 switch_root 与 second-stage init

`TrySwitchSystemAsRoot()` 先尝试 `/system`，成功后调用 `SwitchRoot("/system")`，失败打印 `Failed to mount /system`：`first_stage_mount.cpp:508-535`。`SwitchRoot` 成功日志是 `Switching root to '/system'`，move/chdir/chroot 失败 fatal：`switch_root.cpp:72-95`。随后 first-stage exec `/system/bin/init selinux_setup`：`first_stage_init.cpp:379-389`。

PASS：`Switching root to '/system'` 后出现 `init second stage started!`，并有 `Opening/Loading SELinux policy`。stock 样本中 SELinux 行和 second-stage 行的相对顺序可能因 OPPO/init 日志交织而变化，不要机械要求先后。PARTIAL：有 SwitchRoot 无 second-stage，可能是 exec/policy 前死亡或 ring/持久化缺口。FAIL：`Unable to move mount`、`Could not chdir`、`execv("/system/bin/init") failed`。

### 10 pre-UFS failure / 无持久通道

这是最高优先级判读规则，不是普通第 10 个“成功阶段”：

- 没有 `sdf17`/`RESV5_OPEN_OK` → logger 无法写盘；复位后内存 backlog 丢失。
- 没有 `FX3E4LG1/FX3BLK01` 或没有任何 reserve5 文本 → 只能写“无 reserve5 持久通道”，不能写“无错误”。
- `SDF17_TIMEOUT` 需 120 s 才产生；run2 约 28 s 已回 stock，所以看不到 timeout 是常态。
- 若 reserve5 pre/post diff 只在 62–64 MiB 内但无有效块，也要区分 header 损坏、写失败、从未打开、被后续 stock/其他写入者扰动；不能用裸字符串搜索归因到本次 boot。

## 4. 快速决策顺序

1. 先验证 reserve5 块格式、CRC、boot_magic、seq；无效则只报“无持久通道/证据不足”。
2. 若有日志，先找 5.15 banner；再找 `LOGGER_ARMED`/`EXEC_STOCK_INIT`/`init first stage started!`。
3. 若停在 modules 阶段，按 strict 首个 `Failed to insmod` 分类；不要把 `EEXIST` 当错。
4. 若有模块成功但无 UFS/sda/sde，按 UFS/by-name 失败；若同时无 `sdf17`，注意这可能是“观测 channel 丢失”而非 stock 失败。
5. 若有 metadata/super/dm/mount/AVB/switchroot 日志，按对应阶段第一个 FAIL 字符串定位；成功顺序以“最远达到的 PASS 证据”为准。
6. 任何 `mkfs`/格式化迹象、SMMU fault、panic/oops、strict module failure、`Failed to mount required partitions early` 都是停止条件。

## 5. 与 matrix.tsv 的关系

`matrix.tsv` 是机器可读判读表；本文是语义说明。自动判读器应先匹配停止/失败子串，再计算最远 PASS 阶段，并把缺失证据显式标为 `PARTIAL/UNKNOWN`，不得把空缺升级为 FAIL。特别是 stage 10 优先级最高：无盘后日志时只能得出“无 reserve5 持久通道”，不能得出“stock init 无错误”。

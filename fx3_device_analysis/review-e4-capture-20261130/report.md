# E4 stock first-stage 失败捕获与回退评审

日期：2026-11-30  
范围：只读研究；不实现、不构建、不操作设备、不刷写、不改已有文件。  
目标：Track A E4 使用 stock `/init`、`fstab.qcom`、`oplus.fstab`、`/avb` 和 UFS clockfix kernel/DTB/modules，评估失败行为、日志通道和回退界限。  
标记：**CONFIRMED** = 现有二进制/日志/配置直接证明；**HYPOTHESIS** = AOSP 对应源码推演但目标设备未复现；**UNKNOWN** = 当前无证据。

## 0. 结论

- **CONFIRMED**：当前 clockfix 实机证据止于 UFS host、SCSI host0 和 LUN/分区枚举；metadata、super LP metadata、AVB、first-stage mount 与 switch_root 均未在该候选上验证。见 `phase2-ufs-clockfix-20261130/UFS-ENUM-PASS.md`、`android-firststage-audit-20261130/SUMMARY.md`。
- **HYPOTHESIS（源码一致性高，目标失败路径未实测）**：stock first-stage 遇到必需的 super/逻辑分区/AVB/system mount 错误时通常不会在 init 内循环重试或自行降级到 Recovery；错误沿 `DoFirstStageMount() == false` 返回到 PID 1 的 `LOG(FATAL)`，Linux 对 PID 1 退出会 panic。之后是停在 panic、硬件 watchdog reset，还是别的重启路径，不能只由 AOSP 源码确定。
- **CONFIRMED**：stock 4.19 和 5.15 配置都启用了 PSTORE_RAM；当前 DT 有 4 MiB ramoops 区域，5.15 成功启动日志显示 ramoops backend 注册。**UNKNOWN**：这不能证明 panic/reset 后 DDR 区域仍保留，也不能证明 bootloader 未清零；已有硬复位后 Recovery pstore 为空的记录。5.15→4.19 的跨核读取仅在保留内容、内存布局/子区兼容且未被先行清除时有机会成功。
- **CONFIRMED**：现有 FunctionFS one-shot reader 是自制 init/FFS 流程的一部分。stock first-stage init 不含该 kexec/FFS 取证链，E4 不能预期主机出现 `22d9:2767`。
- **P0 安全边界**：`fstab.qcom` 的 `/metadata` 带 `check,formattable,first_stage_mount`。AOSP `fs_mgr_do_mount_one()` 对 `check` 条目会先尝试 mount/unmount，再执行 `e2fsck -y`；日志/修复过程可对 metadata 写入。first-stage 可忽略 metadata mount 失败并继续；second-stage `fs_mgr_mount_all` 会为未挂载的 formattable first-stage 条目再次尝试，条件满足时可能格式化。故在 metadata/super/AVB 的只读内容检查与 metadata 备份未完成前，不应启动 E4；临时 `fastboot boot` 只保证不写 boot 分区，不保证 Android 启动链不写 metadata 或其他数据分区。
- **推荐**：E4 单变量版本保留 stock init 时，只能以“有限捕获、可回退”执行：一轮临时 boot，主机留存 USB/fastboot/ADB 事件和同次启动日志；成功进入 Android 后尽早拉取日志；失败后尝试从 stock 4.19 Recovery/Android 读取 pstore，但把它视作机会通道而非保证。若必须保证 first-stage 失败可分类且不继续进入可能写盘的 second stage，需要单独的第二变量（带阶段 marker 和失败出口的 init 变体），不能再称为 stock-init 单变量 E4。

## 1. 输入与证据边界

### 1.1 已确认的设备/候选状态

1. **CONFIRMED**：boot image 是 header v2；stock first-stage ramdisk 已解包，SHA256 为 `9a1c9875e9d90678be053c5638713fbbd702324dec002694a87fc74de345631a`。其中 `/init` 为 2,263,824 B，哈希 `8773fd85c7cabc2172622a4afb8b4a7bc99da604c7338abf75bd33ce54b51285`，并有 `/fstab.qcom`、`/oplus.fstab` 与 `/avb` key。见 `track-a-firststage-20261130/report.md` §1–2。
2. **CONFIRMED**：stock `/init` 是 first-stage-only 二进制；字符串显示 `first_stage_mount`、`avb_slot_verify`、`switch_root`，没有 second-stage started 文本或 `mount_all` builtin。stock 成功启动日志展示 `init first stage started!` → fstab 读取 → metadata / dm-linear / erofs mounts → `SwitchRoot("/system")` → `init second stage started!`。见 `track-a-firststage-20261130/evidence/init.strings.txt`、`evidence/first-stage-stock-log.txt`。
3. **CONFIRMED**：clockfix 日志证明 UFS SCSI host 和分区扫描成功；它**没有**证明 metadata ext4、super LP metadata、vbmeta、dm-verity 或 system mount 可用。`E1-PARTNAME-RESULT.md` 已映射 sda7=metadata、sda10=super、sde16/17/18=vbmeta_system/vendor/root，但内容 magic 尚未确认。
4. **CONFIRMED**：stock 4.19 日志曾记录 bootloader `HASH_MISMATCH`，其后 stock first-stage 仍成功挂载并进入 second stage。这个例子证明“bootloader hash mismatch 日志”本身不等同于 init 的 AVB 拒绝或 mount failure；当次运行时状态是 orange/unlocked。不能将其外推到 locked/enforcing 或其他 AVB 错误。
5. **UNKNOWN**：`android-firststage-audit-20261130` 只记录了 `SUMMARY.md`，未发现名为 `SUMMARY` 的其他 Android first-stage 审计输出；AVB 输入见 `review-ufs-avb-20261130/report.md` 与 `E1-PARTNAME-RESULT.md`。本报告沿用其“分区名确认、内容未确认”的边界。

## 2. 必需错误时 stock init 的行为

### 2.1 AOSP 的失败出口

- **CONFIRMED（AOSP 参考实现）**：first-stage main 调用 `DoFirstStageMount()`；返回 false 后执行 `LOG(FATAL) << "Failed to mount required partitions early ..."`。FIRST_STAGE_INIT 对应实现中这不是返回一个可由上层循环重试的错误码。见 [AOSP Android 16 first_stage_init.cpp](https://android.googlesource.com/platform/system/core/%2B/android16-release/init/first_stage_init.cpp) 与 [固定版本 first_stage_init.cpp](https://android.googlesource.com/platform/system/core/%2B/a49d024/init/first_stage_init.cpp#169)。
- **CONFIRMED（AOSP 参考实现）**：`DoFirstStageMount()` 将设备初始化、逻辑分区创建、挂载按序调用；失败立即返回 false。读取 super LP metadata 失败会记 `Could not read logical partition metadata ...` 并返回 false；super 路径缺失会记 `Could not locate logical partition tables ...`。见 [AOSP Android 16 first_stage_mount.cpp](https://android.googlesource.com/platform/system/core/%2B/android16-release/init/first_stage_mount.cpp#366)。
- **HYPOTHESIS（目标预期）**：当前 stock `/init` 的字符串与成功路径符合这代 AOSP first-stage 架构，但精确源码提交未知。因此目标上 super / 必需 system / AVB fatal 的完整文本及重试细节仍应以 E4 原始日志为准；不把当前 AOSP mainline 当成目标二进制逐字源码。
- **结论分类**：没有 AOSP 证据显示必需 mount/AVB 错误后 init 会无限重试。等待 uevent/block device 的阶段可能有有限等待；超时后属于失败返回，不等于无限挂起。一次性 `LOG(FATAL)` 会终止 PID 1，按 Linux init 退出路径进入 kernel panic。设备随后的 reset 由目标内核参数、平台 watchdog、bootloader 和硬件决定，源码不能给出必然的自动重启保证。

### 2.2 metadata 是特别危险的例外

- **CONFIRMED（输入）**：stock `/fstab.qcom` 第 82 行为 `/dev/block/by-name/metadata /metadata ext4`，带 `wait,check,formattable,first_stage_mount`；未标 `ro`。
- **CONFIRMED（AOSP Android 16 参考实现）**：first-stage 先尝试 mount `/metadata`，失败可以忽略以继续创建 logical partitions；主循环遇到 formattable entry 也将 mount failure 记为忽略。见 [first_stage_mount.cpp metadata 与 formattable 路径](https://android.googlesource.com/platform/system/core/%2B/android16-release/init/first_stage_mount.cpp#436) 及 [MountPartitions](https://android.googlesource.com/platform/system/core/%2B/android16-release/init/first_stage_mount.cpp#590)。
- **CONFIRMED（AOSP Android 16 参考实现）**：`fs_mgr_do_mount_one()` 调用 `prepare_fs_for_mount()`；当 fstab 有 `check` 时会执行 `check_fs()`。ext4 check 路径先试 mount/unmount，之后调用 `e2fsck -y`，所以可能重放 journal 或修复写入，不能把该路径视为只读。见 [fs_mgr.cpp prepare_fs_for_mount](https://android.googlesource.com/platform/system/core/%2B/main/fs_mgr/fs_mgr.cpp#727)、[check_fs e2fsck 调用](https://android.googlesource.com/platform/system/core/%2B/main/fs_mgr/fs_mgr.cpp#191) 与 [fs_mgr_do_mount_one](https://android.googlesource.com/platform/system/core/%2B/main/fs_mgr/fs_mgr.cpp#1779)。
- **CONFIRMED（AOSP fs_mgr 参考实现）**：second-stage `fs_mgr_mount_all()` 明确把“first-stage 且 formattable、但当前未挂载”的条目作为例外继续处理；失败后可走 formattable format 路径。见 [AOSP fs_mgr.cpp](https://android.googlesource.com/platform/system/core/%2B/main/fs_mgr/fs_mgr.cpp#1471) 和其对 formattable 的注释/后续处理。
- **HYPOTHESIS（目标实际风险）**：stock init/rc 对 metadata 的实际第二阶段处理与该 AOSP 参考路径一致时，metadata 首阶段挂载失败不一定停在 init panic，反而可能继续 switch_root，再由 second stage 检查/格式化。`check`、ext4 mount 和后续 Android 服务也可能带来写入。目标 `/init` 为厂商二进制，具体行为需用其运行日志证实。
- **E4 门槛**：在只读确认 metadata ext4 内容和 super LP metadata、保存 metadata 原始备份/哈希、确认 AVB 描述符前，不启动 E4。即使这些检查通过，metadata 的 `check` 仍会触发 fsck 路径；应先有可恢复的 metadata 原件并把 E4 记作“可能写 metadata”。若要求整个试验严格不写 metadata，现有 stock fstab 与目标相冲突；必须增加第二变量或放弃该要求。

### 2.3 AVB 区分

- **CONFIRMED（AOSP）**：libfs_avb 会按设备 unlocked 状态决定是否允许 verification error；锁定设备不允许时，加载/密钥/verity 设置失败会返回失败，向 first-stage mount 传播。解锁模式允许部分 verification error 继续，并不代表 I/O、无效 vbmeta、必需 key/设备缺失都被豁免。见 [fs_avb.cpp](https://android.googlesource.com/platform/system/core/%2B/main/fs_mgr/libfs_avb/fs_avb.cpp#284)、[LoadAndVerifyVbmeta](https://android.googlesource.com/platform/system/core/%2B/main/fs_mgr/libfs_avb/fs_avb.cpp#370) 与 [AVB verification result](https://android.googlesource.com/platform/external/avb/%2B/refs/heads/main/libavb/avb_slot_verify.c#1745)。
- **CONFIRMED（已有实机证据）**：当前 5.15 clockfix boot cmdline 是 unlocked/orange；旧 stock 4.19 一次日志里 bootloader 报 hash mismatch 后 first-stage 仍成功。这个只证实那次设备状态和路径。
- **UNKNOWN**：E4 启动时 bootloader 实际的 unlocked/locked 状态、目标 stock init 的 AVB permissive 判定、vbmeta 内容与 descriptors、哪些 fstab 行会建立 dm-verity。E4 的 AVB 失败不能仅靠前一轮 `HASH_MISMATCH` 文本归因。

## 3. pstore/ramoops、FFS、reserve5 与主机取日志

### 3.1 ramoops 兼容条件与现有证据

- **CONFIRMED（配置）**：5.15 合并 `.config` 与冻结 stock 4.19 config 都含 `CONFIG_PSTORE=y`、`CONFIG_PSTORE_RAM=y`、`CONFIG_PSTORE_CONSOLE=y`、`CONFIG_PSTORE_PMSG=y`，双方使用 deflate；两边 `CONFIG_PANIC_TIMEOUT=-1`。5.15 还开 `CONFIG_PANIC_ON_OOPS=y`，stock 4.19 未开。
- **CONFIRMED（DT）**：boot DTB 的 ramoops 区域为 `0xB0000000`、大小 `0x400000`；record/console/ftrace 各 `0x40000`，pmsg `0x200000`，ecc 0。clockfix 只改 UFS clocks，未报告 ramoops 节点变更。见 `boot-unpack/boot-dtb.dts:24212-24220` 和 `phase2-ufs-clockfix-20261130/UFS-ENUM-PASS.md`。
- **CONFIRMED（5.15 实机注册）**：clockfix 运行的 `proc-boot_dmesg-post.raw` 有 `console [pstore-1] enabled`、`pstore: Registered ramoops as persistent store backend`、`pstore: Using compression: deflate`。这证明该次成功 5.15 启动注册了 ramoops，不证明失败启动能读回。
- **HYPOTHESIS**：若重启没有清除 reserved DRAM，stock 4.19 同样启用 ramoops 并读同一 region/geometry，5.15 kernel 的 dmesg console/panic record 可能被 4.19 pstore 后端识别。deflate 同配置提升可读性，但跨内核、记录头/子区及压缩格式兼容并非现有实机证据已验证。
- **UNKNOWN（决定性限制）**：5.15 panic/挂死后的 PS_HOLD/平台 reset 是否保留 `0xB0000000..0xB03fffff`，ABL 是否 scrub，stock Recovery/Android 是否在 host 导出前清理或覆盖 pstore。先前已有硬复位后 Recovery `/sys/fs/pstore` 为空，以及空目录不证明 PSTORE 未启用的证据；成功的 kexec 同 RAM handoff 不能证明 hardware reset retention。见 `parallel-audit-tlmm-evidence-20261128.md:76-82`、`parallel-audit-oplusreserve-515-20261128.md:53`。
- **结论**：pstore 是最合适的无 E4 ramdisk 改动候选通道，但目前只能列为“条件可用”。不能把“stock 4.19 可读”写成已确认保证。

### 3.2 FFS reader 与 reserve5 reader 是否依赖自定义 init

- **CONFIRMED**：`exp-boot1/run-safe-ffs-test.sh` 等待 `22d9:2767` 后执行 PyUSB 单次读取，验证固定 4,194,320 B 流；候选自制 init 负责设置/运行 kexec 与 FunctionFS 导出阶段。已有经验表明 reader sequential one-shot，第二次读取为空。见 `exp-boot1/run-safe-ffs-test.sh`、`exp-boot1/validate_ffs_capture.py` 和 `exp-boot1` 候选 `init_kexecfull.c`。
- **CONFIRMED**：stock `/init` 是 first-stage mount/switch_root，不含 `init_kexecfull`、`init_ffsexfil` 或当前的 FFS gadget 取证链。故 E4 stock init 路径不会自动创建 reader USB endpoint；旧 FFS host script 不能作为 E4 失败捕获器。
- **CONFIRMED / UNKNOWN**：reserve5 parser `reserve5-tools/reserve5_analyze.py` 是 host-side 离线解析器，可分析已取得的 raw partition image；它不会在目标上采集数据。stock 4.19 有 reserve5 writer 先例，现有 5.15实验 initramfs/模块集没有可靠证据表明在 E4 first-stage 写 reserve5；不能把 reserve5 ring 当作 5.15 panic 日志源。raw reserve5 拉取需要设备在可访问的 Android/Recovery 中且有权限，且需绑定同 boot `/proc/boot_dmesg` sidecar，不能将旧 slot/tail 归给 E4。
- **CONFIRMED（现有 clockfix run）**：该轮最终回到 stock `4.19.325-perf+ #155` 且 `sys.boot_completed=1`；运行期间 FFS capture 由候选流程完成。它证明旧实验 harness 可恢复成功试验，不证明 stock-init E4 failure 能通过 FFS 回传。

### 3.3 E4 主机取日志方案

**首选、但非保证：stock-init 单变量方案**

1. 先完成只读 E2/E3：super LP metadata、metadata ext4、vbmeta 内容；保存 metadata 全量只读快照/哈希和现有 boot/DTB/module manifest。确认 metadata 没有触发 formattable 路径的风险。
2. 只用 `fastboot boot <E4.img>` 临时启动，禁止 `fastboot flash`。主机端同步记录 serial、fastboot stdout、USB VID/PID 变化、ADB 状态和单调时间；主机留存完整原始日志，不以 parser 摘要替代。
3. 成功到达 ADB 时，先保存 `/proc/boot_dmesg`、`/sys/fs/pstore` 清单/原文、`/proc/cmdline`、`uname -a`、first-stage marker 与 `sys.boot_completed`。`boot_completed=1` 只能说明 Android userspace 完成，不单独证明哪个挂载/AVB 条件成立；同时核查 mountinfo、dm table 和 AVB 属性。
4. 若 E4 panic 后平台自行回到 stock/Recovery，尽早从 4.19 root ADB/Recovery 读取 `/sys/fs/pstore/*`；同一轮保存 bootloader reboot reason、`/proc/boot_dmesg` 与 reserve5 pre/post image/sidecar（如该通道可读）。先拷原件到主机再分析，不要先重启或让后续 boot 覆盖记录。
5. 若没有 ADB/FFS，主机仅能记录 USB 消失、fastboot/Recovery 是否重新枚举和等待时长；这些不能区分 panic、硬挂死或早期 USB 未启动。确认 pstore retention 之前，不应据“空 pstore”判定无 panic。

**需要单独验证的前置项**：用无副作用的 marker/readback 方案验证 warm reset 的 ramoops 保留、stock 4.19 读回、ABL 未 scrub；这属于另一个设备验证步骤，不应混入 E4 结论。既有材料已经说明硬 reset/PS_HOLD 后曾出现空 pstore，故不要默认此项成立。

## 4. E4 运行停止判据与回退

### 4.1 立即停止/记录的日志分类

| 类别 | 可判据 | 解释与动作 |
|---|---|---|
| 模块加载未发生 | `Unable to open /lib/modules, skipping module loading.` | 表示模块扫描目录不存在/不可打开；在该 E4 设计里属配置失败。保存从 kernel start 至此原始日志并停止，不继续把“UFS 失败”归因到 clockfix。 |
| 模块链失败 | `Failed to insmod`、模块格式/符号错误，或预期 UFS host 没有 bind/没有 `scsi host0` 与 block uevent | rc=0 不是 probe/bind 成功。此时不是 metadata/AVB 证据；停止并回到 stock。 |
| fstab 解析路径 | `ReadFstabFromDt(): failed to read fstab from dt` 后紧跟文件 fstab fallback；`Warning: unknown flag: fscompress` | DT fstab 失败可为设计中的 fallback；`fscompress` warning 本身不是失败，且在 stock 日志中证明 `/fstab.qcom` 被解析。若无文件 fstab 条目/first-stage mount entry，或出现 fstab parse error，停止。 |
| super/LP 失败 | `Could not locate logical partition tables`、`Could not read logical partition metadata`、CreateLogicalPartitions/DM mapping failed | super LP 内容/格式/路径问题；保存日志，禁止再次启动同一 image 直到离线复核。 |
| metadata 风险 | fsck/check 日志、`/metadata` mount failed、`formattable` ignore、second-stage format/`mke2fs`/wipe 迹象 | `check` 本身可能修复写入；不把首阶段继续运行视为成功。停止 E4，核对 metadata pre/post 哈希；若前后不同或无法取得后像，标记潜在写入并保持 STOP。 |
| AVB/verity 硬失败 | 锁定模式下 `Unknown public key is not allowed`、`Failed to load vbmeta`、`Failed to setup verity`、必需 hashtree/descriptor error | 与 bootloader 独立的 hash mismatch 区分；保留 cmdline 和完整 log，不重复 boot。 |
| required mount/switch_root 失败 | `Failed to mount /system`、`Failed to mount required partitions early ...`、PID1 exit/panic/Oops/watchdog reset | 捕获停止。空日志/USB 消失不能当作“模块未加载”或“AVB失败”的证明。 |

### 4.2 回退步骤边界

- E4 仅以 bootloader 的临时 `fastboot boot` 启动候选，不触碰 boot/vendor_boot/vbmeta/super/metadata 分区；禁止 `fastboot flash`、`erase`、`format`、清数据、解锁/锁定。
- 若设备返回 fastboot，使用已校验的 stock `boot.img` 做临时 boot 或让 bootloader 正常启动原 stock slot；这不等于写分区。每次尝试均先核对 serial 与 fastboot mode。
- 若设备挂在 kernel panic/hard hang 且 fastboot/ADB 不响应，只能走设备物理强制重启/bootloader 键序，再临时 boot stock。当前材料没有验证 PEDM00/OP4E5D 的具体按键组合，操作前由设备操作者按已验证手册/流程确认；不要在此状态发 `fastboot flash` 或做擦除恢复。
- 第一次 E4 出现任一必需错误、未知 reset 或 metadata 前后哈希变化即 STOP；保留原始 test.log、USB timeline、fastboot output、pstore/reserve5 原件、pre/post 哈希和 bootloader reason。先离线定位并审阅，不自动重跑、不清 STOP。
- **UNKNOWN**：若 panic_timeout=-1 且 HLOS watchdog 未接管，设备可能一直停在 panic；若 watchdog 接管则 reset 时间/目标模式未被该失败场景验证。目标 clockfix 成功启动 dmesg 出现 Phoenix HLOS watchdog “on”及 240s pet time、MSM watchdog 初始化，但不能据此推断 panic 下必然重启。

## 5. 若要求必定保留 first-stage 失败证据

纯 stock-init E4 无自定义 FFS/kexec 捕获器，也无证据证明跨硬复位 pstore 保留；无法承诺每种失败都可恢复日志。若此要求不可放宽，需另开 **E4b（第二变量）**，不得混称为单变量：

1. 从 stock `/init` 派生小补丁，在模块扫描、fstab 选择、metadata mount、super LP parse/map、AVB setup、system mount、switch_root 前后用 `/dev/kmsg` 写唯一阶段标记；捕获完整 errno/失败阶段。
2. 在 first-stage 返回失败的显式出口，不走默认 PID1 `LOG(FATAL)`；先写 `E4_FAIL:<stage>:<errno>`，再通过 reboot syscall 请求进入 bootloader（不写分区）。正常成功仍走原有 switch_root。
3. 对“代码卡住、不返回”另需有界外部 watchdog/可控 panic timeout；这是额外内核/启动参数变量，可能形成重启循环，须单独设计并验证，不可假装 init wrapper 能捕获所有 hang。
4. 不加格式化/修复逻辑，不改 fstab、AVB policy 或分区；该 wrapper 也不自动解决 metadata `formattable` 的 second-stage 写风险，除非它明确在 first-stage 成功后停住且不 exec second-stage——这又改变了 E4 终点，必须单独命名和验收。
5. 先用静态 binary diff 与离线测试确认唯一变化，再另做设备测试。此报告不实现该变体。

## 6. 证据与来源索引

### 本地输入

- `track-a-firststage-20261130/report.md`、`evidence/first-stage-stock-log.txt`、`evidence/init.strings.txt`、`evidence/fstab.qcom`、`evidence/config-lines.txt`
- `phase2-ufs-clockfix-20261130/UFS-ENUM-PASS.md`、`candidate/dtb-diff.json`
- `android-firststage-audit-20261130/SUMMARY.md`
- `review-ufs-avb-20261130/report.md`、`E1-PARTNAME-RESULT.md`
- `exp-boot1/device-logs/usbfix-msm-dwc3-ufs-clockfix-20261130/proc-boot_dmesg-post.raw`、`test.log`、`final-state.txt`、`oplusreserve5-post.raw`
- `exp-boot1/run-safe-ffs-test.sh`、`validate_ffs_capture.py`、`reserve5-tools/reserve5_analyze.py`
- `parallel-audit-tlmm-evidence-20261128.md`、`parallel-audit-oplusreserve-515-20261128.md`

### 主要 AOSP 源码

- [first_stage_init.cpp Android 16 release](https://android.googlesource.com/platform/system/core/%2B/android16-release/init/first_stage_init.cpp)
- [first_stage_mount.cpp Android 16 release](https://android.googlesource.com/platform/system/core/%2B/android16-release/init/first_stage_mount.cpp)
- [fs_mgr.cpp main](https://android.googlesource.com/platform/system/core/%2B/main/fs_mgr/fs_mgr.cpp)
- [fs_avb.cpp main](https://android.googlesource.com/platform/system/core/%2B/main/fs_mgr/libfs_avb/fs_avb.cpp)
- [avb_slot_verify.c main](https://android.googlesource.com/platform/external/avb/%2B/refs/heads/main/libavb/avb_slot_verify.c)

## 最后 200 字中文总结

**CONFIRMED**：clockfix 仅证明 UFS 枚举，stock 4.19 与 5.15 均启用 ramoops，5.15 成功启动曾注册它；FFS reader 依赖自定义 init。**HYPOTHESIS**：必需 super/AVB/system 失败会经 PID1 FATAL 导致 panic，而非 init 重试；随后是否 watchdog reset 未证实。**UNKNOWN**：跨硬复位 pstore 保留。metadata 的 `check` 会触发可能写入的 fsck，`formattable` 失败后 second stage 也可能格式化。E4 前先完成只读 E2/E3 和 metadata 备份；失败只用临时 fastboot boot 回 stock，不刷写、不重跑。要可靠分类失败，需另立带 marker 的第二变量。

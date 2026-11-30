# UFS metadata / super / AVB first-stage readiness — 静态评审

日期：2026-11-30
性质：只读静态分析；不做设备操作、不构建、不刷写、不提交、不修改既有文件。
本目录（`review-ufs-avb-20261130/`）为唯一输出。
标注：**CONFIRMED** = 输入/构建树/实机日志直接可见；**HYPOTHESIS** = 依赖未冻结二进制或未复现行为；**UNKNOWN** = 缺证据。
路径均相对 `fx3_device_analysis/`（下文简写 `FX3/`）。

---

## 0. 结论摘要

1. **CONFIRMED**：UFS 块枚举已完成，`scsi host0` 注册，sda 126 GB 含 sda1..sda11，
   另有 sdb/sdc/sdd/sde/sdf 五个 LUN。证据：`phase2-ufs-clockfix-20261130/UFS-ENUM-PASS.md:44-56`，
   `exp-boot1/device-logs/usbfix-msm-dwc3-ufs-clockfix-20261130/ufs-probe.txt:23,28,34,40,47,53,60,63`。
2. **CONFIRMED（重要校正）**：本机 boot 镜像是 **header v2**，ramdisk 与 DTB 都在 boot.img 内，
   **没有可用的 vendor_boot**。证据：`boot-unpack/unpack.log:2,4,12,19`；
   bootloader 日志 `Invalid vendor_boot partition. Skipping`
   （`.../proc-boot_dmesg-post.raw:491`）。因此“vendor_boot/ramdisk 未冻结”应改为：
   **first-stage ramdisk 已从 boot 分区解出并本地可用**（`boot-unpack/ramdisk`，
   sha256 `9a1c9875e9d90678be053c5638713fbbd702324dec002694a87fc74de345631a`）。
3. **CONFIRMED**：stock first-stage ramdisk 内含 Android init（2,263,824 B）、`/fstab.qcom`、
   `/oplus.fstab` 与 `/avb/{q,r,s}-gsi.avbpubkey`。init 二进制内含
   `first_stage_mount`、`avb_slot_verify`、`super_partition`、`loop@` 等符号。
4. **CONFIRMED（缺口）**：当前候选镜像的 ramdisk 只有自制 `init`（175,856 B）+ 模块 +
   `dev/{console,kmsg,null}`，**没有 fstab、没有 /avb 公钥、没有 fs_mgr/libavb**。
   该镜像结构上不可能完成 metadata/super/AVB 挂载。证据：
   `phase2-ufs-firststage-20261130/candidate/initramfs-kcap.cpio.gz`（62 条目清单见 §4）。
5. **UNKNOWN**：sda1..11 与 `super` / `metadata` / `vbmeta*` 的对应关系。当前只有容量，
   **没有任何 GPT 分区名、PARTNAME、by-name 或内容 magic 证据**。
6. **UNKNOWN**：super LP metadata 几何、vbmeta/vbmeta_system/vbmeta_vendor 描述符。
   冻结输入只有 `images/boot.img`、`images/dtbo.img`，无任何 vbmeta/super 镜像。
7. **CONFLICT（必须处理）**：AVB 状态证据自相矛盾。冻结 getprop 为 `locked` / `green` /
   `veritymode=enforcing`（`android-firststage-inputs-20261130/meta/stock-getprop.txt:1065,1070,1071`），
   而同一设备 2026-11-30 16:16/16:19 两次启动的 bootloader 命令行都是
   `unlocked` / `orange`（`.../proc-boot_dmesg-pre.raw` 与 `-post.raw:924`），
   且 bootloader 自报 `secureboot_state:1 lock_state:0`（`-post.raw:506`，lock_state:0 = 未锁）。
   first-stage 是否强制 AVB、verity 是否生效完全取决于这一项，**不能沿用“locked/green”假设**。
8. 下一轮唯一推荐的第一步：**只读 GPT/LUN 采集**（§5 E1），它同时是 super、metadata、
   vbmeta 三件事的前置门。

---

## 1. 证据基线与哈希

| 证据 | 路径 | 行 | sha256 |
|---|---|---|---|
| 5.15 合并配置 | `oneplus11_a16/kernel_platform/out/kona-thinlto/msm-kernel/.config` | 见下 | `1be9c51b559fc69d0110954ddebfc6e0996b2ea74f973a3754538c4d16212ec1` |
| stock first-stage ramdisk（boot.img 解出） | `boot-unpack/ramdisk` | — | `9a1c9875e9d90678be053c5638713fbbd702324dec002694a87fc74de345631a` |
| ramdisk `/init` | 解包后 | — | `8773fd85c7cabc2172622a4afb8b4a7bc99da604c7338abf75bd33ce54b51285` |
| ramdisk `/fstab.qcom`（first-stage 用） | 解包后 | 38-47,82,119-120 | `00fd600f86112220346fbb3b68002143aba752e24f60c2abf0e987337fb395d6` |
| ramdisk `/oplus.fstab` | 解包后 | 4-5,8-25 | `e971c3c2ca930d39398b3caf3748720451e81af8666458360878a0964d3c9c57` |
| ramdisk `/avb/q-gsi.avbpubkey` | 解包后 | — | `07b37325316fd483765d474aafcaca908b4de4773e16ed87aed415c15f71fb98` |
| ramdisk `/avb/r-gsi.avbpubkey` | 解包后 | — | `4706b8d2ffd46c5759d9431b8bf95f5c0544f4f6c87bbe35ff591325eb1783f5` |
| ramdisk `/avb/s-gsi.avbpubkey` | 解包后 | — | `ec60e13d92331e2c2d5d1372a5d7f2131861dc602815fd87c0637d14790b4538` |
| `/vendor/etc/fstab.qcom`（第二阶段用） | `android-firststage-inputs-20261130/meta/fstab.qcom` | 38-69,82,87,93,107-110,118-119 | `d25799c10c15d46388c5e5b8c5589465616cc833862b7121977d4162d4461aef` |
| stock getprop | `android-firststage-inputs-20261130/meta/stock-getprop.txt` | 1025-1071 | `cdb47baed98af4edbfddc44c89acb80fd17b06ea626a434cb1a56de3c9df9c40` |
| stock boot 镜像 | `images/boot.img` | — | `edc59e6afe62bfc2f98576b59d996b6a57226ae5afb3ca9804ac72911fdecb67` |
| stock dtbo 镜像 | `images/dtbo.img` | — | `6bee2bd77ef98ac154fa26c6415605985270b804f3a8803e5b1a58ed29169f99` |
| boot 内嵌 DTB 反编译 | `boot-unpack/boot-dtb.dts` | 23947-23960 | `9a1c2c448c1f969f2c13f4b5cdcd54f2df77cada243e259e5b2d9ba029b6674c` |
| bootloader/dmesg（clockfix 运行） | `exp-boot1/device-logs/usbfix-msm-dwc3-ufs-clockfix-20261130/proc-boot_dmesg-post.raw` | 491-506,924,1663 | 见运行清单 |
| UFS 枚举观测 | 同上目录 `ufs-probe.txt` | 11,23-63 | — |

---

## 2. 三条必须先纠正的前提

### 2.1 没有 vendor_boot；first-stage ramdisk 在 boot.img 内

- `boot-unpack/unpack.log:12` `boot image header version: 2`；`:4` ramdisk 1,011,436 B；
  `:19` dtb 1,594,993 B。header v2 的语义就是 kernel+ramdisk+dtb 同在一个 boot 分区。
- bootloader 两次启动都打印 `Invalid vendor_boot partition. Skipping`
  （`proc-boot_dmesg-post.raw:491`、`proc-boot_dmesg-pre.raw:491`）。
- 结论 **CONFIRMED**：目标机不存在可用的 vendor_boot 第一阶段 ramdisk；
  `android-firststage-audit-20261130/init-fstab/gap-matrix.md:19`（G3）与
  `SUMMARY.md:64-68` 中“vendor_boot/ramdisk 未冻结”的表述应被本报告取代：
  first-stage ramdisk 已可得，且内容可完整枚举（12 条目）。

### 2.2 存在两套 fstab，AVB 语义不同——旧审计用错了那一套

| 项 | ramdisk `/fstab.qcom`（真正 first-stage） | `/vendor/etc/fstab.qcom`（第二阶段） |
|---|---|---|
| system / system_ext / product | `wait,logical,first_stage_mount`，**无 `avb=`、无 `avb_keys`**（`:38-43`） | `avb=vbmeta_system` + 3 个 GSI key（`:38-43`） |
| vendor | `avb=vbmeta_vendor`（`:44-45`） | `avb=vbmeta_vendor`（`:44-45`） |
| odm | `wait,logical,first_stage_mount`，**无 avb**（`:46-47`） | `avb_keys=/vendor/etc/oplus_avb.pubkey`（`:46-47`） |
| my_* | `first_stage_mount,nofail`，**无 avb**（`:50-69`） | `avb_keys=/vendor/etc/oplus_avb.pubkey`（`:50-69`） |
| metadata | `/dev/block/by-name/metadata`，`first_stage_mount`（`:82`） | 同（`:82`） |

- **CONFIRMED**：first-stage 阶段真正被 init 读取的是 ramdisk 根目录的 `/fstab.qcom`
  （init 内字符串含 `first_stage_mount`；AOSP first-stage 以 `/fstab.<hardware>` 为准，
  `ro.boot.hardware=qcom` 见 `stock-getprop.txt:1040`）。
- 因此旧结论“first-stage 必须校验 vbmeta_system 与 /avb 公钥”**过强**：
  first-stage fstab 只对 `/vendor` 指定 `avb=vbmeta_vendor`；system/system_ext/product
  在 first-stage 不做 AVB 绑定。`/avb/*-gsi.avbpubkey` 只在 GSI 场景使用。
- **HYPOTHESIS（高风险）**：`oplus.fstab:4-25` 对 odm/my_* 指定
  `avb_keys=/vendor/etc/oplus_avb.pubkey`。该路径位于 `/vendor` 内部，而 `/vendor`
  本身是本阶段待挂载的逻辑分区。fs_mgr 读取该 key 时 `/vendor` 是否已可用，决定
  odm/my_* 能否挂载。**这是本报告识别的 first-stage 最可能的单点失败**，
  需要 E3/E4 实测，不能靠静态推断。
- 附带：`/vendor/etc/fstab.qcom` 与 ramdisk fstab 是不同文件（sha256 不同），
  说明 OPPO 对 first-stage 与第二阶段做了差异化裁剪，不能用后者代替前者审计。

### 2.3 AVB 状态证据冲突（locked/green vs unlocked/orange）

| 来源 | device_state | verifiedbootstate | veritymode |
|---|---|---|---|
| getprop（冻结 14:38） | locked（`:1065`） | green（`:1070`） | enforcing（`:1071`） |
| live cmdline（16:16 / 16:19 两次） | unlocked | orange | —（`proc-boot_dmesg-post.raw:924`） |
| bootloader RPMB | `lock_state:0`（`:506`，0=unlocked） | `secureboot_state:1` | — |
| bootloader AVB | `avb_slot_verify: HASH_MISMATCH`（`:493-499`） | `vbmeta: HASH_MISMATCH`（`:499`） | — |

- **CONFIRMED**：同一台设备上两组证据互斥，且 live 证据（cmdline+RPMB）指向 unlocked/orange。
- 影响：若真为 unlocked，`avb_slot_verify` 通常以“验证失败但允许继续”的 flags 返回，
  first-stage 不会因 vbmeta 缺失而硬失败；若为 locked，任何 vbmeta 缺失/不符都会阻塞。
  **这是 P0 级不确定项**，必须在同一次启动内用 `getprop ro.boot.*` 与 first-stage 日志对齐。
- 不得据此推断“可以永久关闭 verity”。本报告不建议任何关闭动作（见 §6）。

---

## 3. 任务 1：LUN/分区 ↔ super / metadata / vbmeta 的对应证据

### 3.1 为什么不能按大小猜

已观测（`ufs-probe.txt:28-63`）：

| SCSI | 容量 | 分区 | 身份 |
|---|---|---|---|
| sda | 126 GB / 30,816,256×4096 | sda1..sda11 | **UNKNOWN** |
| sdb | 8.00 MiB / 2048 块 | sdb1, sdb2 | **UNKNOWN** |
| sdc | 8.00 MiB / 2048 块 | 无 | **UNKNOWN** |
| sdd | 128 MiB / 32768 块 | 无 | **UNKNOWN** |
| sde | 1.06 GiB / 277504 块 | 无 | **UNKNOWN** |
| sdf | 420 MiB / 107520 块 | 无 | **UNKNOWN** |

反例说明按大小猜必然出错：

- 8 MiB 的 LUN 在 Qualcomm 平台上既可能是 `xbl`/`xbl_config` 类引导分区，也可能是
  `param`/`devinfo`/`frp` 等小分区；两个 8 MiB LUN 中 sdb 还有 2 个子分区，
  说明存在二级分区表，容量完全无法区分用途。
- sda 的 11 个分区里，`super`（动态分区容器，通常数 GB）、`metadata`（通常几十 MB）、
  `vbmeta*`（通常 64 KB~1 MB）在 **GPT 条目名称**已知前无法定位；
  仅凭 `fstab` 里出现名字，不能证明这些名字存在于哪块 LUN。
- `ro.boot.super_partition` **不存在**于 getprop（全文仅 `ro.boot.dynamic_partitions=true`，
  `:1036`；`build.prop:2`）。AOSP 默认 super 名为 `super`，但这是默认值，不是证据。

### 3.2 需要的四层证据链（缺一层就不能下结论）

| 层 | 证据 | 采集方式（只读） | 能证明什么 |
|---|---|---|---|
| L1 GPT | 每 LUN 的 GPT header（LBA1，`EFI PART`）+ 分区条目数组 | `dd if=/dev/sdX bs=512 skip=1 count=1`；条目数组 `skip=2 count=32` | 分区名（UTF-16LE）、起始/结束 LBA、类型 GUID、唯一 GUID |
| L2 内核 uevent | `/sys/class/block/sdXn/uevent` 的 `PARTNAME=`、`DEVTYPE=partition`、`MAJOR:MINOR` | `cat`；`/proc/partitions` | 内核已解析出的分区名（GPT 名的内核视图） |
| L3 by-name 链 | `/dev/block/by-name/<name>` → `/dev/block/platform/soc/1d84000.ufshc/by-name/<name>` | `ls -l /dev/block/by-name` | ueventd/init 是否真的建链（决定 fstab 能否解析） |
| L4 内容签名 | super: LP geometry magic；vbmeta: `AVB0`；AVB footer: 分区尾 `AVBf`；fs magic | 定点 `dd` + `xxd`/`blkid` | 内容与名字是否自洽，防止 GPT 名被改写/错标 |

判定规则（只有同时满足才算 CONFIRMED）：

- **super**：L1 名 = `super` **且** L4 偏移 0 处出现 LP geometry magic
  （`0x616c4467`，小端字节 `67 44 6c 61`），**且** L2 `PARTNAME=super`。
- **metadata**：L1/L2 名 = `metadata` **且** L4 为 ext4 超级块（偏移 1024 处 `53 ef`），
  与 `fstab.qcom:82` 的 `ext4 ... first_stage_mount` 自洽。
- **vbmeta / vbmeta_system / vbmeta_vendor**：L1/L2 名匹配 **且** L4 偏移 0 为 `AVB0`；
  进一步用 `avbtool info_image` 读出 descriptors，确认是否含
  `system`/`system_ext`/`product`（vbmeta_system）、`vendor`（vbmeta_vendor）、
  `odm`/`my_*`（主 vbmeta）的 hashtree/hash 描述符。
- **LUN 归属**：`by-name` 是跨 LUN 聚合目录，名字本身不携带 LUN 号；
  必须用 L3 的 symlink 目标（含 `platform/.../by-name` 或 `sdXn`）把名字绑回 LUN。
  仅看 `ls /dev/block/by-name` 不足以回答“哪个 LUN”。

### 3.3 当前状态

**全部 UNKNOWN。** 现有证据只有容量与分区**数量**（`ufs-probe.txt:63` sda 有 11 个分区，
本身只证明 `CONFIG_EFI_PARTITION=y` 且 GPT 被解析，不证明任何名字）。
下一轮 E1（§5）就是补 L1/L2。

---

## 4. 任务 2：first-stage 真正 mount metadata/super/AVB 的最小条件

先明确“谁来做这件事”。当前候选镜像的 `/init` 是自制 C 程序
（`phase2-ufs-firststage-20261130/candidate/init_kexecfull.c`，3,320 行）：
挂 `proc/sys/configfs/debugfs`（`:495,1757,2987,3037`）、按序 `loadrep` 9 个 UFS 模块
（`:3066-3086`）、起 ADB、最后 `kexec_file_load`（`:3306-3309`）。
它**不调用 fs_mgr、不解析 fstab、不做 AVB、不建 by-name**。
因此“当前镜像能否 mount super”这个问题的答案是：**不能，且不是配置问题，是设计上没做**。

最小条件清单（按依赖顺序）：

| # | 条件 | 为什么必需 | 当前状态 | 证据 |
|---|---|---|---|---|
| C1 | first-stage fstab（`/fstab.qcom` + `/oplus.fstab`） | fs_mgr 的唯一输入；决定挂哪些、用什么 AVB 策略 | **CONFIRMED 有（stock ramdisk）／CONFIRMED 缺（候选 cpio）** | ramdisk `fstab.qcom:38-82,119-120`；候选 cpio 无 fstab |
| C2 | Android init（含 fs_mgr + libavb + first_stage_mount） | 实际执行 mount/avb 的二进制 | **CONFIRMED 有（stock `init` 2,263,824 B）／候选只有 175,856 B 自制 init** | `init` strings 含 `first_stage_mount`/`avb_slot_verify`/`super_partition`/`loop@` |
| C3 | dm-linear | logical 分区映射；缺则所有 `logical` 条目失败 | **CONFIRMED OK** | `.config:2205` `BLK_DEV_DM_BUILTIN=y`；`drivers/md/Makefile:6-8` 把 `dm-linear.o` 无条件编入 `dm-mod-y`（本树无 `CONFIG_DM_LINEAR` 符号，属正常） |
| C4 | dm-verity / dm-crypt / loop | hashtree 校验、metadata 加密、loop@ | **CONFIRMED OK** | `.config:2211,2226,2229,2231`；`CONFIG_BLK_DEV_LOOP=y` |
| C5 | GPT 解析 | 分区可见 | **CONFIRMED OK（运行时）** | `CONFIG_EFI_PARTITION=y`；sda1..11 实际出现（`ufs-probe.txt:63`） |
| C6 | super LP metadata | 动态分区容器；metadata 槽决定 logical 分区表 | **UNKNOWN** | 无 super 镜像、无 `ro.boot.super_partition`、无 LP magic 采样 |
| C7 | vbmeta / vbmeta_system / vbmeta_vendor | AVB 描述符与公钥链 | **UNKNOWN** | `images/` 只有 boot/dtbo；bootloader 报 `HASH_MISMATCH`（`dmesg:493-499`） |
| C8 | `/avb/*.avbpubkey` | GSI key（first-stage fstab 实际未引用，仅 GSI 场景） | **CONFIRMED 有（stock ramdisk，3 个 1032 B）** | sha256 见 §1 |
| C9 | ueventd（init 内建）+ device node 创建 | `CONFIG_DEVTMPFS` **未开**，`/dev/block/*` 完全依赖 ueventd/init 建节点与冷启动 | **UNKNOWN（规则未冻结；stock 4.19 实测可用）** | `.config:1833` `# CONFIG_DEVTMPFS is not set`；ramdisk 内无 `ueventd.rc`（12 条目） |
| C10 | by-name / `ro.boot.boot_devices` | fstab 用 `/dev/block/by-name/metadata` 与 `/dev/block/bootdevice/by-name/*` | **CONFIRMED 有属性／UNKNOWN 建链** | `stock-getprop.txt:1028`；`init.target.rc:60-61` 第二阶段才建 bootdevice |
| C11 | 时序：UFS 扫描必须早于 first-stage `wait` | 否则 by-name 不存在，`wait` 超时 | **HYPOTHESIS（有反证风险）** | 自制 init `wait_limit_s=3` 时 `block_count=0`（`ufs-probe.txt:11`），而 sda 在 4.19 上 0.706 s 出现（`dmesg:1946`） |
| C12 | 模块签名允许加载 | 自建模块无 OPPO 签名 | **CONFIRMED OK** | `.config:842-845` `MODULE_SIG=y` 但 `MODULE_SIG_FORCE` 未设；stock 是 `SIG_FORCE=y`（`stock-config:737-739`） |

补充说明（不建议改）：

- `DM_VERITY_VERIFY_ROOTHASH_SIG` 未开（`.config:2230`）**不是**缺口：AVB 由 libavb 在
  userspace 完成，dm-verity 只校验 hashtree。
- `CONFIG_PARTITION_ADVANCED` 未开（`.config`）不影响 GPT：`EFI_PARTITION=y` 已足够，
  且 sda1..11 的运行时证据已证明。
- `boot-dtb.dts:23947-23960` 的 `android,vbmeta` parts 列表是 4.19 时代的
  `vbmeta,boot,system,vendor,dtbo,recovery`，**不含** `vbmeta_system/vbmeta_vendor`。
  该节点是旧 AOSP `android,firmware` 描述，Android 17 的 fs_mgr 以 fstab 为准；
  不要据此认为 `vbmeta_system` 不存在，也不要用它替代 G5 的实测。

**最小结论**：C1/C2/C3/C4/C5/C8/C12 已经具备（其中 C1/C2/C8 只在 stock ramdisk 里，
不在候选镜像里）；真正缺的是 **C6/C7（未知）** 和 **C9/C10/C11（未验证）**。

---

## 5. 任务 3：下一轮最小单变量实验（全部只读）

原则：一次只改一个变量；不格式化、不写分区、不 `fastboot flash` 任何分区、
不改 stock DTBO；每步先记录 SHA256 与序列号。

### E1（首选）只读 GPT / LUN 采集 —— 补 L1/L2

- 基线镜像：已枚举的 `candidate/phase2-ufs-clockfix.img`
  （sha256 `c501ac046fc191f35dcc15865d1530641ce478cf20bbbf62e3c14e34a9c9cd25`）。
- 变量：**零**（只加只读采集动作，不改镜像、不改 init 逻辑以外的东西；
  采集脚本可作为独立只读 module/命令注入，或直接用 ADB）。
- 采集：
  ```
  cat /proc/partitions
  for d in sda sdb sdc sdd sde sdf; do
      dd if=/dev/$d bs=512 skip=1 count=1 2>/dev/null | xxd | head -4   # GPT header
      dd if=/dev/$d bs=512 skip=2 count=32 2>/dev/null | strings -el    # 分区名
  done
  for n in /sys/class/block/sd*; do echo "== $n"; cat $n/uevent; done
  ls -l /dev/block/by-name 2>/dev/null
  ```
  （若 `xxd` 不存在，用 `od -A x -t x1z`；若 busybox 无 `strings -el`，
  把条目数组原样 hex 回传，在主机侧按 UTF-16LE 解码。**不要**为此安装工具到设备。）
- 成功判据：每个 LUN 的 GPT header 以 `45 46 49 20 50 41 52 54`（`EFI PART`）开头，
  且能解出分区名集合；sda 的 11 个名字与 sda1..11 一一对应。
- 失败判据：header 非 `EFI PART`（该 LUN 无 GPT，属正常，需记录为“无表”而非失败）；
  或读取返回 `EIO`/短读（记录，不重试写）。
- 产出：`review-ufs-avb-20261130/evidence/e1-gpt-<serial>-<date>/`（新建，只写本目录）。
- 这一步同时回答“super/metadata/vbmeta 在哪”：若 `super`/`metadata`/`vbmeta*`
  名字不出现，则结论是 **first-stage 的 fstab 与真实分区表不匹配**（P0），
  而不是“AVB 配置问题”。

### E2 只读 super LP metadata

- 前置：E1 已确认 `super` 分区所在 LUN 与设备节点。
- 变量：零。只读两个 4 KiB 块：
  ```
  dd if=/dev/block/by-name/super bs=4096 count=1 | xxd | head
  dd if=/dev/block/by-name/super bs=4096 skip=1 count=1 | xxd | head
  ```
- 成功判据：偏移 0 出现 LP geometry magic `0x616c4467`（字节 `67 44 6c 61`），
  第二块为 LP metadata header（含 metadata 槽数、max-slot、block device size）。
- 失败判据：magic 不符 → 该名不是 super，或 super 未格式化；**不要**尝试写入/格式化。
- 主机侧用冻结的 `lpdump`/`liblp` 离线解析副本，不在设备上解析。

### E3 只读 AVB verify

- 前置：E1 已定位 `vbmeta`/`vbmeta_system`/`vbmeta_vendor` 节点。
- 变量：零。只读各分区前若干 KiB（vbmeta 很小，读 1 MiB 足够）：
  ```
  dd if=/dev/block/by-name/vbmeta bs=4096 count=256 of=/tmp/vbmeta.img
  # 同法取 vbmeta_system / vbmeta_vendor（若存在）
  ```
- 主机侧：`avbtool info_image --image vbmeta.img`，比对：
  - 是否含 `system`/`system_ext`/`product` 的 hashtree 描述符（对应 `avb=vbmeta_system`）；
  - 是否含 `vendor`（对应 `avb=vbmeta_vendor`）；
  - 主 vbmeta 是否含 `odm`/`my_*`（对应 `oplus.fstab` 的默认回落）。
- 成功判据：描述符集合与 fstab 条目一一覆盖；否则记录“缺描述符”。
- **不做**：不 `avbtool make_vbmeta_image`、不 `--set_hashtree_disabled_flag`、不刷写。

### E4（最后做）ueventd/fstab 最小化打包验证

- 变量：**唯一**——把 stock ramdisk 的 `/init`、`/fstab.qcom`、`/oplus.fstab`、
  `/avb/*` 与现有 UFS 模块一起放进 clockfix 镜像的 ramdisk；kernel/DTB/cmdline/
  模块集合全部保持不变。
- 目的：在不写任何分区的前提下，观察 first-stage init 是否：
  1) 建出 `/dev/block/by-name/metadata`；
  2) 打出 `first_stage_mount` 相关日志；
  3) 在 unlocked 状态下对缺失/不符 vbmeta 的实际处置。
- 关键观察点：`ueventd` 冷启动耗时、`wait for /dev/block/by-name/*` 是否超时、
  `avb_slot_verify` 返回码、`fs_mgr` 的 `avb_keys` 打开错误（尤其 E2.2 的
  `/vendor/etc/oplus_avb.pubkey`）。
- 失败即停：任何 panic/oops、SMMU fault、bootloop、ADB 丢失 → 回退（§6），不自动重试。
- 注意：这是**打包**改动，不是分区写入；但仍需按实验规范冻结 SHA256 并记录回退镜像。

**顺序理由**：E1 是 E2/E3 的前置；E4 只有在 E1 证明 fstab 名字与分区表自洽后才有意义，
否则会把“分区名不存在”误判成“init/ueventd 有问题”（单变量原则）。

---

## 6. 任务 4：风险与回退

### 6.1 硬约束（本报告不建议、也不包含）

- 不格式化、不 `mkfs`、不 `resize`、不写 GPT、不 `fastboot flash`/`erase` 任何分区。
- **不建议关闭 dm-verity、不建议 `setenforce 0`、不建议改 `androidboot.veritymode`**。
  理由：关闭 verity 会把“可验证的失败”变成“静默的数据损坏/不可复现”；
  SELinux 关闭会让后续 first-stage 策略问题被掩盖（`selinux` 线已单独审计）。
- 不建议改 stock DTBO（UFS 已由 stock DTBO 在运行时置 `ok`：
  `init-fstab/G1-LIVE-DT-CORRECTION.md:19-29`）。

### 6.2 风险表

| # | 风险 | 触发条件 | 影响 | 缓解/回退 |
|---|---|---|---|---|
| R1 | E1 读到的是 Android 正在使用的分区 | 在 stock 启动态做读取 | 读到缓存中的不一致视图 | 仅在自定义镜像（Android 未运行）内做 E1；或纯 `dd count=` 只读 |
| R2 | `super`/`metadata` 名字不存在 | fstab 与真实 GPT 不匹配 | first-stage 必然失败 | 以 E1 结果为准，修 fstab/分区名，而不是改 AVB |
| R3 | `/vendor/etc/oplus_avb.pubkey` 在 `/vendor` 挂载前不可读 | `oplus.fstab:4-25` 的 odm/my_* | odm/my_* 挂载失败（nofail 项可能只降级） | 先用 E3 确认描述符；必要时把它改为 `nofail` 之外的最小修法需另行评审，不现场改 |
| R4 | unlocked/orange 下 AVB 被“允许失败”，换锁机后行为反转 | 设备被重新上锁 | 现在能挂、以后挂不上 | 每次启动记录 `ro.boot.vbmeta.device_state`；不把 unlocked 当长期前提 |
| R5 | ueventd 冷启动与 UFS async scan 竞争 | UFS 枚举慢于 init `wait` | by-name 超时、挂载失败 | 记录 `scsi host0`→`sda` 时间；必要时仅调整等待，不改分区 |
| R6 | `CONFIG_DEVTMPFS` 未开 + 候选 init 只建 3 个节点 | 用自制 init 做 first-stage | 任何 `/dev/block/*` 不存在 | 用 stock init（E4）或显式 mknod，不能假设 devtmpfs |
| R7 | 读 vbmeta/super 时设备掉电/异常 | 实验中断 | 只读不损坏，但会留半截采集 | 采集写本目录，失败即丢弃重来，不写设备 |
| R8 | 误把“枚举成功”当“first-stage 可用” | 报告口径 | 决策错误 | 本报告 §0 已明确：枚举 ≠ mount ≠ switch_root |

### 6.3 回退链（只换镜像，不碰分区）

- 当前候选：`phase2-ufs-clockfix` `c501ac04…`（UFS 枚举成功，无 mount 验证）。
- 上一稳定：R3 `phase2-icc-r3` `2c75576b…`
  （`phase2-ufs-clockfix-20261130/UFS-ENUM-PASS.md:71-73`）。
- 最终回退：stock boot 分区镜像 `images/boot.img` `edc59e6a…`（重刷需另行授权）。
- 任一步失败：停止、保留日志、回到上一稳定镜像，不自动重试、不进入写路径。

---

## 7. 边界声明

- 本报告不验证 init 二进制的运行行为、不验证 fs_mgr 的 mount 顺序、不验证 verity
  失败路径；C6/C7/C9/C10/C11 仍是 HYPOTHESIS/UNKNOWN。
- 静态审计 ≠ 启动验证。任何“first-stage ready”结论都需要同设备、同一次启动的
  first-stage 日志 + by-name 清单 + mount 结果。
- 本报告未执行任何设备操作，未修改任何既有文件，未做 git 提交。
- 唯一写入：本目录 `report.md`、`matrix.tsv`。

---

## 8. 200 字总结

UFS 已经能枚举，但这只证明块设备存在，不证明能挂载。最重要的三处校正：本机 boot
头是 v2，没有 vendor_boot，first-stage ramdisk 就在 boot.img 里并已本地解出；
first-stage 用的是 ramdisk 根目录的 fstab，它对 system/system_ext/product 不做 AVB
绑定，只有 vendor 绑 vbmeta_vendor，旧审计用 /vendor 版 fstab 得出的结论偏严；
AVB 状态证据冲突，getprop 说 locked/green，实机 cmdline 与 RPMB 说 unlocked/orange。
最小条件里，dm-linear、dm-verity、loop、GPT、模块签名已满足；fstab、Android
init、/avb 公钥只存在于 stock ramdisk，当前候选 cpio 完全没有。真正未知的是
super/metadata/vbmeta 到底在哪个 LUN——只有容量不足以判定。下一步应先做只读 GPT
采集，再读 super LP metadata 与 vbmeta 描述符，最后才做 ramdisk 打包验证；
全程不格式化、不关 verity/SELinux。

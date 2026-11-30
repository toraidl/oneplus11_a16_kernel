# init / fstab / first-stage 静态审计报告（init-fstab 线）

目标：Find X3 / PEDM00（OP4E5D），Android 17 stock userspace + 5.15.197 kona
内核尝试。产出为 **gap matrix**，不是 boot candidate。本报告只做静态审计，
不含任何设备操作、刷写或提交。

## 1. 输入与校验

| 项 | 值 |
|---|---|
| 冻结树 | `fx3_device_analysis/android-firststage-inputs-20261130/` |
| 哈希校验 | `sha256sum -c input-sha256.txt`：98/98 OK |
| 设备 | PEDM00 / OP4E5D，serial `7f95dee9`，A17 `C.3601857-f47121-f4775e` |
| stock 内核 | `4.19.325-perf+ #155`，SELinux Enforcing / verifiedbootstate green |
| 5.15 合并配置 | `oneplus11_a16/kernel_platform/out/kona-thinlto/msm-kernel/.config`，sha256 `1be9c51b559fc69d0110954ddebfc6e0996b2ea74f973a3754538c4d16212ec1` |
| 冻结 5.15 配置 | `configs/dist-kernel.config`，sha256 `1be3fe4f5035ed8e2aed3d26a5724c1d2312b9dc9472f71944513d8ab20d2177`（GKI-only，见 G2） |
| stock 4.19 配置 | `configs/stock-config.gz`（解压后 Linux/arm64 4.19.325） |

关键输入哈希（`input-sha256.txt`）：

```
d25799c1…61aef  meta/fstab.qcom
fd816c78…ddedf1 meta/init.qcom.rc
a2fb0a6e…e9d11c meta/init.qti.ufs.rc
4a924da4…df0ba3 meta/init.target.rc
f1849e03…fb8a354 meta/build.prop
59a78d36…330037 meta/vendor-file-list.txt
cdb47bae…f9c40   meta/stock-getprop.txt
```

## 2. first-stage 关键路径（switch_root 之前）

依据 stock `fstab.qcom` 的 `first_stage_mount` 标志，AOSP first-stage init 在
`switch_root` 之前必须完成：

1. **内核模块**：加载 UFS 及 PHY（5.15 中 `CONFIG_SCSI_UFS_QCOM=m`、
   `CONFIG_PHY_QCOM_UFS=m`），否则不存在
   `/dev/block/platform/soc/1d84000.ufshc`。
2. **块设备**：UFS 枚举后由 ueventd/fs_mgr 解析
   `/dev/block/by-name/metadata`（`fstab.qcom:82`）与 super。
3. **逻辑分区**：system / system_ext / product / vendor / odm / my_*
   （`fstab.qcom:38-69`），全部 `logical,first_stage_mount`，走 dm-linear。
4. **AVB/dm-verity**：system/system_ext/product 用 `avb=vbmeta_system`
   （`:38-43`），vendor 用 `avb=vbmeta_vendor`（`:44-45`），odm/my_*
   用 `avb_keys=/vendor/etc/oplus_avb.pubkey`（`:46-69`）。
5. **metadata**：ext4，`wait,check,formattable,first_stage_mount`（`:82`）。
6. **oplusreserve2**：ext4，`nofail`（`:118-119`），缺失不阻塞。
7. **属性**：`ro.boot.hardware=qcom`、`ro.boot.boot_devices=soc/1d84000.ufshc`、
   `ro.boot.dynamic_partitions=true`、`ro.boot.veritymode=enforcing`、
   `ro.boot.vbmeta.device_state=locked`、`ro.boot.enable_dm_verity=1`、
   `ro.boot.slot_suffix` 为空（A-only）。
8. **服务**：first-stage 内不启动任何 rc 服务；`logd`/`vold`/
   `hwservicemanager` 的 `start` 都在 `init.target.rc:64,72,78`，
   属于 switch_root 之后的第二阶段。

switch_root 之后（第二阶段，stock vendor rc）才开始
`mount_all /vendor/etc/fstab.qcom --early`（`init.target.rc:94`），挂载
`/dev/block/bootdevice/by-name/{persist,spunvm,modem,dsp,bluetooth,modemdump}`，
再 `--late` 挂载 `/data`（`:127`）。

## 3. 逐项审计

### 3.1 first-stage mount 与 /dev/block/by-name

- **CONFIRMED**：`fstab.qcom:82` 的 metadata 使用 `/dev/block/by-name/metadata`；
  其余块设备用 `/dev/block/bootdevice/by-name/*`（`:87,93,107-110`）。
- **CONFIRMED**：`/dev/block/bootdevice` 是 `init.target.rc:60-61` 在 `on init`
  时对 `/dev/block/platform/soc/1d84000.ufshc` 建的 symlink，因此第二阶段
  依赖 UFS 平台设备已存在；first-stage 的 `by-name` 只能由 ueventd/fs_mgr 依
  `ro.boot.boot_devices` 解析。
- **UNKNOWN**：ueventd 规则文件（`ueventd.qcom.rc` / `ueventd.rc`）不在冻结树，
  无法确认 `metadata`、`loop*`、`dma_heap` 节点的创建时点与权限。
- 结论：G4。owner = RAMDISK。

### 3.2 verity / AVB flags

- **CONFIRMED**：system→`vbmeta_system`、vendor→`vbmeta_vendor`、odm/my_*→
  `avb_keys=/vendor/etc/oplus_avb.pubkey`（`fstab.qcom:38-69`）。
- **CONFIRMED**：内核侧 `DM_VERITY=y`、`DM_VERITY_FEC=y`、`DM_CRYPT=y`、
  `DM_INIT=y`、`DM_SNAPSHOT=y`、`DM_BOW=y`（合并 config:2211-2236）。
  `DM_VERITY_VERIFY_ROOTHASH_SIG` 未开不构成缺口：AVB 走 libavb + hashtree。
- **HYPOTHESIS**：odm/my_* 无 `avb=` 时回落主 `vbmeta`，描述符是否存在未冻结；
  若缺失且 `veritymode=enforcing`，首批逻辑分区挂载可能失败（G5）。
- **UNKNOWN**：`/avb/q-gsi.avbpubkey` 是否在目标 ramdisk（G6）。
- owner = AVB / RAMDISK。

### 3.3 slot suffix

- **CONFIRMED**：`device-slot.txt` 为空，getprop 无 `ro.boot.slot_suffix`，
  `ro.boot.fstab_suffix=default`（getprop:1039），fstab 无 `_a/_b`。
- 结论：A-only，fstab 与属性一致。注意 5.15 DTB 的 `android,fstab` 仍带
  `slotselect`（`kona.dtsi:450`），空 suffix 下解析为无后缀，不冲突（G13 附注）。

### 3.4 androidboot.*

- **CONFIRMED**：`ro.boot.dynamic_partitions=true`（:1036）、
  `ro.boot.enable_dm_verity=1`（:1037）、`ro.boot.flash.locked=1`（:1038）、
  `ro.boot.hardware=qcom`（:1040）、`ro.boot.boot_devices=soc/1d84000.ufshc`
  （:1028）、`ro.boot.vbmeta.device_state=locked`（:1065）、
  `ro.boot.veritymode=enforcing`（:1071）、`ro.boot.verifiedbootstate=green`（:1070）、
  `ro.boot.avb_version=1.1`（:1025）。
- 5.15 `CONFIG_CMDLINE_EXTEND=y`（合并:566-568），bootloader cmdline 会被保留，
  前提是 bootloader 仍传同样的 androidboot.*。**HYPOTHESIS**：实际 cmdline
  未冻结，只能以 getprop 反推。

### 3.5 ueventd

- **UNKNOWN**：冻结树没有 ueventd 规则；无法判断 `/dev/kmsg`、`/dev/block/loop*`、
  `/dev/dma_heap/*`、`/dev/binderfs` 的创建与权限。这是 G3/G4 的共同前置。

### 3.6 firmware

- **CONFIRMED**：`fstab.qcom:107-110` 定义 spunvm(vfat)、modem(vfat,
  `/vendor/firmware_mnt`)、dsp(ext4)、bluetooth(vfat)；`init.qcom.rc:91-93`
  建 `/firmware`、`/bt_firmware`、`/dsp` symlink。
- **CONFIRMED**：5.15 `CONFIG_FW_LOADER=y`、`CONFIG_QCOM_MDT_LOADER=m`（:5962），
  且 `mdt_loader.ko` 在 first-stage `modules.load` 中。
- 结论：路径与类型在配置层面 OK；实际 PIL 加载属于第二阶段/驱动任务，不在本次判定。

### 3.7 binderfs

- **CONFIRMED OK**：5.15 `CONFIG_ANDROID_BINDERFS=y`、
  `CONFIG_ANDROID_BINDER_DEVICES="binder,hwbinder,vndbinder"`（:6802-6803）；
  stock 4.19 同（:5831-5832）。挂载点创建属 init 行为，见 3.5 UNKNOWN 边界。

### 3.8 dma-buf heaps 与 /dev/ion

- **CONFIRMED**：5.15 无 `CONFIG_ION`；只有 `CONFIG_QCOM_DMABUF_HEAPS=m`
  及 `QCOM_DMABUF_HEAPS_SYSTEM/SYSTEM_SECURE/SYSTEM_UNCACHED/CMA/CARVEOUT`
  （合并:5478-5486）。DT 有 `qcom,dma-heaps` 节点
  （`kona-dma-heaps.dtsi`：adsp/secure_cdsp/sp_hlos/user_contig/qseecom/
  qseecom_ta/display）。
- **CONFIRMED**：stock 4.19 有 `CONFIG_ION=y` + `ION_DMABUF_HEAP=y`
  （stock:4910-4912），stock vendor `debug.c2.use_dmabufheaps=0`
  （`meta/build.prop:212`）说明至少 codec2 走 ION。
- **HYPOTHESIS**：若不补 ION 兼容层，媒体/相机/显示可能在第二阶段失败。
  first-stage 不使用 dma-buf，因此不阻塞 switch_root（G9，P1）。
- owner = GFX。

### 3.9 zram / swap

- **CONFIRMED**：5.15 合并 config `# CONFIG_ZSMALLOC is not set`（:1009），
  因此 `CONFIG_ZRAM` 符号不存在；`OPLUS_FEATURE_ZRAM_OPT`、
  `HYBRID_ZSMALLOC` 也未开（:1043,1063）。stock 为
  `ZSMALLOC=y`/`ZRAM=y`/`OPLUS_ZRAM_OPT=y`（stock:885,1628,1632）。
- **CONFIRMED**：stock 运行 `persist.sys.oplus.nandswap=true`、
  `swapsize=8`（getprop:858-865），rc 只建 `/data/vendor/swap` 目录
  （`init.qcom.rc:453-454`），实际 zram 配置由 Oplus 脚本完成（未冻结）。
- 结论：G8，P1；不阻塞 first-stage，但内存/swap 功能缺失。
- owner = MEM。

### 3.10 pstore

- **CONFIRMED OK**：`CONFIG_PSTORE=y`、`PSTORE_RAM=y`、`PSTORE_CONSOLE=y`、
  `PSTORE_PMSG=y`、`PSTORE_COMPRESS=y`（合并:7036-7041）。

### 3.11 5.15 config 与 stock 4.19 的结构差异（影响 first-stage 或紧邻阶段）

| 项 | stock 4.19 | 5.15 合并 config | 影响 |
|---|---|---|---|
| UFS 驱动 | `SCSI_UFS_QCOM=y`（:1849） | `=m`（:2171），ramdisk 加载 | G2/G3：必须首启前加载 |
| ION | `ION=y`（:4910） | 无 | G9 |
| zram | `ZRAM=y`（:1628） | 无（ZSMALLOC 未开） | G8 |
| schedtune | `SCHED_TUNE=y`（:199） | 无 | G12 |
| 串口 | `SERIAL_MSM_GENI=y`+console（:2657-2660） | `SERIAL_MSM_GENI=m`、无 MSM console；builtin `qcom_geni_serial` 不匹配 downstream compatible | G11 |
| sdcardfs | `SDCARD_FS=y`（:6059） | 无 | 外置存储/兼容层需另行确认（本线不展开） |
| f2fs Oplus 参数 | 私有实现（未冻结） | 源码无 `checkpoint=fs`/`fscompress`/`reservedsize` | G7 |
| 模块签名 | — | `MODVERSIONS=y`+`MODULE_SIG=y`（:838,842） | G10 |

### 3.12 5.15 DT 现状

- **CONFIRMED**：5.15 构建的 DTB/DTBO 全部是 kona-iot / kona-rb5 / kona-hdk
  参考板产物（`out/kona-thinlto/dist/`：`kona-iot-v2.1.dtb`、`kona-iot-v2.dtb`、
  `kona-iot.dtb`、`kona-*-overlay.dtbo`），没有 PEDM00/Find X3 板；反编译
  `kona-iot-v2.1.dtb` 后 `/soc/ufshc@1d84000`（phandle 0x98）、
  `/soc/ufsphy_mem@1d87000`（phandle 0x9a）均为 `status = "disabled"`；
  `kona.dtsi:1850` ufsphy 默认 disabled。即当前 DTB 起不了 UFS →
  first-stage 不可能挂载 super（G1，P0）。
- **CONFIRMED**：`kona.dtsi:439-450` 自带 `android,vbmeta` parts 与
  `android,fstab` vendor 节点（ext4+slotselect+avb），与 `fstab.qcom` 的
  ext4/erofs 双行不一致（G13，P2）。
- 说明：Find X3 的 stock DTBO overlay（80 fragments，`oplus,dtsi_no=0x4e5d`）
  未在本次输入中，DT/overlay 适配属于 DT-BOARD 任务，本报告只给依赖点。

## 4. 最小修复顺序（建议）

1. **DT-BOARD**：让 UFS 在两个 PHY/GDSC/regulator 就绪的前提下 `status="ok"`，
   并保证 PEDM00 overlay 能应用（G1）。
2. **KCFG**：以 kona 合并 `.config` 冻结基线；确认 `ufs_qcom`、
   `phy-qcom-ufs*`、`ufshcd-crypto-qti`、`mdt_loader`、`qcom_dma_heaps`
   进 first-stage ramdisk 且签名/vermagic 同批（G2、G3）。
3. **RAMDISK**：解包目标 vendor_boot，核对 fstab/ueventd/modules.load 与
   `/avb/*` 公钥（G3、G4、G6）。
4. **AVB**：离线检查 vbmeta/vbmeta_system/vbmeta_vendor 描述符（G5）。
5. **F2FS/INIT-RC**：确认 stock fs_mgr 是否过滤 Oplus f2fs 参数；对齐
   `--early/--late`、`loop@` 语法（G7、G16）。
6. **MEM/GFX/VMOD**：zram、ION/dma-heap、5.15 vendor 模块（G8、G9、G10）。

## 5. 边界声明

- 本报告不验证 init 二进制行为、不验证 mount 顺序、不验证 verity 失败路径；
  这些均因 vendor_boot/first-stage ramdisk 未冻结而只能标 HYPOTHESIS/UNKNOWN。
- 静态审计 ≠ 启动验证；任何“可启动”结论都需要同设备、同 boot 的实机证据。
- 不建议、也不包含任何分区修改或刷写步骤。

## 6. 200 字总结

first-stage 的硬阻塞有三处：当前 5.15 构建 DTB 把 ufshc/ufsphy 标成 disabled
（G1）；冻结的 dist-kernel.config 是 GKI-only，缺 UFS 与 dma-heap 驱动，
实际 kona 构建需靠 kona_GKI.config 以模块补入（G2/G3）；by-name/ueventd 与
vbmeta 描述符未冻结，metadata 与 AVB 只能判 HYPOTHESIS（G4-G6）。往后，
/data 的 Oplus 私有 f2fs 参数、缺失的 zram/zsmalloc、无 /dev/ion、4.19
vendor 模块不兼容，会依次卡住 userspace（G7-G10）。建议按 DT → 配置/ramdisk
→ AVB → f2fs/rc → 内存/图形/模块 修，且以实机同 boot 证据为准。

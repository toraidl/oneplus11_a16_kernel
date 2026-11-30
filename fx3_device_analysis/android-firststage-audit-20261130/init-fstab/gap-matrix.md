# init/fstab/first-stage gap matrix — PEDM00 / OP4E5D

输入范围：只读冻结树 `fx3_device_analysis/android-firststage-inputs-20261130/`
（98 项 sha256 全部 OK，见 `input-sha256.txt`）。对照对象：5.15 kona 构建配置
`oneplus11_a16/kernel_platform/out/kona-thinlto/msm-kernel/.config`
（sha256 `1be9c51b559fc69d0110954ddebfc6e0996b2ea74f973a3754538c4d16212ec1`）、
QTI kona DTS 与冻结的 stock 4.19 config。

严重度定义：**P0** = switch_root 前必然失败的静态证据；**P1** = 能过 first-stage
但 Android 17 userspace 必然卡住；**P2** = 功能退化/需适配；**P3** = 一致性/清理。

状态定义：**CONFIRMED** = 输入或构建树中直接可见；**HYPOTHESIS** = 依赖未冻结
二进制的行为推断；**UNKNOWN** = 缺少证据。

| # | 项目 | 严重度 / 状态 | 证据 | 最小修复建议 | Owner task |
|---|---|---|---|---|---|
| G1 | 5.15 构建 DTB 把 UFS 关掉 | **P0 / CONFIRMED** | `out/kona-thinlto/dist/` 的 DTB/DTBO 全部是 kona-iot / kona-rb5 / kona-hdk 参考板产物（`kona-iot-v2.1.dtb`、`kona-iot-v2.dtb`、`kona-iot.dtb`、`kona-*-overlay.dtbo`），没有 PEDM00/Find X3 板；反编译 `kona-iot-v2.1.dtb` 得 `/soc/ufshc@1d84000`（phandle 0x98）与 `/soc/ufsphy_mem@1d87000`（phandle 0x9a）均 `status = "disabled"`；`kona.dtsi:1850` 的 ufsphy 默认 disabled，只有 `kona-iot-*-rb5.dtsi`/`kona-iot-vc.dtsi` 才 `&ufshc_mem`/`&ufsphy_mem` 置 ok | 交付 Find X3/PEDM00 板级 DTS（或 overlay 片段）显式 `&ufsphy_mem { status="ok"; }`、`&ufshc_mem { status="ok"; }` 及 vdd/vcc/clock 约束；以 DTBO 可应用为前提 | DT-BOARD |
| G2 | 冻结的 5.15 `.config` 缺 UFS/dma-heap 驱动 | **P0 / CONFIRMED（冻结件层面）** | `configs/dist-kernel.config:2035` = `# CONFIG_SCSI_UFS_QCOM is not set`，且无 `CONFIG_QCOM_DMABUF_HEAPS`；实际 kona 构建把 `msm-kernel/arch/arm64/configs/vendor/kona_GKI.config:148-149,171-179,310-311` 合入后得到 `CONFIG_SCSI_UFS_QCOM=m`、`CONFIG_PHY_QCOM_UFS=m`、`CONFIG_QCOM_DMABUF_HEAPS=m`（合并后 `.config:2171,6769,5478-5486`） | 冻结基线改为 kona 合并后的 `.config`（含 vendor 片段），不要用 GKI-only dist config 判断首启可行性 | KCFG |
| G3 | first-stage 依赖以模块形式加载 UFS，实际 ramdisk 未冻结 | **P0 / UNKNOWN** | first-stage 必须在挂载 super 之前拿到 `/dev/block/platform/soc/1d84000.ufshc`；构建产物 `out/kona-thinlto/staging/initramfs_staging` 只有 `lib/modules`（无 init/fstab/ueventd），`modules.load:45-49` 含 `ufs_qcom.ko`/`phy-qcom-ufs*`/`ufshcd-crypto-qti.ko`（第 69 行重复一次）；`vendor_boot.img` 仅 3,051,520 字节；冻结说明明确 vendor_boot/first-stage ramdisk 未收集 | 离线解包目标 vendor_boot，核对 `/lib/modules/<vermagic>/modules.load` 的加载顺序、模块签名（`CONFIG_MODVERSIONS=y`、`CONFIG_MODULE_SIG=y`，合并 config:838,842）与 fstab/ueventd 是否同批；记录 `first_stage_mount` 日志 | RAMDISK |
| G4 | `/dev/block/by-name` 与 `/dev/block/bootdevice` 两条路径并存，造链规则未冻结 | **P0 / UNKNOWN（文本依赖 CONFIRMED）** | `fstab.qcom:82` 用 `/dev/block/by-name/metadata` 且 `first_stage_mount`；`fstab.qcom:87,93,107-110` 用 `/dev/block/bootdevice/by-name/*`；`init.target.rc:60-61` 在 `on init` 才 `wait`/`symlink` bootdevice；`ro.boot.boot_devices=soc/1d84000.ufshc`（`stock-getprop.txt:1028-1029`） | first-stage 侧必须由 ueventd/fs_mgr 依 `ro.boot.boot_devices` 解析 by-name；提供 ueventd.qcom.rc（或 ramdisk 内 ueventd 规则）静态清单，确认 `metadata` 在 super 挂载同批可见 | RAMDISK |
| G5 | ODM 与 my_* 只给 `avb_keys` 不给 `avb=` | **P1 / HYPOTHESIS** | `fstab.qcom:46-47` odm：`wait,logical,first_stage_mount,avb_keys=/vendor/etc/oplus_avb.pubkey`（无 `avb=`）；`fstab.qcom:50-69` my_* 同形；默认回落主 `vbmeta`，其描述符未冻结 | 静态检查 vbmeta/vbmeta_system/vbmeta_vendor 内是否含 odm/my_* 的 hashtree 描述符与 key；再决定是否补 `avb=vbmeta_system` 或保持默认 | AVB |
| G6 | `/avb/q-gsi.avbpubkey` 等 GSI 公钥需在 first-stage ramdisk | **P1 / UNKNOWN** | `fstab.qcom:38-39` system：`avb_keys=/avb/q-gsi.avbpubkey:/avb/r-gsi.avbpubkey:/avb/s-gsi.avbpubkey` | 在目标 ramdisk 内确认 `/avb/q-gsi.avbpubkey` 等存在并哈希；缺失时记录 fs_mgr 是否降级到 vbmeta 内嵌 key | RAMDISK / AVB |
| G7 | `/data` 使用 5.15 f2fs 不认识的 Oplus 私有挂载参数 | **P1 / CONFIRMED 文本，HYPOTHESIS 失败路径** | `fstab.qcom:87` 含 `reservedsize=128M`、`checkpoint=fs`、`fscompress`；5.15 `common/fs/f2fs/super.c` 只识别 `checkpoint=disable/disable:X/enable/checkpoint_merge`（177-262, 1132-1152），全树无 `fscompress`/`reservedsize` token；stock 4.19 树同样无这些 token（Oplus 私有） | 先确认 stock `fs_mgr/vold` 是否过滤这些参数；若不过滤，最小方案是移除/改写这三个参数，或在 5.15 f2fs 上补等价实现 | F2FS |
| G8 | 5.15 完全没有 zram/zsmalloc | **P1 / CONFIRMED** | 合并 config：`# CONFIG_ZSMALLOC is not set`（:1009），无 `CONFIG_ZRAM` 符号，`# CONFIG_OPLUS_FEATURE_ZRAM_OPT is not set`（:1043）、`# CONFIG_HYBRID_ZSMALLOC`（:1063）；stock 4.19 为 `ZSMALLOC=y`/`ZRAM=y`/`OPLUS_ZRAM_OPT=y`（stock config:885,1628,1632）；stock 运行 `persist.sys.oplus.nandswap=true`、`swapsize=8`（getprop:858-865） | 打开 `ZSMALLOC`+`ZRAM`（内置或首启前可加载模块），并评估 Oplus nandswap/hybridswap 脚本在无 `OPLUS_ZRAM_OPT` 时的降级；不要静默关闭 swap | MEM |
| G9 | 无 `/dev/ion`，只有 Qualcomm dma-heap | **P1 / CONFIRMED 缺失，HYPOTHESIS 用户态影响** | 合并 config 无 `CONFIG_ION=`（grep 0），只有 `CONFIG_QCOM_DMABUF_HEAPS=m`（:5478）与 system/secure/cma heaps（:5479-5486）；stock 4.19 `CONFIG_ION=y`+`ION_DMABUF_HEAP=y`（stock:4910-4912）；stock vendor `meta/build.prop:212` `debug.c2.use_dmabufheaps=0` | 明确 stock gralloc/codec2 用 ion 还是 dma_heap；若用 ion，最小方案是恢复 ION 兼容层或切换到 `/dev/dma_heap/qcom,system` 并验证 gralloc/codec2；核对 ueventd 对 `/dev/dma_heap/*` 的权限 | GFX |
| G10 | 4.19 vendor 模块无法加载到 5.15 | **P1 / CONFIRMED 机制，实际加载结果 UNKNOWN** | `init.target.rc:43` early-init modprobe 整组 audio `.ko`（audio_q6_pdr…audio_ak4376），`:206` modprobe `qca_cld3_qca6390/qca6490`；`init.qcom.rc:115` modprobe `msm_11ad_proxy`；`vendor-file-list.txt` 列 45 个模块文件（41 个 `.ko` + modules.alias/dep/load/softdep），均来自 4.19；5.15 `CONFIG_MODVERSIONS=y`+`CONFIG_MODULE_SIG=y`（:838,842）；冻结说明明确 vermagic 不匹配 | 由 VMOD 任务为 5.15 重建 vendor 模块集（至少 audio/wlan/rmnet/lcd），保持同一签名与 Module.symvers；在此之前不要以 stock `/vendor/lib/modules` 作为首启依据 | VMOD |
| G11 | 串口 console 驱动从内置变成模块 | **P2 / CONFIRMED 配置差异** | `androidboot.console=ttyMSM0`（getprop:1032）；5.15 `CONFIG_SERIAL_MSM_GENI=m`（合并:2968）且无 `MSM_GENI_CONSOLE`；内置的 `CONFIG_SERIAL_QCOM_GENI=y`/`CONSOLE=y`（:2964-2966）走 upstream compatible，而 kona DT 用 downstream `qcom,msm-geni-serial-hs`，ttyMSM0 只能等模块加载后出现；stock 4.19 为内置 `SERIAL_MSM_GENI=y`+`SERIAL_MSM_GENI_CONSOLE=y`（stock:2657-2660） | 若需要首启串口日志，把 `SERIAL_MSM_GENI`+console 内置；否则接受 early log 只走 `/dev/kmsg` | KCFG |
| G12 | `/dev/stune` 不存在，rc 多处写 schedtune | **P2 / CONFIRMED 缺失，写入失败非致命 HYPOTHESIS** | `init.target.rc:53-59`、`init.qcom.rc:124-128` 写 `/dev/stune/*`；合并 config 无 `CONFIG_SCHED_TUNE`（stock:199 `CONFIG_SCHED_TUNE=y`），仅有 `CONFIG_SCHED_WALT=m`（合并:7855）；`CONFIG_OPLUS_SCHED_TUNE is not set`（:182） | 以 uclamp（`CONFIG_UCLAMP_TASK=y`）重建等价策略，或在 rc 中按产品条件跳过 stune 写入；不要留着静默失败当成功 | INIT-RC |
| G13 | 5.15 DTB 自带 `android,fstab` 与 `fstab.qcom` 冲突 | **P2 / HYPOTHESIS** | `kona.dtsi:439-440` `android,vbmeta parts="vbmeta,boot,system,vendor,dtbo,recovery"`（缺 vbmeta_system/vbmeta_vendor）；`:444-450` DT fstab 把 vendor 写成 `ext4`+`slotselect`+`avb`；`fstab.qcom:44-45` vendor 是 ext4/erofs 双行、无 slotselect | 若目标 DT 包含该节点，评估 fs_mgr 是否合并 DT fstab；最小方案是移除/对齐该节点，避免第二个 vendor 挂载源 | DT-BOARD |
| G14 | `my_aimodel` 未进 fstab，`my_manifest` 不在扩展列表 | **P3 / CONFIRMED 不一致** | `stock-getprop.txt:1098` `ro.build.oplus_ext_partitions` 含 `my_aimodel`；`fstab.qcom:50-69` 有 `my_manifest`、无 `my_aimodel` | 按 `ro.build.oplus_ext_partitions` 对齐 fstab（my_aimodel 增加 nofail 条目或说明由其它服务挂载） | FSTAB |
| G15 | `init.qti.ufs.rc` 依赖 vendor 调试脚本与域 | **P3 / UNKNOWN（脚本未冻结）** | `init.qti.ufs.rc:29-30` `exec u:r:vendor-qti-testscripts:s0 -- /vendor/bin/sh /vendor/bin/init.qti.ufs.debug.sh`；同目录 SELinux 线已记录 `vendor-qti-testscripts` 在冻结 CIL 中不存在 | 确认脚本是否随产品发布；仅调试时按条件启用，缺失时不要让 `on init` exec 失败刷屏 | VMOD |
| G16 | `mount_all --early/--late`、`mount erofs loop@file` 在 Android 17 init 上的支持 | **P2 / UNKNOWN（init 二进制未冻结）** | `init.target.rc:94,127-129,158`；AOSP init 语法随版本演进，冻结说明明确 first-stage/init 二进制未收集 | 用 A17 init 离线跑 `init --help`/解析器或用目标 ramdisk 的 init 做静态字符串/符号核对；必要时改为 `mount`/`exec` 等价写法 | INIT-RC |

## 已核对且未发现 gap 的项（CONFIRMED OK，配置层面）

| 项 | 结论 | 证据 |
|---|---|---|
| binderfs | OK | 5.15 `CONFIG_ANDROID_BINDERFS=y`、`ANDROID_BINDER_DEVICES="binder,hwbinder,vndbinder"`（合并:6802-6803）；stock 同（4.19:5831-5832） |
| dm-verity / AVB 内核侧 | OK（配置层面） | `CONFIG_DM_VERITY=y`、`DM_VERITY_FEC=y`、`DM_CRYPT=y`、`DM_INIT=y`、`DM_SNAPSHOT=y`、`DM_USER=y`、`DM_BOW=y`（合并:2211-2236）；`DM_VERITY_VERIFY_ROOTHASH_SIG` 未开，但 AVB 用 libavb+hashtree，不需要该签名项 |
| dynamic partitions | OK | `ro.boot.dynamic_partitions=true`（getprop:1036）；`BLK_DEV_DM=y`（dist:2069）；`logical` 条目见 `fstab.qcom:38-69` |
| slot suffix | OK（A-only） | `device-slot.txt` 为空；getprop 无 `ro.boot.slot_suffix`；fstab 无 `_a/_b`；`ro.boot.fstab_suffix=default`（:1039） |
| erofs / ext4 / vfat / f2fs / loop | OK | 合并:7045(EROFS=y)、6892(EXT4=y)、6977(VFAT=y)、6907(F2FS=y)、1987(BLK_DEV_LOOP=y) |
| pstore | OK | 合并:7036-7041 含 COMPRESS/CONSOLE/PMSG/RAM；`PSTORE_DEFAULT_KMSG_BYTES=10240` |
| debugfs/tracefs | OK | `CONFIG_DEBUG_FS=y`（:7592）、`CONFIG_TRACING=y`（:7767）；rc 见 `init.qcom.rc:85-87` |
| firmware 挂载点 | OK（路径与类型） | `fstab.qcom:107-110` spunvm/modem/dsp/bluetooth；`init.qcom.rc:91-93` symlink `/firmware`、`/bt_firmware`、`/dsp`；`CONFIG_FW_LOADER=y`、`CONFIG_QCOM_MDT_LOADER=m`（:5962） |
| 第一阶段无 rc 服务启动 | OK | switch_root 前只做 mounts/modules/ueventd；`logd`/`vold`/`hwservicemanager` 分别在 `init.target.rc:64,72,78`（均在 switch_root 之后） |

## 状态边界

- **CONFIRMED**：冻结 98 项哈希通过；fstab 行、rc 行、getprop 值、5.15 构建 DTB 的 UFS disabled、5.15 合并 config 的 UFS/dma-heap/zram/ION 差异均直接可见。
- **HYPOTHESIS**：init 二进制对 `--early/--late`、`loop@`、`avb_keys`、`checkpoint=fs` 的处理；missing key 时 fs_mgr 的降级路径。
- **UNKNOWN**：实际 vendor_boot ramdisk 内容、ueventd 规则、vbmeta 描述符、stock `fs_mgr` 是否过滤 Oplus 挂载参数。
- 本矩阵是静态 gap 清单，不是 boot candidate；不得据此宣称“可启动”。

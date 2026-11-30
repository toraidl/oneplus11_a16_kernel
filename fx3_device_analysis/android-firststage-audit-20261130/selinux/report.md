# PEDM00 / OP4E5D Android first-stage SELinux 静态审计

**产物类型：gap matrix；不是 boot candidate，也不代表任何 5.15 启动或设备验收。**

## 范围与完整性

输入冻结于 2026-11-30，stock 身份为 PEDM00/OP4E5D、Android 17、build `C.3601857-f47121-f4775e`，采样 SELinux 为 Enforcing、内核 `4.19.325-perf+ #155`。冻结说明明确排除 vendor_boot/first-stage ramdisk、全量分区镜像和完整 dmesg。按 `input-sha256.txt` 对冻结树校验，98 项均 OK。分析只读，无设备操作。

冻结入口：`../INPUT-FREEZE.md`、`../provenance.json`、`../input-sha256.txt`。关键输入哈希证据位于冻结清单：vendor CIL 第50行、plat CIL 第35行、fstab 第4行、UFS rc 第7行。完整哈希以清单原文为准。

## 结论概览

1. **First-stage 通常先于完整 plat/vendor SELinux 策略加载。** AOSP 标准序列中，first-stage init 先挂载可访问 system/vendor 的分区，再将控制交给 `selinux_setup` 编译并加载策略，然后进入 second-stage init。故 fstab 的 `first_stage_mount` 是早期挂载输入；`init.qcom.rc`、`init.target.rc`、`init.qti.ufs.rc` 的 rc action/service 是后续 init 阶段，不应把它们当作 pre-policy first-stage 命令。AOSP 的 [init 阶段说明](https://android.googlesource.com/platform/system/core/%2B/refs/heads/android15-s1-release/init/) 与 [SELinux 构建说明](https://source.android.com/docs/security/features/selinux/build)描述了这一路径。**目标设备是否按此路径运行仍 UNKNOWN**，因为冻结中没有目标 ramdisk/init 二进制。
2. **SELinux 版本关系有兼容路径，不能因内核从 4.19 升到 5.15 就判定 CIL 不兼容。** vendor policy 版本 `30.0` 与系统 Android 17/API 37 不同；plat 中有 `mapping/30.0.cil`、`30.0.compat.cil` 及其他历史版本映射。Android 把平台 public policy 类型映射到版本化属性，以支持 vendor/system 分区独立升级；见 AOSP [policy compatibility](https://source.android.com/docs/security/features/selinux/compatibility)。`30.0` 是 vendor policy 接口版本，不是 Linux kernel 版本，也不是 CIL ABI。CIL 由 Android userspace policy 构建流程编译，内核消费的是二进制策略。最终合并与 5.15 实际加载未验证。
3. **明确的静态域缺口：`vendor-qti-testscripts`。** `init.qti.ufs.rc` 与被 `init.qcom.rc` 导入的 `init.qcom.usb.rc` 均用该显式 seclabel 调试脚本；该类型在冻结 plat/vendor release/debug CIL 中均未检出，相关脚本也不在冻结文件上下文中。冻结不含完整 vendor 文件，因此实际脚本是否存在、动作会否执行失败为 HYPOTHESIS。见 gap matrix。
4. **firmware mount contexts 有对应类型；spunvm 有明确标签不一致。** fstab 的 `firmware_file`、`bt_firmware_file` 在 vendor policy 定义；但 spunvm mount context 请求 `spunvm_file`，冻结 plat/vendor policy 未定义该类型，vendor file context 与 mount allow 使用的是 `vendor_spunvm_file`。由于 spunvm 行无 `first_stage_mount`，它是后续 mount 风险。`/dev/kmsg` 由 plat file contexts 标记，`/dev/ipa` 和 UFS sysfs 节点有 vendor 标签。标签存在不证明路径在新内核实际存在或命令获得授权。

## 策略文件与接口版本

| 分区范围 | 文件 | 静态观察 |
|---|---|---|
| plat/system | `system/etc/selinux/plat_sepolicy.cil` | 存在；包含平台 `init`、`vendor_init`、`vendor_modprobe` 类型/域。示例行 2913、4417、4423。 |
| vendor | `vendor/etc/selinux/vendor_sepolicy.cil` | 存在；含 QTI/Oplus 类型、策略规则和 domain 集合。冻结中的 vendor CIL 同时含 `vendor_modprobe`、`vendor_qti_init_shell`。 |
| 平台映射 | `system/etc/selinux/mapping/` | 30.0 到 34.0 及更新映射文件均在冻结树；`30.0.compat.cil` 明示面向 30.0 vendor 的兼容补充。 |
| file contexts | `plat_file_contexts`、`vendor_file_contexts` | plat 与 vendor 分拆；`/dev/kmsg` 是 `kmsg_device`；vendor 为 QTI/Oplus sysfs、dev、firmware 路径添加标签。 |
| property contexts | `plat_property_contexts`、`vendor_property_contexts` | `sys.` 通用规则、Android boot property 和 vendor 专属属性均可见；示例见下节。 |
| service contexts | `plat_service_contexts`、`vendor_service_contexts`、`vndservice_contexts` | plat/vendor/vndbinder 命名空间分开；vendor contexts 含 Oplus HAL 服务名到服务类型的映射。 |
| seapp contexts | `plat_seapp_contexts`、`vendor_seapp_contexts` | 平台 app contexts 与 Qualcomm vendor app domain 规则分开；用于应用进程分类，不是 first-stage init 的加载前授权。 |
| mac permissions | `plat_mac_permissions.xml`、`vendor_mac_permissions.xml` | 两个分区来源的 signer→seinfo 规则都存在；这些规则影响包签名信息与应用域匹配，不为 first-stage mount 提供 SELinux allow。文件在冻结哈希清单第31、47行。 |

`plat_sepolicy_vers.txt` 实际路径为 `vendor/etc/selinux/plat_sepolicy_vers.txt`，内容 `30.0`。`meta/build.prop:17-21` 中 vendor build properties 报 Android 12/API 30、vendor SDK 30；`meta/stock-getprop.txt:1122-1125,1383,1483` 报运行系统 Android 17/API 37、first API 35、vendor SDK 30。该分层与 Treble vendor policy versioning 一致，不能把 `ro.vendor.build.version.sdk=30` 单独视为策略错误。`build.prop` 中 `ro.product.first_api_level=30` 与 merged getprop 的 `35` 来源不同；没有足够分区来源信息判定该值的覆盖链，也不据此判 SELinux 失败。

## First-stage fstab 与后续 init 依赖

### fstab 中的早期挂载候选

`meta/fstab.qcom:38-47` 为 system、system_ext、product、vendor、odm 声明 logical、AVB 和 `first_stage_mount`；第50-80行对多个 Oplus `my_*` 分区和 bind mount 声明相同早期标志；第82行为 metadata first-stage mount。第87行 userdata 为 `latemount`，不属于首轮 first-stage mount。第118-120行 Oplus reserve 项存在 `first_stage_mount,nofail`（受文件内条件注释结构影响，具体解析结果仍要检查目标构建生成的实际 fstab）。

第107-110行指定 spunvm、modem firmware、DSP、Bluetooth firmware 的挂载路径和部分 `context=` 标签。第108/110行 `firmware_file`、`bt_firmware_file` 在 vendor CIL 有定义，mount `context=` 会指定对应 superblock context。第107行则请求 `spunvm_file`，在冻结的 plat/vendor release/debug CIL 未找到；`vendor_file_contexts:989` 和 vendor CIL `:3174-3175,14132-14133` 使用 `vendor_spunvm_file`。这构成冻结输入中的静态不一致。因为 fstab 第107行不带 `first_stage_mount`，风险落在后续挂载；system_ext/product policy 未冻结，所以最终合并策略是否另有该 type 仍 UNKNOWN。实际 first-stage 读取哪份 fstab、AVB key 是否可用、节点是否出现，因 ramdisk 与分区镜像缺失也均 UNKNOWN。

### init rc 的服务、域、节点和属性

`init.qcom.rc:28-31` 导入 `init.qti.ufs.rc`、`init.qcom.usb.rc`、`init.target.rc`。这些是 vendor rc 的后续执行入口，不意味着其中 action 在 first-stage mount 前运行。典型命令包含：

- `init.qcom.rc:115`、`init.target.rc:43,206` 显式用 `vendor_modprobe` 执行模块加载；该域在 plat/vendor CIL 存在。`:148-149` 用 `vendor_qti_init_shell` 执行 early-boot 脚本；该域和 exec type 在 vendor CIL 存在。stock policy 对相应域的存在是 CONFIRMED，模块二进制对 5.15 的兼容性是另一条独立问题（冻结说明记录这些 modules 是 stock 4.19）。
- `init.target.rc:162-167,227-259,279-284` 声明 `generate_runtime_props`、`vendor.lowi`、`vendor.pd_mapper`、`vendor.per_mgr`、`vendor.per_proxy`、`vendor.mdm_helper`、`vendor.mdm_launcher`、`dcvs-sh`。`vendor.pd_mapper`、`vendor.per_mgr`、`vendor.per_proxy`、`vendor.mdm_helper` 的 executable contexts 与 vendor policy domain/transition 存在。常规服务的进程 domain 由 exec 文件 label 和策略 transition 决定；`user`/`group` 并不等于 SELinux domain。vendor init 内建命令由 vendor-init 语义/规则处理，不能据服务声明推断所有服务都运行在 `vendor_init`。
- `init.target.rc:53-63,116,137-146,177-195` 与 `init.qcom.rc:85-115,145-150` 涉及 `/dev/stune`、`/dev/ipa`、`/dev/kmsg`、UFS sysfs、debugfs/tracefs、DSP/NPU boot 节点及 firmware symlink。`/dev/kmsg`、`/dev/ipa` 和 UFS clkscale 文件有已冻结标签；debugfs/tracefs 与驱动节点的实际标签取决于新内核 genfs/sysfs 节点和最终策略，不能只靠静态文本证明允许访问。
- 属性例：`sys.oplus.bootupgrade` 由 plat `sys.` 通用规则归 `system_prop`（`plat_property_contexts:28`）；`vendor.display.*` 对应 `vendor_display_prop`（`vendor_property_contexts:364-367`）；`vendor.dcvs.prop` 对应 `vendor_dcvs_prop`（第443行）；`sys.boot_completed` 有 plat 专属映射（第992行）。这些是命名映射证据，不证明属性写入者授权、触发时序或值实际出现。
- Oplus vendor service contexts 明确覆盖 orms、wifi、charger、project 等 AIDL/HIDL 名称，例如 `vendor_service_contexts:4,41,46,111,150`。vendor seapp contexts 有 QTI/vendor app domain（例如行2-13）。Oplus policy 中存在大量自定义域、文件类型和属性类型；它们应与目标 Oplus vendor policy 配套，不能由通用 AOSP plat policy替代。

## Enforcing、first-stage 与拒绝风险

stock 的 `Enforcing` 来自冻结时运行状态（`device-selinux-boot.txt:1`），不是首次加载策略前的状态。AOSP 标准设计把早期挂载放在 full policy compile/load 之前，因此这段期间不应要求 vendor CIL 先授权挂载动作；策略加载后，second-stage/vendor init action、service exec、property set 和文件访问才受合并策略约束。目标是否有 initramfs debug policy、bootconfig override 或厂商分支变更，本批证据无法确认。

目前最具体的策略不一致是 spunvm fstab 请求未在冻结 plat/vendor CIL 中定义的 `spunvm_file`，其次是 UFS/USB rc 请求 `vendor-qti-testscripts` 域缺失；前者不是 first-stage mount，实际后果受完整合并策略影响。较宽泛但需要保留的风险是完整 system_ext/product policy 未冻结，以及 5.15 新内核节点标签/实际 policy load 不明。不存在证据支持把 kernel 5.15 视为 CIL ABI 变更，也不存在默认关闭 SELinux 的理由。风险排序、状态和 owner action 见 [gap-matrix.md](gap-matrix.md)。

## 最后总结（约 200 字）

冻结证据表明，stock vendor policy API 为 30.0，Android 17 系统保留 30.0 映射；这是 Treble 版本兼容机制，不能因内核切到 5.15 就推断 CIL ABI 不兼容。AOSP 标准流程在 first-stage 挂载后编译并加载完整 plat/vendor 策略，但目标 ramdisk 未冻结，实际时序仍未知。fstab 的 spunvm context 请求未在冻结 plat/vendor CIL 定义的 `spunvm_file`，而 vendor label/type 是 `vendor_spunvm_file`；该 mount 非 first-stage，最终影响待完整策略核实。UFS/USB rc 请求的 `vendor-qti-testscripts` 也缺失。5.15 policy load 未验证；本报告仅为静态差距矩阵，不构成启动或硬件验收。

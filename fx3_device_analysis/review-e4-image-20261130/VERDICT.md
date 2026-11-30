# E4 镜像独立审计结论

日期：2026-11-30  
对象：`/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4-20261130/candidate/phase2-ufs-e4.img`  
范围：只读离线审计。未运行 `tools/build.py` 或 `tools/audit.py`，未用 adb/fastboot，未启动、刷写、挂载或写任何设备/分区；未提交 Git。

## 总结与放行结论

**GO：可在单独授权并满足下列现场条件后，进行一次临时 `fastboot boot` 验证；不刷写。** 这是对一次测试的放行，不是 Android 启动成功或量产可用结论。制品静态项没有发现阻止该次测试的硬性错误；stock init 的 50 模块 strict-load 结果仍须由该次运行证实。

制品层 must-fix：**无**。运行门槛：

1. 启动前现场核对物理设备型号、序列号、当前槽位及 fastboot 目标；候选内的 `androidboot.serialno=7f95dee9` 不能代替设备身份核对。
2. 仅执行一次 `fastboot boot /home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4-20261130/candidate/phase2-ufs-e4.img`，不执行 `fastboot flash`。该镜像保留 stock `/init`，若启动继续进入 Android，可能触发正常挂载及运行期数据写入；设备所有者须已接受相应副作用。
3. 同一次启动保存原始 bootloader/kernel/init 日志及 `/proc/cmdline`、`/proc/bootconfig`、`/proc/modules`。若 first-stage 报模块加载错误、fatal、重启或 STOP，保留原始证据并停止，不在本次授权外重试。

## 逐项结果

| # | 判定 | 独立核验结果 |
|---|---|---|
| 1 镜像及 boot header | **PASS** | `sha256sum candidate/phase2-ufs-e4.img` = `92b7126d507fcca16eda5a138f0165c729526a410f0fb16afcb1a2665a11237b`；大小 `53,620,736 B`。header v2、page `4096`、header_size `1660`。kernel 段 SHA256 `5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4`、DTB 段 `76686b73d53d0820764db9fabea657c5cf82be22fa9be2ab33d65176d200a07b`，均与 pin 相同。header cmdline 与 `candidate/cmdline.txt` 逐字节一致，长度 `824 B`。镜像尾偏移与文件长度均为 `53,620,736`。 |
| 2 stock ramdisk | **PASS** | gzip 解压后的 stock 12 个非 trailer 条目在输出中保持原顺序前缀；所有 12 项 metadata 和 payload 均逐项相同。`/init` SHA256 `8773fd85c7cabc2172622a4afb8b4a7bc99da604c7338abf75bd33ce54b51285`；`/fstab.qcom` `00fd600f86112220346fbb3b68002143aba752e24f60c2abf0e987337fb395d6`；`/oplus.fstab` `e971c3c2ca930d39398b3caf3748720451e81af8666458360878a0964d3c9c57`。三把 `/avb/{q,r,s}-gsi.avbpubkey` 分别为 `07b37325316fd483765d474aafcaca908b4de4773e16ed87aed415c15f71fb98`、`4706b8d2ffd46c5759d9431b8bf95f5c0544f4f6c87bbe35ff591325eb1783f5`、`ec60e13d92331e2c2d5d1372a5d7f2131861dc602815fd87c0637d14790b4538`。没有替换或新增 init。 |
| 3 模块及依赖 | **PASS** | 输出 `/lib/modules/5.15/` 恰有 `50` 个 `.ko`；50 个均与 pinned `phase2-ufs-firststage-20261130/candidate/initramfs-kcap.cpio` 同名且 SHA256/字节完全相同。`fx3kmsg.ko` 两处均不存在。`modules.load` 共 `50` 行、无重复，首行为 `qcom-scm.ko`；末四行为 `phy-qcom-ufs.ko`、`phy-qcom-ufs-qmp-v4.ko`、`phy-qcom-ufs-qmp-v4-kona.ko`、`ufs_qcom.ko`。`modules.dep` 有 50 个目标；逐行规范化模块名后 50/50 均有记录，依赖文件缺失 `0`、闭包缺失 `0`、循环 `0`。 |
| 4 Android strict-load 行为 | **PASS（语义）；运行结果待证** | Android 12 AOSP first-stage 对 `modules.load` 逐项调用 `LoadWithAliases`；strict 列表出错会停止并向 first-stage 返回失败。若 `want_console` 非零则以非 strict 模式继续并启动 console；候选 header cmdline 没有 `androidboot.first_stage_console`，但 bootloader bootconfig/构建开关未由镜像单独证明。`libmodprobe` 构造时读取 `/proc/cmdline` 并解析 `module.param=value`；模块名中的 `-` canonicalize 为 `_`。因此三项 `qcom-scm.download_mode=0`、`qcom-scm.diag_skip_dload_query=1`、`qcom-scm.diag_skip_kexec_poweroff_actions=1` 按 Android 12 解析规则可传给 qcom-scm；`qcom-scm.ko` 是 `modules.load` 首项，避免被后续依赖提前装入。`finit_module` 遇 `EEXIST` 会被 Android 12 libmodprobe 当作已加载处理，不会单因模块已存在令 strict 列表失败；若 qcom-scm 在此之前已加载，其新参数当然不能追溯生效。`arm_smmu pre: virt-arm-smmu-v3` 中目标缺失，但 softdep 通过 `LoadWithAliases(..., false)` 尝试，返回值被忽略，不会令 strict 主列表直接失败。剩余风险是其余模块自身运行期初始化失败；静态检查无法证明 50 次装载均返回成功。 |
| 5 cmdline / fstab / boot device | **PASS（静态）** | `824 B < 1535 B`。包含 `androidboot.fstab_suffix=default`、`androidboot.hardware=qcom`、`androidboot.boot_devices=soc/1d84000.ufshc` 与 `androidboot.bootdevice=1d84000.ufshc`。Android 12 fstab 查找依次尝试 suffix、hardware、hardware.platform；stock ramdisk 有 `/fstab.qcom`、无 `/fstab.default`，因此 default 未命中后会回落到 `/fstab.qcom`。已有同机启动记录的 bootloader/kernel 状态是 `unlocked`/`orange`，与候选加入的 `androidboot.vbmeta.device_state=unlocked`、`androidboot.verifiedbootstate=orange` 相符；受控内核 config 有 `CONFIG_CMDLINE_EXTEND=y`，所以启动时可能出现重复项。当前证据未见状态值冲突，但本次 fastboot boot 的最终 `/proc/cmdline` 和 bootconfig 仍须现场核对。 |
| 6 49/50 计数 | **PASS（50 对 pinned source 正确）** | pinned cpio 清点为 `50` 个非 `fx3kmsg` 模块，且 cpio 中原本无 `fx3kmsg.ko`。因此“完整保留所有非 fx3kmsg 源模块”的正确数量是 `50`，不是把 50 再减一。没有证据可合理挑出一个额外模块删除。若另有不可变的“必须恰为 49”上游验收条款，则该条款与 pinned 输入冲突，需先由需求方裁决；本审计不把任意删模块视为修复。 |
| 7 determinism / 46 checks | **PASS（限定范围），有审计覆盖缺口** | `static-checks.json` 的 `46/46` 为 true、`failed=[]`。同一 audit 进程重建前后比较了 11 个列明产物（image、cpio/gzip、kernel、DTB、cmdline、四个 modules 元文件及 provenance），足以支持同一主机/工具环境下这些文件可重复；不证明跨环境确定性，也不覆盖全部 evidence/log/report。独立比对发现 `evidence.json` 只有 45 个 checks，缺最后追加的 `sha256sum_c_pass`；`SHA256SUMS` 未覆盖 `candidate/evidence/static-checks.json`。46 项也不模拟 first-stage 严格加载/模块 init 成功、bootconfig console 开关、bootloader 合并后的重复 cmdline 或 fstab 运行结果。`audit.py` 会清理/写 `tmp/audit-modules`、运行重建并重写 candidate evidence/log/checksum，故它不是只读审计命令；本次没有运行它。 |

## 独立执行的只读核验

核心命令和值：

```text
sha256sum fx3_device_analysis/phase2-ufs-e4-20261130/candidate/phase2-ufs-e4.img
92b7126d507fcca16eda5a138f0165c729526a410f0fb16afcb1a2665a11237b  fx3_device_analysis/phase2-ufs-e4-20261130/candidate/phase2-ufs-e4.img
```

另以只读 Python 解析 boot header 与 newc cpio（不落盘），核对三个 boot 段、stock cpio 前缀、metadata/payload、模块逐字节哈希、50 行 load 列表及 cmdline 长度；对 `modules.dep` 以 basename/canonical-name 规则独立遍历依赖闭包，结果为 `50 targets / 50 listed / missing 0 / cycles 0`。另将 E4 `module-hashes.json` 与 pinned first-stage `module-abi-audit.json` 对照：`50/50` 模块哈希相同；该 ABI 审计覆盖 `2559` 个 imports、`0` mismatch、`50/50 module_layout=0x0222dd63`。受控 kernel config 是 `CONFIG_MODVERSIONS=y`、`# CONFIG_MODULE_FORCE_LOAD is not set`；因此 37 个旧 release vermagic 的差异不能单独推导为拒载，CRC/import 审计结果才是本次静态兼容证据。它仍不证明驱动 init 在目标设备现场全部成功。

## 主要未覆盖风险

- E4 `modules.load` 将 50 个模块全部列入 stock init 的 strict 列表；如果任一模块的 `finit_module` 失败且本次没有 first-stage console 容错，Android 12 first-stage 会报错/终止。静态 ABI、dep 闭包和既有自定义 init 运行证据不能代替此路径的一次现场验证。
- 该测试会使用完整 stock init/fstab/AVB 行为；静态保留 AVB key 和 fstab 不等于分区已验证、挂载或 switch_root 成功。
- bootloader 注入参数及 bootconfig 是运行时输入；header cmdline 一致只证明镜像内部字段，不证明最终内核命令行完全相同。

## 参考实现

- [Android 12 libmodprobe.cpp](https://android.googlesource.com/platform/system/core/%2B/refs/tags/android-12.0.0_r10/libmodprobe/libmodprobe.cpp)：cmdline 参数解析、模块名规范化、strict 列表及软依赖加载路径。
- [Android 12 libmodprobe_ext.cpp](https://android.googlesource.com/platform/system/core/%2B/refs/tags/android-12.0.0_r10/libmodprobe/libmodprobe_ext.cpp)：`finit_module` 参数与 `EEXIST` 处理。
- [Android 12 first_stage_init.cpp](https://android.googlesource.com/platform/system/core/%2B/refs/tags/android-12.0.0_r31/init/first_stage_init.cpp)：strict 由 `want_console` 控制，模块失败路径。
- [Android 12 fs_mgr_fstab.cpp](https://android.googlesource.com/platform/system/core/%2B/refs/tags/android-12.0.0_r5/fs_mgr/fs_mgr_fstab.cpp)：fstab suffix/hardware 搜索顺序。
- [Android common 5.15 module loader](https://android.googlesource.com/kernel/common/%2B/refs/tags/android13-5.15-2023-04_r11/kernel/module.c)：`CONFIG_MODVERSIONS` 存在 CRC 时，vermagic 比较忽略 release 字段；本地 controlled config 与 50 模块 ABI 审计提供目标构建的对应证据。

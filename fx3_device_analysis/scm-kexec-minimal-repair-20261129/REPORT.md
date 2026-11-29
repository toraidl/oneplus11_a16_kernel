# SCM/kexec 最小诊断修复离线报告

日期：2026-11-29  
目录：`/home/bruce/kernel_build/fx3_device_analysis/scm-kexec-minimal-repair-20261129/`  
范围：仅离线设计、补丁草稿、私有复制源码、私有 Kbuild、静态 ELF/CRC 审计。未修改共享源码、DT、Kbuild 输出、PROGRESS、旧候选或其他报告；未操作 ADB/fastboot/ARTEMIS/设备；未生成或运行启动镜像/设备 wrapper；未采用新的 SysRq watchdog，未调整恢复策略；未修改 Image 或 EUD。

## 结论

给出一个**有限、可编译、无未决 ABI/链接缺口的离线方案**。它不是生产修复，也不保证设备 bind、SMC 成功、WAITQ 可完成或 reader 可继续。

- 补丁草稿：`patch/qcom-scm-kexec-diag.patch`，SHA-256 `1f3522269cfdde8a8be8e1db53c5ee57d5a890b088c8693554c76c5073bcb090`。
- 私有模块：`build/qcom-scm-diag.ko`，SHA-256 `5f3013f0ede0788be6cede0d44e52fd7a808f5c32e07b67b9b6fed9496b517d3`。
- clean rebuild 已验证复现同一 SHA-256：`5f3013f0ede0788be6cede0d44e52fd7a808f5c32e07b67b9b6fed9496b517d3`。
- 严格 modpost/ELF/CRC 审计通过：86 个 modversion imports，全部 kernel-first 命中，0 peer-only，0 CRC mismatch，0 untracked，0 direct-vmlinux CRC mismatch，0 undefined-not-modversioned；`module_layout` 是唯一“modversioned 但不在 nm -u”的常规特例；`.BTF` 存在。
- 与 stock `qcom-scm.ko` 相比只新增 5 个 imports：`_dev_info`、`register_reboot_notifier`、`unregister_reboot_notifier`、`unregister_restart_handler`、`strcmp`；没有移除 imports。五者在 frozen vmlinux/kernel-first 表中均存在且 CRC 匹配。

## 接口设计与默认行为

### 1. `diag_skip_dload_query`（默认 false）

- 默认 false 时不改变 vendor 的 dload availability 查询策略。
- 显式 `diag_skip_dload_query=1` 时只跳过 probe 前的 `QCOM_SCM_BOOT_SET_DLOAD_MODE` availability 查询；仍解析真实 DT `qcom,dload-mode`，不猜 TCSR 地址，不伪造查询成功，`legacy_dload_method` 保持 false。
- `diag_skip_dload_query=1` 与 `download_mode=1` 冲突时在 module init 返回 `-EINVAL`，使 `finit_module` 可失败；probe 中也保留防御性检查。当前 vendor 编译配置 `CONFIG_QCOM_SCM_DOWNLOAD_MODE_DEFAULT` unset、stock 参数默认 `download_mode=false`，所以目标实验默认不冲突。
- convention 探测仍由 `__get_convention()` 真实执行 ARM64/ARM32/legacy 探测；不硬编码 ARM64。

### 2. `diag_skip_kexec_poweroff_actions`（默认 false）

- 默认 false 时 `qcom_scm_shutdown()` 保持 vendor 策略：继续执行 SDI disable 和 SPMI PMIC arbiter halt。
- 显式为 true 时注册 reboot notifier。只有收到 `SYS_RESTART` 且 command 精确等于 `"kexec reboot"` 时才置一次性状态；随后 shutdown 跳过 `qcom_scm_disable_sdi()` 与 `qcom_scm_halt_spmi_pmic_arbiter()` 并消耗该状态。
- 普通 restart、halt、poweroff notifier 事件会清除该状态，因此普通重启/关机不会被悄悄全面禁用；普通 watchdog/restart 若走 `kernel_restart(NULL)`，不会命中 `"kexec reboot"`。
- 该判别不是生产级语义：内核没有向 reboot notifier 提供不可伪造的 kexec 原因，`LINUX_REBOOT_CMD_RESTART2` 可以传入同名字符串。正规化修复需要核心内核显式传递 shutdown/kexec 原因或提供正式可导出状态；本方案不使用未导出的 `kexec_in_progress`，不新增 undefined 强符号，不硬编码符号地址。
- arm64 `machine_kexec()` 正常不返回，末尾为 `BUG()`；不存在可依赖的“kexec 失败后恢复原 shutdown”路径。这里的 cleanup 是 probe 失败、模块 remove/exit 注销 notifier，以及普通 restart/halt/poweroff 清除一次性状态。

### 3. probe waitq/drvdata/`__scm` 时序修复

补丁无条件做有限生命周期修复（与诊断参数分开）：

- 在第一次 NORMAL SCM 调用前初始化 waitq IDR/spinlock/work 并设置 drvdata，避免 WAITQ 时 `dev_get_drvdata()==NULL` 后直接解引用。
- `__scm` 推迟到所有可失败初始化完成后发布；`qcom,scm-v1.1` IRQ 缺失/请求失败不再留下悬空 readiness。
- probe 失败路径清 drvdata、销毁 waitq IDR、注销已注册 notifier。
- 新增 `.remove`：撤销 `__scm`、注销 reboot/restart notifier、清 drvdata、销毁 IDR。
- `qtee_shmbridge_driver_init()` 失败时注销已注册的 qcom_scm platform driver；模块 exit 调整为 qtee 先卸载、qcom_scm 后卸载、最后关闭 QCPE/HAB 通道，避免 qtee remove 需要先失去的 SCM provider。
- PAS reset ops 改为从 `reset_controller_dev` 反查实例并使用该实例 device，不再依赖提前发布的 `__scm`。

这些是生命周期/失败路径修复，不代表默认 shutdown policy 改变；诊断参数全默认 false 时，vendor 的 dload 查询与 shutdown 固件动作策略仍保留。

## SMC/FAST 位核验

根线程补充属实：`qcom_scm-smc.c` 最终用 `ARM_SMCCC_CALL_VAL()` 编码 type/SMC64/owner/fnid；旧报告中 `0x02000601` 只能视为 owner+fnid 中间组合，不能当最终 a0。证据写入 `evidence/smc-encoding.txt`：

- ARM64 atomic convention probe a0：`0xc2000601`；ARM32：`0x82000601`。
- ARM64 normal dload availability query a0：`0x42000110`；ARM32：`0x02000110`。
- ARM64 atomic shutdown SDI a0：`0xc2000109`；SPMI halt a0：`0xc2000901`。
- legacy `0x410` 是 `SCM_LEGACY_FNID(1,0x10)` command id，不是 SMCCC a0。

## 仍需保持的真实未知

- generic `qcom,scm` 节点没有 `qcom,scm-v1.1` IRQ；若 NORMAL SCM 收到 `QCOM_SCM_WAITQ_SLEEP`，无 IRQ 时 completion 能否完成仍未证明。补丁只消除必然 NULL drvdata 解引用并允许诊断模式避开 probe 的 dload availability 查询，不宣称解决 EL3 永久 hang。
- 离线结果不能保证 live DT 节点存在、driver bind、固件 convention 是 ARM64、SMC 返回成功、reader/FFS/stock restore 可继续。
- shutdown 发生在既有 kmsg dump 后；本报告没有新增任何设备侧可观察证据。
- 跳过 SDI/SPMI halt 只适用于受控 kexec 诊断；它不是生产修复，也不评估 secure watchdog 在 kexec continuation 中的长期语义。

## 编译与配置依据

- frozen Image：`0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d`。
- 精确 vmlinux：`8d05d7468729dbc47466405bed77e94f088495c974ecfc6a5ef17e21c749dfe0`，BuildID `5831ffa9edc619388c9eb58453ed37039b99b189`；私有树中复制该 vmlinux 仅用于正确生成模块 BTF。
- kernel-first `Module.symvers`：`b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f`。
- peer full `Module.symvers`：`925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae`；peer-only fallback 表 SHA-256 `e44e857e5ab4f6969929b347e9b32d3bd4fc1a2323a645387b7e20c6fcdb098c`。
- symvers policy 是 kernel-first，peer 只补充 frozen vmlinux 没有的 module provider；不合并 peer vmlinux 行、不改写 CRC。kernel/peer overlap 有 11 个 CRC 冲突，记录在 `build/symvers-source-manifest.json`；本模块 imports 均未命中这些冲突。
- `common/.config` 污染未用于编译。模块编译使用私有复制的 `out/kona-thinlto/msm-kernel` Kbuild 输出；`.config` SHA-256 `1be9c51b559fc69d0110954ddebfc6e0996b2ea74f973a3754538c4d16212ec1`，`include/config/auto.conf` SHA-256 `0c31bcfba46d6fe0fa5f0099e2d4dd5f5de635af9a817f1894259ad03181310d`。
- 配置绑定分开：精确 core IKCONFIG 的 `CONFIG_POWER_RESET_MSM` unset 只说明 core Image 配置；实际 vendor `qcom-scm.ko` 编译配置是 `CONFIG_QCOM_SCM=m`、`CONFIG_POWER_RESET_MSM=m`、`CONFIG_QTEE_SHM_BRIDGE=y`、`CONFIG_QCOM_SCM_DOWNLOAD_MODE_DEFAULT` unset、无 `CONFIG_QCOM_SCM_HAB`。
- 工具链：Android clang-r450784e，clang 14.0.7，`ARCH=arm64 LLVM=1 LLVM_IAS=1`。

## 精确 rebuild 命令

```sh
bash /home/bruce/kernel_build/fx3_device_analysis/scm-kexec-minimal-repair-20261129/build/rebuild.sh
```

脚本会校验 frozen inputs，必要时在任务目录内复制私有 Kbuild 输出，准备 kernel-first/peer-only symvers，执行 clean module rebuild，并重新运行审计。已运行一次 clean rebuild 验证：前后 `qcom-scm-diag.ko` SHA-256 完全相同。关键 make 命令为：

```sh
make -C /home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel \
  O=/home/bruce/kernel_build/fx3_device_analysis/scm-kexec-minimal-repair-20261129/build/kbuild-out \
  M=/home/bruce/kernel_build/fx3_device_analysis/scm-kexec-minimal-repair-20261129/source/qcom-scm \
  ARCH=arm64 LLVM=1 LLVM_IAS=1 \
  KBUILD_EXTRA_SYMBOLS=/home/bruce/kernel_build/fx3_device_analysis/scm-kexec-minimal-repair-20261129/build/peer-only.Module.symvers \
  modules
```

## 审计摘要

完整机器可读结果：`audit/qcom-scm-abi-audit.json`；原始证据：`audit/modversions.raw.txt`、`audit/undefined.nm.txt`。

| 项 | 结果 |
|---|---:|
| modversion imports | 86 |
| kernel-first imports | 86 |
| peer-only imports | 0 |
| CRC mismatches | 0 |
| untracked imports | 0 |
| direct vmlinux CRC mismatches | 0 |
| undefined-not-modversioned | 0 |
| modversioned-not-undefined | 仅 `module_layout` |
| `.BTF` | present |
| stock 相比新增 imports | `_dev_info`, `register_reboot_notifier`, `unregister_reboot_notifier`, `unregister_restart_handler`, `strcmp` |
| stock 相比移除 imports | 无 |

## 交付物

- `REPORT.md`：本报告。
- `design/DESIGN.md`：短设计。
- `patch/qcom-scm-kexec-diag.patch`：补丁草稿。
- `build/qcom-scm-diag.ko`：离线私有模块。
- `build/rebuild.sh`：可重复私有 rebuild。
- `build/build-final.log`、`build/rebuild-verify.log`：编译/复现日志。
- `build/symvers-source-manifest.json`：kernel-first/peer fallback 冲突与筛选证据。
- `audit/qcom-scm-abi-audit.json`、`audit/audit-summary.txt`、`audit/modversions.raw.txt`、`audit/undefined.nm.txt`：严格 ELF/CRC 审计。
- `evidence/`：输入/输出 SHA、配置、SMC 编码、reboot/kexec 路径、参数默认值、patched probe/shutdown 行号证据。
- `SHA256SUMS.txt`：交付物哈希清单。

所有结果只称为离线构建与静态审计通过；不做任何设备侧保证。

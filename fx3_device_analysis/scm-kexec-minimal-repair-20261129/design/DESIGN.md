# SCM/kexec 最小诊断修复设计（离线）

日期：2026-11-29  
范围：仅离线源码设计、补丁草稿、私有 Kbuild 与静态审计。不触碰共享源码/DT/Image/EUD，不做 ADB/fastboot/ARTEMIS/设备操作，不新增 SysRq 看门狗，不调整恢复策略。

## 输入边界

- frozen Image：SHA-256 `0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d`。
- 精确 vmlinux：`oneplus11_a16/kernel_platform/common/vmlinux`，BuildID `5831ffa9edc619388c9eb58453ed37039b99b189`。
- kernel-first exports：`common/Module.symvers` SHA-256 `b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f`。
- peer fallback exports：`out/kona-thinlto/msm-kernel/Module.symvers` SHA-256 `925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae`。
- `common/.config` 已污染，不作为模块编译配置；精确 core IKCONFIG 只用于 core 行为证据。vendor `qcom-scm.ko` 的实际编译配置绑定 `out/kona-thinlto/msm-kernel/.config/auto.conf`：`CONFIG_QCOM_SCM=m`、`CONFIG_POWER_RESET_MSM=m`、`CONFIG_QCOM_SCM_DOWNLOAD_MODE_DEFAULT` unset、`CONFIG_QTEE_SHM_BRIDGE=y`、无 `CONFIG_QCOM_SCM_HAB`。core IKCONFIG 中 `CONFIG_POWER_RESET_MSM` unset 不否定 vendor module 配置为 `m`；二者必须分开引用。

## 目标 1：诊断模式跳过 dload availability 查询

新增 `diag_skip_dload_query` bool module parameter，默认 `false`，只可在 `finit_module` 参数中显式启用。

- 默认 `false`：保留 vendor 现有 dload availability 查询路径。
- 显式 `true`：只跳过 `QCOM_SCM_BOOT_SET_DLOAD_MODE` availability 查询；仍解析真实 DT `qcom,dload-mode`（本实验节点不提供、也不猜 TCSR 地址），不伪造查询成功，`legacy_dload_method` 保持 false。
- `diag_skip_dload_query=1` 与 `download_mode=1`（或编译默认导致的 true）冲突时在 module init 直接 `-EINVAL` 拒绝加载（probe 中也保留防御性检查），因为此时跳过查询会使 download-mode 语义不可证。
- convention 探测仍执行真实 SMC：跳过后 probe 后段调用 `__get_convention()`，由 ARM64/ARM32/legacy 的真实返回决定；不硬编码 ARM64。

## 目标 2：仅 kexec shutdown 跳过最终 poweroff 动作

新增 `diag_skip_kexec_poweroff_actions` bool module parameter，默认 `false`，只可在 `finit_module` 参数中显式启用。

- 默认 `false`：`qcom_scm_shutdown()` 保持 vendor 行为，继续无条件执行 SDI disable 与 SPMI PMIC arbiter halt。
- 显式 `true`：注册一个 reboot notifier。只有在 notifier 收到 `SYS_RESTART` 且 command 字符串精确等于 `"kexec reboot"` 时，才设置本设备的一次性状态；随后的 `qcom_scm_shutdown()` 跳过 `qcom_scm_disable_sdi()` 与 `qcom_scm_halt_spmi_pmic_arbiter()`，并消耗该状态。任何普通 restart、halt、poweroff notifier 事件都会清除该状态，因此普通重启/关机不会被悄悄全面禁用。
- 该方案使用已导出的 `register_reboot_notifier` / `unregister_reboot_notifier` 与 `strcmp`；不读取未导出的 `kexec_in_progress`，不新增 undefined 强符号，不硬编码符号地址。
- 诊断限制：内核没有给 reboot notifier 传递不可伪造的 kexec 原因；`LINUX_REBOOT_CMD_RESTART2` 用户也可传入完全相同字符串 `"kexec reboot"`。因此这不是生产级 kexec 判别，只是受控 init 环境中的显式诊断接口。正规化修复应由核心内核显式传递 shutdown/kexec 原因（或提供可导出的正式状态/ notifier 语义），而不是靠字符串匹配。
- arm64 `machine_kexec()` 正常不返回，返回路径末尾为 `BUG()`；不存在可依赖的“kexec 失败后恢复旧内核并清理 shutdown”路径。这里的 cleanup 指 probe 失败、模块 remove/exit 时注销 notifier，以及普通 restart/halt/poweroff 事件清除一次性状态。

## 目标 3：waitq/drvdata/`__scm` 时序

补丁做有限的本地时序修复：

1. probe 一开始初始化 `waitq.idr_lock`、`waitq.idr`、`waitq.scm_irq_work`，并在任何 NORMAL SCM 调用之前设置 `platform_set_drvdata()`；这样 dload availability 查询若收到 WAITQ，`dev_get_drvdata() -> qcom_scm_lookup_wq()` 不再必然 NULL 解引用。
2. 所有 probe 失败路径清 drvdata 并注销已注册 notifier；`__scm` 推迟到所有可失败初始化完成后发布，避免 `qcom,scm-v1.1` IRQ 缺失/请求失败时留下悬空全局 readiness。
3. `.remove` 中撤销 `__scm`、注销 reboot/restart notifier、清 drvdata；这修正模块 unload/remove 清理，不改变在线默认行为。
4. PAS reset ops 改为使用 `reset_controller_dev` 反查本实例并传递其 device，不再依赖提前发布的 `__scm`；这使 reset controller 注册与全局 readiness 解耦。

真实未知保留：generic `qcom,scm` 节点没有 `qcom,scm-v1.1` IRQ。若 NORMAL 调用收到 `QCOM_SCM_WAITQ_SLEEP`，没有 IRQ 时 completion 能否由其它 wake/ack 路径完成是未证明的；本设计不宣称解决 EL3 永久 hang，也不新增恢复策略。诊断模式跳过的是本次 probe 的 dload availability 查询，不是宣称所有 WAITQ/EL3 hang 消失。

## SMC/FAST 位勘误

`qcom_scm-smc.c` 用 `ARM_SMCCC_CALL_VAL(type, calling_convention, owner, SCM_SMC_FNID(svc,cmd))` 编码 a0。报告中的 `0x02000601` 只是 owner+fnid 的中间组合，不是最终 a0。对本 ARM64 目标：

- convention 探测是 atomic：`type=FAST (bit31)`，`SMC64 (bit30)`，`owner=SIP (2<<24)`，`fnid=0x0601`，实际 a0 为 `0xc2000601`；ARM32 探测为 `0x82000601`。
- dload availability 是 NORMAL：ARM64 实际 a0 为 `0x42000110`；ARM32 为 `0x02000110`。legacy fnid `0x410` 是 legacy command buffer id，不应当作 SMCCC a0。
- shutdown 两个 atomic 调用在 ARM64 下实际 a0：SDI `0xc2000109`，SPMI halt `0xc2000901`（若固件/探测选择 ARM32，则分别是 `0x82000109`/`0x82000901`）。

## 交付判断

此方案不需要核心内核新增导出，不需要未知 layout，不需要改 Image/EUD；新增 imports 均为 frozen vmlinux 已导出符号。因此可以进入私有复制源码 + 私有 Kbuild 编译与严格静态审计。即便编译和 CRC 全通过，结果仍只称“离线可链接/imports 匹配”，不保证 bind、SMC 成功、WAITQ 可完成或 reader 可继续。

# SCM/kexec 最小诊断修复 v2 设计（离线、受限）

日期：2026-11-29  
目录：`/home/bruce/kernel_build/fx3_device_analysis/scm-kexec-minimal-repair-v2-20261129/`  
边界：仅私有源码、私有 Kbuild、静态 ELF/CRC 审计和 host 侧抽象生命周期验证。未修改 v1、共享源码、DT/Kbuild/Image/PROGRESS 或其他候选；未操作设备/ADB/fastboot/ARTEMIS；未打 boot 镜像或 wrapper；未授权设备启动。

## 输入与诊断范围

冻结输入：Image `0ff4cfba...de0d`、vmlinux `8d05d746...dfe0`（BuildID `5831ffa9edc619388c9eb58453ed37039b99b189`）、kernel-first `Module.symvers` `b728e000...a90f`、peer full symvers `925ddca2...1512ae`。`common/.config` 已污染且不复制、不使用；实际编译配置来自私有复制的 vendor msm-kernel 输出：`CONFIG_QCOM_SCM=m`、`CONFIG_POWER_RESET_MSM=m`、`CONFIG_QTEE_SHM_BRIDGE=y`、download-mode 默认 unset。

两个诊断参数仍默认 false。任一诊断参数显式为 true 时，只接受**精确单 compatible** 的 generic `qcom,scm` 节点；`qcom,scm-v1.1`、平台专用 compatible、带 fallback 列表或非 firmware 节点都以 `-EINVAL` 拒绝。这样 v2 不伪称修复全平台默认生命周期；base lifecycle 修复仍按源码实现，但诊断 readiness 只针对该受控 generic 路径。

## lifecycle 修复

1. probe 一开始就初始化 drvdata、WAITQ IDR/spinlock/work、reset rwsem；v1.1 在第一次可能 WAITQ 的 normal SCM availability 查询前请求 IRQ。
2. `qcom_scm_call()` 与 `_noretry` 纳入 sleepable normal-SCM lifecycle read gate。teardown 先关闭新调用，再唤醒 WAITQ sleeper，最后 drain；atomic 调用不能睡 rwsem，只保留 close 后 `-ENODEV` 防线，其主要来源（restart/reboot notifier）由对应 unregister 同步语义停止。
3. reset controller 改为非 devm 注册并显式注销；reset callback 由实例 rwsem drain，`owner=THIS_MODULE` 让 reset core 的消费者持有模块引用。reset 发布推迟到 restart/reboot 注册等后续可失败步骤之后，避免 probe 失败时已公开 reset 后再失败。
4. 统一 teardown 顺序：撤销 `__scm` readiness → close normal lifecycle → unregister reboot/restart → unregister reset → WAITQ reject/wake → reset drain → normal-SCM drain → `devm_free_irq()` → `cancel_work_sync()` → clear drvdata → `idr_destroy()`。
5. WAITQ lookup 在 teardown 后返回 `-ENODEV`；SMC WAITQ sleep 被 teardown 唤醒后不发送 RESUME，而返回 `-ENODEV`；`dev_get_drvdata()==NULL` 也显式拒绝。
6. 不在 `idr_lock` 内等待 work、rwsem、normal SMC 或 completion。锁顺序为 reset-read → lifecycle-read → SCM mutex/WAITQ；teardown 以相同顺序 drain，避免锁反向。

## qtee 边界

保留模块 exit 中 qtee 先退出、qcom_scm platform driver 后撤销、QCPE/HAB 最后关闭的顺序。`qtee_shmbridge_driver_init()` 若本身返回注册错误，`qcom_scm_init()` 会 unregister qcom driver，从而走上述 normal remove。qtee probe 硬失败的现有内部路径会释放 genpool/DMA/pages；本任务不重设计 qtee enable/disable 策略，也不扩大 unrelated 功能改造。

## 诊断参数语义

- `diag_skip_dload_query=false` 默认保留 vendor availability query。显式 true 只跳过 pre-probe BOOT/SET_DLOAD_MODE availability query，不伪造地址或成功。
- `diag_skip_kexec_poweroff_actions=false` 默认保留 shutdown 的 SDI disable 与 SPMI halt。显式 true 仅在 reboot notifier 收到 `SYS_RESTART` 且 command 精确为 `"kexec reboot"` 时 arm 一次性跳过；普通 restart/halt/poweroff 清除该状态并保留 vendor 行为。
- 字符串匹配只称诊断，不是不可伪造 kexec identity；不引用未导出的 `kexec_in_progress`、不假地址、不强 undefined。

## SMC 编码勘误

availability query 的 `desc.svc=INFO`、`desc.cmd=IS_CALL_AVAIL`。ARM64 NORMAL 的 a0 是 `0x42000601`，ARM32 是 `0x02000601`；被查询目标 BOOT/SET_DLOAD_MODE 的 owner+fnid `0x02000110` 是 `desc.args[0]`，由 `qcom_scm-smc.c` 放入寄存器 a2，不是 a0。只有直接调用 SET_DLOAD_MODE 才在 ARM64 NORMAL/atomic 得到 a0 `0x42000110`/`0xc2000110`。完整推导见 `evidence/smc-encoding.txt`。

## 仍不声明的事项

- 不声明设备 bind、SMC 成功、generic 无 IRQ 时所有 WAITQ 都可完成、reader/FFS/restore 可继续。
- 不声明生产级 kexec 判别或全平台 v1.1 默认生命周期完全修复；v1.1 `.shutdown` 的 IRQ/work teardown 也不纳入本候选认证范围。受控 exact generic 节点无 v1.1 IRQ 可调度该 work，且 v1.1 诊断模式被拒绝。
- 不改变 SMC retry、SysRq、watchdog、恢复策略，不运行 clean 全 Image build。

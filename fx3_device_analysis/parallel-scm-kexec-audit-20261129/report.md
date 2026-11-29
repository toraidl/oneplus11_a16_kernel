# Find X3 (kona / PEDM00) — SCM-only probe 与 kexec shutdown 精确审计

日期：2026-11-29  
范围：纯离线源码 / 配置 / 既有采集复用。**没有** ADB / fastboot / ARTEMIS / 设备访问，**没有**构建、打包、加载、启动，**没有**修改共享源码、DT、PROGRESS 或任何现有候选。  
本目录之外未写文件。未创建子代理。

证据等级：

- **[R]** 既有实机采集 / 已验收运行时证据（引用 capture SHA）。
- **[S]** 源码 / 配置 / 二进制 / 构建产物静态确定。
- **[I]** 由 [S] 推出的强条件预测（条件写明）。
- **[U]** 未观察，必须由下一候选的有界实验回答。

已接受主线程勘误，不重审：静态 DT 缺 `qcom,scm` 节点只证明“当前静态输入没有 provider”，不等于运行时 `__scm` 必为 NULL；EUD 与 HS PHY 没有 Linux 独占 resource 冲突；EUD `clocks=<&gcc 42>` 是 5.15 空槽、不猜替代 clock；module/vermagic 旧差异已有解释，不再作为失败证据。本报告只回答尚未解决、会影响下一 SCM-only 实验的精确问题。

---

## 0. 给主线程的提前结论（影响 SCM-only 恢复链）

1. **只加 `/firmware/qcom_scm { compatible = "qcom,scm"; }` 足以让 vendor `qcom_scm` 驱动 bind，但不是“无副作用”。**  
   `qcom_scm_probe()` 在 `__scm` 赋值**之前**至少会执行一次 `QCOM_SCM_SVC_INFO/QCOM_SCM_INFO_IS_CALL_AVAIL` 查询（用于 `QCOM_SCM_BOOT_SET_DLOAD_MODE` 可用性）；原因是 `CONFIG_POWER_RESET_MSM=m` 使 `is_dload_enabled()` 恒为真，而节点没有 `qcom,dload-mode`。这次调用是 NORMAL（可睡眠）路径，带 EBUSY 重试、WAITQ 等待、以及 legacy 的 `is_complete` 无界轮询，并存在一个 `platform_set_drvdata()` 尚未设置时的 WAITQ NULL 解引用条件。**[S]/[I]**
2. **如果 SCM 在 live DT 中 bind 成功，当前 kexec 路径确定会执行 `qcom_scm_shutdown()`。**  
   `kernel_kexec()` → `kernel_restart_prepare("kexec reboot")` → `device_shutdown()` → platform bus `platform_shutdown()` → `drv->shutdown`。`CONFIG_KEXEC_JUMP` 未编译，所以不存在“preserve_context 跳过 device_shutdown”的分支。**[S]**
3. **`qcom_scm_shutdown()` 无条件调用 `qcom_scm_disable_sdi()` 和 `qcom_scm_halt_spmi_pmic_arbiter()`**，之后才按 `download_mode` 条件清 dload；`download_mode=0`，所以 dload 写被跳过。`halt_spmi_pmic_arbiter()` 在 stock 4.19 只在真正 restart/poweroff、PS_HOLD 将降下之前调用；kexec 不降 PS_HOLD、也不复位 SoC，这是语义错配。它**可能**改变 reader 看到的 SPMI/PMIC 状态，但本任务不声称会或不会破坏 reader。**[S]/[I]**
4. **reader 不会继承这个 DT 节点。**  
   frozen 5.15 Image 的 `of_kexec_alloc_and_setup_fdt()` 被改成无条件使用嵌入的 stock boot FDT（`fx3_stock_fdt`，`drivers/of/kexec.c:281-313`）；既有审计显示 stock/effective DT 中 `qcom,scm` 命中 0。因此 reader 的 stock 平台 `qcom_scm` 驱动不会 bind（stock old SCM library 仍按 stock 正常初始化），也不会在 reader 侧产生同样的 shutdown/halt。**[S]/[I]**（嵌入的 1.11 MB blob 未在本轮重新逐字节扫描；结论来自源码固定路径 + 既有 effective/stock DT 计数。）
5. **panic 路径与 kexec 路径必须分开，并注意 init 会清 `panic_on_oops`：**  
   精确 Image 是 `CONFIG_PANIC_ON_OOPS=y`、`CONFIG_PANIC_TIMEOUT=-1`，5.15 cmdline 含 `reboot=panic_warm`。当前 init 在 `qcom-scm.ko` 加载后、pdc 之前把 `/proc/sys/kernel/panic_on_oops` 写成 `0`（`init_kexecfull.c:510-511`）。因此：
   - qcom_scm probe 在写 0 **之前**，若 oops 仍按 `panic_on_oops=1` 或 PID1 死亡进入 panic；panic_timeout=-1 ⇒ 立即 `emergency_restart()`，`panic_reboot_mode=WARM`。
   - 写 0 之后，**非 init 子进程**（例如 pdc 的 clone 子进程，`init_kexecfull.c:514-522`）的 oops 不再触发全局 panic，这是现有的 crash 隔离；PID1 自身的致命 oops 仍会 "Attempted to kill init" panic。
   - 若 SCM 已 bind，`qcom_scm_do_restart`（优先级 130）会在 PSCI（129）之前调用 `QCOM_SCM_SVC_OEM_POWER/QCOM_SCM_OEM_POWER_REBOOT`。**panic 路径不执行 `device_shutdown()`，所以不执行 shutdown 里的 halt。** **[S]**
6. **最小可审方案仍存在不可自动恢复的“probe 纯 hang”风险。**  
   `finit_module` 的 probe 在 PID 1 上下文同步执行；若 probe 在 EL3/mutex 中永久不返回，PID 1 持有 device_lock。现有 170 s wdchild（`init_kexecfull.c:484`）用的是 `reboot(RESTART)`，会进入 `device_shutdown()` 的 `wait_for_device_probe()` / device_lock 而再次阻塞；而且 qcom-scm 在 `:509` 加载时 `/proc` 尚未 mount（`:510`）。qcom_scm probe 的 oops 发生在 init 写 `panic_on_oops=0` 之前（`:511`），仍有 `panic_on_oops=1 + panic_timeout=-1` 自动复位；PID1 的致命 oops 也仍会 panic。**纯 hang 没有 oops，不会触发这条路径。** 设计上应把 `/proc` mount 提前、加一个 45 s child 写 `/proc/sysrq-trigger` 的 `b`（`emergency_restart`，跳过 device_shutdown），而不是 `reboot(RESTART)`。**[S]/[I]**

---

## 1. `qcom_scm_probe()` 的固件调用：`__scm` 赋值前 / 后

源码：`/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/firmware/qcom_scm.c`（SHA-256 `edcb2ae8…f52f9`）。  
`__scm = scm; __scm->dev = &pdev->dev;` 在 **`3147-3148`**。

### 1.1 probe 顺序（只列会影响固件/状态的步骤）

| # | 行 | 动作 | 固件调用? | 条件 |
|---:|---:|---|---|---|
| 1 | 3068-3070 | `devm_kzalloc(scm)` | 否 | 总是 |
| 2 | 3077-3086 | `is_dload_enabled()` → `qcom_scm_find_dload_address()`；无地址时 `__qcom_scm_is_call_available(BOOT, SET_DLOAD_MODE)` | **是（关键）** | `CONFIG_POWER_RESET_MSM=m` ⇒ 恒真；节点无 `qcom,dload-mode` |
| 3 | 3090-3127 | `devm_clk_get("core"/"iface"/"bus")` | 否 | `qcom,scm` match data 为 0，缺 clocks 时 `-ENOENT` 被当 NULL |
| 4 | 3129-3134 | `devm_reset_controller_register()` | 否 | 总是；不要求 `#reset-cells` |
| 5 | 3137-3139 | `clk_set_rate(scm->core_clk, INT_MAX)` | 否 | NULL clock 返回 0（`clk.c:2443-2448`） |
| 6 | 3141-3143 | `dma_set_mask_and_coherent(64)` | 否 | 64-bit mask 在 direct DMA 下 `dma_supported` 返回 1（`direct.c:516-527`） |
| 7 | 3145 | `platform_set_drvdata(pdev, scm)` | 否 | **在 dload 查询之后** |
| 8 | **3147-3148** | **`__scm = scm; __scm->dev = &pdev->dev;`** | 否 | **readiness 分界** |
| 9 | 3169-3170 | `__qcom_scm_init(); __get_convention();` | **否（本配置）** | HAB 编译关闭；convention 已在步骤 2 缓存 |
| 10 | 3172-3174 | `register_restart_handler()` | 否 | 总是 |
| 11 | 3181-3182 | `if (download_mode) qcom_scm_set_download_mode(FULLDUMP,0)` | 否 | `download_mode=0`，跳过 |

**结论：** 在 `__scm` 赋值**前**，probe 有 1–2 次 convention SMC（ARM64，失败再 ARM32）＋ 1 次 dload availability 查询；在 `__scm` 赋值**后**，probe 没有固件调用（HAB stub、convention 已缓存、dload 写跳过）。**[S]**

### 1.2 `__get_convention()`（`qcom_scm.c:139-204`）

- 入口：`qcom_scm_convention == UNKNOWN` 才探测；否则返回缓存。
- ARM64 探测：`__scm_smc_call(NULL, desc, ARM64, &res, true)`，`true == QCOM_SCM_CALL_ATOMIC`（enum 值 1）→ FAST SMC。
- 服务：`QCOM_SCM_SVC_INFO=0x06`，`QCOM_SCM_INFO_IS_CALL_AVAIL=0x01`；`SCM_SMC_FNID(0x06,0x01)=0x0601`，owner `ARM_SMCCC_OWNER_SIP=2` ⇒ a0 `0x02000601`（FAST/SMC64 位为 0）。
- `res.result[0] == 1` ⇒ ARM64；否则 ARM32 再试；否则 LEGACY。
- 实现：`qcom_scm-smc.c:34-57` `__scm_smc_do_quirk()`：HAB 关闭时走 `arm_smccc_smc_quirk()`；`res->a0 == QCOM_SCM_INTERRUPTED(1)` 时**无界重试**。
- 返回处理：只比较 `res.result[0]==1`；失败不返回错误，固定回退 LEGACY。

### 1.3 dload availability 查询（`qcom_scm.c:285-314`）

- 条件：`is_dload_enabled()` 为真且 `qcom_scm_find_dload_address()` 返回 0 且 `dload_mode_addr==0`。本节点无 `qcom,dload-mode`，所以成立。
- 服务：`QCOM_SCM_SVC_BOOT=0x01`，`QCOM_SCM_BOOT_SET_DLOAD_MODE=0x10`。
  - SMC fnid：`0x0110`；SIP owner ⇒ 查询参数 `0x02000110`。
  - legacy fnid：`SCM_LEGACY_FNID(1,0x10)=0x410`。
- 调用类型：`qcom_scm_call()` → NORMAL（可睡眠），不是 atomic。
  - ARM64/32：`scm_smc_call(..., QCOM_SCM_CALL_NORMAL)` → mutex → `scm_smc_do_quirk()`。
    - `QCOM_SCM_V2_EBUSY(-12)`：最多 `QCOM_SCM_EBUSY_MAX_RETRY=20` 次，每次 `msleep(30)`（约 600 ms 上限）。
    - `QCOM_SCM_WAITQ_SLEEP(2)` / `QCOM_SCM_WAITQ_WAKE(3)`：先 `dev_get_drvdata(dev)`；**此时 drvdata 尚未设置（`platform_set_drvdata` 在 3145）**，返回 NULL，`qcom_scm_lookup_wq(NULL,…)` 解引用 `scm->waitq` ⇒ NULL 解引用/oops 条件。**[S]/[I]**
    - SLEEP 后 `wait_for_completion(wq)`；WAKE 走 ack 路径。
    - `QCOM_SCM_INTERRUPTED(1)`：`__scm_smc_do_quirk` 无界重试。
  - LEGACY：`scm_legacy_call()` → `scm_legacy_call_atomic` 不是此路径；非 atomic 版本在 `qcom_scm-legacy.c:174-177` 有 `do { dma_sync… } while (!rsp->is_complete);` **无界轮询**。
- 返回处理：`ret ? false : !!res.result[0]`，结果只写入 `scm->legacy_dload_method`；失败被吞掉，不阻止 probe。
- 该查询 **在 `__scm` 赋值之前**，但使用 `dev=&pdev->dev`，不需要 `__scm`；不会因 `__scm==NULL` 直接解引用。

### 1.4 `__qcom_scm_init()`（`qcom_scm-smc.c:298-312`）

- `scm_qcpe_hab_open()`。
- 本模块构建没有 `CONFIG_QCOM_SCM_HAB`（vendor auto.conf 无此项；`qcom-scm.ko` import 审计 81 个 import、0 peer、无 habmm 符号），`qcom_scm_hab.h` 走 `-EOPNOTSUPP` inline stub。
- `if (ret != -EOPNOTSUPP)` 为假 ⇒ `hab_calling_convention` 保持 false ⇒ 所有调用走 SMC，不走 HAB。**没有 HVC 分支**；`qcom_scm` 只调用 `arm_smccc_smc_quirk`。
- 实际构建证据：exact dist 的 `out/kona-thinlto/msm-kernel/Module.symvers` 明确列出 `qcom_scm_disable_sdi` / `qcom_scm_halt_spmi_pmic_arbiter` / `qcom_scm_io_readl` / `qcom_scm_io_writel` 由 `drivers/firmware/qcom-scm` 导出，CRC 分别为 `0x34a9f581` / `0x117f115a` / `0x4e2e74c1` / `0x1de67f9b`；同一文件没有 `scm_qcpe_hab_open` / `scm_call_qcpe` / habmm 符号。这证明 dist `qcom-scm.ko` 是 vendor 变体（含 shutdown 的两个调用、HAB 关闭），不是 GKI common 变体。**[S]**

### 1.5 readiness / NULL 条件

`__scm` 非 NULL 的充分条件：probe 到达 3147 且之后返回 0。可能失败的静态点：

| 点 | 结果 | 可观察性 |
|---|---|---|
| dload 查询 hang（EL3 不返回 / legacy `is_complete` 不置位 / WAITQ sleep） | probe 不返回，`__scm==NULL` | 无后续日志；只能靠 watchdog/复位 |
| dload 查询 WAITQ 且 drvdata NULL | oops（`panic_on_oops=1` ⇒ 立即 WARN/panic/reset） | 可能无 capture |
| `qcom_scm_find_dload_address()` 返回 <0 | probe 返回错误，`__scm==NULL` | 仅在节点有非法 `qcom,dload-mode` 时；本节点无 |
| `dma_set_mask_and_coherent(64)` 返回错误 | probe 返回 `-EIO`，`__scm==NULL` | 无 dev_err；只能看 driver symlink |
| reset controller 注册失败 | probe 返回错误，`__scm==NULL` | 无 dev_err；只能看 driver symlink |
| 上述都通过 | `__scm` 设置；driver bind | `/sys/bus/platform/devices/<动态名>/driver` 存在 |

**module load rc=0 不代表 probe 成功**：`finit_module` 只代表 `qcom_scm_init()` 的 `platform_driver_register()` 返回；probe 同步执行但失败不改变 module rc。必须用 bus 的 driver symlink 作为 gate。

---

## 2. `qcom_scm_shutdown()` 与当前 kexec / restart / panic 路径

源码：`qcom_scm.c:3187-3195`

```c
static void qcom_scm_shutdown(struct platform_device *pdev)
{
	idr_destroy(&__scm->waitq.idr);
	qcom_scm_disable_sdi();
	qcom_scm_halt_spmi_pmic_arbiter();
	/* Clean shutdown, disable download mode to allow normal restart */
	if (download_mode)
		qcom_scm_set_download_mode(QCOM_DOWNLOAD_NODUMP, 0);
}
```

驱动注册：`.shutdown = qcom_scm_shutdown`（3234）；match `{ .compatible = "qcom,scm" }`（3221）。

### 2.1 kexec 路径是否执行 shutdown：会

| 层 | 证据 |
|---|---|
| `SYS_reboot(LINUX_REBOOT_CMD_KEXEC)` | `kernel/reboot.c:385-387` → `kernel_kexec()` |
| `kernel_kexec()` | `kernel/kexec_core.c:1170-1184`：`kexec_in_progress=true; kernel_restart_prepare("kexec reboot"); … machine_shutdown();` |
| `kernel_restart_prepare()` | `kernel/reboot.c:77-83`：`blocking_notifier_call_chain(...SYS_RESTART...); system_state=SYSTEM_RESTART; usermodehelper_disable(); device_shutdown();` |
| `device_shutdown()` | `drivers/base/core.c:4523-4578`：反向遍历 devices_kset；`if (dev->bus && dev->bus->shutdown) dev->bus->shutdown(dev);` |
| platform bus | `drivers/base/platform.c:1419-1430,1454-1461`：`platform_shutdown()` 取 `to_platform_driver(_dev->driver)`，`if (drv->shutdown) drv->shutdown(dev);` |
| `qcom_scm` | 只有 `dev->driver` 非 NULL（已 bind）且 `drv->shutdown` 非 NULL 才调用；当前 baseline 未 bind，所以今天不调用；加节点并 bind 后调用。 |
| `CONFIG_KEXEC_JUMP` | 精确 IKCONFIG 未设置；`kernel_kexec` 的 `preserve_context` 分支不编译。即便编译，`kexec_file_load` 也不设置 preserve_context。 |

**结论：如果 SCM 在 live DT 中 bind 成功，SCM-only 候选的 kexec 一定会进入 `qcom_scm_shutdown()`。** 这是相对今天 29 模块 baseline 的**新增**行为；如果节点被 bootloader 丢弃或 probe 失败，则不会 bind、也不会执行该 shutdown。

### 2.2 三个分支分开

| 分支 | 是否 `device_shutdown` | 是否 `qcom_scm_shutdown` | 是否 `qcom_scm_do_restart` | 备注 |
|---|---|---|---|---|
| **kexec** (`LINUX_REBOOT_CMD_KEXEC`) | 是 | 是 | **否**（`machine_restart`/`do_kernel_restart` 不在 kexec 路径） | `machine_shutdown` 只停非 boot CPU；SoC 不复位 |
| **普通 restart** (`LINUX_REBOOT_CMD_RESTART`) | 是 | 是 | 是；`reboot_mode` 默认 `REBOOT_COLD=0`，`qcom_scm_custom_reset_type=QCOM_SCM_RST_NONE` ⇒ no-op；随后 PSCI handler（prio 129）复位 | SoC 复位，halt 后紧接复位，接近 stock 语义 |
| **panic/oops**（显式 panic 或 PID1 致命 oops；`panic_timeout=-1`，`reboot=panic_warm`） | **否**（`emergency_restart` → `machine_restart`） | **否** | 是；`panic.c:408-410` 把 `reboot_mode=panic_reboot_mode=REBOOT_WARM`；若 SCM 已 bind，`qcom_scm_do_restart` 先发 `OEM_POWER_REBOOT`，再 PSCI | 没有 halt；但新增一个 OEM reboot 固件调用。注意 init 在 qcom-scm 加载后写 `panic_on_oops=0`；之后只有 PID1 致命 oops/显式 panic 走此路径，普通子进程 oops 不 panic |

> poweroff 也走 `kernel_shutdown_prepare()` → `device_shutdown()`；halt 在 poweroff 语义上合理。**kexec 是唯一“执行 shutdown 但不降 PS_HOLD、不复位 SoC”的分支。**
>
> 顺序差异：stock 的 halt 在 `machine_restart` 里、`syscore_shutdown` 之后；5.15 `qcom_scm_shutdown` 的 halt 在 `device_shutdown` 里、`syscore_shutdown` 之前。normal restart 仍会紧接复位；kexec 没有 `syscore_shutdown`，halt 直接留到 reader。

> 5.15 cmdline 见 `../usbpd-pdphy-iio-live-gate-20261129/candidate/cmdline.txt`：含 `reboot=panic_warm`，不含 `panic=`；精确 IKCONFIG `CONFIG_PANIC_TIMEOUT=-1`，所以 panic 默认立即复位。bootloader 是否追加 `panic=` 需在下一候选 dump `/proc/cmdline` 确认。**[U]**

### 2.3 两个 shutdown 固件调用逐项

| 调用 | 服务/命令 | SMC fnid / legacy fnid | owner | 类型 | 返回处理 | stock 4.19 对应 |
|---|---|---|---|---|---|---|
| `qcom_scm_disable_sdi()` (`qcom_scm.c:467-483`) | `SVC_BOOT=0x01` / `BOOT_WDOG_DEBUG_PART=0x09` | `0x0109` / `0x409` | SIP | atomic | `ret` 非 0 时 `pr_err("Failed to disable secure wdog debug")`；否则静默 | `msm-poweroff.c:492-506` `scm_disable_sdi()` 同一服务/命令；stock probe 在 `!download_mode` 时调用（`:810-812`） |
| `qcom_scm_halt_spmi_pmic_arbiter()` (`qcom_scm.c:965-980`) | `SVC_PWR=0x09` / `IO_DISABLE_PMIC_ARBITER=0x01` | `0x0901` / `0x2401` | SIP | atomic | `ret` 非 0 时 `pr_debug`（当前日志级别不可见）；否则静默 | `msm-poweroff.c:520-532` 同名；**只在 `scm_pmic_arbiter_disable_supported` 时调用**，且只在 `do_msm_restart()` / `do_msm_poweroff()`（`:727-760`）中、PS_HOLD 降下之前 |
| `qcom_scm_set_download_mode(NODUMP,0)` | `SVC_BOOT/SET_DLOAD_MODE=0x10` 或 `qcom_scm_io_writel(dload_addr)` | `0x0110` / — | SIP | atomic / MMIO | `ret` 非 0 时 `dev_err`；否则静默 | stock 平台驱动 variant（若 bind）在 shutdown 调 `set_download_mode(false)`；active old library 无 device shutdown；本 5.15 受 `download_mode` 条件，**本配置跳过** |

**stock 4.19 的 active SCM 提供者是 `drivers/soc/qcom/scm.c` 库（`early_initcall(scm_mem_protection_init)`，无平台 device、无 `.shutdown`）；`drivers/firmware/qcom_scm.c` 的平台驱动即使被编译，其 `qcom_scm_shutdown()` 也只做 `set_download_mode(false)`（`:586-590`），没有 disable_sdi/halt。**（stock 源码用最接近的 4.19.157；设备是 4.19.325-perf+ #155，命令/门控语义已核对，但不声称逐行相同。）  
**5.15 vendor `qcom_scm_shutdown()` 把 stock `msm-poweroff` 的 restart 尾部动作搬进了 SCM 驱动的 shutdown，且去掉了 `scm_pmic_arbiter_disable_supported` 可用性门控。** 这是本审计最重要的差异。**[S]**

### 2.4 可能改变的状态（不声称会/不会破坏 reader）

| 状态 | 直接动作 | 可能后果 | 可观察门槛 |
|---|---|---|---|
| SDI / secure wdog debug | `BOOT/WDOG_DEBUG_PART(1,0)` | 关闭 secure debug；stock msm-poweroff 在 probe（`!download_mode`）或 restart/poweroff 时也做，通常幂等；若失败仅 pr_err（发生在 dump 之后，capture 看不到） | 无直接 5.15 日志；只能看 reader/stock 行为 |
| SPMI PMIC arbiter | `PWR/IO_DISABLE_PMIC_ARBITER(0)` | TZ 可能禁用 AP 侧 SPMI 事务；kexec 不复位 SoC，reader 的 SPMI/PMIC/RTC/regulator 可能失败或变慢；完整 SoC 复位应清除 | reader 22d9:2767 是否出现、4 MiB capture 是否有效、stock 是否恢复；**不能直接证明 reader 的 SPMI 健康** |
| download mode | 条件 `download_mode` | 本配置 false ⇒ 无写入 | 无 |
| SCM waitq idr | `idr_destroy` | 若 kexec 失败且内核继续，后续 waitq SCM 调用使用已销毁 idr | 仅异常路径 |
| 复位类型 | panic 路径 WARM + OEM reboot；normal restart PSCI | 可能改变 panic 后的复位路径/是否进入 download | `/proc/cmdline`、panic 日志、复位原因 |

### 2.5 观察边界（关键）

- 5.15 的 kmsg/ramoops dump 发生在 init 里、**kexec 之前**（`fx3kmsg.ko`/`diag()`）；`qcom_scm_shutdown()` 在 `reboot()` 内部、dump **之后**执行。  
  ⇒ **shutdown 的 `Failed to disable…` / halt 失败 / 任何 shutdown 日志都不在本次 capture 中。**
- reader 的自身 dmesg 没有进入当前 FFS 4 MiB capture（capture 是 5.15 DDR/DBGC 快照）。  
  ⇒ **halt 是否真的影响 reader 的 SPMI，只能通过 reader 是否成功枚举 FFS、是否成功恢复 stock 间接判断；不是直接寄存器/日志证据。**
- `kernel_kexec()` 在 `machine_shutdown()` 后有 `kmsg_dump(KMSG_DUMP_SHUTDOWN)`，理论上可写 pstore；但 frozen Image 的 reader FDT 已把 ramoops 改成 xamoops（PROGRESS 3891），当前 FFS capture 也不读 pstore。因此 FFS capture 本身不含 shutdown 日志；若主线程想额外确认 **disable_sdi 失败**，可在 stock 恢复后读现有 `/sys/fs/pstore`（5.15 kexec 的 SHUTDOWN 记录，若该记录仍在）；**halt 失败是 pr_debug，仍不可见**。
- 加节点只改变 5.15 侧；reader 用嵌入 stock FDT，不继承节点，不会在 reader 侧重演 vendor shutdown（reader 的 stock old SCM library 仍按 stock 初始化）。
- `device_shutdown()` 反向遍历 devices_kset。qcom_scm 平台设备在 `arch_initcall_sync` 的 `/firmware` populate 中创建，通常晚于 SPMI/PMIC 设备的 shutdown；因此 halt 通常发生在其它 SPMI 消费者 shutdown 之后。这是静态推断，不作为安全论据；不改变“kexec 会执行 shutdown”的结论。

---

## 3. 条件调用审计：还有谁会因为 `__scm` 变非 NULL 而改走 SCM？

在已验收 29 模块 baseline 中，依赖 `qcom-scm.ko` 的包括 `pinctrl-msm`、`qcom-pdc`、`secure_buffer`、`phy-msm-snps-hs`。逐项：

| 驱动 | SCM 调用点 | 条件 | 当前 effective DT / 运行条件 | 结论 |
|---|---|---|---|---|
| `qcom-pdc` | `__spi_pin_read/write` → `qcom_scm_io_readl/writel` (`qcom-pdc.c:114-138`) | `spi_cfg->scm_io`，来自 DT 属性 `qcom,scm-spi-cfg` (`:584-602`) | effective PDC 节点只有 `compatible/reg/qcom,pdc-ranges/#interrupt-cells/interrupt-parent/interrupt-controller/phandle`，**无 `qcom,scm-spi-cfg`** | 不走 SCM；与 `__scm` 无关 |
| `pinctrl-msm` | `irq_set_type` 的 `intr_target_use_scm` (`pinctrl-msm.c:1291-1307`) | `of_device_is_compatible(..., "qcom,ipq8064-pinctrl")` (`:2082-2084`) | kona TLMM 是 `qcom,kona-pinctrl` | 不走 SCM |
| `phy-msm-snps-hs` | `msm_hsphy_init` host 模式 `qcom_scm_io_writel(eud_reg,0)` (`:442-469`)；suspend 的 `re_enable_eud` (`:600-626`) | `phy->eud_enable_reg` 读到 `EUD_EN2(BIT0)` 且 `PHY_HOST_MODE`；probe 尾部只读 MMIO (`:1019-1020`) | 当前无 DWC3/UDC，`usb_phy_init` 不由此路径触发；probe 不写 | 本阶段不新增 SCM 调用 |
| `secure_buffer` | `qcom_scm_assign_mem_regions` 等 | 只有消费者调用时才发生 | baseline 无消费者 | 不新增 |
| `eud`（下一阶段） | probe `qcom_scm_io_readl(0x88e2000)` ×2 | `qcom,secure-eud-en` + probe 到达第 9/11 步 | 本阶段不加载 | 留到 EUD-only |

**结论：SCM-only 阶段把 `__scm` 变非 NULL，本身不会让 pdc/pinctrl/HS PHY 产生新的固件调用。** 新增固件调用只有 `qcom_scm_probe()` 的 pre-`__scm` 查询和 kexec 的 `qcom_scm_shutdown()`。**[S]**

---

## 4. 最小 / 可审后续方案（只写设计，不构建、不启动）

### 4.1 结论：只加 generic 节点“足以 bind”，但“不足以成为一个无副作用实验”

必须同时具备：

1. **base DTB 的 `/firmware` 下最小节点**（无 `reg`/`clocks`/`resets`/`qcom,dload-mode`）。
2. **live DT 与动态 device name 的只读 gate**（不假定 `firmware:qcom_scm` 目录名）。
3. **driver bind gate**（不是 module rc）。
4. **probe 阶段 kmsg 证据**（convention、error）。
5. **probe hang watchdog**（SysRq `b`，不是普通 `reboot()`）。
6. **kexec/FFS/stock-restore 的恢复 gate**。
7. **对 shutdown halt 的显式风险接受或后续 guard 设计**。

### 4.2 阶段 S0：SCM-readiness-only（不加 EUD）

**基线不变**：已验收 29 模块（HS PHY + SMB5）、frozen Image `0ff4cfba…48de0d`、cmdline、stock DTBO。  
**唯一 DT 变更**：`/firmware/qcom_scm { compatible = "qcom,scm"; };`（base DTB，DTBO 之前；无 `reg`/`clocks`/`resets`/`qcom,dload-mode`/`qcom,scm-v1.1`）。  
**init 变更范围**：SCM gate/markers + hang watchdog；为让 watchdog 能写 SysRq，可把 `/proc` mount 提前到 `qcom-scm.ko` 加载之前。模块列表仍 29；`eud.ko` 不加载。

**加载位置**：保持既有顺序（`qcom-scm.ko` 在 `qcom-pdc.ko` 之前，位置 ~13）。  
因为节点在 boot 时已由 `/firmware` populate 创建，`finit_module` 的 `platform_driver_register()` 会同步 probe。

**不重开 UFS/reserve5 writer 编译线**：S0 复用现有 5.15 → 4.19 reader → FFS capture/stock restore 链；没有新增 reserve5 writer，也没有 UFS 依赖。

**必须记录的 phase/error markers（freestanding init 写 `/dev/kmsg`）**：

```text
FX3SCM: phase=precheck live_dt=<1|0> node_path=<动态> compatible=<...>
FX3SCM: phase=module_load_begin path=/modules/qcom-scm.ko
FX3SCM: phase=module_load_ret rc=<n>          /* rc=0 不代表 probe 成功 */
FX3SCM: phase=bind_wait result=<BOUND|TIMEOUT> dev=<动态名> driver=<qcom_scm?> of_compatible=<...>
FX3SCM: phase=probe_kmsg convention=<...> hab=<absent|...> probe_err=<none|...>
FX3SCM: phase=baseline spmi=<10/10?> pmic_gpio=<3/4?> rtc=<1?> adc=<1?> hsphy=<BOUND?> smb5=<BOUND?>
FX3SCM: phase=pre_kexec scm=<BOUND|NOT_BOUND> dev=<动态名> cmdline=<panic=/reboot= 摘要> kexec_file_load_rc=<n>
```

> **pre-kexec 必须重新读 SCM bind 状态，不能只用早期 gate 的结论。** 如果 probe 在 12 s gate 时 TIMEOUT、但在 baseline 加载期间 deferred probe 才 bind，kexec 仍然会执行 `qcom_scm_shutdown()`。早期 `NOT_BOUND` 不能作为“无 shutdown 副作用”的证明；pass/fail 和 EUD gate 都以**加载/ kexec 前的最新状态**为准。最稳妥是在 `kexec_file_load()` 成功后、`SYS_reboot(KEXEC)` 之前再查一次；这仍有一个很小的 deferred-probe 窗口，但 reader gate 会兜底。

**只读检查（不写任何硬件）**：

| 检查 | 期望 | 失败动作 |
|---|---|---|
| 扫描 `/sys/firmware/devicetree/base/firmware/*/compatible` | 有一个含 `qcom,scm` | `SCM result=NO_DT_NODE`；继续 baseline，不加 EUD，记录负结果 |
| 扫描 `/sys/bus/platform/devices/*/of_node/compatible` | 同一节点的平台设备存在 | 记录 `NO_PLATFORM_DEV` |
| 该设备的 `driver` symlink | basename `qcom_scm` | `SCM result=NOT_BOUND`；继续 baseline，但**在 kexec 前必须重查**：若 deferred probe 晚 bind，shutdown 仍会发生，不能按“无副作用”处理 |
| kmsg 含 `convention:` | `smc arm 64`（预期）；ARM32/LEGACY 是强警告 | 记录；ARM32/LEGACY 时不要进入 EUD |
| kmsg 无 `Unknown current SCM calling convention` | 无 | 记录错误 |
| kmsg 无 `habmm_socket_open failed` | 无（HAB 编译关闭，理论上不可能） | 记录错误 |
| `/proc/cmdline` | 记录 `panic=`/`reboot=` 实际值 | 仅记录 |
| baseline gates | 与 4bbfc4 相同的 SPMI/PMIC/RTC/ADC/TLMM/HS/SMB5 | 任一回归 ⇒ 停止 |

**hang watchdog（设计）**：

- 在加载 `qcom-scm.ko` 之前 fork 一个 child；child 每秒检查 `/scm_probe_done` 是否存在。
- PID 1 在 bind wait 结束后（无论 BOUND/TIMEOUT）创建 `/scm_probe_done`。
- child 超过 45 s 仍未看到标记 ⇒ 写 `b` 到 `/proc/sysrq-trigger`（`emergency_restart`，跳过 `device_shutdown`，避免 `wait_for_device_probe`/device_lock 阻塞）。
- 保留既有 170 s `reboot(RESTART)` 作为第二道；但**不要把 45 s 的路径设成 `reboot()`**。
- **不要把 `qcom-scm.ko` 改到 clone 子进程来“隔离” probe oops**：probe oops 仍可能持有 device_lock，后续 kexec 的 `device_shutdown()` 仍可能阻塞；而且会改变已验收加载路径。现有 pdc 子进程隔离是历史 crash 的局部措施，不构成对 qcom_scm probe 的安全证明。
- 依据：`CONFIG_MAGIC_SYSRQ=y`、`/proc/sysrq-trigger` 的 write 走 `__handle_sysrq(c,false)`，不受 enable mask 限制；`sysrq_handle_reboot` 调 `emergency_restart`（`sysrq.c:168-173`）。**[S]**

**恢复判据（S0 pass）**：

1. **pre-kexec 最新状态**为 `SCM result=BOUND`；动态 device 的 `driver` 指向 `qcom_scm`；`of_node/compatible` 含 `qcom,scm`；kmsg 有 `convention:` 且无 `Unknown current SCM calling convention`（ARM64 预期；ARM32/LEGACY 视为强警告，不进入 EUD）。早期 gate 的 TIMEOUT 不能替代这一步。
2. 5.15 capture 有效（4 MiB DBGC，5.15.197 banner，既有 diagnostic chain 通过）。
3. reader 22d9:2767 出现并完成 capture；stock 恢复 `4.19.325-perf+ #155`、`boot_completed=1`。
4. post stock dmesg 有 `spmi spmi-0: PMIC arbiter version v5`、SPMI 10/10、RTC/ADC/PMIC GPIO 正常。
5. 无 STOP；无重试。

**S0 失败/中止**：

- live 节点缺失：这是可接受的负结果；不要加载 EUD；若需要，下一候选只调 DT。
- bind TIMEOUT：记录负结果；继续 baseline，但 pre-kexec 必须重查。若晚 bind，shutdown 仍会发生；此时该 run 仍可观察 reader/FFS，但不能声称“无 shutdown 副作用”。
- convention 不是 `smc arm 64`：停止，不进入 EUD；记录。
- reader 无 FFS / capture 无效 / stock 未恢复：等待既有 reader watchdog/stock 恢复；若 reader 在 init/watchdog 之前就挂死，则只能人工复位。写 STOP；**不重试**。这可能是 halt 持久化的首个行为证据，但不是寄存器级证明。
- probe 纯 hang：45 s SysRq `b` 复位；若 SysRq 也失败，需要人工长按电源；这是本方案唯一不可自动保证的角落。

### 4.3 阶段 E1：EUD-only（仅在 S0 全 pass 后）

- 保持同一 SCM 节点和 29 模块 baseline；新增 `eud.ko`（30 模块）。
- 在 SCM bind gate 之后加载 `eud.ko`；不写 `/sys/module/eud/parameters/enable`；不加 `qcom,eud-tcsr-check-enable`；不 raw MMIO 写 `0x88e2000`。
- EUD probe 只新增两次 `QCOM_SCM_SVC_IO/IO_READ`（`0x88e2000`）；无写；shutdown 行为与 S0 相同（SCM 已 bind）。
- 额外 gate：`88e0000.qcom,msm-eud` 的 `driver` symlink、`uevent DRIVER=msm-eud`、extcon `name=88e0000.qcom,msm-eud`（不假定 extconN）、`ttyEUD0`/EUD UART 日志、无 `qcom_scm_io_readl failed with rc`。
- 绝不同时加载 `dwc3-msm`/SSPHY/generic PHY/usbpd/qpnp-pdphy/redriver。
- 不要加载 `msm-poweroff.ko`：它的 probe 会在 `!download_mode` 时调 `qcom_scm_disable_sdi()`，并注册 `pm_power_off`/restart handler；restart 时会再调 halt + deassert PS_HOLD。本阶段不需要第二个 shutdown/restart owner。

### 4.4 如果 S0 的 reader 链失败：guard 设计（仅设计，不构建）

DT-only 无法关闭 shutdown halt：

- `qcom_scm_shutdown` 无条件调用；节点没有可关闭它的属性。
- `suppress_bind_attrs=true`（`qcom_scm.c:3231`）⇒ 没有 sysfs bind/unbind；模块被 pinctrl/pdc/secure_buffer 引用，不能 `rmmod`。
- `kexec_in_progress` 未导出，模块不能读；`system_state` 在 kexec 与 restart 都是 `SYSTEM_RESTART`，不能区分。

可选 guard（需要私有模块重建 + 重新 ABI 审计，**本轮不做**）：

```c
static bool skip_spmi_halt;                 /* 新 module_param，默认 false */
module_param(skip_spmi_halt, bool, 0644);

static void qcom_scm_shutdown(struct platform_device *pdev)
{
    idr_destroy(&__scm->waitq.idr);
    qcom_scm_disable_sdi();
    if (!skip_spmi_halt)
        qcom_scm_halt_spmi_pmic_arbiter();
    if (download_mode)
        qcom_scm_set_download_mode(QCOM_DOWNLOAD_NODUMP, 0);
}
```

init 在 `kexec_file_load()` 成功之后、`SYS_reboot(KEXEC)` 之前写 `1` 到该参数；若 `SYS_reboot(KEXEC)` 意外返回，先写回 `0` 再走 fallback `reboot(RESTART)`，避免真实 restart 也跳过 halt。这样 real restart 仍保留 stock 语义，只有 kexec 跳过 halt。  
**不要在 S0 之前采用**：它改变模块 SHA/构建，需要单独审查；先让 S0 回答“未 guard 时 reader 链是否可用”。

### 4.5 可选 guarded S0b（同时去掉 pre-`__scm` 查询）

如果主线程认为“未修改驱动的 dload 查询 hang”不可接受，可在同一个私有 `qcom-scm.ko` 重建里再加一个参数：

```c
static bool skip_dload_query;               /* 默认 false；finit_module 参数可置 1 */
module_param(skip_dload_query, bool, 0644);

if (is_dload_enabled() && !skip_dload_query) {
    ...
}
```

`finit_module(fd, "skip_dload_query=1 skip_spmi_halt=1", 0)` 在 probe 之前解析参数，因此：

- probe 不再执行 NORMAL/WAITQ/legacy 的 dload availability 查询；`legacy_dload_method` 保持 false，但 dload 写本来就因 `download_mode=0` 跳过，所以无功能损失；
- `__get_convention()` 在 `__scm` 赋值后执行，走 atomic SMC（无 WAITQ/非 atomic legacy 风险）；
- shutdown 跳过 halt，但仍执行 disable_sdi（stock probe 也做）；
- 代价：不再测“未修改 vendor shutdown”的真实行为；S0b 证明的是“SCM bound + 受控 shutdown 下 kexec/FFS/restore 链可用”。

S0b 需要私有模块重建 + 新 ABI/CRC 审计；它不是本轮交付，也不替代 S0 的静态结论。若主线程选择 S0b，应先单独评审这个模块 diff，再做单次实验。若 `SYS_reboot(KEXEC)` 意外返回、要走 fallback `reboot(RESTART)`，应先把 `skip_spmi_halt` 写回 0，保留真实 restart 的 stock halt 语义。

---

## 5. 证据状态、未知与下一实验

### 5.1 条件调用 / 无条件调用清单

| 调用 | 条件性 |
|---|---|
| convention 探测（INFO/IS_CALL_AVAIL，ARM64→ARM32→LEGACY） | 条件：convention 未缓存；本 probe 由 dload 查询触发 |
| dload availability（BOOT/SET_DLOAD_MODE） | **条件成立**：`POWER_RESET_MSM=m` + 无 `qcom,dload-mode` |
| HAB QCPE | **编译关闭**（无 `CONFIG_QCOM_SCM_HAB`；无 habmm import） |
| dload 写 | 条件：`download_mode`；本配置 false |
| restart handler 的 OEM reboot | 条件：`reboot_mode==WARM` 或 custom type；本 5.15 正常 restart 是 COLD；显式 panic/PID1 致命 oops 经 `panic_timeout=-1` + `reboot=panic_warm` 变成 WARM |
| shutdown disable_sdi | **无条件**（bind 后每次 restart/kexec/poweroff） |
| shutdown halt_spmi | **无条件**（bind 后每次 restart/kexec/poweroff）；stock 只在 restart/poweroff 且可用性为真 |
| shutdown dload(false) | 条件：`download_mode`；false |
| pdc SCM | 条件：`qcom,scm-spi-cfg`；本 DT 无 |
| pinctrl SCM | 条件：ipq8064 compatible；本 DT 无 |
| HS PHY SCM | 条件：`usb_phy_init` + `EUD_EN2` + host mode；本阶段不触发 |
| EUD SCM 读 | 下一阶段；`qcom,secure-eud-en` |
| msm-poweroff（本阶段不加载） | probe `!download_mode` 调 disable_sdi；restart/poweroff 调 halt + deassert PS_HOLD；不属于 S0 |

### 5.2 仍缺的证据

- live DT 是否保留 `/firmware/qcom_scm`（bootloader/DTBO/fixup）。
- 实际 bind 成功与动态设备名。
- 本固件上的 convention 实际值（期望 ARM64，未观察）。
- dload availability 查询的实际返回/是否支持（不打印）。
- `disable_sdi`/`halt_spmi` 的实际返回（shutdown 日志在 dump 之后，capture 看不到）。
- halt 是否在 kexec 后持续影响 reader 的 SPMI/PMIC/USB。
- reader 自身的早期 dmesg（当前 capture 不含）。
- bootloader 是否追加 `panic=`（影响 panic 路径的立即复位）。
- init 写 `panic_on_oops=0` 之后，各阶段 oops 的实际归属（PID1 vs clone 子进程）和 device_lock 残留。

### 5.3 可复用的已有证据

- **[R]** `qcom-scm.ko` 已验收 SHA `7a658862…4d34b1`；29 模块 baseline；HS/SMB5/PDPHY 运行时通过（`242a1590…93bc`、`4bbfc4b2…094`）。
- `qcom-scm.ko` import 审计：81 imports、0 peer、无 habmm ⇒ HAB 关闭。
- **[S]** exact dist `out/kona-thinlto/msm-kernel/Module.symvers`：`qcom_scm_disable_sdi` / `qcom_scm_halt_spmi_pmic_arbiter` 由 `drivers/firmware/qcom-scm` 导出（CRC `0x34a9f581` / `0x117f115a`）⇒ dist 模块是 vendor 变体，shutdown 分支存在。
- vendor `auto.conf`：`CONFIG_POWER_RESET_MSM=m`、`CONFIG_QCOM_SCM=m`，无 `QCOM_SCM_HAB`、无 `DOWNLOAD_MODE_DEFAULT`。
- 精确 IKCONFIG：`KEXEC=y`、`KEXEC_JUMP` 未设、`PANIC_ON_OOPS=y`、`PANIC_TIMEOUT=-1`、`MAGIC_SYSRQ=y`、`PSTORE_RAM=y`。
- 精确源码 `drivers/of/kexec.c:281-313`：kexec FDT 固定为嵌入 stock FDT。
- **[S]/[R]** stock 4.19 源码与日志：active SCM 是 `drivers/soc/qcom/scm.c` 库（无 device shutdown）；SCM conduit 工作（`scm_call failed func id 0x42001907 ret -1` 等单点失败；SPMI arbiter v5）；`msm-poweroff` 的 disable_sdi/halt 语义与门控。stock 使用 `scm_call2` 说明设备支持新版 SCM 协议，**倾向于** ARM64 convention，但这不是 5.15 `__get_convention()` 返回值的直接证据。
- EUD/HS 资源不冲突、id42 空槽、EUD 节点属性等（DeepSeek/GLM 既有报告）。
- 既有 `dist-kernel.config` **不是**最终 Image 配置（缺 `KEXEC`/`QCOM_SCM`）；不要用它判断 kexec/module 分支。用 IKCONFIG + vendor auto.conf。

### 5.4 下一单次实验最能消除的未知

**S0（只加节点、只加载 29 模块、不加载 EUD）的 kexec 运行**最能消除：

- “generic 节点是否真的 bind、convention 是什么、probe 是否返回”（readiness）；
- “新增的 `qcom_scm_shutdown`（尤其 halt）是否与 `5.15 kexec → 4.19 reader → stock restore` 链兼容”（恢复链）。

这两个未知是 EUD-only 的前置门；一次 S0 同时回答。  
**如果 S0 通过**：进入 E1（EUD-only），此时 shutdown 风险已被同一路径验证过。  
**如果 S0 失败在 reader/FFS**：在“只加节点”的 A/B 下，最可疑的 delta 是“unmodified vendor shutdown 的 halt 与 kexec continuation 不兼容”；但这不是唯一可能（reader/USB 本身也有 flake），所以只能作为**首要嫌疑**，需要结合 5.15 capture 是否有效、reader 是否曾出现、stock 是否恢复来区分。此时才考虑 4.4 的 guard 设计（或放弃 SCM-only 路线），而不是继续 EUD。

### 5.5 如果没有安全可审最小方案：具体阻碍

本审计认为 S0 **可审但非零风险**，具体阻碍是：

1. **无法用 DT 跳过 pre-`__scm` 的 dload availability 查询**：`POWER_RESET_MSM=m` 是编译期真；不加 `qcom,dload-mode` 就必然查询；加一个猜测的 TCSR 地址被明令禁止，且会伪造 dload 语义。
2. **无法用 DT 跳过 shutdown halt**：`qcom_scm_shutdown` 无条件；`suppress_bind_attrs` 阻止 unbind；模块被引用不能卸载；`kexec_in_progress` 未导出。
3. **probe 纯 hang 的自动恢复不完整**：PID 1 持 device_lock；普通 `reboot()` 会在 `device_shutdown()` 的 `wait_for_device_probe()` / device_lock 处阻塞。必须用 SysRq `b`（设计已给），但仍依赖 SysRq/EL3 在该 hang 下可用。
4. **reader 侧 SPMI 状态不可直接观察**：shutdown 日志在 dump 后丢失，reader dmesg 不在 capture；只能看 FFS/恢复的行为结果。
5. **reader 若在 init/watchdog 之前挂死，自动恢复不保证**：stock 恢复依赖 reader watchdog 或下一次复位；若两者都未发生，需要人工复位。这使 S0 的失败路径不是完全自动闭环。

因此：**S0 可以作为“一次、带 STOP、带人工复位预案”的最小实验；不能把它描述成“已证明安全”。** 若主线程要求“无任何不可自动恢复角落”，则当前没有满足该标准的 DT-only 方案，必须先做 4.4/4.5 的 guard 模块（新构建 + 新审计），或改采集链以捕获 reader 日志。

---

## 6. 交付物

| 文件 | 内容 |
|---|---|
| `report.md` | 本报告 |
| `call-paths.json` | 机器可读的 probe/shutdown/kexec/restart/panic 调用路径、ID、条件、超时、返回处理 |
| `evidence/probe-call-path.txt` | probe 源码精确摘录与行号 |
| `evidence/kexec-shutdown-path.txt` | kernel_kexec/device_shutdown/platform_shutdown 源码摘录 |
| `evidence/config-elf-evidence.txt` | IKCONFIG / vendor auto.conf / module import 审计摘录 |
| `evidence/stock-4.19-comparison.txt` | stock 4.19 qcom_scm / msm-poweroff / 日志摘录 |
| `evidence/conditional-callers.txt` | pdc/pinctrl/HS PHY 的 SCM 条件 |
| `evidence/observability-and-recovery.txt` | dump 时序、reader FDT、恢复/观察边界 |
| `design/scm-only-init-pseudocode.md` | S0 init 伪代码（设计，不应用） |
| `design/firmware-qcom-scm.dtsi` | 最小节点草稿（未应用） |
| `SHA256SUMS.inputs.txt` | 已验证输入的 SHA-256 |
| `hash_new_artifacts.sh` | 新增文件哈希命令（本离线会话无 shell，未伪造新文件哈希） |

没有设备操作、没有构建、没有加载、没有修改共享源码/DT/PROGRESS/现有候选。本报告不声称任何新设备结果。

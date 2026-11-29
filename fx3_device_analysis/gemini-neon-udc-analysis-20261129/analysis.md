# Find X3（SM8250/Kona）Linux 5.15 USB Gadget 绑定触发整机复位深度分析与工程建议

日期：2026-11-29  
分析范围：纯离线静态源码、DTB 反编译、ARM64 `vmlinux`/`dwc3-msm.ko` 反汇编与 BTF 偏移核验、以及 D2 / D3 / D3-lite / D3-E / D3-MS / D1-E0 已有实机日志。未执行任何设备操作。

---

## 核心颠覆性发现（先看事实，再谈假设）

在回答 5 个核心问题前，必须先修正一个贯穿此前讨论的**关键误判**：

### 发现 1：写 UDC 后并非“挂起 90 秒”，而是触发了即时 `PM: HARD RESET by PS_HOLD`
对比实机时间线与 PMIC/XBL 复位记录：
- **写 UDC 的时间点**：在 D3-lite 捕获的 5.15 日志中，到达 `write_UDC` 位置时内核时间为 **`19.466695s`**（加上 fastboot 引导约 2–3s，对应墙钟 **`t ≈ 22s`**）[ffs-capture-attempt-1.bin 提取记录；对照 `/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-d3lite-20261129/test.log:19-45`]。
- **D3-E 与 D3-MS 的返回时间**：
  - D3-E：`t=0s` fastboot 启动 → **`t=53s`** 直接进入 stock 4.19 `adb_normal`（`/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-d3e-20261129/test.log:19-45`）。
  - D3-MS：`t=0s` fastboot 启动 → **`t=53s`** 直接进入 stock 4.19 `adb_normal`（`/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-d3ms-20261129/test.log:19-45`）。
  - 扣除 stock 4.19 从冷复位到 `adb_normal` 所需的 ~28–30 秒，说明 **SoC 在 `t ≈ 22–24s`（即 `write_UDC` 后约 0–2 秒内）就立即发生了硬复位**！
- **为什么 D3 是 97 秒？** D3 在硬复位后先被引导进了 `adb_recovery`（`t=97s`），再重启到 `adb_normal`（`t=115s`），reserve5 变化了 2 个槽（bootcount 1545 + 1546），而 D3-E（1549）和 D3-MS（1550）只变化了 1 个槽（`/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-d3-20261129/test.log:66-73`、`/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-d3-20261129/reserve5-analysis/report.md:28-34`）。
- **三次失败的 PMIC 复位原因完全一致**：在 D3、D3-E、D3-MS 的 `proc-boot_dmesg-post.raw` 及 D3 `rec-resetlines.txt:1` 中均为：
  - `B - ... - PM: HARD RESET by PS_HOLD`
  - `PMIC@SID0 Power-on reason: Triggered from Hard Reset and 'cold' boot`
  - `PMIC@SID0: Power-off reason: Triggered from PS_HOLD (PS_HOLD/MSM Controlled Shutdown)`
- **排除用户态 watchdog 与硬件 WDT 超时**：
  - `init_kexecfull.c` 的 `wdchild()` 休眠 **170 秒**才发 `LINUX_REBOOT_CMD_RESTART`（`/home/bruce/kernel_build/fx3_device_analysis/msm-dwc3-consumer-stage-d1-20261129/d3/init_kexecfull.c:29`）；
  - XBL 明确打印 `HW Wdog Setting from PCD : Disabled`（`rec-boot_dmesg.txt:194`），且 5.15 未加载 `qcom_wdt` 模块；
  - 从 `arm-b-patched/kernel.Image` 提取的嵌入式 IKCONFIG 显示：**`CONFIG_PANIC_TIMEOUT=-1`**、`CONFIG_PANIC_ON_OOPS=y`、`CONFIG_CFI_CLANG=y`（`# CONFIG_CFI_PERMISSIVE is not set`）、`CONFIG_UBSAN_TRAP=y`、`CONFIG_KASAN_HW_TAGS=y`。虽然 `init_kexecfull.c:1587` 将 `/proc/sys/kernel/panic_on_oops` 设为 `0`，但 **`panic_on_oops=0` 无法阻止 SError（`arm64_serror_panic`）、中断/原子上下文异常、CFI/UBSAN 致命陷阱或硬件/TZ/NoC 直接拉低 `PS_HOLD`**；一旦进入 Linux `panic()`，`CONFIG_PANIC_TIMEOUT=-1` 会**0 秒延迟立即 `emergency_restart()` → 拉低 `PS_HOLD`**！这也完美解释了为什么 D3-E 父进程只等 4 秒却连 kexec 都跑不到就被整机带走，以及为什么不跨冷复位的 `ramoops@0xB0000000` 为空。

### 发现 2：写 UDC 时 `pm_runtime_get_sync()` 根本没有触发 `dwc3_msm_resume()` 和 PHY runtime
这是通过 **DTB + 源码 + D2/D3-lite 真实 dmesg** 交叉证伪的关键事实：
1. **DTB 事实**：反编译 `d3/dtb-v3e.dtb` 的 `ssusb@a600000` 节点显示，它**既没有 `extcon` 属性，也没有 `usb-role-switch` 属性**。
2. **源码路径**：在 `dwc3_msm_probe()`（`/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:6145-6174`）中，当 `!mdwc->role_switch && !mdwc->extcon` 且 `dr_mode == USB_DR_MODE_OTG` 时，驱动默认执行 `mdwc->vbus_active = true;` 并立刻调用 `dwc3_ext_event_notify(mdwc)`，置位 `ID` 和 `B_SESS_VLD`，入队 `sm_work`（`dwc3_otg_sm_work`）。
3. **D3-lite 实机 dmesg 时间线闭环证明**（来自 `usbfix-msm-dwc3-d3lite-20261129/ffs-capture-attempt-1.bin`）：
   - `[16.465596] msm-dwc3 a600000.ssusb: DWC3 exited from low power mode`：`DRD_STATE_UNDEFINED` 执行 `pm_runtime_resume_and_get(mdwc->dev)`（`dwc3-msm-core.c:6934`），**此时 `dwc3_msm_resume()` 含 `usb_phy_set_suspend(ss/hs, 0)` 已经成功跑完**。
   - `[16.466126] msm-usb-ssphy-qmp 88e8000.ssphy: USB DP QMP PHY: Update TYPEC CTRL(3)`：第 1 次，`dwc3_msm_core_init()`（`dwc3-msm-core.c:5568`）调用 `usb_phy_init(mdwc->ss_phy)`。
   - `[16.468486] dwc3 a600000.dwc3: Configuration mismatch. dr_mode forced to gadget`：`of_platform_populate()` → `dwc3_probe()` → `dwc3_get_dr_mode()`（`/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/core.c:88-101`），因子节点无 `usb-role-switch` 且为 DWC31 ≥ 3.30a，被强制为 `USB_DR_MODE_PERIPHERAL`。
   - `[16.468725] ... Update TYPEC CTRL(3)`：第 2 次，`dwc3_probe()` → `dwc3_core_init()`（`core.c:1048`）再次 `usb_phy_init(dwc->usb3_phy)`，随后 `dwc3_core_soft_reset()`（`core.c:353` `msleep(50)`）耗时 ~50ms 并注册 UDC，最后 `dwc3_msm_core_init()` 调用 `pm_runtime_set_autosuspend_delay(dwc->dev, 0); pm_runtime_allow(dwc->dev);`（`dwc3-msm-core.c:5662-5663`），使 `dwc->dev` 短暂 runtime suspend。
   - `[16.531341] msm-dwc3 a600000.ssusb: dwc3 msm iommu domain not available`（`dwc3-msm-core.c:6950`）。
   - **`[16.532868] ... Update TYPEC CTRL(3)`（第 3 次！）**：因为 `B_SESS_VLD=1`，`dwc3_otg_sm_work()` 跳过 6953 行的 LPM 分支，直接 `fallthrough` 进入 `DRD_STATE_IDLE`（`dwc3-msm-core.c:6972-7009`）：先持有 `pm_runtime_resume_and_get(mdwc->dev)`（6997 行），再调用 **`dwc3_otg_start_peripheral(mdwc, 1)`**（7006 行）→ 第 6760 行调用 **`pm_runtime_get_sync(&mdwc->dwc3->dev)`**，把刚刚 autosuspend 的 `a600000.dwc3` 唤醒（触发 `dwc3_runtime_resume` → `dwc3_core_init` → 第 3 次 `Update TYPEC CTRL(3)`）并**持续持有其 runtime PM 引用计数，直到拔线**！
   - 此后直到 `t=41.6s` kexec，**从未打印过 `DWC3 in low power mode`**；且在 `19.465972s`（写 UDC 前 0.7ms），`FX3DIAG: GDSC-GATE result=FOUND state=enabled num_users=1 consumer_link=1`。
4. **结论**：在执行 `write_UDC` 时，父设备 `a600000.ssusb`（`in_lpm=0`）和子设备 `a600000.dwc3`（`RPM_ACTIVE`，`usage_count >= 1`）**早已全部处于 ACTIVE 状态**。因此 `dwc3_gadget_pullup()`（`/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/gadget.c:2690`）里的 `pm_runtime_get_sync(dwc->dev)` **直接返回 `1`，不会进入 `dwc3_runtime_resume()`，更不会进入 `dwc3_msm_resume()` 或 `usb_phy_set_suspend()`**！

---

## 问题 1：调用链上最可能造成整机失联/即时复位的机制（按概率排序）

因为 `pm_runtime_get_sync(dwc->dev)` 直接返回 `1`，`dwc3_gadget_pullup(g, 1)`（`gadget.c:2690-2712`）必然同步进入 **`dwc3_gadget_soft_connect(dwc)`**（`gadget.c:2651-2664`）。该路径位于 `udc_bind_to_driver()` 的公共后半段（`/home/bruce/kernel_build/oneplus11_a16/kernel_platform/common/drivers/usb/gadget/udc/core.c:1514-1520`），在任何 function 数据端点启用之前执行（ACM 与 mass_storage 均只走到公共的 EP0 启动与 `RUN_STOP`，尚未进入 `set_alt`），所以 **ACM 与 mass_storage 必然 100% 同构触发**。

### 排名 1（概率 ~45–55%）：首次真实 DWC3 Bus-Master DMA 事务撞上未初始化/失配的 `apps_smmu`（`anoc_1_tbu`, SID `0x00`）与零投票的 AggreNoC-DDR 总线通路 → NoC/SMMU/XPU 致命错误或 SError → 即时 `PS_HOLD` 硬复位

- **为什么 D2 / D3-lite 完全不触发，而 D3 / D3-E / D3-MS 必触发？**
  - D2 和 D3-lite 虽然调用了 `dma_alloc_coherent` 分配 `ev_buf`、`ep0_trb`、`bounce`、`scratchbuf`、`gsi_ev_buff` 并把地址写入 `GEVNTADRLO/HI`（`dwc3/core.c:1088`、`dwc3-msm-core.c:3287-3298`），但从未使能 `DEVTEN`、从未下发 `DEPSTRTXFER`、也从未置位 `DCTL.RUN_STOP=1`。**整个 D2/D3-lite 期间 DWC3 控制器作为 AXI Master 发起的 DDR DMA 事务数为 0**（只有 CPU → USB 的 `config_noc` slave MMIO 访问）。
  - 写 UDC 后，`dwc3_gadget_soft_connect()` 触发了**全系统第一次 DWC3 DMA 主设备访存**：
    1. `__dwc3_gadget_start()` → `dwc3_ep0_out_start(dwc)`（`gadget.c:2857`；`/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/ep0.c:276-288`）对 EP0 OUT 下发 `DWC3_DEPCMD_STARTTRANSFER`（`DEPSTRTXFER`），DWC3 DMA 引擎立刻经 AXI → Aggre1NoC → `anoc_1_tbu` 读取 `dwc->ep0_trb_addr`（16 字节 SETUP TRB）；
    2. `dwc3_gadget_run_stop(dwc, true)`（`gadget.c:2545-2555`）置位 `DCTL.RUN_STOP`，主机检测到上拉后发送 USB Reset / Connect 事件，DWC3 DMA 引擎向 `dwc->ev_buf->dma` 写事件。
- **叠加的三重硬件缺陷（均已在 DTB 与 D2 日志中实证）**：
  1. **删除 `ssusb` 的 `iommus = <&apps_smmu 0x0 0x0>` 且未加载 `arm_smmu`**：stock DT 明确 `ssusb@a600000` 走 `apps-smmu@15000000` → `anoc_1_tbu@15185000`（`stream-id-range = <0x00 0x400>`, 36-bit，`extracted-nodes/usb_a600000.dts:5`、`dtb-v3e.dtb`）。绕开 IOMMU 后，`dma_set_mask_and_coherent(dev, 64)`（`dwc3-msm-core.c:6057`、`dwc3/core.c:1712`）直接把原始物理 DDR 地址（可能 >4 GiB 或不在 ABL/TZ 残留 SMMU 上下文允许范围内）交给 DWC3。若 ABL 退出 fastboot 后未将 `apps_smmu` / `anoc_1_tbu` SID `0x00` 保持在合法全通 bypass（或存在全局/上下文故障映射、或 XPU/安全区边界冲突），第一次 DMA 就会在 TBU/SMMU/NoC 产生致命总线错误 → TZ/APSS 直接拉低 `PS_HOLD` 或上抛不可恢复 SError（`arch/arm64/kernel/traps.c:932-944`）→ `CONFIG_PANIC_TIMEOUT=-1` 即时复位。
  2. **5.15 `interconnects` 缺失导致 `usb-ddr` AggreNoC 通路零投票**：D2/D3-lite 日志明确打印 `msm-dwc3 a600000.ssusb: No interconnects found.` / `Using default bus votes`（`d3lite` 日志 321–322 行）。反编译 `dtb-v3e.dtb` 显示 `ssusb@a600000` 仍保留 4.19 时代的 `qcom,msm-bus,*` 属性，完全没有 5.15 `dwc3_msm_interconnect_vote_populate()` 所需的 `interconnect-names` / `interconnects`（`dwc3-msm-core.c:5747`），因此 `dwc3_msm_update_bus_bw()`（`dwc3-msm-core.c:3783-3790`）对空指针循环，**从未向 RPMh BCM 投票开启 USB→DDR 主设备带宽/时钟**；同时 `ssusb@a600000` `clock-names` 中也没有 `noc_aggr_clk`（`dwc3-msm-core.c:4616,3832`）。CPU→USB MMIO 走 `config_noc` + `iface_clk` 所以 D2 正常，而首次 USB→DDR DMA 走 `aggre1_noc` → `snoc` → `llcc` → `ebi1` 才暴露问题。
  3. **GSI Event Buffer 残留编程**：`dtb-v3e.dtb` 保留了 `qcom,num-gsi-evt-buffs = <3>`，使 `dwc3_msm_core_init()` 分配了 3 个原始物理地址的 GSI 事件缓冲，并在 `entry___dwc3_gadget_start`（`dwc3-msm-ops.c:179`）→ `DWC3_GSI_EVT_BUF_SETUP`（`dwc3-msm-core.c:3266-3300`）中重新编程 `GEVNT*(1..3)`。

### 排名 2（概率 ~25–30%）：`dwc3-msm-ops.c` kretprobe 钩子（尤其是 `entry_dwc3_gadget_run_stop`）在 ARM64 `BRK` 原子/关中断上下文调用 `dev_info()` + `sched_set_normal()`，叠加 `CONFIG_CFI_CLANG` + `CONFIG_SHADOW_CALL_STACK` + `CONFIG_PANIC_TIMEOUT=-1` 引发同步崩溃并即时重启

这是一个此前完全被忽视的高危盲区：
- `dwc3-msm.ko` 在 `dwc3_msm_init()`（`dwc3-msm-core.c:7359`）注册了 **11 个 kretprobe**（`/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-ops.c:255-270`），其中 6 个挂在 gadget 启动与中断热路径上：
  - `dwc3_gadget_pullup`（ENTRY_EXIT，`145-168`）
  - `__dwc3_gadget_start`（ENTRY，`170-182`）
  - `dwc3_send_gadget_ep_cmd`（ENTRY，`102-115`）
  - **`dwc3_gadget_run_stop`（ENTRY，`65-100`）**
  - `dwc3_gadget_reset_interrupt` / `dwc3_gadget_conndone_interrupt`（`117-143`）
- **D2/D3-lite 从未触发这 6 个 kretprobe**（仅触发过 `usb_ep_set_maxpacket_limit`），写 UDC 时 ACM 与 mass_storage 都会首次完整命中。
- 我们通过 `pahole -F btf` 核验了 `arm-b-patched/vmlinux` 与 `dwc3-msm.ko` 反汇编的关键结构体偏移：`dwc->dev=400`、`dwc->regs=976`、`dwc->irq_gadget=1076`、`dep->dwc=152`、`g->dev.platform_data=264`、`irq_desc->action=120`、`irqaction->thread=40`、`task_struct->pid=1496`、`task_struct->comm=1960`——**结构体偏移本身一致，不是简单偏移错位**。
- **真正高危的是执行上下文违规**：
  - 在 ARM64 上，`kprobe_breakpoint_handler()`（`/home/bruce/kernel_build/oneplus11_a16/kernel_platform/common/arch/arm64/kernel/probes/kprobes.c:294-366`）在 `BRK` 同步异常中执行，`DAIF.I=1`（本地硬中断关闭）、`kprobe_running()` 置位。
  - `entry_dwc3_gadget_run_stop(is_on=1)`（`dwc3-msm-ops.c:71-92`）在这个 `BRK` 异常上下文里直接遍历 `irq_to_desc(dwc->irq_gadget)->action`，调用 `dev_info()`（触达 `pstore_console`）并调用 **`sched_set_normal(action->thread, MIN_NICE)`**（`kernel/sched/core.c:7867-7875` → `sched_setattr_nocheck()` → `task_rq_lock()` / 调度器类切换 / tracepoint）。
  - 一旦该路径内发生 kprobe 重入（`reenter_kprobe()` 直接 `BUG()`，`arch/arm64/kernel/probes/kprobes.c:226`）、调度器锁/中断状态违例、或 `CONFIG_CFI_CLANG=y`（严苛模式，无 permissive）/ `CONFIG_UBSAN_TRAP=y` 陷阱，在异常/中断上下文中 `die()` 会无视 `panic_on_oops=0` 直接调用 `panic()`，配合 `CONFIG_PANIC_TIMEOUT=-1` **毫秒级触发 `PS_HOLD` 硬复位**！

### 排名 3（概率 ~15–20%）：`soft_connect` 中 `DCTL.CSFTRST` / `SUSPHY` / `RUN_STOP` 激活 SS 链路时与未真实上电的 QMP SSPHY（`usb3_dp_phy_gdsc` dummy regulator）及缺失 `dis_u2_susphy_quirk` 冲突

- 证据：D2/D3-lite 日志显示 `88e8000.ssphy: supply usb3_dp_phy_gdsc not found, using dummy regulator`；`dtb-v3e.dtb` 的 `dwc3@a600000` 设为 `maximum-speed = "super-speed"`，且**缺少**上游 `sm8250.dtsi:2456-2457` 的 `snps,dis_u2_susphy_quirk` 和 `snps,dis_enblslpm_quirk`。
- `__dwc3_gadget_start()` 在 `gadget.c:2860` 调用 `dwc3_enable_susphy(dwc, true)` 使能 `GUSB3PIPECTL.SUSPHY` 与 `GUSB2PHYCFG.SUSPHY`，紧接着 `dwc3_gadget_run_stop(true)` 清除 `GUSB2PHYCFG.SUSPHY`（但未清除 `GUSB3PIPECTL.SUSPHY`）并置位 `RUN_STOP` 开始 SS `Rx.Detect`。
- **为什么排第 3 而非第 1**：纯时钟未锁或 `DEPCMD` / `DSTS.DEVCTRLHLT` 超时在软件侧有明确超时上限（`gadget.c:303,439` 为 5000 次轮询、`gadget.c:2503,2558-2570` 为 2000×1–2ms ≈ 2–4 秒后返回 `-ETIMEDOUT`），不会单独造成即时 `PS_HOLD` 硬复位；只有在 `CSFTRST`/`SUSPHY` 后读/写未就绪 PHY/控制器寄存器引发不可恢复总线错误（SError/NoC timeout）时才会导致即时硬复位。

### 排名 4（概率 ~5–10%）：`dwc3_gadget_start()` 使能 GIC SPI 133（`0x85`）后触发首波中断风暴或 `dwc3_interrupt()` / `dwc3_thread_interrupt()` 异常

- `dwc3_gadget_start()`（`gadget.c:2879-2886`）首次注册 GIC SPI `0x85`（`dwc3_interrupt` + `dwc3_thread_interrupt`）。若硬件中已有未清挂起中断、或 `RUN_STOP=1` 产生事件后 `dwc3_check_event_buf()`（`gadget.c:4423-4449`）在硬中断上下文读取 `GEVNTCOUNT(0)` / `memcpy` 异常，或 `dwc3_gadget_reset_interrupt` / `dwc3_gadget_conndone_interrupt` 的 kretprobe 崩溃，硬中断内 `die()` 会直接 `panic()` → `PS_HOLD` 复位。该机制与排名 1（DMA 写事件缓冲）高度耦合。

---

## 问题 2：`skip_phy_runtime` 假设是否合理？是否值得跑？

**结论：不合理，不值得消耗一次实机启动去跑。**

### 证伪依据（全部来自已核验文件）
1. **补丁实际修改点**：审查 `/home/bruce/kernel_build/fx3_device_analysis/dwc3-skip-phy-runtime-20261129/patch/dwc3-msm-skip-phy-runtime.patch:20-102`，`skip_phy_runtime=1` **只**跳过 3 处 `usb_phy_set_suspend()` 调用：
   - `dwc3_msm_suspend()`（`dwc3-msm-core.c:3970,3997`）
   - `dwc3_msm_resume()`（`dwc3-msm-core.c:4158,4175`）
   - `dwc3_ext_event_notify()` 的 EUD 断线分支（`dwc3-msm-core.c:4319`）
2. **写 UDC 时这些路径压根不会执行**：如“发现 2”已用 D3-lite 真实日志证明，因为 `ssusb@a600000` 无 `extcon`/`usb-role-switch`，`dwc3_otg_sm_work()` 在 `16.53s` 已进入 `DRD_STATE_PERIPHERAL` 并永久持有 `mdwc->dev`（`in_lpm=0`, `usb30_prim_gdsc num_users=1`）和 `dwc->dev`（`RPM_ACTIVE`）的 runtime PM 引用。`19.47s` 写 UDC 时，`dwc3_gadget_pullup()` 的 `pm_runtime_get_sync(dwc->dev)` 直接返回 `1`，**根本不会进入 `dwc3_runtime_resume()` 或 `dwc3_msm_resume()`**。
3. **唯一执行到 `dwc3_msm_resume()` 的时机早已成功**：`dwc3_msm_resume()` 仅在 `16.465s` 初始化时执行过一次，D2 和 D3-lite 均已证明该次 `usb_phy_set_suspend(ss/hs, 0)` 无任何挂起或错误；此时用 `skip_phy_runtime=1` 跳过它，不仅救不了 `19.47s` 的 `write_UDC`，反而可能在 `16.465s` 破坏 `phy->in_suspend` 初始状态机（`phy-msm-ssusb-qmp.c:732-778`）。

### 替代假设
替代假设即问题 1 的**排名 1（首次 DWC3 DMA 撞上 `apps_smmu`/`anoc_1_tbu` + 无 `interconnects` 投票）**与**排名 2（`dwc3-msm-ops.c` kretprobe 在 `run_stop`/`pullup` 触发原子上下文崩溃 + `CONFIG_PANIC_TIMEOUT=-1` 即时重启）**，辅以排名 3（HS-only 排除 SS QMP PHY）。

---

## 问题 3：无 UART、无 `/dev/mem`、ramoops 不跨冷复位前提下的可行取证办法

按**可行性 × 证据密度 / 风险比**从高到低排序：

### 方案 A（首选，最高证据密度）：`CONFIG_CRASH_DUMP=y`（kdump-to-reader）——把现有 4.19 FunctionFS reader 作为 crash kernel
- **具体路径**：
  1. 确认 ARM64 `kernel_platform/common/arch/arm64/kernel/machine_kexec_file.c:44-98` 与 `kernel/kexec_file.c:279-415` 已完整实现 `KEXEC_FILE_ON_CRASH`；目前仅因 `arm-b-patched` IKCONFIG 中 `# CONFIG_CRASH_DUMP is not set` 导致 `kernel/panic.c:328` 的 `__crash_kexec(NULL)` 是空桩。
  2. 以现有 Arm-B 私有内核配置为基础，仅开启 `CONFIG_CRASH_DUMP=y`（保留所有已有改动与模块 ABI），cmdline 追加 `crashkernel=128M`（或 `192M`）。
  3. 在 `init_kexecfull.c` 执行 `write_UDC` **之前**，用 `sc5(SYS_kexec_file_load, kfd, ifd, sizeof(cmdl), (long)cmdl, KEXEC_FILE_ON_CRASH)`（`KEXEC_FILE_ON_CRASH = 2`）预加载已验证的 `/rkernel` + `/rinitrd`（4.19 FunctionFS reader）。
  4. 当 `write_UDC` 触发任何 Linux `panic()`（SError / IRQ oops / kprobe `BUG()` / CFI / UBSAN）时，`panic()` 在 `emergency_restart()` 之前调用 `__crash_kexec()` 直接热跳转到 4.19 reader（DDR 全程不断电），由现有 PyUSB 脚本直接拉出含完整 Oops/SError/PC/LR/ESR/调用栈的 `ramoops` 4 MiB 原始日志！
  5. **双重判定价值**：即使 kdump 仍未触发而设备在 `t≈53s` 经 `PS_HOLD` 回到 stock，也直接 100% 排除所有 Linux `panic()` 路径，钉死为**硬件/TZ/SMMU/NoC 直接拉低 `PS_HOLD`**！
- **风险**：需要重编核心 `Image` 并确认模块 CRC 兼容（此前 `usb-phy-core-controlled-pair-20261129` 已有成熟隔离构建流水线）；`crashkernel` 预留地址需避开 `0xB0000000` ramoops 与 `0x9FE00000` `kboot_uboot_logmem`（`memblock` 避让 `no-map` 区域）。

### 方案 B（零内核重编、极低成本的定性探针）：cmdline 加 `panic=0`（或 `/proc/sys/kernel/panic` 写 `0`）+ Host 侧 `dmesg -w` / `usbmon`
- **具体路径**：
  - 在 `d3/cmdline.txt` 追加 `panic=0`（覆盖 `CONFIG_PANIC_TIMEOUT=-1`），或在 `init_kexecfull.c:1587` 写完 `panic_on_oops=0` 后顺手写 `/proc/sys/kernel/panic` 为 `0`；同时在宿主机运行 `dmesg -w`（观察 `xhci_hcd` 是否出现端口连接/复位/枚举失败日志，而不仅仅是 `lsusb` 每秒轮询）。
  - **判定**：若设备不再于 `t≈53s` 返回 stock（而是停留至 170s 或更久），则证明故障是 **Linux `panic()`**（而非硬件直拉 `PS_HOLD`），且 `dmesg -w` 能揭示 `RUN_STOP=1` 是否已到达物理线缆。
- **风险**：仅给予定性分类与时间/总线侧信道，不直接吐出 5.15 栈日志；若挂死需依赖手动复位或 `wdchild`（注意 `panic()` 会停掉调度器导致 `wdchild` 失效，因此最好设为 **`panic=45`** 而不是 `panic=0`：如果 `t≈98s`（`23+45+30`）回 stock，就既 100% 证明是 Linux `panic()`，又保证设备自动恢复无需人工干预！）。

### 方案 C（跨冷复位 DDR 探针，需先做对照验证）：通过 5.15 轻量诊断 `.ko` 写 `kboot_uboot_logmem@0x9FE00000` 安全尾区或独立未清零 DDR
- **具体路径**：`dtb-v3e.dtb` 中 `kboot_uboot_logmem@0x9FE00000`（2 MiB，`xbluefi-offset = 0x1f7000`）是 stock `/proc/boot_dmesg` 的来源，内核模块可通过 `memremap()` 写入无需 `CONFIG_DEVMEM`。
- **风险**：高不确定性。实测 `ramoops@0xB0000000` 在 `PS_HOLD` 冷复位后为空（`rec-pstore-ls.txt` 为空），说明 XBL/SDI 复位可能丢失 DDR 自刷新或覆写部分区域；必须先在 D3-lite/已知正常复位上验证目标偏移是否跨 `PS_HOLD` 存活，不能直接拿它去打未知故障。

### 方案 D（不推荐）：直接写 UFS 块设备（`oplusreserve5`）、硬件 Watchdog、改 4.19 reader 读其他 DDR 区
- **写 UFS 块设备**：`arm-b-patched` IKCONFIG 中 `# CONFIG_SCSI_UFS_QCOM is not set`；`PROGRESS.md:1169-1248` 已证实 5.15 UFS 模块链庞大且依赖 SMMU/时钟，此前 `modinit1`/`modinit2` 均未写盘成功，且原始写块设备有破坏分区表/数据的真实风险。
- **硬件 Watchdog（`qcom,wdt@17c10000`）**：当前故障在 `write_UDC` 后 0–2s 就触发 `PS_HOLD` 硬复位，早于 WDT bark/bite 周期（~10–20s），且 WDT 复位同样是冷复位不保留日志（开启 dload/minidump 又有落入 EDL 风险）。
- **改 4.19 reader 扫描其他 DDR 区域**：仅在 5.15 成功 kexec 到 4.19 reader 时生效；当前 5.15 根本走不到 kexec 就硬复位进了 stock 4.19，改 reader 毫无作用。

---

## 问题 4：如果只允许再做一次设备实验，应该选哪个？

### 唯一推荐实验：`CONFIG_CRASH_DUMP=y`（预加载现有 4.19 reader 作为 kdump crash kernel）+ D3 基准不变
- **明确单变量**：保持 D3 的 DT（`dtb-v3e.dtb`）、38 个模块（含未修改的 `dwc3-msm.ko`）、configfs ACM 配置和 `write_UDC` 序列**完全不变**；仅改变**崩溃捕获路径**（`Image` 仅加 `CONFIG_CRASH_DUMP=y` + cmdline `crashkernel=128M` + `init_kexecfull.c` 在 `write_UDC` 前增加 `kexec_file_load(..., KEXEC_FILE_ON_CRASH)` 预加载现有 4.19 reader，同时在宿主机并行记录 `dmesg -w`）。
  - *(注：如果严格禁止重编 `Image`、只允许改 `cmdline`/`init` 或单个 `.ko`，次选单变量为 `cmdline` 追加 `panic=45` 并在 `dwc3-msm.ko` 用模块参数跳过 `dwc3_msm_kretprobe_init()` — 但两者不可同时改；若只允许改 1 个变量且不重编 `Image`，优先 **`dwc3-msm.ko` 仅加 `disable_kretprobes=1`** 或 **`cmdline` 仅加 `panic=45`**。之所以把 kdump 排第一，是因为它是唯一能在**一次启动内直接拿到崩溃 PC/LR/ESR/调用栈**、终结盲调的方案。)*
- **离线先决校验**：确认 `KEXEC_FILE_ON_CRASH` 在 `D3-lite`（不写 UDC）逻辑下加载返回 `rc=0` 且不影响常规路径，新 `Image` 与现有 38 个 `.ko` 的 Module.symvers/CRC 100% 匹配。
- **预期日志与严格分支判定**：
  1. **分支 1（高概率命中，`capture_ok=1` 且由 crash kexec 触发）**：在 `t ≈ 22–35s` 宿主机直接捕获到 `22d9:2767` FunctionFS reader，4 MiB 日志中包含 `FX3DIAG: GADGET step=symlink_acm_usb0 rc=0` 之后的完整 `Kernel panic` / `SError` / `Oops` / `CFI` / `BUG` 调用栈与寄存器现场 → **直接定位到唯一根因函数与指令地址**。
  2. **分支 2（`capture_ok=0`，且 `t ≈ 53s` 经 `PM: HARD RESET by PS_HOLD` 回到 stock，kdump 未触发）**：一次性排除全部 Linux `panic()` / SError / kretprobe `BUG()` / CFI / UBSAN 路径 → **直接锁定为硬件/TZ/NoC/SMMU 直接拉低 `PS_HOLD`**（排名 1：`apps_smmu`/`anoc_1_tbu` DMA 故障或 `aggre1_noc` 无 interconnect 投票），下一步直指恢复 `apps_smmu` / `interconnects` DT 契约，不再浪费时间在驱动软逻辑上。
  3. **分支 3（主机 `dmesg -w` 观察到端口事件且 `capture_ok=1` 正常返回）**：说明原故障偶发或受内存布局影响（极低概率）。
- **明确停止条件**：
  - 严格执行 **1 次** `fastboot boot`，无论 `capture_ok=1` 或 `0` 均立即停止，禁止自动重试；
  - 若宿主机 180s 内无 `ffs_reader` 且无 `adb_normal`/`adb_recovery` 返回，停止测试并执行人工恢复检查；
  - 若设备回到 stock，必须验证 `boot_completed=1`、`uname=4.19.325-perf+`、`STOP` 熔断器状态与 pre/post `oplusreserve5` + `proc-boot_dmesg` 快照齐全后即收口。

---

## 问题 5：是否存在比“修驱动”更稳妥的中间里程碑？

**存在，而且应当把“排雷/降维验证”拆成两个比硬改驱动更稳妥的中间里程碑：**

1. **里程碑 M1（观测闭环优先，不改 USB 驱动逻辑）**：建立 `CONFIG_CRASH_DUMP=y` kdump-to-reader（或 `panic=45` 定时定性探针），先结束“一旦失败就 `capture_ok=0` 无日志”的盲人摸象状态。这是整个 5.15 移植（包括后续 `arm_smmu`、UFS、显示、Wi-Fi）的通用基础设施，投入产出比最高。
2. **里程碑 M2（HS/FS-only 降维 USB 枚举，彻底绕开 SS QMP PHY）**：
   - 在 `dtb-v3e.dtb` 中将 `dwc3@a600000` 的 `maximum-speed` 从 `"super-speed"` 改为 `"high-speed"`，并按上游 `sm8250.dtsi:2456-2457` 补齐 `snps,dis_u2_susphy_quirk;` 和 `snps,dis_enblslpm_quirk;`（以及去掉非必需的 `qcom,num-gsi-evt-buffs`）。
   - 查看源码可确认：`dwc3_msm_core_init()`（`dwc3-msm-core.c:5567`）、`dwc3_otg_start_peripheral()`（`dwc3-msm-core.c:6776`）、`dwc3_override_vbus_status()`（`dwc3-msm-core.c:6722`）以及 `dwc3_msm_suspend/resume()`（`dwc3-msm-core.c:3982,4153`）**全部以 `dwc3_msm_get_max_speed(mdwc) >= USB_SPEED_SUPER` 为门控**！一旦设为 `"high-speed"`，驱动会自动跳过全部 SS QMP PHY 初始化/connect/runtime 操作，并通过 `dwc3_msm_set_clk_sel()` → `dwc3_msm_switch_utmi(mdwc, 1)`（`dwc3-msm-core.c:3114-3149`）切换为纯 UTMI（HS/FS）模式，彻底剥离 `usb3_dp_phy_gdsc` dummy regulator 风险。
   - **前提边界**：如果 M1 证实根因是排名 1（`apps_smmu` / `anoc_1_tbu` DMA 或缺 `interconnects`），那么 HS-only 同样要做 EP0 DMA，仍需配合补齐 5.15 `interconnects` 或解决 `arm_smmu`；只有在 DMA 通路可用后，HS-only 才能作为最稳妥的首个 USB 枚举里程碑（先拿到 480Mbps ACM/FFS 控制台，再碰 SS PHY）。
3. **里程碑 M3（离线可控排障：剥离 vendor kretprobe 干扰）**：`dwc3-msm-ops.c` 的 11 个 kretprobe 是高通为了 GSI/吞吐量优化与 Oplus 充电补丁加的旁路钩子，并非基本 USB gadget 枚举所必需；在确认根因前或作为独立单变量，关闭 `dwc3_msm_kretprobe_init()`（尤其 `entry_dwc3_gadget_run_stop`）可以大幅减少 `CFI + SCS + BRK atomic context` 的不确定性。

---

## 附：关键源码与实机证据索引

| 证据项 | 文件路径与行号 | 证实的事实 |
|---|---|---|
| D3/D3-E/D3-MS 硬复位时间线 | `/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-d3e-20261129/test.log:19-45`；`usbfix-msm-dwc3-d3ms-20261129/test.log:19-45` | `t=53s` 直接回到 stock `adb_normal`，推算复位发生在 `t≈22-24s`（`write_UDC` 后 0–2s） |
| PMIC `PS_HOLD` 硬复位 | `/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-d3-20261129/rec-resetlines.txt:1`；`rec-boot_dmesg.txt:51,194,1241-1242` | `PM: HARD RESET by PS_HOLD`，`HW Wdog Setting from PCD : Disabled` |
| `wdchild` 170s 与 `panic_on_oops=0` | `/home/bruce/kernel_build/fx3_device_analysis/msm-dwc3-consumer-stage-d1-20261129/d3/init_kexecfull.c:29,1587` | 用户态 watchdog 需 170s，绝非 22s 复位源；`panic_on_oops=0` 不拦 SError/IRQ panic |
| 5.15 IKCONFIG 关键配置 | `/home/bruce/kernel_build/fx3_device_analysis/usb-phy-core-controlled-pair-20261129/packages/arm-b-patched/kernel.Image`（IKCFG） | `CONFIG_PANIC_TIMEOUT=-1`、`CONFIG_CFI_CLANG=y`（非 permissive）、`CONFIG_UBSAN_TRAP=y`、`# CONFIG_CRASH_DUMP is not set`、`# CONFIG_SCSI_UFS_QCOM is not set` |
| `ssusb` 无 `extcon`/`interconnects` | `/home/bruce/kernel_build/fx3_device_analysis/msm-dwc3-consumer-stage-d1-20261129/d3/dtb-v3e.dtb`（反编译） | 无 `extcon`、无 `usb-role-switch`、无 `interconnects`、无 `iommus`，保留 `qcom,num-gsi-evt-buffs=<3>` |
| 默认进入 `DRD_STATE_PERIPHERAL` 并常驻 ACTIVE | `/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:6145-6174,6760,6934-7009` | probe 默认 `vbus_active=true` → `start_peripheral(1)` 持 `dwc->dev` 和 `mdwc->dev` RPM 计数；D3-lite 日志第 3 次 `Update TYPEC CTRL(3)`@16.532s + `GDSC num_users=1`@19.466s 佐证 |
| `pullup` 不走 `dwc3_msm_resume` | `/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/gadget.c:2651-2713` | `pm_runtime_get_sync` 返回 `1` 直接进 `soft_connect`，证伪 `skip_phy_runtime` |
| 首次 DWC3 DMA 事务 | `/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/ep0.c:276-288`；`gadget.c:2545-2561,2857` | `dwc3_ep0_out_start` 发 `DEPSTRTXFER` 读 TRB + `RUN_STOP=1` 写 `ev_buf` |
| `dwc3-msm` 无 interconnect 投票 | `/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:3765-3795,5741-5749` | `No interconnects found` → `icc_set_bw` 全部空操作 |
| `dwc3-msm-ops.c` kretprobe 原子上下文 | `/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-ops.c:65-182,255-270`；`common/arch/arm64/kernel/probes/kprobes.c:212-366` | `entry_dwc3_gadget_run_stop` 在 ARM64 `BRK` kprobe 上下文调用 `dev_info` + `sched_set_normal` |
| `skip_phy_runtime` 补丁范围 | `/home/bruce/kernel_build/fx3_device_analysis/dwc3-skip-phy-runtime-20261129/patch/dwc3-msm-skip-phy-runtime.patch:20-102` | 仅覆盖 `dwc3_msm_suspend`/`resume`/`ext_event_notify` 中的 `usb_phy_set_suspend` |
| HS-only UTMI 门控与上游 quirk | `/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:3114-3149,5567`；`sm8250.dtsi:2451-2460` | `maximum-speed="high-speed"` 自动跳过 SS PHY 并切 UTMI；上游带 `dis_u2_susphy_quirk` 与 `dis_enblslpm_quirk` |
| ARM64 kdump 支持 | `/home/bruce/kernel_build/oneplus11_a16/kernel_platform/common/arch/arm64/kernel/machine_kexec_file.c:44-98`；`common/kernel/kexec_file.c:279-415` | 原生支持 `KEXEC_FILE_ON_CRASH` |

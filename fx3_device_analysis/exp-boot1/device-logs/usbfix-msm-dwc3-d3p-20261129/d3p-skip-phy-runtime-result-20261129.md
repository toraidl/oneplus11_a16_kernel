# D3-P：skip_phy_runtime 无效（2026-11-29）

镜像 `87563511`。在 D3（ACM + 写 UDC）基础上，`dwc3-msm` 以
`skip_phy_runtime=1` 加载：保留 core_init、PHY init、gadget、UDC，
只在 resume/suspend 跳过 `usb_phy_set_suspend(hs/ss)`。

结果：`capture_ok=0`，约 125 秒回 stock，与 D3 相同。

## 结论

- PHY runtime suspend/resume 不是 write_UDC 的挂起点。
- 与 Gemini 4 Neon 的独立分析一致：DT 没有 extcon/role-switch，
  `dwc3_otg_start_peripheral` 已让 ssusb/dwc3 常驻 RPM ACTIVE，
  write_UDC 时 `pm_runtime_get_sync` 直接返回，不会进入
  `dwc3_msm_resume` / `usb_phy_set_suspend`。

## Gemini 的根因假设（待验证）

1. **首位**：`soft_connect` 的 EP0 `DEPSTRTXFER` / `RUN_STOP` 触发首次
   DWC3 AXI DMA；此时 apps-SMMU 未接管、`No interconnects found`
   （AggreNoC 零投票），可能引发 NoC/SMMU 复位或 SError。
2. **次位**：`dwc3-msm-ops.c` 的 `entry_dwc3_gadget_run_stop` kretprobe
   在 ARM64 BRK 原子上下文调用 `dev_info`/`sched_set_normal` 触发崩溃。

两者都在公共路径，所以 ACM 与 mass_storage 必同时触发。

## 其建议（未执行）

- 单变量开启 `CONFIG_CRASH_DUMP=y` + `crashkernel=128M`，在 write_UDC 前
  用 `KEXEC_FILE_ON_CRASH` 预加载 4.19 reader，抓 panic/oops 调用栈；
- 若仍 53 秒硬复位，则钉死为硬件/TZ `PS_HOLD` 复位；
- 次选：cmdline 加 `panic=45` 做定性分流。

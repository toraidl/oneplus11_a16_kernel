# UDC bind 阻塞：当前证据链与剩余假设（2026-11-29）

## 已排除

| 假设 | 证据 |
|---|---|
| configfs / init 本身 | D3-lite 全部步骤 rc=0，capture 成功 |
| ACM / gserial | D3-MS 用 mass_storage 也挂 |
| PHY runtime suspend/resume | D3-P 用 skip_phy_runtime=1 也挂 |
| 父进程等待子进程 | D3-E fork 子进程写 UDC 也挂 |
| PS_HOLD 作为 D3 特有信号 | 成功的 D1-noarm 也有同样 post-dmesg 记录 |

## 剩余假设（未证）

1. **EP0 首次 DMA 撞未接管的 apps-SMMU**：
   D2 只做 PHY init，不做 DMA；D3 bind 触发 EP0 `DEPSTRTXFER`/`RUN_STOP`，
   这是第一次 USB DMA。DT 删了 `iommus`，但硬件 SMMU 仍在，
   DMA 地址可能被拦截。
2. **AggreNoC 零投票**：
   `dwc3-msm` 用 `of_icc_get("usb-ddr"/"usb-ipa"/"ddr-usb")`，
   DT 只有旧式 `qcom,msm-bus`，没有 `interconnect-names`/`interconnects`，
   所以 `icc_paths` 全为 NULL，`icc_set_bw` 不执行。
3. **dwc3-msm-ops kretprobe**：
   `entry_dwc3_gadget_run_stop` 在原子上下文调用 `dev_info`/`sched_set_normal`。

## 取证限制

- 无 UART、`CONFIG_DEVMEM` 未设置；
- ramoops 在 `0xB0000000`，不跨重启；
- 失败运行没有 FFS reader，5.15 日志无法取出；
- 失败的复位机制尚未确定（PS_HOLD 记录不可靠）。

## 可选的下一步

1. **crashkernel 取证**：`CONFIG_CRASH_DUMP=y` + `crashkernel=128M`，
   write_UDC 前 `KEXEC_FILE_ON_CRASH` 预加载 reader。能抓 panic/oops，
   但对 TZ/硬件复位无效。
2. **DT 补 interconnect**：参考 `sa410m-usb.dtsi` 的
   `interconnect-names`/`interconnects`，给 kona 的 ssusb 补三条路径。
   需要 kona 的 icc provider 和 master/slave ID。
3. **恢复 iommus + 修 arm_smmu**：能从根上让 USB DMA 受 SMMU 管理，
   但 arm_smmu 自身 ID0 挂起未解。
4. **暂停 UDC bind**：保留 D2 的 UDC 注册成果，转向 apid31 或其它。

## 建议

先做 2（DT interconnect），因为它成本低、单变量，且直接针对
Gemini 的“零投票”假设；若无效，再做 1（crashkernel）取证。

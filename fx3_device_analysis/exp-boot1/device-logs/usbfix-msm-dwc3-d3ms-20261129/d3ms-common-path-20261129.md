# D3-MS：mass_storage 也挂起，确认是 composite/UDC 公共路径（2026-11-29）

镜像 `f3dd2258`。把 `acm.usb0` 换成 `mass_storage.0`，其余 configfs 步骤和写 UDC 不变。

结果：`capture_ok=0`，63 秒回 stock。

## 结论

- ACM（gserial）与 mass_storage（非 gserial）都在写 UDC 后全局挂起。
- 因此挂点不在 ACM/gserial，而在 **composite/UDC 公共路径**：
  `configfs_composite_bind → udc_bind_to_driver → dwc3_gadget_start (IRQ) →
   usb_udc_connect_control → dwc3_gadget_pullup → pm_runtime_get_sync →
   dwc3 core/glue resume → soft_connect / EP0`。
- 这与静态分析给出的最高风险段一致。

## 剩余未知

- 具体是 pullup 的 PM/runtime resume、PHY runtime 操作、还是 EP0 命令。
- 全局挂起导致 5.15 日志无法通过 kexec reader 取出。

## 下一步候选

1. 检查 hard/soft lockup detector 是否会在挂起时自动 panic 并写 pstore/ramoops；
2. 或修改 dwc3-msm 的 gdsc_only 路径，让 core_init/populate 正常但跳过 pullup 的 PHY runtime 操作；
3. 或用 4.19 stock 对照确认硬件/PHY 正常。

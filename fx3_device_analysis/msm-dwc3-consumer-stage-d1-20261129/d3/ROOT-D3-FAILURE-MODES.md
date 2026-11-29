# D3 失败模式预分析（root，2026-11-29）

D3 目标：configfs + `acm.usb0` + 绑定 `a600000.dwc3`，host 侧看到 `1d6b:0104`。

## 1. 配置阶段可能的失败

| 步骤 | 失败表现 | 预判 |
|---|---|---|
| mount configfs | `/sys/kernel/config` 不存在或 EBUSY | initramfs 需要先创建挂载点；`CONFIG_CONFIGFS_FS=y` 已内建 |
| mkdir `usb_gadget/g1` | EEXIST / ENOENT | 若上次运行残留，需要先清理；单次运行不存在 |
| 写 `idVendor` 等 | ENOENT | 属性文件在 `mkdir` 后才出现；顺序必须正确 |
| mkdir `functions/acm.usb0` | ENODEV | `CONFIG_USB_F_ACM=y` 已内建，function 驱动应已注册 |
| symlink | EEXIST / ENOENT | 目标路径必须存在 |
| 写 `UDC` | EBUSY / EINVAL | 若 composite 未 ready、或 UDC 已被占用 |

## 2. 绑定之后可能的失败

- **无 VBUS**：`dr_mode forced to gadget` 且 OTG 状态机可能没有真实 VBUS；
  设备通过 USB 连接时 VBUS 应该存在，但 5.15 PHY 重新初始化会短暂断开。
- **SS 链路失败**：`maximum-speed="super-speed"`，若 SSPHY/电源岛未就绪，
  链路可能降速或失败；HS 回退是合理结果。
- **DMA 不可用**：`dwc3 msm iommu domain not available`，gadget DMA 走父设备
  bypass；如果 composite 的 DMA 分配失败，绑定会报错。
- **host 侧端口号漂移**：lsusb 只看 VID:PID，不受端口影响。

## 3. 判据

PASS：
- `FX3DIAG: GADGET result=BOUND`
- host `usb-watch.log` 出现 `1d6b:0104`
- host `dmesg` 出现 `new high-speed USB device` 或 `new full-speed`

PARTIAL：
- UDC 绑定成功但 host 无枚举 → 检查 VBUS/链路/PHY，不宣称 USB 可用。

FAIL：
- 任一步 `FX3DIAG: GADGET step=... rc=<0 之外>`，或写 UDC 失败。

## 4. 不改变的因素

- 不改 DT、不加载 arm_smmu、不改 PHY 驱动。
- 如果失败，先按 step 定位，不同时改多个变量。

# `bridge configuration invalid ([bus ff-ff])` 与 `rc=134` 定论（SM8250 / QCA6390）

## 1. `[bus ff-ff]` 的真正原因：不是 DT `bus-range` 冲突，也不是 `parf/reg` 窗口错

- **排除 DT / `parf/reg`**：若 `parf/ecam/reg` 窗口配置错误，RC 根本不可能在开机时枚举出 `0000:01:00.0 = 17cb:1101`。`bus-range=<0 1>` 与 `device_type="pci"` 均正确。
- **真正原因：`msm_pcie_oper_conf()` 的软件门禁把包括 bus 0（RC 自身）在内的所有 config 访问全部截断并返回 `0xffffffff` + `PCIBIOS_DEVICE_NOT_FOUND (134)`**。
- 源码铁证（`wifi-8/work/pci-msm/drivers/pci/controller/pci-msm.c`）：
  - **L3498**：`if (!dev->cfg_access)` → `*val = ~0; return PCIBIOS_DEVICE_NOT_FOUND;`（**连 `bus 0` RC 自身也拦截**）
  - **L3515**：`if (dev->link_status != MSM_PCIE_LINK_ENABLED)` → `*val = ~0; return PCIBIOS_DEVICE_NOT_FOUND;`（**同样拦截 `bus 0` RC 自身**）
- 当手动 `bind` 触发 `pci_rescan_bus` 读 `0000:00:00.0`（RC）的 `0x18`（Primary/Secondary/Subordinate Bus）寄存器时，被上述门禁直接返回 `0xffffffff`，内核即报 `bridge configuration invalid ([bus ff-ff]), reconfiguring`。
- **谁锁死了门禁（三条唯一路径）**：
  1. **Linkdown IRQ (`pci-msm.c:6799-6831`)**：端点断电/复位触发 `msm_pcie_handle_linkdown()` → 设 `dev->link_status = MSM_PCIE_LINK_DOWN`（L6806）并拉低 `PERST`（L6828）。
  2. **`config_recovery` (`pci-msm.c:3581-3586`)**：任意一次读到 `0xffffffff` 即设 `dev->cfg_access = false`，调度 `handle_link_recover()`（L6218），后者仅通知已注册 client；因 `!CONFIG_PCI_MSM` 下 `cnss2` 未注册 client，**`cfg_access` 永久卡死在 `false`**。
  3. **Suspend (`pci-msm.c:9607,9636`)**：`msm_pcie_fixup_suspend()` 设 `cfg_access = false` 并调 `msm_pcie_disable()`（`link_status = MSM_PCIE_LINK_DISABLED`）。

## 2. `of_irq_parse_pci rc=134` 定论

- **定论：是 `pci-msm` 软件门禁拒绝 config 访问（config 访问被截断），而非“物理设备不在”**。
- `134` = `0x86` = `PCIBIOS_DEVICE_NOT_FOUND`（`include/linux/pci.h:745`），由 `of_irq_parse_pci()`（`drivers/pci/of.c:448`）调 `pci_read_config_byte(PCI_INTERRUPT_PIN)` 时被 `msm_pcie_oper_conf`（L3498/L3515）直接返回。
- 连 SoC 内部 `0000:00:00.0`（`dm_core`）都读出 `ff-ff`，证明请求根本没到达硬件寄存器。

## 3. 修复方向（不改 DT；先定位首次冷启动锁门事件 + 补链路恢复）

1. **DT 不需要再改**：保留 `device_type="pci"`、`bus-range=<0 1>`、`ranges`、`reg`。
2. **先拿冷启动首因日志**（为何 `0e02d300` 冷启动仍未自动绑定，以及是谁在 21 s 锁死了 `cfg_access` / `link_status`）：
   ```sh
   dmesg | grep -iE 'PCIe:|msm_pcie|cnss|0000:00:00|0000:01:00|link.*down|recover|suspend|msi|mhi' | head -n 80
   ```
   重点看 `cnss_probe` 首次加载时的第一条 `err =`（例如 `Failed to get enough MSI vectors (32)` 或 `cnss_pci_register_mhi` 失败 → 随后 `cnss_power_off_device()` 触发 Linkdown IRQ 把 `link_status` 置 `LINK_DOWN`）。
3. **驱动补丁方向**：
   - 修复冷启动日志里首次 `cnss_pci_probe` 的真正报错（若是 32-vector MSI 分配失败，在 `pci_platform.h` 放开 `cnss_pci_fallback_one_msi`）。
   - 若要支持断链后恢复/手动重新 `bind`：在 `cnss2/pci_platform.h` 的 `_cnss_pci_enumerate()` 中，当 `bus != NULL` 且读 `bus->self` 的 `PCI_VENDOR_ID` 为 `0xffff`（门禁已锁）时，调用 `00-pci-msm-drv` 导出的 `msm_pcie_pm_control()` 走一次 suspend/resume 重训链路（恢复 `link_status = ENABLED` + `cfg_access = true`），再 `pci_rescan_bus`。

## 4. 用户态最小验证（区分 RC 门禁锁死 vs 端点问题）

**注意**：`/sys/bus/pci/devices/.../vendor` 只读内核缓存；必须读 `config` 文件才会真实触发 `msm_pcie_oper_conf`：
```sh
# 1) 读 RC 自身 (bus 0) 实时 config 前 32B（含 VID/DID 与 0x18 bus 号）
od -An -tx4 -N 32 /sys/bus/pci/devices/0000:00:00.0/config
# 2) 读端点 (bus 1) 实时 config 前 32B
od -An -tx4 -N 32 /sys/bus/pci/devices/0000:01:00.0/config
# 3) 查看 pci-msm 调试状态（link_status / cfg_access）
ls /sys/kernel/debug/pci* 2>/dev/null
```
- **判据 A**：`0000:00:00.0/config` 全是 `ffffffff`（或读失败）→ **100% 证实 `pci-msm` 软件门禁锁死**（`cfg_access=false` 或 `link_status!=ENABLED`）。
- **判据 B**：`0000:00:00.0/config` 首字为有效 QCOM RC ID（如 `xxxx17cb`），仅 `0000:01:00.0/config` 为 `ffffffff` → RC 门禁正常，单纯是端点掉电/链路未起。

# 定死 `0xffff` / `rc=134` 根因与修复方案（SM8250 / QCA6390）

## 1. 定死：谁把 PCIe 端点弄成 `0xffff`？

**不是 `msm_pcie_enumerate(0)` 把链路置低**（`pci-msm.c:6035` 的 `msm_pcie_config_link_pm(dev, true)` 只配置 Common Clock / CPM / L1SS / L1 / L0s，不会关链路或清 `cfg_access`）。

**真凶是 `cnss2` 在首次 `cnss_pci_probe` 必败后的清理断电链，叠加 `!CONFIG_PCI_MSM` 空 stub：**
1. **必败点（21 s 首次 probe）**：`wifi-8b` 编译 `60-cnss2.ko` 时未启用 `CONFIG_PCI_MSM`，走的是 `pci_platform.h:195` 空 stub：
   `static inline int cnss_pci_get_msi_assignment(...) { return 0; }`（未赋值 `pci_priv->msi_config`）。
   进入 `cnss_pci_enable_msi()`（`pci.c:5266-5277`）后，L5274 `if (!msi_config)` **100% 命中**，报 `msi_config is NULL!` 并返回 `-EINVAL`。
2. **断电杀链路**：
   - `cnss_pci_probe()`（`pci.c:7295`）失败清理 `plat_priv->bus_priv = NULL`。
   - `cnss_pci_init()`（`pci.c:7538-7547`）见 `!plat_priv->bus_priv` → 调用 `pci_unregister_driver(&cnss_pci_driver)`（所以 `/sys/bus/pci/drivers/` 无 `cnss_pci`），返回 `-ENODEV`。
   - `cnss_wlan_device_init()`（`main.c:5088-5110`）捕获失败 → 调用 **`cnss_power_off_device(plat_priv)`（`power.c:1192-1203`）**，**拉低 `wlan-en-gpio` 并关闭 4 路 `vdd-wlan-*`**，随后在 `retry` 循环里再次 `cnss_power_on_device(plat_priv, true)`（`Kbuild:73` 开了 `CONFIG_PULLDOWN_WLANEN`，`power.c:1152-1170` 先拉低 4-5 ms 再拉高）。
   - 因为 `pci_platform.h:190` 的 `cnss_set_pci_link()` 是空 stub，且 `_cnss_pci_enumerate()` 在 `pci_find_bus(0,0)!=NULL` 时只跑 `pci_rescan_bus` **不再调 `msm_pcie_enumerate`/`msm_pcie_pm_control`**，QCA6390 断电复位后 RC0 链路永久断开。
3. **永久 `0xffff` + `rc=134`**：此后每次读 config，进入 `msm_pcie_oper_conf()`（`pci-msm.c:3525` `!msm_pcie_is_link_up(dev)` 或 L3585 触发 `config_recovery` 设 `dev->cfg_access = false`）直接返回 `PCIBIOS_DEVICE_NOT_FOUND`（`0x86 = 134`）和 `*val = ~0`（`0xffff`）。

## 2. 为什么 58 s 时 `0000:01:00.0` 已存在且显示 `17cb:1101`，但平台驱动未绑定？

- `qcom,boot-option = <1>` 确实阻止了 RC0 预枚举；**正是 `60-cnss2.ko` 在 ~21 s 首次 `cnss_probe()` 里上电并调用 `msm_pcie_enumerate(0)` 枚举出了 `0000:01:00.0`**。
- 58 s 时 `/sys/bus/pci/devices/0000:01:00.0/{vendor,device}` 读到 `17cb:1101`，是因为 sysfs 读的是枚举时缓存在内核 `struct pci_dev` 内存里的 ID，**不是实时 PCIe config 事务**；此时硬件早在 21 s 清理阶段已被 `cnss_power_off_device()` 断电、链路已断。
- 因为 21 s 首次 `cnss_probe()` 最终返回 `-ENODEV`（`cnss_pci_init` 失败），内核将其解绑且不放进 `devices_deferred`；之后手动 `bind` 只会重复“无链路重训下读死链 → `rc=134` / `0xffff`”。

## 3. 最小修复方案（`60-cnss2.ko` 补丁，不改 DT、不改 `pci-msm`）

需要修 **2 个必中点**（同一份补丁），均位于 `wifi-8b/work/wlan-src/platform/cnss2/`：

1. **补齐 QCA6390 MSI 分配表**（`pci_platform.h` 约 L195，`!CONFIG_PCI_MSM` 分支）：
   将空 stub `cnss_pci_get_msi_assignment()` 改为赋值静态 32-vector 表（与 `pci_qcom.c:7-16,471-476` 一致）：
   ```c
   static struct cnss_msi_config cnss_qca6390_msi_cfg = {
       .total_vectors = 32,
       .total_users = 4,
       .users = (struct cnss_msi_user[]) {
           { .name = "MHI",  .num_vectors = 3,  .base_vector = 0 },
           { .name = "CE",   .num_vectors = 10, .base_vector = 3 },
           { .name = "WAKE", .num_vectors = 1,  .base_vector = 13 },
           { .name = "DP",   .num_vectors = 18, .base_vector = 14 },
       },
   };
   static inline int cnss_pci_get_msi_assignment(struct cnss_pci_data *pci_priv)
   {
       pci_priv->msi_config = &cnss_qca6390_msi_cfg;
       return 0;
   }
   ```
2. **禁止在无 `cnss_set_pci_link` 时于 probe 末尾断电**（`pci.c:7343` `cnss_pci_probe()`）：
   当前 L7343 调用 `cnss_pci_suspend_pwroff(pci_dev)`（`pci.c:7194-7215`），若 `suspend_pwroff==true` 会调用空 stub `cnss_suspend_pci_link()` 再调用 `cnss_power_off_device()`，同样会把刚 probe 好的 QCA6390 断电致死链。
   **改法**：在 `#ifdef CONFIG_PCI_MSM` 内保留 `cnss_pci_suspend_pwroff(pci_dev);`，`!CONFIG_PCI_MSM` 下跳过它（保持电源与链路常开，直到 `90-qca_cld3_wlan` 接管），或把 `cnss_set_pci_link()` 接到 `msm_pcie_pm_control()`。

## 4. 可证伪上机判据（冷启动，不手工预枚举/不手工 bind）

- **成功判据**：
  1. `dmesg` 出现 `CNSS2: QCA6390 RC0 enumeration handoff returned 0`，**不再出现** `msi_config is NULL!`、`of_irq_parse_pci: failed with rc=134`、`config ID: 0xffff`。
  2. `dmesg` 出现 `Platform driver probed successfully.`；`readlink /sys/bus/platform/devices/b0000000.qcom,cnss-qca6390/driver` 指向 `cnss2`，`readlink /sys/bus/pci/devices/0000:01:00.0/driver` 指向 `cnss_pci`。
  3. 接着加载 `90-qca_cld3_wlan.ko` 返回 `rc=0`（不再报 `-EINVAL`）。
- **失败判据**：
  - 若 `cnss_pci_enable_msi` 报 `Failed to get enough MSI vectors (32)`，需在 `pci_platform.h` 同步放开 `cnss_pci_fallback_one_msi`（见 `pci_qcom.c:486`）。
  - 若在 `cnss_pci_register_mhi` 失败，则直接抓其后第一行 `err =` 定位 MHI，不再被 `0xffff` 掩盖。

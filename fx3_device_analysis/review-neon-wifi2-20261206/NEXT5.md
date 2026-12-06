# MSI `-28 (-ENOSPC)` 根因定论与 `impl-msifix3` 交付（SM8250 / QCA6390）

## 1. 定死：IRQ 485 就是 `pcieport` 从同一个 `msm_msi` 域偷走了 bit 0

- **分配路径铁证**：
  1. `msm_pcie_enumerate()`（`pci-msm.c:5978`）在 `pci_host_probe(bridge)`（L5985）**之前**就调用了 `msm_msi_init(&dev->pdev->dev)`，注册了 32 向量的 `msm_msi` PCI MSI 域（`nr_virqs = 32`）。
  2. `pci-msm.c` **从未**对 Root Port `0000:00:00.0` 设置 `no_msi = 1`（全文件无 `no_msi`）。
  3. `pci_host_probe()` 扫描到 `0000:00:00.0` 并绑定 `pcieport` 时，PME/AER 优先申请 MSI，走 `msm_msi_irq_domain_alloc()`（`pci-msm-msi.c:377`）拿走 **bit 0（IRQ 485）**（若是 INTx，`pcieport` 会打印 GIC SPI 映射而不是 485 且 PME/AER 优先走 MSI）。
  4. 4 ms 后 `cnss_pci` 为 `0000:01:00.0` 申请 32 个向量：`bitmap_find_next_zero_area(bitmap, 32, 0, 32, 31)` 要求 `[0..31]` 全空且 32 对齐，因 bit 0 已被 `pcieport` 占掉，直接返回 **`-ENOSPC (-28)`** → `cnss_pci_enable_msi` 失败 → `cnss_pci_probe` 返回 `-22` → `cnss_power_off_device()` 断电引发 `msm_pcie_handle_linkdown` 和后续 `0xffff`。
- **后续恢复 32 向量的最干净修法（下一阶段）**：在 `pci-msm-msi.c` 的 `msm_msi_domain_prepare()` 对 `pci_pcie_type(to_pci_dev(dev)) == PCI_EXP_TYPE_ROOT_PORT` 返回 `-ENODEV`（或对 RC0 `17cb:010b` 加 `DECLARE_PCI_FIXUP_EARLY` 设 `dev->no_msi = 1`），让 `pcieport` 退回 INTx，把全部 32 个 `msm_msi` 留给 QCA6390。

## 2. `CONFIG_ONE_MSI_VECTOR` 现状与构建改法

- 当前 `wifi-8b` 构建未传 `CONFIG_ONE_MSI_VECTOR=y`（`platform/Kbuild:13` 已有 `ifeq ($(CONFIG_ONE_MSI_VECTOR),y)` 判断）。
- 更关键的是：当前 `cnss2` 在 `!CONFIG_PCI_MSM` 下不编 `pci_qcom.c`，单 MSI 钩子由 `pci_platform.h` 提供（原版全为空 stub/返回 `false`）。
- 本次构建同时在 `make` 参数打开 `CONFIG_ONE_MSI_VECTOR=y`，并在 `pci_platform.h` 实现与 `pci_qcom.c:18-35,478-515` 等价的 `cnss_qca6390_one_msi_cfg`（`MHI=1@0`, `CNSS_ONE_MSI_MHI_IRQ_NUM=3`）与 `cnss_pci_fallback_one_msi()`；**绝对不含任何 `msm_pcie_pm_control` 强制重训**。

## 3. 交付清单（`fx3_device_analysis/review-integrated-20261206/impl-msifix3/`）

- `60-cnss2.ko`：SHA-256 `df23156e696a474a4cd3df07c459c33db8d2e9cacadea8f68bf7c4ec1058b10a`（325/325 导入全匹配，0 未解析，0 CRC 冲突，导出与 `wifi-8b` 一致，`has_msm_pcie_pm_control: false`）。
- `00-pci-msm-drv.ko`（可选观测版）：SHA-256 `22bac1f3278645a6bf1b011b657ec84336be73f93c9554bb9708a4bf2884d4ff`（在 `msm_msi_irq_domain_alloc` `-ENOSPC` 分支打印 `bitmap` 与已占 client；193/193 导入全匹配，16/16 导出与 `wifi-8` 一致）。
- 补丁与清单：`cnss2-msifix3.patch`、`pci-msm-obs.patch`、`REPORT.md`、`validation.json`、`SHA256SUMS`。

## 4. 上机判据（`17-wifidt`，boot_completed 后按序加载）

- **成功**：
  1. （若换上观测版 `00-pci-msm-drv.ko`）见 `MSI: ENOSPC dev=0000:01:00.0 req=32 nr_virqs=32 bitmap=0x00000001` + `MSI: holder dev=0000:00:00.0 nr_irqs=1`。
  2. 见 `CNSS2: fallback to one MSI vector succeeded (num_vectors=1)`、`CNSS2: cnss_pci_probe succeeded for 0x1101 (one_msi=1)`、`Platform driver probed successfully.`，无 `-22`、无 `link is down`。
  3. 随后 `insmod 90-qca_cld3_wlan.ko` 返回 `rc=0`。
- **失败**：若 `cnss_pci_register_mhi` 失败，直接看紧随其后的 `CNSS2: cnss_pci_register_mhi failed ret=<err>`。

# `impl-msifix5` 诊断+修复构建与上机判据（SM8250 / QCA6390）

## 1. 上轮复盘（为何 `-28` 未走到 `msm_msi_irq_domain_alloc`）

- 5.15 `drivers/pci/msi.c:1022-1026`（`__pci_enable_msi_range`）在进入 `msm_msi_irq_domain_alloc` **之前**检查 `nvec = pci_msi_vec_count(dev); if (nvec < minvec) return -ENOSPC;`。
- 若 QCA6390 的 MSI capability MMC 字段给出 `nvec < 32`（例如 1/2/4/8/16），或 MSI-X 不可用，则 `pci_alloc_irq_vectors(32, 32)` 会在内核核心层直接返回 `-28`（不触发 `msm_msi_irq_domain_alloc`）。
- 本轮交付在 `cnss_pci_enable_msi()` 分配前/后全量打出 `CNSS2:` 诊断字段，并同步在 `00-pci-msm-drv.ko` 的 `msm_msi_domain_prepare()` 直接按 `PCI_EXP_TYPE_ROOT_PORT` 拦截 `0000:00:00.0`（不再依赖未命中的 bus notifier）。

## 2. 本轮构建交付（`fx3_device_analysis/review-integrated-20261206/impl-msifix5/`）

- **`60-cnss2.ko`**：SHA-256 `90130a15fe80fe3ef7f0f8ba76e9fd43c77fca2bda939955cd3df52458e22afb`
  - 打印 `CNSS2: pre-MSI msi_vec=... msix_vec=... msi_cap=... msix_cap=... no_msi=... msi_en=... msix_en=... pm_state=... msi_flags=0x... msi_dom=yes/no`。
  - 策略：(a) `msix_vec>=32` 优先 `PCI_IRQ_MSIX`；(b) `msi_vec>=32` 用 `PCI_IRQ_MSI`；(c) 失败或 `MMC<32` 自动走 `cnss_pci_fallback_one_msi`（`PCI_IRQ_MSI | PCI_IRQ_MSIX`, 1 vector），必打 `CNSS2: fallback one-MSI/MSI-X ret=%d`。
  - 校验：`327/327` 导入全匹配，`module_layout=0x0222dd63`，导出与 `wifi-8b` 一致，**无 `msm_pcie_pm_control` 强制重训**。
- **`00-pci-msm-drv.ko`**：SHA-256 `edf00afc5b9a7f2a842f91f99cd59095d9997dbe75440cf7d2724441def7495c`
  - `msm_msi_domain_prepare()` 打印每个请求者 `dev/devfn/pcie_type/nvec`，并对 `PCI_EXP_TYPE_ROOT_PORT` 返回 `-ENODEV`；`msm_msi_irq_domain_alloc()` `-ENOSPC` 打印 `bitmap` 与 `holder`。
  - 校验：`194/194` 导入、`16/16` 导出全匹配，`module_layout=0x0222dd63`。

## 3. 一次冷启动上机判据（`17-wifidt`，boot_completed 后加载）

### 判据 1：CNSS2 MSI/MSI-X Capability 诊断
- **必见**：`dmesg | grep 'CNSS2:'` 出现 `CNSS2: pre-MSI msi_vec=<M> msix_vec=<X> msi_cap=0x... msi_flags=0x... msi_dom=...` 以及 `CNSS2: alloc(32, ...) ret=...`。
- **分流解读**：
  - 若 `msix_vec >= 32` 且 `alloc(32, flags=0x4) ret=32` → 32 向量 MSI-X 直接打通；
  - 若 `msi_vec < 32`（MMC 不足 32）→ 应紧接着见 `CNSS2: fallback one-MSI/MSI-X ret=1`（若需多向量则下轮按 `msi_vec` 的 2^n 对齐调整 `cnss_qca6390_msi_cfg`）；
  - 若 `msi_vec <= 0` 或 `msi_flags=0xffff` → 证实该瞬间 config 不可读（需在 `cnss_pci_enable_bus` 后加延迟/重试）；
  - 若 `msi_dom=no` → 证实 `0000:01:00.0` 未挂上 `msm_msi` 域（`pci-msm` 未给 bus 1 设 `msi_domain`）。

### 判据 2：Root Port 是否被挡在 `msm_msi` 池外
- **被挡成功**：`dmesg` 出现 `MSI: prepare dev=0000:00:00.0 devfn=0x00 pcie_type=4 nvec=...` 紧跟 `MSI: blocking root port 0000:00:00.0 (devfn=0x00) from msm_msi pool`（且 `pcieport` 不再占 `msm_msi` bit 0）。
- **明确未走 `msm_msi`**：若 `pcieport` 仍打印 `IRQ 485` 但 **从未** 出现 `MSI: prepare dev=0000:00:00.0`，则 100% 证实 `IRQ 485` 来自 INTx（`interrupt-map`）而非 `msm_msi` 池。

### 判据 3：`cnss_pci` probe 是否越过 MSI（不再 `-22`）
- **通过**：见 `CNSS2: cnss_pci_probe succeeded for 0x1101 (one_msi=0/1)` 与 `Platform driver probed successfully.`，无 `err = -22`、无 `link is down`；随后 `90-qca_cld3_wlan.ko` 返回 `rc=0`。
- **未通过**：若停在 MHI，见 `CNSS2: cnss_pci_register_mhi failed ret=<err>`（不再被 MSI 失败掩盖）。

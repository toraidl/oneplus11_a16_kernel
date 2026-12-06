# CNSS2 Probe 失败链深度分析（SM8250 / QCA6390）

## 1. 最上游原因（两条独立根因叠加）

1. **最上游（主机桥窗口为空 → BAR 13/14/15 全部 `no space`）**：
   - 5.15 `msm_pcie_enumerate` (`pci-msm.c:5971`) 调用 `devm_pci_alloc_host_bridge` → `devm_of_pci_bridge_init` (`drivers/pci/of.c:591`) → `of_pci_range_parser_init` → `of_match_bus(node)` (`drivers/of/address.c:721`)。
   - `of_bus_pci_match` (`drivers/of/address.c:175-188`) **仅**匹配 `device_type = "pci"`/`"pciex"` 或节点名为 `pcie`。我们的节点名是 `qcom,pcie@1c00000` 且**缺少 `device_type = "pci";`**，导致回落到 `of_bus_default`（`flag_cells=0`），`ranges` 解析错位/丢弃，host bridge 既无 IO 也无 MEM 窗口，触发 `BAR 15 failed` + `BAR 13/14 no space`。
   - **次级**：`ranges` 也确实只有 32-bit 非预取 MEM (`0x02000000`) 无 64-bit 预取 (`0x43000000`)；但一旦 `device_type = "pci"` 补上，`BAR 14` (32-bit MEM 61 MB) 有空间，Linux 会将 64-bit pref BAR 0 回退分配到 32-bit MEM 窗口（与 stock 4.19 行为一致）。

2. **直接导致 `0xffff` + `rc=134` + `BAR 0 bogus alignment`（手动 bind 时机与链路掉线）**：
   - `134` = `0x86` = **`PCIBIOS_DEVICE_NOT_FOUND`**（`include/linux/pci.h:745`，**不是 `-ENOENT`**）。
   - `of_irq_parse_pci` (`drivers/pci/of.c:448`) 在读 `interrupt-map` **之前**就调用 `pci_read_config_byte(PCI_INTERRUPT_PIN)`，从 `msm_pcie_oper_conf` (`pci-msm.c:3498-3531`) 直接收到 `PCIBIOS_DEVICE_NOT_FOUND (134)` 和 `*val = ~0`；紧接着 `cnss_pci_enable_bus` (`cnss2/pci.c:5501`) 读 `PCI_DEVICE_ID` 得到 `0xffff` → 返回 `-EIO (-5)`。
   - 原因：RC0 已先枚举 `0000:01:00.0` 后，手动 bind `cnss2` 会执行 `cnss_power_on_device(plat_priv, true)` (`power.c:1152-1174`) 拉低/重拉 `wlan-en-gpio` 复位 QCA6390；而 `pci_platform.h.patched` 中 `cnss_set_pci_link`/`cnss_pci_assert_perst` 是空 stub，未通知 `pci-msm` 重训链路。随后 `_cnss_pci_enumerate` 走 `pci_rescan_bus` 时链路已断（`msm_pcie_is_link_up()==false` 或读到 `0xffffffff` 触发 `config_recovery` 把 `dev->cfg_access = false`，`pci-msm.c:3525,3585`），导致 `BAR 0` 读出 `flags 0x20000000` (`IORESOURCE_UNSET` / bogus alignment)、`of_irq_parse_pci` 返回 `134`、`config ID = 0xffff`。

## 2. 5.15 DT 对比 Stock 4.19 `live-dt` 差异与精确 Delta

对照 `live-dt/soc/qcom,pcie@1c00000/` 与 `final-effective.dts`：两者除 `clocks` ID 外属性完全一致（`ranges`、`interrupt-map`/`mask`、`iommu-map`、`qcom,boot-option=<1>`、`qcom,phy-*`、regulator/pinctrl 均一致），均未写 `device_type`、`bus-range`、`num-lanes`、`max-link-speed`、`qcom,ep-widget`。4.19 的 vendor `pci-msm` 手工解析 `ranges`，但 5.15 `devm_pci_alloc_host_bridge` 强制走 OF PCI parser，必须补 `device_type`。

### 精确 DT Delta（overlay）
```dts
&{/soc/qcom,pcie@1c00000} {
    device_type = "pci";
    bus-range = <0x00 0x01>;
};

&{/soc/qcom,pcie@1c10000} {
    device_type = "pci";
    bus-range = <0x00 0x01>;
};
```
*(暂不改 `ranges` 拆出 64-bit pref，先验证 32-bit MEM 窗口恢复后 BAR 14/BAR 0 分配是否直接成功；`interrupt-map`、`num-lanes`、`max-link-speed`、`phy/ldo` 无需改动。)*

## 3. `of_irq_parse_pci rc=134` 结论

- `rc=134` 是 **`PCIBIOS_DEVICE_NOT_FOUND` (0x86)**，发生在 `drivers/pci/of.c:448` 的 `pci_read_config_byte`，**尚未触及 `interrupt-map`**。
- `qcom,pcie@1c00000` 已有完整 `interrupt-map`（pin 1..4 → GIC SPI `0x95..0x98`）且 QCA6390 使用 MSI (`msi-parent = <0x165>`)。**不需要改 `interrupt-map` 或 endpoint 属性**，恢复 PCIe 链路与 `cfg_access=true` 后该报错自然消失。

## 4. 加载时机与绑定策略

- **禁止**“等 `0000:01:00.0` 出现后再 `insmod`/`bind` `cnss2`”：这会触发 `cnss_power_on_device` 在链路已建立后硬复位 QCA6390，必现 `0xffff`。
- **正确顺序**：保持 `qcom,boot-option = <0x01>` (`MSM_PCIE_NO_PROBE_ENUMERATION`)，让 `00-pci-msm-drv` 先 probe（仅设 `drv_ready=true`，**不预先枚举 RC0**）→ 再加载全部前置模块（含 `45-wlan_firmware_service`）→ 最后加载 `60-cnss2.ko`。
- `cnss_probe` 自身会先上电 `vdd-wlan-*` + 拉高 `wlan-en-gpio`，再通过 `_cnss_pci_enumerate` 调用 `msm_pcie_enumerate(0)`（若 `00-pci-msm-drv` 未就绪，`pci-msm.c:5947` **已自带返回 `-EPROBE_DEFER`**）。
- **核查为何开机未自动 bind**：检查 `/sys/bus/platform/drivers_autoprobe` 是否为 `1`，以及开机日志中 `cnss2` 首次加载是否因缺 `45-wlan_firmware_service` 或 `00-pci-msm-drv` 尚未 probe 而失败/未触发 `probe`。

## 5. 最小下一步（3 步 + 判据）

1. **补 DT overlay (`device_type = "pci"` + `bus-range = <0x00 0x01>`) 到 `qcom,pcie@1c00000` / `1c10000`**。
   - **成功判据**：`dmesg` 出现 `host bridge /soc/qcom,pcie@1c00000 ranges:` 且列出 `IO 0x000060200000..0x0000602fffff` 与 `MEM 0x000060300000..0x000063ffffff`，不再出现 `BAR 13/14: no space`。
   - **失败判据**：仍无 `host bridge ... ranges:` 输出或仍报 `BAR 14: no space`。
2. **严禁预先手动枚举 RC0；按完整顺序加载 `00-pci-msm-drv` → `05..50`（含 `45-wlan_firmware_service`）→ `60-cnss2`，让 `cnss2` 自动 probe 并在上电后首次调用 `msm_pcie_enumerate(0)`**。
   - **成功判据**：`dmesg` 出现 `CNSS2: QCA6390 RC0 enumeration handoff returned 0`、无 `of_irq_parse_pci: failed with rc=134`、无 `config ID: 0xffff`、`pci 0000:01:00.0: BAR 0: assigned [mem 0x60300000-...]`, 且 `b0000000.qcom,cnss-qca6390/driver -> cnss2`、`0000:01:00.0/driver -> cnss_pci`。
   - **失败判据**：仍出现 `config ID: 0xffff`（说明 `msm_pcie_enable` 或 `cnss_power_on_device` 链路未起）或 `Platform driver probed` 未打印。
3. **步骤 2 绑定完成后再加载 `90-qca_cld3_wlan.ko`**。
   - **成功判据**：`insmod 90-qca_cld3_wlan.ko` 返回 `rc=0` 且 `ip link` 出现 `wlan0`。
   - **失败判据**：返回 `-EINVAL`（`cnss_pci` 未就绪）或固件下载超时（进入 `aux_ucode.elf`/BDF 门禁排查）。

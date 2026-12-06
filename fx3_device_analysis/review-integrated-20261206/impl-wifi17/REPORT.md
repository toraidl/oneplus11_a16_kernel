# 17-wifidt: PCIe Host Bridge DT Properties (`device_type` + `bus-range`)

## Summary
- **Baseline**: `fx3_device_analysis/review-integrated-20261206/impl-wifi13/boot-integrated-13-mhi.img` (SHA-256 `41702368a88ae6d58b9006825da9e3147fa52369a315bd69297a75a0bdbfcfd5`, 99,774,464 B)
- **Output**: `fx3_device_analysis/review-integrated-20261206/impl-wifi17/boot-integrated-17-wifidt.img` (SHA-256 `9f498f59fb94ca2b452d33386fe45a72a51a4e5eb8841884214479eed9a14824`, 99,774,464 B)
- **Method**: `fdtoverlay` merging a 2-node DTBO (`pcie_dt.dtbo`, SHA-256 `4c88d061c02f60fb708fdf62a612f770f14dd5d700ec3dae50d5c6a457b0f51c`) onto baseline raw DTB. No CPIO, kernel, `.ko`, `modules.load`, or script changes.

## DTB Hashes
- **Raw DTB (old)**: `6e22728a299292ce6b4864f98e3916637cd9dcf84866015fd46af10e81ba2a10` (576,017 B)
- **Raw DTB (new)**: `5146a521fff24952a560d91450e95e61e07f831c27d468de05e1234b20ad443b` (576,099 B)
- **Effective DTB after stock `dtbo.0` (old)**: `8439dc339ec1d9f1b496291ffb8fa33336dabaf88f40f42f302c2c93065fee53`
- **Effective DTB after stock `dtbo.0` (new)**: `18cf8f21407532630493ee5af85e6813744063aa1ec759fa8ee4bb76989d7e04`

## Offline Gates
| Gate | Status | Result |
|---|---|---|
| Image size <= 100,663,296 B | PASS | 99,774,464 B (headroom 888,832 B) |
| CPIO 164 records (set/order/content) | PASS | 164 records, ramdisk SHA-256 `e9b2a5d3f73b29601cd817594fe16acc61131d0cd7bb284431ec27a146577010` byte-identical |
| Kernel `Image` byte-identical | PASS | `6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5` |
| `dtc -s -I dtb -O dts` decompile | PASS | Clean decompile on packed raw and effective DTBs |
| Raw DTB diff allowlist | PASS | Only `device_type = "pci"` and `bus-range = <0x00 0x01>` on `/soc/qcom,pcie@1c00000` & `/soc/qcom,pcie@1c10000` |
| Effective DTB diff allowlist | PASS | Identical 4-property delta after `dtbo.0` |

## Raw DTB Unified Diff (`dtc -s`)
```diff
--- base_raw.dts
+++ packed_raw.dts
@@ -19314,10 +19314,12 @@
 			#address-cells = <0x03>;
 			#interrupt-cells = <0x01>;
 			#size-cells = <0x02>;
+			bus-range = <0x00 0x01>;
 			cell-index = <0x00>;
 			clock-names = "pcie_0_pipe_clk\0pcie_0_ref_clk_src\0pcie_0_aux_clk\0pcie_0_cfg_ahb_clk\0pcie_0_mstr_axi_clk\0pcie_0_slv_axi_clk\0pcie_0_ldo\0pcie_0_slv_q2a_axi_clk\0pcie_tbu_clk\0pcie_phy_refgen_clk\0pcie_ddrss_sf_tbu_clk";
 			clocks = <0x16 0x35 0x15 0x00 0x16 0x31 0x16 0x33 0x16 0x34 0x16 0x36 0x16 0x49 0x16 0x37 0x16 0x04 0x16 0x2e 0x16 0x16>;
 			compatible = "qcom,pci-msm";
+			device_type = "pci";
 			dma-coherent;
 			gdsc-vdd-supply = <0x16a>;
 			interrupt-map = <0x00 0x00 0x00 0x00 0x01 0x00 0x8c 0x04 0x00 0x00 0x00 0x01 0x01 0x00 0x95 0x04 0x00 0x00 0x00 0x02 0x01 0x00 0x96 0x04 0x00 0x00 0x00 0x03 0x01 0x00 0x97 0x04 0x00 0x00 0x00 0x04 0x01 0x00 0x98 0x04>;
@@ -19475,10 +19477,12 @@
 			#address-cells = <0x03>;
 			#interrupt-cells = <0x01>;
 			#size-cells = <0x02>;
+			bus-range = <0x00 0x01>;
 			cell-index = <0x02>;
 			clock-names = "pcie_2_pipe_clk\0pcie_2_ref_clk_src\0pcie_2_aux_clk\0pcie_2_cfg_ahb_clk\0pcie_2_mstr_axi_clk\0pcie_2_slv_axi_clk\0pcie_2_ldo\0pcie_2_slv_q2a_axi_clk\0pcie_tbu_clk\0pcie_phy_refgen_clk\0pcie_ddrss_sf_tbu_clk";
 			clocks = <0x16 0x43 0x15 0x00 0x16 0x3f 0x16 0x41 0x16 0x42 0x16 0x44 0x16 0x46 0x16 0x45 0x16 0x04 0x16 0x30 0x16 0x16>;
 			compatible = "qcom,pci-msm";
+			device_type = "pci";
 			dma-coherent;
 			gdsc-vdd-supply = <0x177>;
 			interrupt-map = <0x00 0x00 0x00 0x00 0x01 0x00 0xec 0x04 0x00 0x00 0x00 0x01 0x01 0x00 0x122 0x04 0x00 0x00 0x00 0x02 0x01 0x00 0x19f 0x04 0x00 0x00 0x00 0x03 0x01 0x00 0x1a0 0x04 0x00 0x00 0x00 0x04 0x01 0x00 0x1a1 0x04>;
```

## Effective DTB Unified Diff (`dtc -s` after `dtbo.0`)
```diff
--- base_eff.dts
+++ packed_eff.dts
@@ -32799,10 +32799,12 @@
 			#address-cells = <0x03>;
 			#interrupt-cells = <0x01>;
 			#size-cells = <0x02>;
+			bus-range = <0x00 0x01>;
 			cell-index = <0x00>;
 			clock-names = "pcie_0_pipe_clk\0pcie_0_ref_clk_src\0pcie_0_aux_clk\0pcie_0_cfg_ahb_clk\0pcie_0_mstr_axi_clk\0pcie_0_slv_axi_clk\0pcie_0_ldo\0pcie_0_slv_q2a_axi_clk\0pcie_tbu_clk\0pcie_phy_refgen_clk\0pcie_ddrss_sf_tbu_clk";
 			clocks = <0x16 0x35 0x15 0x00 0x16 0x31 0x16 0x33 0x16 0x34 0x16 0x36 0x16 0x49 0x16 0x37 0x16 0x04 0x16 0x2e 0x16 0x16>;
 			compatible = "qcom,pci-msm";
+			device_type = "pci";
 			dma-coherent;
 			gdsc-vdd-supply = <0x16a>;
 			interrupt-map = <0x00 0x00 0x00 0x00 0x01 0x00 0x8c 0x04 0x00 0x00 0x00 0x01 0x01 0x00 0x95 0x04 0x00 0x00 0x00 0x02 0x01 0x00 0x96 0x04 0x00 0x00 0x00 0x03 0x01 0x00 0x97 0x04 0x00 0x00 0x00 0x04 0x01 0x00 0x98 0x04>;
@@ -32960,10 +32962,12 @@
 			#address-cells = <0x03>;
 			#interrupt-cells = <0x01>;
 			#size-cells = <0x02>;
+			bus-range = <0x00 0x01>;
 			cell-index = <0x02>;
 			clock-names = "pcie_2_pipe_clk\0pcie_2_ref_clk_src\0pcie_2_aux_clk\0pcie_2_cfg_ahb_clk\0pcie_2_mstr_axi_clk\0pcie_2_slv_axi_clk\0pcie_2_ldo\0pcie_2_slv_q2a_axi_clk\0pcie_tbu_clk\0pcie_phy_refgen_clk\0pcie_ddrss_sf_tbu_clk";
 			clocks = <0x16 0x43 0x15 0x00 0x16 0x3f 0x16 0x41 0x16 0x42 0x16 0x44 0x16 0x46 0x16 0x45 0x16 0x04 0x16 0x30 0x16 0x16>;
 			compatible = "qcom,pci-msm";
+			device_type = "pci";
 			dma-coherent;
 			gdsc-vdd-supply = <0x177>;
 			interrupt-map = <0x00 0x00 0x00 0x00 0x01 0x00 0xec 0x04 0x00 0x00 0x00 0x01 0x01 0x00 0x122 0x04 0x00 0x00 0x00 0x02 0x01 0x00 0x19f 0x04 0x00 0x00 0x00 0x03 0x01 0x00 0x1a0 0x04 0x00 0x00 0x00 0x04 0x01 0x00 0x1a1 0x04>;
```

## On-Device Verification Criterion
Check `dmesg` for host bridge window parsing:
- `host bridge /soc/qcom,pcie@1c00000 ranges:` with `IO 0x000060200000..0x0000602fffff` and `MEM 0x000060300000..0x000063ffffff`, and no `BAR 13/14: no space`.

# SS-PHY module source and probe audit

Pinned binary: `source/phy-msm-ssusb-qmp.ko`, SHA-256 `a7c0f5db289182e1af1a77619aafe0b9708571c52b240029497bdddd597ded0d`. Kbuild source snapshot: `source/kernel/phy-msm-ssusb-qmp.c`, SHA-256 `c1ee77d20b11b06528bb44d7838c45569a4291be07f77562041ee3023d4ab5b8`. The `.ko.cmd`, `.o.cmd`, per-directory `Module.symvers`, `mod` file, and kernel/peer symbol tables are retained under `source/kernel/`.

The driver registers as `msm-usb-ssphy-qmp` and matches `qcom,usb-ssphy-qmp-dp-combo`. Its probe resolves six clock handles, two reset handles, supply handles, DT init-sequence data and named memory resources; maps the QMP range with `devm_ioremap` and optional ranges with `devm_ioremap_resource`; then calls `usb_add_phy_dev()` to publish a USB PHY provider. It assigns `msm_ssphy_qmp_init` as the PHY callback but does not call that callback in probe. The callback's explicit regulator enable, clock prepare/enable, reset operations, QMP register programming, software reset, and PHY power-up happen only on the init path, which this initramfs does not call because DWC3/consumer modules are not loaded.

One existing probe-time side effect is present and must be reviewed: `msm_ssphy_qmp_get_clks()` calls `clk_set_rate(aux_clk, clk_round_rate(aux_clk, ULONG_MAX))`. That may program the clock provider even though it does not enable the clock or initialize the PHY. The candidate does not patch or suppress this behavior. The probe also requests/maps normal resources and registers the USB PHY provider. The remove callback disables clocks and the LDO path, but this one-shot init does not remove the module.

This package-level module/provider result does not establish PHY initialization, link training, USB data, UDC, gadget, or PD negotiation success.

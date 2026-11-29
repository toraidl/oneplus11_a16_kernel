# Packaged DT and runtime matching plan

The boot-v2 payload contains DTB SHA-256 `fbbc3359587697fd572097014290f5f5a0efc0f30e8c3fd0902de136cc332aca`; the stock `dtbo.img` is preserved unchanged at SHA-256 `6bee2bd77ef98ac154fa26c6415605985270b804f3a8803e5b1a58ed29169f99`, entry 0 SHA-256 `568bfdda1182c544dff3c6b3d5f1aeed0c75210b4c59b5435527c967792c1cf6`. The exact effective-tree DTS and prior merge readback are retained in `source/dt/`.

The effective SS-PHY node is `/soc/ssphy@88e8000`, compatible `qcom,usb-ssphy-qmp-dp-combo`, `reg=<0x088e8000 0x3000>`, with status absent (enabled by OF default). Stock DTBO supplies its `extcon=<0x70a>` link to the PDPHY node `/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,usb-pdphy@1700`, compatible `qcom,qpnp-pdphy`, `reg=<0x1700 0x100>`, phandle `0x70a`. SS-PHY supplies resolve to PM8150 L18 and L9. Clock names are `aux_clk`, `pipe_clk`, `pipe_clk_mux`, `pipe_clk_ext_src`, `ref_clk_src`, and `com_aux_clk`; reset names are `global_phy_reset` and `phy_reset`.

At runtime the new init observer reads only DT properties, sysfs platform `of_node` compatible/reg/uevent/driver links, regulator class names and OF links, and platform provider names/driver links for clock/reset phandles. It identifies platform devices by exact OF fullpath plus compatible and first `reg` cell, rejects zero/multiple matches, records the driver link, and checks SS-PHY extcon against the runtime PDPHY phandle before loading. Device directory names are recorded as observations and never used as matching keys. It reads no ADC or regulator values, no clock rates, and no debugfs MMIO; the inherited baseline only reads `devices_deferred` metadata from debugfs.

See `candidate/dt-target-readback.json` and `candidate/module-source-audit.json` for machine-readable checks.

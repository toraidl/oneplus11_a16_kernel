# Conditional SCM callers recheck — actual S0 effective DT/module set

Date: 2026-11-29. Host-only static/artifact recheck; no device action.

Inputs:
- effective DT: `evidence/final-effective-pass1.dtb` / `.dts`, two identical stock-DTBO merges in `evidence/dt-validation.json`
- exact packaged module set: 32 modules; S0 load order is 31 modules and excludes `phy-msm-ssusb-qmp.ko`
- dependency/closure evidence: `candidate/module-dependency-closure.json`
- SCM imports measured with `modprobe --show-modversions` from the actual packaged modules

## Result matrix

| consumer | actual S0 condition | SCM consequence |
|---|---|---|
| `qcom-pdc.ko` | effective `/soc/interrupt-controller@b220000` compatible is `qcom,kona-pdc\0qcom,pdc`; property `qcom,scm-spi-cfg` is absent. Source selects SCM only when that property exists. | remains MMIO/ioremap path; no new PDC SCM I/O |
| `pinctrl-msm.ko` / TLMM | effective `/soc/pinctrl@f000000` compatible is exactly `qcom,kona-pinctrl`, not `qcom,ipq8064-pinctrl`; `intr_target_use_scm` is therefore false. | no TLMM SCM read/write path |
| `phy-msm-snps-hs.ko` | packaged and loaded as the proven HS supplier. It imports `qcom_scm_io_writel`, but the only located writes are in `msm_hsphy_init()` host-mode/EUD handling and `msm_hsphy_set_suspend()` re-enable handling. S0 loads no DWC3/UDC/controller, performs no `usb_phy_init` and no suspend/cable role action. | module import is present, but no S0 trigger for those conditional SCM writes is established; this is not a claim that every future HS PHY path is inactive |
| `secure_buffer.ko` | imports `qcom_scm_assign_mem_regions` only inside exported secure-buffer/hyp assignment implementation. No packaged S0 module depends on `secure_buffer`; closure has no consumer edge. | no consumer-invoked SCM memory assignment in this module set |
| `usbpd.ko` | actual packaged module has zero `qcom_scm*`/`qtee*` modversion imports; source grep for SCM/qtee/secure-buffer tokens in `drivers/usb/pd/policy_engine.c` and `usbpd.h` is empty. | no SCM call |
| `qpnp-pdphy.ko` | actual packaged module has zero `qcom_scm*`/`qtee*` modversion imports; source grep in `drivers/usb/pd/qpnp-pdphy.c` is empty. | no SCM call |
| `phy-msm-ssusb-qmp.ko` | payload retained byte-identical for exact-CPIO provenance but removed from the S0 load order. | not loaded; no PHY init, link training or role switch |

## DT exclusion recheck

The effective tree contains exactly one SCM-compatible node:

```text
/firmware/qcom_scm {
    compatible = "qcom,scm";
};
```

There is no `qcom,scm-v1.1`, interrupt property, clock, reg, dload address, fallback compatible, or `qcom,tee-shared-memory-bridge` node in the validated effective tree. Existing `qcom,msm-imem-dload-type` / `qcom,msm-imem-diag-dload` nodes are unrelated IMEM nodes and were not used as a dload-mode address or TCSR guess.

## Explicit non-claims

- The generic node has no v1.1 IRQ. This experiment does not prove that WAITQ or EL3 hangs are solved.
- A successful reader handoff would only show that this exact diagnostic shutdown-skip path reached the existing reader; it is not proof that every SMC or PMIC shutdown operation is healthy.
- The v2 module's skip log is expected only after capture/dump ordering if it is emitted at all; capture of that message is not promised.

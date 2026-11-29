# USBPD/PDPHY static resource map

Scope is the exact effective base DTB produced by the selected stock DTBO entry, as frozen with the tested HS-PHY/SMB5 candidate. No regulator state or ADC value is sampled here. Live registration and device association remain unknown until the later reviewed runtime run.

## PDPHY node and SPMI parent

| Property | Effective-tree result | Meaning |
|---|---|---|
| Node | `/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,usb-pdphy@1700` | child of the PM8150B SPMI peripheral |
| `compatible` | `qcom,qpnp-pdphy` | exact `qpnp-pdphy.c` OF match |
| `reg` | `<0x1700 0x100>` | SPMI peripheral address/size |
| SPMI controller | `/soc/qcom,spmi@c440000`, compatible `qcom,spmi-pmic-arb`, `#interrupt-cells = <4>`, interrupt controller | parent regmap and SPMI IRQ domain; runtime parent/regmap still must be inferred only from probe logs and binding |
| PMIC parent | `qcom,pm8150b@2`, compatible `qcom,spmi-pmic` | SPMI child parent |
| `vdd-pdphy-supply` | phandle `0x185` → `/soc/rsc@18200000/drv@2/rpmh-regulator-ldoa2/regulator-pm8150-l2`, `regulator-name = "pm8150_l2"` | RPMh LDO provider; `rpmh-regulator.ko` is already in the tested 29-module CPIO. Actual regulator class registration is unknown. |
| `vbus-supply` | phandle `0x718` → SMB5 child `qcom,smb5-vbus`, `regulator-name = "smb5-vbus"` | actual SMB5 regulator registration and PDPHY association are unknown |
| `vconn-supply` | phandle `0x719` → SMB5 child `qcom,smb5-vconn`, `regulator-name = "smb5-vconn"` | actual SMB5 regulator registration and PDPHY association are unknown |

The node supplies eight DT IRQ names. The matching `qpnp-pdphy.c` requests exactly these seven; `fr-swap` is present in DT but is not requested by this driver.

| Requested action | DT IRQ name |
|---|---|
| 1 | `sig-tx` |
| 2 | `sig-rx` |
| 3 | `msg-tx` |
| 4 | `msg-rx` |
| 5 | `msg-tx-failed` |
| 6 | `msg-tx-discarded` |
| 7 | `msg-rx-discarded` |

The candidate observer records bounded `/proc/interrupts` lines only when an action appears as a complete whitespace/colon-delimited token, plus a count for each of these seven exact names. It does not count `fr-swap` as a request. Static DT names do not establish that IRQ lookup or `devm_request_threaded_irq()` succeeded.

## SMB5 provider links

The same PM8150B node contains SMB5 at `qcom,qpnp-smb5`, with child regulator nodes `qcom,smb5-vbus` and `qcom,smb5-vconn` (phandles above). The tested baseline captured `QPNP SMB5 probed successfully`, SMB5 bound, and an empty deferred list. That capture proves the baseline provider stage, but it did not enumerate these two regulator class objects individually. The new observer reports each live regulator object's class name, OF-node link, and parent-device link for `pm8150_l2`, `smb5-vbus`, and `smb5-vconn`, or an explicit unavailable/not-found status. It does not read `state`, `microvolts`, current, or enable controls.

## USBPD class, extcon, and source caveat

The implementation is `drivers/usb/pd/policy_engine.c` (not `usbpd.c`). `usbpd_init()` calls `class_register()` for a class named `usbpd`; it does not register a bus or a driver. `usbpd_create(&pdev->dev, ...)` creates `usbpdN` with `dev.class = &usbpd_class` and `dev.parent = &pdev->dev`. It allocates and registers an extcon against that same parent device. For non-micro-USB connector types it also calls `typec_register_port(parent, ...)`, which is a separate Type-C class object.

The live observer reports USBPD module/class presence, each USBPD class object's parent link, and extcon class objects and their parent links. It does not treat class registration alone as creation of a USBPD port. The observer separately reports PDPHY platform-device driver binding.

`usbpd_create()` first requires the SMB5-created `usb` power supply, then requests 14 named IIO channels (`pd_active`, `typec_cc_orientation`, `connector_type`, `typec_power_role`, `pd_usb_suspend_supported`, `typec_src_rp`, `pd_in_hard_reset`, `pr_current_max`, `pr_swap`, `pd_voltage_min`, `pd_voltage_max`, `real_type`, `typec_mode`, `pe_start`) from the PDPHY parent. The effective PDPHY node excerpt has no `io-channel-names` property. The mapping or runtime result for these names is unresolved by this static pass and must be checked in first-probe diagnostics; this candidate deliberately adds no consumer/provider module to mask that result.

## Inputs and provenance

- Effective merged DTS: `../hsphy-dpdm-smb5-20261129/source/input/mask-baseline/candidate-effective-base-plus-stock-dtbo.dts`, SHA-256 `c03dc79fcb2356b460109006bef8e9154e8d6fba355ee875f1d15b081fcb5ce7`.
- Stock DTBO merge record: `../hsphy-dpdm-smb5-20261129/source/input/mask-baseline/dtbo-merge-evidence.json`, SHA-256 `fe204db96b7e8ff22d7f0c5da838f3d80a5fa79b128e4091854c972f5a20aaf8`; selected entry 0, matching the frozen cmdline `androidboot.dtbo_idx=0`.
- The base DTB and merged stock overlay are inherited byte-for-byte from image SHA-256 `cbc34c9402d48676eeaf933ce65290caf3d6c9599c533b8b605d1a60c3042451`; candidate DTB SHA-256 remains `0839955a245bb45e3210814833c818c230b1c372bea2daf37c0fccdd075b40db`.
- Driver sources: `qpnp-pdphy.c` SHA-256 `0fadb2e8989c87b39507db0d28c0e71c3aecdb0772521f00bfb1243ddc31f9f5`; `policy_engine.c` SHA-256 `02e40604f887fe95a8859951d8adc3d1bad2566c8808cd292486018b9fcc5ba9`; `usbpd.h` SHA-256 `926094050fb8f788f3ad7e29ac5b7700a8c8b3e67bfc1bea5ec9da35aa31d3a8`.

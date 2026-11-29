# USBPD/PDPHY source and module audit

## Exact module inputs

| CPIO file | Exact dist input | SHA-256 | `modinfo name` | `modinfo depends` | Alias |
|---|---|---|---|---|---|
| `modules/usbpd.ko` | `oneplus11_a16/kernel_platform/out/kona-thinlto/dist/usbpd.ko` | `caf208afa13311f007025c47c4179e6f68f6703d79dd0e6b32907ef250fce811` | `usbpd` | `qcom_ipc_logging` (already in the tested 29-module package) | none reported |
| `modules/qpnp-pdphy.ko` | `oneplus11_a16/kernel_platform/out/kona-thinlto/dist/qpnp-pdphy.ko` | `1075668f93d8aaf2b2ac4a09d55c17ef6df6494bc332444eec9eb800f0b10001` | `qpnp_pdphy` | `usbpd` | `platform:qpnp-pdphy`; OF `qcom,qpnp-pdphy` |

Both exact modules report vermagic `5.15.197-g8b939bbf6d30-dirty SMP preempt mod_unload modversions aarch64`. This candidate makes no new vermagic-bypass change and does not substitute another Image, DTB, CRC table, or rebuilt module.

## Source correspondence

- `../../oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/pd/policy_engine.c`: `usbpd_create`, `usbpd_destroy`, class `usbpd`, and `module_init(usbpd_init)`.
- `../../oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/pd/qpnp-pdphy.c`: `pdphy_probe`, IRQ request order, `usbpd_create()` call, OF match, and platform driver registration.
- `../../oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/pd/usbpd.h`: `usbpd_create` / `usbpd_destroy` interface and compile-time configuration stubs.
- Source SHA-256 values and effective-DT provenance are recorded in [DT_RESOURCE_MAP.md](DT_RESOURCE_MAP.md).

The selected module files are the already built dist artifacts from the matching kona-thinlto output. They are copied byte-for-byte into the CPIO. The closed dependency set adds only these two modules because `qcom_ipc_logging.ko` is already packaged and `usbpd.ko` is packaged before `qpnp-pdphy.ko`.

## Strict module CRC result

The final CPIO was audited with `modprobe --show-modversions` for every packaged `.ko`. Imported CRCs were compared against the pinned kernel and peer `Module.symvers` files:

- Kernel Image: `0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d`.
- Kernel `Module.symvers`: `b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f`.
- Peer `Module.symvers`: `925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae`.
- Packaged modules: 31; imported symbols checked: 1,448; CRC mismatches: 0; untracked imports: 0; all 31 contain `module_layout`.

Machine-readable evidence is in `candidate/module-abi-audit.json` and `candidate/module-provenance.json`. This is a static package ABI check; it is not evidence that either module loads or probes on a device.

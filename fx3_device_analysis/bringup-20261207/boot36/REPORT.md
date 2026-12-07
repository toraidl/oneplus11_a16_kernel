# boot-36 — USB adb restored (PD-PHY IIO provider repoint) — PASS LIVE

**Date:** 2026-12-07
**Device:** Find X3 `PEDM00` / USB serial `7f95dee9`
**Base:** `boot-35` (DTB differs by one property value), kernel + ramdisk inherited unchanged from `boot-34`
**Image:** `boot-integrated-36-usb-pdphy-runtime-phandle.img`
`e6036ad54c70cde784e83e9815535e0690bd650c171fcda9cfdff98e90052c00`, 90,669,056 B (cap 100,663,296 B)

## Symptom

`adb devices` only ever showed the Wi-Fi transport; USB debugging never
connected. `/sys/class/udc/` was empty, and init's
`write /config/usb_gadget/g1/UDC a600000.dwc3` failed with `-19` / "No such
device" on every retry.

## Root cause (confirmed, not inferred)

Four-stage dependency chain:

1. `/sys/kernel/debug/devices_deferred` named the first blocker:
   `88e8000.ssphy` and `a600000.ssusb` both deferred on supplier
   `c440000.qcom,spmi:qcom,pm8150b@2:qcom,usb-pdphy@1700`.
2. That PD PHY had no driver binding. A manual `qpnp-pdphy` bind reproduced its
   probe failure:
   ```
   OF: .../qcom,usb-pdphy@1700: could not get #io-channel-cells for
       /soc/qcom,spmi@c440000/qcom,pm8150@0/pinctrl@c000/mps_otg_en_active
   ERROR: could not get IIO channel ...:pd_active(0)
   usbpd usbpd0: failed to get pd_active iio channel
   qpnp-pdphy ...: usbpd_create failed: -19
   ```
   The ported 4.19-era DTB lists the PD PHY's 14 `io-channels` with phandle
   `0x7ad`, which in the merged 5.15 DT resolves to a *pinctrl child*, not an
   IIO provider.
3. In 5.15 these channels are no longer ADC channels: the reference kona DTS
   points them at the SMB5 charger (`&pm8150b_charger`, `PSY_IIO_*`). The
   channel numbers already in the DTB (`0x04 0x03 0x0d 0x02 0x1f 0x1d 0x1e
   0x00 0x20 0x0c 0x0b 0x0a 0x01 0x07`) are exactly
   `include/dt-bindings/iio/qti_power_supply_iio.h`'s `PSY_IIO_*` values, so
   only the provider phandle was wrong.
4. Because `88e8000.ssphy` and `a600000.ssusb` declare the PD PHY as a
   firmware-devicelink supplier, neither probed, the DWC3 child never appeared,
   no UDC was registered, and configfs could not bind a gadget.

## Fix (DT only)

On `/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,usb-pdphy@1700`:

- `io-channels` provider changed from the stale phandle to the SMB5 charger;
- `#io-channel-cells = <1>` added (matches the 5.15 reference DTS).

Two iterations were needed, and the second one is the actual content of this
image:

- boot-35 used the **base-DTB** charger phandle `0x6e4` → runtime
  `could not find phandle 1764`. The bootloader's dtbo merge renumbers base
  phandles by `+0xdf`, but base-only properties are copied verbatim without
  fixup (details in `../boot35/FAILED_ATTEMPT.md`).
- boot-36 writes the **runtime** phandle `0x7c3`, which is what the kernel
  actually resolves.

Diff: `DT-PATCH.diff`. Channel order and numbers are unchanged; only the
provider phandle and the `#io-channel-cells` property differ.

## Offline gates (`validation.json`, all true)

`baseline_sha`, `kernel_identical`, `ramdisk_identical` (so the boot-34 kgsl
devfreq fix is preserved), `dtb_changed`, `pdphy_uses_charger`,
`pdphy_io_cells`, `diff_is_node_scoped_only`, `cmdline_enforcing`,
`size_under_cap`. Kernel/DTB-except-one-property/bootconfig are otherwise
byte-identical to boot-34/35.

## Live verification (`live-boot36-usb-adb.txt`)

- boot partition SHA readback `e6036ad5…` PASS.
- `/sys/class/udc/a600000.dwc3` exists, state **`configured`**, speed `high-speed`.
- bindings: `88e8000.ssphy` → `msm-usb-ssphy-qmp`, `a600000.ssusb` →
  `msm-dwc3`, `a600000.dwc3` → `dwc3`, PD PHY → `qpnp-pdphy`.
- `devices_deferred` no longer lists any USB device.
- init's configfs UDC write **succeeded** (77 ms).
- Host: `adb devices -l` now shows `7f95dee9 device usb:5-1 product:PEDM00 …`
  alongside the Wi-Fi entry; `adb -s 7f95dee9 shell getprop ro.serialno` returns
  `7f95dee9`, `sys.usb.state` = `adb`.
- Regression check: `kgsl devfreq/min_freq=305000000`, `cur_freq=330000000`,
  `trans_stat` shows 330/400/510/587 transitions — the boot-34 GPU fix is
  intact.

## Residuals / follow-ups

- Link is `high-speed` (USB 2.0), not SuperSpeed: the QMP SS PHY is bound and
  the UDC reports `high-speed`, so this is either the cable/port or SS
  lane/redriver tuning. Not required for adb; note it if file-transfer speed
  matters.
- A `Modules linked in:` line was seen once in the ring buffer around 129 s,
  before it scrolled; no `BUG:`/`Oops`/`WARNING:`/`Call trace` remains
  retrievable. Next boot should capture an unfiltered early `dmesg` to confirm
  whether a transient warning accompanies the first gadget bind.
- `usb-pdphy` now probes, so `typec`/PD state should be re-checked with a real
  cable (attach/detach, role swap), which the Wi-Fi-only session cannot drive.

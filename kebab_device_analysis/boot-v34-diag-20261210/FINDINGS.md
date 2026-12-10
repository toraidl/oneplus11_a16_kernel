# v33/v34 — patched `usbpd.ko` binds `qpnp-pdphy`; only the dwc3 core gadget is left

Status 2026-12-10 15:35. All runs `fastboot boot`, zero partition writes.

## Why a module patch was needed

R10 fixed the ADC channels, which let `vadc@3100` and then `smb5` bind. The next
blocker was `qpnp-pdphy`:

```text
[2.665859] qpnp-pdphy …:qcom,usb-pdphy@1700: usbpd_create failed: -19
```

`usbpd_create()` (`drivers/usb/pd/policy_engine.c:4670`) needs 14 IIO channels on the
pdphy DT node (`usbpd_iio_channel_map`, provided by the smb5 IIO device). The 4.19 DTBO
has no `io-channels`/`io-channel-names`, so `devm_iio_channel_get()` returns -ENODEV and
`usbpd_create` aborts; `qpnp-pdphy` never binds; the DTBO-injected
`ssusb extcon = <&pdphy …>` then keeps `dwc3_msm_extcon_register()` at -EPROBE_DEFER.

The vendor tree on this host reproduces the shipping module byte-for-byte
(`out/kona-thinlto/…/usbpd.ko` == ramdisk `usbpd.ko`, sha `caf208af…`), so it can be
rebuilt with the same signer and CRCs. Patch
(`usbpd-tolerate-missing-iio-channels.patch`):

1. IIO lookup: `-ENODEV` (name not described by the DT) → channel `NULL`, continue;
   `-EPROBE_DEFER` still aborts.
2. `usbpd_get/set_psy_iio_property()`: return `-ENODEV` when the channel is `NULL`.
3. `get_connector_type()` failure (it reads `CONNECTOR_TYPE` through the same path) →
   warn and assume Type-C instead of aborting; a failing `typec_register_port()` no
   longer aborts either.

Rebuilt module: `usbpd.ko` `5ff73f83…` (v34), `__versions` byte-identical to the original
(`0c55b500…`, 343 lines) → ABI-compatible; loaded fine on device
(`init: Loaded kernel module /lib/modules/5.15/usbpd.ko`).

## v34 device result — the whole PMIC/PD/extcon chain is now up

```text
devices_deferred (v34):
  soc:qcom,smp2p-npu, 3d00000.qcom,kgsl-3d0, soc:regulator-dbb1,
  soc:qcom,msm-pcm-voice, soc:qcom,msm-voip-dsp
  ← no vadc, no smb5, no pdphy, no ssphy, no ssusb

/sys/class/extcon: extcon0 extcon1 extcon2
```

and the mixtape that had been silent for days:

```text
qcom,qpnp-smb5 …: using read-only external bms power_supply telemetry fallback
msm-usb-ssphy-qmp 88e8000.ssphy: extcon device …:qcom,usb-pdphy@1700 supports no USB
                                 charger cables; charger type tracking disabled
msm-dwc3 a600000.ssusb: Adding to iommu group 3
msm-dwc3 a600000.ssusb: DWC3-PROBE-BREADCRUMB step=probe_entry ret=0
msm-dwc3 a600000.ssusb: IRQ hs_phy_irq not found
msm-dwc3 a600000.ssusb: DWC3-PROBE-BREADCRUMB step=extcon ret=0
msm-dwc3 a600000.ssusb: DWC3-PROBE-BREADCRUMB step=probe_success ret=0
```

## Remaining gap: no UDC yet

`/sys/class/udc` is still empty and init keeps failing
`write /config/usb_gadget/g1/UDC a600000.dwc3` with `-19`. The **dwc3 core**
(`CONFIG_USB_DWC3=y`, child node `dwc3@a600000`, `compatible = "snps,dwc3"`) never logs
`Core release`, so the gadget never registers even though the msm glue probed.

Next probe should capture, in one shot:

```sh
ls -l /sys/bus/platform/drivers/dwc3/            # is a600000.dwc3 bound?
ls /sys/bus/platform/devices | grep -E 'dwc3|phy'
ls -l /sys/bus/platform/devices/a600000.dwc3/    # modalias/driver
cat /sys/bus/platform/devices/a600000.dwc3/driver_override
ls -l /sys/class/phy/ 2>/dev/null
```

Likely causes, ranked: (a) `devm_usb_get_phy_by_phandle(dev, "usb-phy", 0)` returns
-EPROBE_DEFER because the HS PHY (`hsphy@88e3000`) has not bound (it logs nothing at all
in the v34 dump); (b) the core's `dwc3_get_clocks()` fails because the `dwc3@a600000` node
carries no clocks (clocks live on the `ssusb` parent); (c) `dwc3_core_init()` fails on
PHY/GDSC.

`IRQ hs_phy_irq not found` also shows the 8T DT names its IRQs
`dp_hs_phy_irq/pwr_event_irq/ss_phy_irq/dm_hs_phy_irq`, i.e. no `hs_phy_irq` entry — a
4.19-vs-5.15 naming difference worth fixing once the UDC is up.

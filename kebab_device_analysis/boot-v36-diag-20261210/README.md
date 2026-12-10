# boot-kebab-v36-diag — dwc3 core/UDC fixed (R11)

Built 2026-12-10. `boot-kebab-v36-diag.img` = v35-diag with the R11 DTB
(`a416c8da…`, `528,309` B, merged `823,444` B) so that `ssusb@a600000` carries
`qcom,msm-probe-core-init`.

## Result (device 50a390b0)

```text
/sys/class/udc:
a600000.dwc3

/sys/bus/platform/devices/a600000.dwc3 -> ../a600000.ssusb/a600000.dwc3
/sys/bus/platform/devices/a600000.dwc3/driver -> .../drivers/dwc3
/sys/bus/platform/drivers/dwc3/a600000.dwc3 -> ... (bound)

init: Command 'write /config/usb_gadget/g1/UDC ${sys.usb.controller}' …
      took 150ms and succeeded
```

`couldn't find an available UDC` occurrences in the whole run: **0** (v34/v35 had
hundreds).

## What R11 changes

`dwc3-msm-core.c`: with `extcon` in DT, `dwc3_msm_probe()` skips the
"no extcon, no role-switch" block that unconditionally calls
`dwc3_ext_event_notify()`. `dwc3_msm_core_init()` — which
`of_platform_populate()`s `dwc3@a600000` and registers the UDC — only runs from
the OTG state machine's `DRD_STATE_UNDEFINED` branch, so without the 5.15 boolean
`qcom,msm-probe-core-init` the child device never exists. R11 sets it and gates it.

## Still open: host enumeration

The gadget binds, but the host still does not see the 8T. The remaining suspect is
the VBUS/connect path: the QMP PHY logs

```text
msm-usb-ssphy-qmp 88e8000.ssphy: No separate ID extcon device
msm-usb-ssphy-qmp 88e8000.ssphy: extcon device …qcom,usb-pdphy@1700 supports no
                                 USB charger cables; charger type tracking disabled
```

i.e. the pdphy extcon (which we now have) does not advertise USB charger cables,
so no VBUS event reaches `dwc3-msm` and the D+ pullup may never be enabled. Next
probe: `cat /sys/class/udc/a600000.dwc3/state`, `…/current_speed`,
`/sys/class/power_supply/usb/{online,voltage_now}`, and the extcon cable states.

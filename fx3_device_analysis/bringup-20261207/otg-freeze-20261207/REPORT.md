# OTG attach freeze — reserve5 analysis (2026-12-07 ~20:08-20:11)

Device: Find X3 `7f95dee9` (boot-36, runtime modem stack up). Host: OnePlus 8T
`KB2000` (`192.168.144.228`) acting as the OTG/USB relay.

## Timeline from `opporeserve5` (slot 1, the boot that ended at 20:11:47)

The X3 was up 42 min (boot 19:29:xx). At ts **2446.825** init begins retrying the
USB gadget configuration and keeps failing for ~108 s:

```
2446.826  UDC core: couldn't find an available UDC or it's busy: -19
2446.826  init: Command 'write /config/usb_gadget/g1/UDC ...' failed
... repeated every ~2 s through ...
2554.539  UDC core: couldn't find an available UDC or it's busy: -19
2555.689  init: Sending SIGTERM to service 'oplus_charger_hal_service'
2555.778  init: Sending SIGTERM to service 'vendor.usb-hal-1-2'
2557.880  sysrq: Terminate All Tasks        <- emergency restart
```

Observations:

- No `dwc3`, `msm-dwc3`, PHY, PD or role-switch message accompanies the UDC
  loss — the peripheral controller was taken away silently, before/at the attach.
- The retry loop is init reacting to `sys.usb.config=adb` + `sys.usb.ffs.ready=1`
  (adbd came up) while no UDC exists to bind.
- The end is the power-key emergency path (`sysrq: Terminate All Tasks`), i.e. a
  UI-level freeze with a live kernel, not a panic/oops (none in the dump).

## Host (8T) side

- 8T dmesg has **no** `xhci`/`usb`/`new device` line at all for the attempt, so
  the 8T never enumerated the X3.
- 8T Type-C state right now: `data_role=[host]`, `power_role=[source]`,
  `preferred_role=sink`, `port_type=[dual]` → the 8T is presenting itself as
  host/source with nothing attached.
- X3 Type-C state now (cable removed): `data_role=host [device]`,
  `power_role=source [sink]`, `preferred_role=sink` → normal device/sink.

## Interpretation

The link never enumerated on the host side, and the X3 lost its UDC at the same
time. That is a **role/PD negotiation failure on attach**, not a data, protocol,
fastboot or kernel-panic problem:

- phone-to-phone USB is a DRP-to-DRP attach; the X3's PD path was only made
  functional in boot-36 (qpnp-pdphy io-channels), so a role/PD decision now
  actually executes where before the PD PHY never probed.
- The 8T is source/host, the X3 should stay sink/device, but the X3's UDC
  disappeared instead (host-mode switch or a PD hard-reset loop). With no UDC,
  init hammers the gadget and the UI wedges; the user's long-press took the
  `sysrq` emergency path.
- Both ends sourcing VBUS / flipping roles is the most plausible trigger; the
  8T's host controller never saw a device, consistent with VBUS/CC confusion
  rather than a bad cable data pair.

## Recommendation

1. **Flash `boot` only from the bootloader**, never from running Android with the
   OTG attached: `adb reboot bootloader` first (over Wi-Fi), then plug the OTG.
   The bootloader's USB stack is independent of Linux `dwc3`/`pqnp-pdphy`, so the
   role/PD path that hung Android is not involved.
2. **Do not use `fastbootd` for `vendor` yet** — fastbootd runs on the Linux USB
   gadget stack and can hit the same attach sequence. Persist the modem stack via
   a KernelSU module instead (no flashing); keep `vendor-modem.img` for later
   (PC host worked fine in earlier sessions).
3. If the bootloader attach also fails, the fallback is a PC/laptop as host (that
   path already enumerated successfully at 17:36) or an OTA/local-update package.
4. Before any retry, keep the current (device/sink) role and avoid plugging while
   Android is up; a retry with the same sequence will likely freeze again.

Evidence: reserve5 dump sha256 `108cfd29368c08147ae2cb7aa405254a5aec4db75cc0c2376c2b90e10c891eb0`
(`/dev/block/sdf17`, 64 MiB, not tracked; this file records the extracted lines).

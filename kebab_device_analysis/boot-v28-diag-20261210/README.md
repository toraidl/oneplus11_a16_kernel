# boot-kebab-v28-diag — one-shot capture for the USB defer chain and the display hang

Built (not yet booted) 2026-12-10. Base is the already-verified v27 kernel + DTB, with
the proven v26 pure-bypass PID-1 wrapper as `/init` and Permissive SELinux.

| Item | Value |
|---|---|
| Image | `out/kebab/boot-kebab-v28-diag.img` |
| SHA-256 | `c632208375f701edabac87148da0e47cdbfbadf113204b5d75cc44c4bf1498e6` |
| Size | `86,077,440` B (14.59 MB headroom under 96 MiB) |
| Kernel | `6f1c834c…` (unchanged from v27) |
| DTB | `444b969a…` (unchanged from v27) |
| Ramdisk `/init` | wrapper `f2b76a47…` (10,000 B) |
| Ramdisk `/init.stock` | stock init `2f4405f0…` |
| Mode | `Enforcing=no` (`fx3sel.permissive=1`), `fx3.odm_manifest_dsds=1` |

## Why this image

v27 proved the SMMU fix but left two independent failures (`../boot-v27-20261210/ONDEVICE-20261210.md`):

- **USB**: `dwc3-msm.ko` loads but no `msm-dwc3` / PHY probe ever runs, so `UDC` writes
  return `-19`. The stock DTBO injects `extcon = <&qcom,usb-pdphy …>` into
  `ssusb@a600000`, and `dwc3-msm-core.c` returns `-EPROBE_DEFER` from
  `extcon_get_edev_by_phandle()` before it registers the UDC. Suspect chain:
  PM8150B `vadc@3100` (-22) → `smb5` → `smb5-vbus`/`smb5-vconn` → `qpnp-pdphy` → `extcon` → PHYs → `ssusb`.
- **Display**: kernel bring-up completes, but `surfaceflinger`/`composer` never register
  `SurfaceFlingerAIDL` and never exit — a hang, with `system_server` Watchdog dumping the
  process tree every ~26–51 s. A crash tombstone will not exist.

## Capture

The wrapper streams the kernel ring to `kernel_log` (`/dev/block/sde68`) from `20 MiB`
up to `31 MiB`, then every 10 s appends a `sh -c` snapshot. The v28 command (373 bytes,
patched over the v26 one at file offset 933 of the wrapper) captures:

```
mount -t debugfs none /sys/kernel/debug
---D---  cat /sys/kernel/debug/devices_deferred
---E---  ls /sys/class/extcon /sys/class/udc
         cd /sys/bus/platform/drivers; ls | grep -Ei 'dwc3|ssphy|hsphy|smb5|pdphy|eud'
---S---  for p in surfaceflinger, vendor…composer-service: /proc/<p>/wchan, /proc/<p>/stack
```

Read it back from Recovery:

```sh
adb -s 50a390b0 pull /dev/block/sde68 kernel_log.bin
dd if=kernel_log.bin bs=1M skip=20 count=11 of=v28dump.bin
strings -a v28dump.bin | less
```

## Decision table

| Observation in `---D---` | Conclusion / next action |
|---|---|
| `a600000.ssusb`, `88e8000.phy`, `88e3000.phy` listed | extcon/supply chain confirmed → fix `smb5` (start at PM8150B `vadc@3100`) |
| only `88e8000.phy`/`88e3000.phy` listed | PHY-side supply (vdd/vdda) is the blocker, dwc3 is downstream |
| only `a600000.ssusb` listed | extcon resolved but PHY/ICC still deferred, read `---S---` |
| `---E---` has no `/sys/class/extcon` entry | `qpnp-pdphy` never probed → go up to smb5/PD |
| `---S---` shows `surfaceflinger` in `binder_wait_for_work`/`drm` wait | userspace-level stall; correlate with `logcat` tail in the same dump |

If Permissive makes `SurfaceFlingerAIDL` register (panel lights up), the display blocker
is the Enforcing denials on `/product/bin/init.qti.display.sh` and
`vendor_display_notch_prop`, not a HAL defect.

## Reproduce the build

```sh
python3 patch_wrapper_v28.py out/kebab/boot-kebab-v26-diag.img /tmp/wrapper_v28_init
python3 ../boot-v26-20261210/pack_boot_diag.py \
  --board kebab \
  --stock-boot /home/bruce/coloros_port/devices/OnePlus8T/boot_ksu.img \
  --donor-boot out/kebab/boot-kebab-v27-pure.img \
  --dtb out/kebab/dtb/kona-5.15-kebab.dtb \
  --override-dir out/shared-ko --enforcing no \
  --wrapper-init /tmp/wrapper_v28_init \
  --out out/kebab/boot-kebab-v28-diag.img \
  --report out/kebab/boot-kebab-v28-diag.validation.json
```

`patch_wrapper_v28.py` is byte-reproducible: it regenerates `f2b76a47…` from the
shipped v26-diag image without a compiler.

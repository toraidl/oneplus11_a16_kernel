# v40-pure / v41-v43-diag — nvmem_qfprom in ramdisk; kgsl still not binding

2026-12-10 17:16-17:45. All runs `fastboot boot`, zero partition writes.

## What changed

`784000.qfprom` is the devlink supplier that keeps `3d00000.qcom,kgsl-3d0` deferred,
`CONFIG_QCOM_QFPROM` is not set in the kernel, and the 8T vendor modules are 4.19, so
`nvmem_qfprom.ko` (`5d8e507a…`, from the same vendor build as `usbpd`/`dwc3-msm`) is now
in the ramdisk via `tools/sm8250/add_ramdisk_module.py`, inserted in `modules.load`
right before `msm_kgsl.ko` and keyed as `nvmem_qfprom.ko:` in `modules.dep`.

`cohort-reconcile.py` for the module: **VERDICT PASS**, 42/42 kernel symbols, 0 exports.

One trap worth recording: this vendor `modules.dep` keys entries by **bare file name**
(`foo.ko: deps`), not full path. The first v40 build used the full path and the
`pack_boot_diag` gate rejected it; the first boot of that broken image also failed to
reach userspace.

## Result

| Image | Result |
|---|---|
| v40-pure `f65c5154…` (fixed dep) | **ADB at +54 s**, `Enforcing`, `784000.qfprom` bound to `qcom,qfprom` |
| v41-diag `ef35dd81…` | ADB +75 s (wrapper, Permissive) |
| v42-diag `503740c7…` | live probe dump to `/data/local/tmp/fx3probe.txt` |
| v43-diag `123e810b…` | same + manual `bind` attempt |

## Still broken: kgsl-3d0 does not bind

```text
/dev/kgsl*                        -> No such file or directory
/sys/bus/platform/drivers/kgsl-3d -> bind module uevent unbind   (no device link)
3d00000.qcom,kgsl-3d0/driver      -> does not exist
/sys/kernel/debug/devices_deferred-> kgsl not listed (not deferred)
module OF_COMPATIBLE_0=qcom,kgsl-3d0 ; module alias of:N*T*Cqcom,kgsl-3d0
msm_kgsl loaded and Live, kmod has qcom,kgsl-3d0 in its of_match strings
dmesg | grep -i kgsl              -> nothing (no probe error at all)
echo 3d00000.qcom,kgsl-3d0 > /sys/bus/platform/drivers/kgsl-3d/bind -> fails
```

So the device is neither bound nor deferred and the driver prints nothing. Since the
`EXTRA_FIRMWARE`/GPU firmware path already fails (`Direct firmware load for cdsp.mdt
failed with error -2`, and GPU firmware lives on /vendor), the next step is to force the
match and see the real probe error:

```sh
echo qcom,kgsl-3d0 > /sys/bus/platform/devices/3d00000.qcom,kgsl-3d0/driver_override
echo 3d00000.qcom,kgsl-3d0 > /sys/bus/platform/drivers/kgsl-3d/bind
dmesg | tail -40
```

If the override bind also fails, the probe error is the next thing to chase (firmware,
gmu, or iommu). Display (`SurfaceFlingerAIDL`) stays blocked until the GPU stack is up.

## v44-diag (built, not yet run)

`boot-kebab-v44-diag.img` = v40-pure + wrapper `11941176…` that, once
`/config/usb_gadget/g1/UDC` is bound, runs once per snapshot:

```sh
echo qcom,kgsl-3d0 > /sys/bus/platform/devices/3d00000.qcom,kgsl-3d0/driver_override
echo /sys/bus/platform/devices/3d00000.qcom,kgsl-3d0 > /sys/bus/platform/drivers/kgsl-3d/bind
ls /dev/kgsl*
dmesg | tail -25
```

appending to `/data/local/tmp/fx3probe.txt` (root-owned, 0644, readable by
`adb pull`), so no recovery round-trip is needed.

First attempt aborted: the 8T disappeared from the host USB bus at ~17:45 before
`adb reboot bootloader` could run (no `usb 1-2` events afterwards; only the Find X3
remains). Replug and `fastboot boot out/kebab/boot-kebab-v44-diag.img` to continue.

## v44/v45-diag run (17:5x) — forced bind still fails, no probe message

```text
echo qcom,kgsl-3d0 > .../driver_override   -> ovr=0   (v44, wrong value:
                                             driver_override matches drv->name)
echo kgsl-3d       > .../driver_override   -> ovr=0   (v45, correct)
echo <dev> > /sys/bus/platform/drivers/kgsl-3d/bind -> bind=1 (both)
ls /dev/kgsl*                              -> No such file or directory
dmesg | tail                               -> no kgsl line at all
```

So even a forced match does not reach a printing probe path. `bind_store()` returns
the probe error but the driver core does not log it for a sysfs-initiated bind, and
the shell only reports exit status 1. Next options (pick one):

1. `dyndbg="file drivers/gpu/msm/* +p"` on the cmdline (kgsl is `msm_kgsl.ko`, so
   `module msm_kgsl +p`) to make `dev_dbg`/`dev_err`-less paths visible, then bind
   again and read `/data/local/tmp/fx3probe.txt`.
2. Rebuild `msm_kgsl.ko` with the same breadcrumb technique already used for
   `arm-smmu`/`dwc3-msm` (the FX3 tree has that pattern), then bind and read the
   breadcrumb directly.
3. Compare the 8T's kgsl DT node against Find X3's working one (the FX3 is on adb)
   for missing properties (`qcom,gmu`, `qcom,arc-level`, `qcom,gx-bus-votes`,
   `qcom,iommu-dma = "disabled"`, `qcom,initial-pwrlevel`, ...).

# E5n run: SMMU child creation hangs before the client probe

Image `E5n-mdp-aspace.img`
`413c88af6323d838ccf4be5071dc8e183fcbf6e11b875f9594378aa3955fae23`,
`msm_drm.ko` `d8e0a238ab3d29214a6b5ab92b98946f0362abc46ceaea9c955d050d3f443429`.
E5m MDP-only plus Codex patch 1 (create the display SMMU children).
One temporary `fastboot boot`; stock 4.19 #155 recovered by watchdog.

## Timeline (local CST, host journal)

- 09:37:30 stock adb gadget disconnects; device enters fastboot.
- 09:37:37 fastboot enumerates as `18d1:d00d` (this device's fastboot ID).
- 09:37:42 `fastboot boot` finishes (77,124 KB, 2.295 s).
- 09:37:46 fastboot disconnects (kernel start).
- No Android/adb gadget from the 5.15 kernel.
- 09:38:15 stock re-enumerates as `22d9:2769`; the kernel watchdog
  reset the device. Stock `4.19.325-perf+ #155`, new boot ID
  `c74173b7-7e6d-42db-8ae8-56fd19f9c8a8`, `boot_completed=1`.
- `usb-host-events.txt` is the host journal excerpt.

## Collector

Tail was cleared before boot (pre-image
`68aea7bb0c7b4e64b0033bcec57f5b87022a328f732ccb0b0e335e6e73d03dbc`).
Post image `80734a5623cb225ef4089378aa4ef374d7c6de42b1b5a18f3cd132363ac0fc03`;
2 MiB tail `0774dee519b310d16d65ffa1c6ffec82f0d359129f52c31fb6ed5bcf32cda334`.
Parser: `valid=true`, 1405 records, 56 valid blocks, 0 lost, 0 sequence
gaps.  Last record timestamp 2.580 s.

The last T1 records are:

```text
2.580  sde_power_mnoc_bus_parse: mnoc interconnect path(s) not defined
2.580  sde rsc init successfully done
2.580  sde rsc index:0 probed successfully
```

Then nothing.  There is **no** `skip connector`, no DSI PHY/ctrl probe,
no `probing device qcom,smmu_sde_unsec`, no `Created domain`, no
`mapped mdp address space` and no aspace error.

## Comparison with E5l

E5l used the same kernel/DT/ramdisk except `msm_drm.ko` without patch 1.
At the same point it continued at 2.722 s with
`skip connector /soc/qcom,dp_display@ae90000`, then the DSI PHY/ctrl
probes, component binds, `mapped mdp address space`, hardware revision
and the aspace -22 / SLUB BUG at 2.738 s.

E5n stops immediately after `sde_rsc_probe`, which is the last step of
`msm_drm_register()` before `msm_smmu_driver_init()` and
`platform_driver_register(&msm_platform_driver)`.  The next code that
runs is `msm_pdev_probe()`:

1. `msm_drm_component_dependency_check()` — rscc is ready, returns 0.
2. `msm_sde_add_smmu_children()` — new in E5n.
3. `msm_drm_device_init()`, `add_display_components()`, component
   master.

The hang is therefore at the first
`of_platform_device_create(qcom,smmu_sde_unsec_cb)` in step 2, during
`device_add`/`of_iommu_configure`, before `msm_smmu_probe()` can print
`probing device`.  This is a new failure introduced by patch 1, not the
E5l display path.

## Prime suspects (for the next analysis)

- `device_add()` on the reg-less child with `iommus = <&apps_smmu …>`
  runs `of_iommu_configure()` -> `arm_smmu_probe_device()` ->
  `arm_smmu_rpm_get()` + `arm_smmu_master_alloc_smes()` (SMR/S2CR
  writes), and `device_link_add(..., DL_FLAG_PM_RUNTIME)`.
- The child is created from inside the `qcom,sde-kms` device's probe,
  with the parent device mid-probe and fw_devlink active.  4.19 creates
  the same child during `_sde_kms_mmu_init()` in the component bind,
  not before `component_master_add_with_match()`.
- The custom qcom-scm shmbridge and the 5.15 arm-smmu runtime PM path
  are both new relative to the 4.19 display stack.

## Stock 4.19 comparison (read-only, after recovery)

The live DT apps-smmu node is `compatible = "qcom,qsmmu-v500"` (the
5.15 upstream-style `arm/arm-smmu` in `review-r47…/kernel` only lists
`qcom,smmu-v2`; the booted module is from the vendor
`oneplus11_a16/kernel_platform/msm-kernel` tree and the controlled
breadcrumb build, which do support `qcom,qsmmu-v500`).

On stock 4.19:

```text
/sys/devices/platform/soc/15000000.apps-smmu
  driver -> arm-smmu
  power/runtime_status = unsupported
  power/control = auto
.../ae00000.qcom,mdss_mdp:qcom,smmu_sde_unsec_cb
  driver -> msmdrm_smmu, iommu_group -> 52
.../ae00000.qcom,mdss_mdp:qcom,smmu_sde_sec_cb
  driver -> msmdrm_smmu, iommu_group -> 53
```

`runtime_status=unsupported` means the 4.19 arm-smmu driver never
enabled runtime PM; the 4.19 tree has no `pm_runtime_enable` in its
arm-smmu driver.  The 5.15 vendor driver does enable it, sets a 20 ms
autosuspend delay, and `arm_smmu_probe_device()` calls
`arm_smmu_rpm_get()` before allocating SMRs.  The 4.19 DT's apps-smmu
node has no `clocks`, `power-domains` or regulator supplies of its
own (`qcom,msm-bus` only), while the QSMMUv500 TBU children carry
`vdd-supply`/interconnect properties.  The first runtime resume/reset
of the apps-smmu at child-create time is therefore the leading
difference to test, alongside the QSMMUv500 TBU power/interconnect
path and the parent-probe/fw_devlink context.

The packaged 5.15 arm-smmu module is `92618390…` (the controlled
breadcrumb baseline), confirmed by extracting the E5n ramdisk with
`cpio`.  An earlier ad-hoc cpio parser was off by one byte and produced
a bogus `e2e5a58e` hash; that reading is withdrawn.  The module has the
68-step probe breadcrumbs, but they cover only the SMMU device probe,
not `arm_smmu_probe_device()` or the runtime resume; a diagnostic
rebuild of `arm_smmu.ko` can add those.

## State

- The device is stock and healthy; no pstore, no 5.15 ADB capture.
- E5n is rejected for runtime.  Do not re-run it.
- `ALLOW_RUN` is consumed (one boot).  The next image needs a revised
  patch and a new single-run plan.
- The next diagnostic should add breadcrumbs around the child create
  and/or move the create to 4.19 timing, then prove the SMMU client
  probe with a single reviewed boot.

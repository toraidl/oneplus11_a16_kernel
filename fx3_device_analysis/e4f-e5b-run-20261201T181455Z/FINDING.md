# E5b full (KGSL/GMU): safe boot, GPU deferred at the TBU iova-width

Image `e5b.img`
`84acfd0a42b2009b5d9a69a05606d3b07b1669ec9e513e43831564b5b48d3f5e`
(65 138 688 B), booted once via `fastboot boot`. No flash, no
slot/vbmeta change. Stock 4.19 #155 restored.

## Result

The image booted and 5.15 ADB came up. The GPU modules all loaded:

- `gpucc_sm8250`: `Registered GPU CC clocks` at 1.95 s;
- `arm_smmu` 3da0000.kgsl-smmu: TBU create/populate, then
  **`qsmmuv500-tbu: probe of 3dc5000.gfx_0_tbu failed with error -22`**
  (and the same for `3dc9000.gfx_1_tbu`), so
  `tbu_register_after ret=-22` and the SMMU probe exits `-517`
  (`EPROBE_DEFER`);
- `msm_kgsl` loaded, but `/dev/kgsl-3d0` never appeared.

The rest of the E5b stack is healthy:

- composer `vendor.qti.hardware.display.composer` pid 832 running;
  SurfaceFlinger pid 988; IComposer 2.1–2.4 + IQtiComposer 3.0.
- TEE intact: qseecomd 415, qseecom-service 416, vold 419,
  keystore2 457; IKeystoreService/default found; `/dev/qseecom`,
  `/dev/sg0`, `/dev/ion` present.
- ION probe PASS (heaps 27/26/25/19; the three heap-25 allocations).
- `/dev/dri` absent (display is E5c), `sys.boot_completed` empty.

## GPU root cause (precise)

The 5.15 `qsmmuv500_tbu_probe` requires `qcom,iova-width`:

```c
ret = of_property_read_u32(dev->of_node, "qcom,iova-width", &tbu->iova_width);
if (ret < 0)
    return ret;                     /* -EINVAL -> probe -22 */
```

The stock 4.19 DTB TBU nodes have only `qcom,stream-id-range`; the kona
5.15 DT has `qcom,iova-width = <49>` on both GPU TBUs. Without it:

`TBU probe -22` → `qsmmuv500_tbu_register` sees no driver and returns
`-EINVAL` → `qsmmuv500_create` returns `-EPROBE_DEFER` → the GPU SMMU,
both `kgsl-iommu` children, the GMU and `kgsl-3d0` stay deferred.

The live `devices_deferred` list also names two later suppliers:

- `3d00000.qcom,kgsl-3d0`: supplier `soc:qcom,cpucc` not ready
  (the `l3_vote` clock in the kgsl node; the 5.15 kernel has no CPUCC
  clock driver);
- `3d6a000.qcom,gmu`: supplier `c300000.qcom,qmp-aop` not ready
  (`mboxes = <&qmp_aop>`, mbox-name "aop"; `CONFIG_MSM_QMP` is
  `qcom,qmp-mbox`, not `qcom,qmp-aop`).

So even after the TBU property, kgsl and the GMU need those two
suppliers resolved (or their DT references made optional for bring-up).

## Fix path (next GPU step)

1. Add `qcom,iova-width = <49>` to `gfx_0_tbu@3dc5000` and
   `gfx_1_tbu@3dc9000`. This is a DT property the E5c base-DTB patch can
   carry, or the arm-smmu driver can default it to 49 when absent.
2. Decide the CPUCC `l3_vote` path: build/port the CPUCC driver, or make
   the kgsl clock optional/remove it for bring-up (L3 vote is a
   performance vote, not needed for first GPU probe).
3. Decide the AOP QMP path: add the `qcom,qmp-aop` driver, or drop the
   GMU `aop` mailbox for the first probe.
4. Then expect `arm-smmu 3da0000` bound, `/dev/kgsl-3d0`, and the GMU
   HFI/zap firmware load on the first SF open.

This is a focused GPU DT/driver fix; it does not block E5c display.

## Recovery

Stock `4.19.325-perf+`, `sys.boot_completed=1`, boot_id
`31aa5cef-15f2-44e3-aa5f-4716eb275a80`. Post reserve5
`e5f865f3…`, tail `a16e06ef…`; parsed 9366 records, 1 lost, valid.
SELinux restored to Enforcing.

## Evidence

- `console.log`, `live-gpu.txt`, `kgsl-state.txt`, `kgsl-state2.txt`,
  `ion-probe.txt`, `live-state.txt`, `stock-identity.txt`
- `8t/run/`: `fx3-events.txt`, `live-dmesg*.txt`, `identity-*`,
  `pre.sha256`, `post.sha256`
- `post-parse/`: `reserve5-log.txt`, `reserve5-parse-report.json`
- Build/gates: `../review-e5b-20261202/`

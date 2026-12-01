# Find X3 5.15 E5e GPU probe candidate

E5e-gpu.img is 65,138,688 bytes with SHA-256
`486068624a56618c41720abbcedd189d26d03c6aecf7a257e860f157dcab8936`.
Payload readback and the offline module gate passed.

The E5b [finding](../e4f-e5b-run-20261201T181455Z/FINDING.md),
[live deferred list](../e4f-e5b-run-20261201T181455Z/kgsl-state2.txt)
and [reserve5 log](../e4f-e5b-run-20261201T181455Z/post-parse/reserve5-log.txt)
show both GPU TBUs failing with `-EINVAL`, followed by GPU SMMU deferral
with `-EPROBE_DEFER`. They also show the GPU waiting on CPUCC and GMU
waiting on QMP AOP.

- **TBU width.** `qsmmuv500_tbu_probe` in [arm-smmu-qcom.c](../arm_smmu-breadcrumb-20261129/source/patched/arm-smmu-qcom.c#L1658)
  propagates the error from reading `qcom,iova-width`. Both GPU TBUs now
  carry `<49>` as specified in the [Kona 5.15 DTSI](../../oneplus11_a16/kernel_platform/qcom/proprietary/devicetree/qcom/msm-arm-smmu-kona.dtsi#L47).
- **CPUCC.** The E5b build source [kgsl_pwrctrl.c](../review-e5b-20261202/work/build/graphics-kernel/kgsl_pwrctrl.c#L1423)
  calls `devm_clk_get` only for DT names matching its clock table.
  `l3_vote` is absent from that table. The separate optional L3 voting
  path uses DCVS. E5e drops the legacy `l3_vote` name and its matching
  `<0x1ad 3>` clock specifier.
- **GMU.** In the E5b build source [adreno_a6xx_gmu.c](../review-e5b-20261202/work/build/graphics-kernel/adreno_a6xx_gmu.c#L2579),
  `mbox_request_channel` belongs to ACD setup. Its caller is void and
  logs the failure without propagating it. The AOP send path guards
  invalid and absent channels. E5e removes `mboxes` and `mbox-names`
  from GMU, so AOP-backed adaptive clock distribution is unavailable
  in this probe candidate. E5b already removed the per-level ACD table
  inputs.

The packed DTB matches E5b byte-for-byte after applying the expected
edits to those four nodes. The packed kernel and full ramdisk match
E5b byte-for-byte, including the null-display and firmware-path helper,
all 56 modules, and the qcom-scm, qseecom and sg load sequence.

## Expected runtime evidence

A future device run should show `arm-smmu 3da0000.kgsl-smmu` TBU
registration succeeding and the SMMU binding, followed by the
`gfx3d_user` and `gfx3d_secure` IOMMU devices binding. The GPU and GMU
should leave the deferred list and `/dev/kgsl-3d0` should appear. On the
first GPU start, check GMU firmware and HFI startup and the zap shader
load. These checks rely on the existing firmware path; the optional
AOP channel is absent from this candidate. Verify TEE separately at
runtime. This delivery was built and verified offline.

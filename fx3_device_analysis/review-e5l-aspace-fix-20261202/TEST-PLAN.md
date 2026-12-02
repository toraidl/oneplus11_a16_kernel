# One reviewed temporary boot on Find X3 PEDM00

## Candidate and preflight

The coordinator builds a fresh E5m MDP-only image with **patch 1 only**. Keep the E5m connector cuts, verified E5d DTB, kernel, command line, logger and existing module members/order. Run the same E5m readback and offline gate with the new module and image. Check that the read-back DT has exactly the expected SDE children, APPS SMMU supplier, SID/masks, early-map and secure VMID. Check new imports and CRCs against the shipped, trimmed kernel. Pin the exact image and module hashes and confirm the boot contract before obtaining single-run review. The prepared E5m image with SHA beginning `70a082bb` lacks the fix.

Verify USB target identity on stock #155, including PEDM00/OP4E5D, kona, build, slot, kernel, completed stock boot, boot ID and authorized root transport. Use one confirmed USB host and one designated device. Start a timestamped USB event capture before transition. Use a new UTC-named capture directory and retain the previous STOP and its cause. Arm only after exact image approval and healthy stock verification. [E5m build inputs](../review-e5m-mdp-only-20261202/BUILD.md) · [E5m gate](../review-e5m-mdp-only-20261202/offline-gate.txt)

Use the approved collector preflight. Resolve the named reserve5 partition on stock, verify unique identity and exactly 64 MiB, and hash an original full read. If the exact run approval includes tail preparation, zero only the collector's last 2 MiB and save and verify the complete pre-image with an all-zero tail. Leave the earlier E5l evidence intact. A pre-image is stock provenance. Tie the new collection to the 5.15 boot using collector magic, kernel banner, USB chronology and the candidate boot ID where reachable.

## Run and collect

Consume the one-shot gate immediately before executing the sole temporary boot:

```bash
timeout 45 fastboot -s "$VERIFIED_USB_SERIAL" boot "$REVIEWED_IMAGE"
```

Count a failed or ambiguous transfer as the attempt. Observe the verified USB endpoint for up to 120 seconds from the attempt, with bounded ADB calls. On first authorized 5.15 ADB, capture the complete kernel log and boot ID immediately. Save a second same-boot capture after collector completion when available. Record build/kernel identity, slot, boot completion if reached, loaded modules, deferred devices and reasons, both context-bank devices' `of_node`, `driver` and `iommu_group` links, and the MDP platform device's runtime PM status. Save DRM node and sysfs inventories. With an existing read-only DRM query, record GETRESOURCES counts (connectors = 0, encoders = 0, planes and CRTCs as enumerated). Collect regulator, clock and interconnect summaries if available without changing votes. Preserve the first capture and raw host USB log.

## Pass criteria

Require the following order in the same candidate boot:

1. `probing device qcom,smmu_sde_unsec`, `Created domain mdp_ns, secure=0`, `probing device qcom,smmu_sde_sec` and `Created domain mdp_s, secure=1`. Require each probe before its own creation message and both created domains before KMS initialization. Both driver links resolve to `msmdrm_smmu`.
2. Component bind includes RSC and both SMMU children. The MDP log shows `mapped mdp address space` and `sde hardware revision:0x60000000`. There are no DSI/WB binds and no panel prepare or DSI link bring-up.
3. KMS passes MMU, object and IRQ init. There is no unconditional success print at the end of `sde_kms_hw_init()`. Use `cont_splash feature not enabled` followed by `Initialized msm_drm ... for ae00000.qcom,mdss_mdp on minor 0` as downstream markers, then confirm the card persists after KMS post-init. Require usable ADB, `/dev/dri/card0` and zero connectors. If DRM numbering differs, identify the MDP-owned card and record the deviation.
4. No `failed to get aspace`, `Failed to allocate reg dma`, `iommu get domain for dev failed`, `failed to enable_s1_translations`, `kms hw init failed`, relevant SMMU fault or SLUB BUG. Optional absent NRT domains can be skipped. Lack of DSI/WB error strings by itself is expected with those paths disabled. The positive evidence is creation of both domains, KMS/IRQ completion and persistent registration.

## Stop and recover

Set and preserve STOP on an identity mismatch, failed or ambiguous boot transfer, lost candidate USB, no usable 5.15 ADB by the deadline, init/translation error, kernel BUG or missing KMS acceptance evidence. Record whether the run reached live `adb`, cleanly failed to bind, or stopped at a particular persisted milestone. An unauthorized or absent ADB transport alone does not establish a kernel hang. Return to stock using normal reboot if reachable or the established physical recovery path if required. There is one candidate boot. No module rebind/unload trial, live modeset, flash, slot change, vbmeta/verity change, bootloader change, userdata wipe or writes outside the specifically approved capture tail.

After stock fully returns, verify stock #155 and new boot ID. Save and hash the original full post read and extract/hash its last 2 MiB and marker page on the host. Parse with `parse_reserve5_log.py` to a fresh directory. Save raw inputs, parse validity and loss metadata, first and last candidate sequence, collector marker and available pstore/boot_dmesg. Correlate the stock return with its own logs and keep it distinct from the candidate. Document unavailable evidence explicitly and keep STOP on any failed or ambiguous run. The rollback endpoint is verified stock #155. The test covers MDP initialization with context banks and zero connectors.

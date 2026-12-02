# One reviewed Find X3 boot

The recommended candidate is diagnostic patches 0002 and 0003 with the E5n child timing. Patch 0001 is available for a separately reviewed candidate. This plan authorizes no execution. The one action to review is a temporary boot on the verified PEDM00/OP4E5D SM8250 from healthy stock 4.19 #155.

## Build and offline gate

1. Pin the E5n display source hashes and select one variant. Keep the E5m skip of DSI/WB connector matches and encoder creation, DSI ctrl/PHY and WB registration suppression, and DSI display probe guard. The prior E5l DSI error unwind patch stays separate.
2. Build in an isolated copy using the E5n DRM Kbuild procedure and the same prepared vendor output, compiler, config and target symvers. For 0003 use the S2 vendor arm_smmu build provenance, with the baseline restored and verified before applying the diagnostic. The historic read-only-log build recipe is a build-environment reference. Its own instrumentation is a different source change. Gate the new `arm_smmu.ko` against actual E5n providers and module consumers. [E5n build](/home/bruce/kernel_build/fx3_device_analysis/review-e5n-mdp-aspace-20261202/BUILD.md), [S2 build inputs](/home/bruce/kernel_build/fx3_device_analysis/smmu-readonly-log-20261130/REBUILD.md).
3. Reuse r47m Image `e1b813fd902f1cde815ce3f2371e150c5e46968bb15d09c3718194d7764dec56`, E5d DTB `4477aa2e3845611be581ccb42041b3873edbd74ef51e37e97615858dcbefcb10`, r38 cmdline `7c6b20a43286f381bbb3f7cea218df958cb7999fddf484b065887ea69ce57827` and E5c 69-module ramdisk `7d14ed96ddb3fd359f74c4c6ac024f1db40990f286e83393dff438291e95dca7`. Replace only `lib/modules/5.15/msm_drm.ko` and, for 0003, `lib/modules/5.15/arm_smmu.ko`. Preserve load order, arguments and the collector.
4. Read back Image, DTB, cmdline, ramdisk entries and header from the packed candidate. Record full hashes, the ramdisk module-set diff, vermagic, symbol ownership/CRCs, modversions, `__this_module` size, CFI and load-order/offline gate. Verify the actual diagnostic strings in the packaged modules. Inspect the candidate DTB and known overlay policy for the two display clients and the apps supplier. Obtain review for the exact image hash, device and one-time run gate before any device action.

## Prepare, capture and recover

Verify stock identity, exact #155, current boot ID, slot and boot state, USB transport and authorized ADB identity. Confirm the fastboot endpoint is the same physical target when it enumerates. Record the USB timeline before the bootloader transition. Preserve the previous STOP and the raw E5n evidence. The E5n run authorization is consumed.

Use only the previously reviewed reserve5 procedure. Verify the by-name mapping to `/dev/block/sdf17` and size 67,108,864 bytes. Keep a fresh full pre-clear read, then a full preboot read after any separately authorized clear of exactly the last 2 MiB. Verify sizes and hashes and restore the original SELinux mode before reboot. Use a new timestamped capture folder. Inspect the previous workstation script before reuse. Its no-ADB branch exits before stock capture, and its transport selection can accept the first matching device. The reviewed procedure must preserve the post-run capture even when candidate ADB never enumerates and use explicit USB target selection.

After review, consume the hash-bound run gate once for the exact candidate using `timeout 60 fastboot -s "$FX3_FASTBOOT_SERIAL" boot "$FX3_CANDIDATE_IMAGE"`. Treat a failed or ambiguous command after issuance as a spent attempt. Observe USB and allow up to 120 s for usable candidate ADB. If available, immediately record same-boot dmesg, identity and boot ID, cmdline, modules, deferred devices, `/dev/dri`, DRM sysfs, both clients' driver and IOMMU group links, and read-only runtime PM status for MDP and apps SMMU. Capture a final dmesg if the candidate remains available. Use transient logs and reserve5 sequence numbers to establish order. A later stock ADB session belongs to recovery.

Stop on identity mismatch, unverified preparation, transfer failure, reset, lost candidate, absent candidate ADB by deadline, IOMMU/KMS/SLUB error or incomplete acceptance evidence. If the candidate is reachable, use the reviewed normal reboot to stock after capture. Otherwise allow watchdog return and use the tested physical power-cycle path if needed. Verify stock #155, new stock boot ID and `sys.boot_completed=1`. In both success and failure, keep original USB/boot outputs, pstore if available, and a first full 64 MiB post image. Hash, extract and parse the last 2 MiB and archive parser metadata and raw records. Keep STOP on failure or ambiguity and record the last verified interval before another review. A useful diagnostic failure still spends the only candidate boot.

## Marker interpretation

Read marker pairs by device name and occurrence. Generic IOMMU may probe before fwspec on ADD and replay later with fwspec. A matching callback entry without an RPM marker can be normal for the early attempt.

| Last reliable evidence | What it establishes |
|---|---|
| RSC success without `E5N-SDE populate_enter` | No proof the helper ran. Investigate driver registration, master attach/defer, its dependency check or collector visibility. |
| `populate_enter` then `create_before <node>` | The helper reached this exact call. Missing arm probe entry leaves pre-callback publication, the global IOMMU mutex, fw_devlink and pre-bind paths open. |
| `E5N-SMMU probe_enter` then `rpm_get_before enabled=1` without `rpm_get_after` | The vendor runtime-PM operation was entered. A wait, supplier resume or power callback remains possible. An `enabled=0` marker identifies the no-op branch in this source. |
| `rpm_get_after ret=0`, `smes_before` without `stream_lock_acquired` | The stop interval reaches SME allocation before acquisition was logged. The stream-map mutex is the candidate. |
| `stream_lock_acquired` then `sme_write_before idx=N` without matching `sme_write_after` | The matched SME register write helper was reached. S2CR then SMR is the order. The marker pair does not distinguish those two writes. |
| `smes_after ret=...`, `rpm_put_before` or `link_before` without its mate | Pinpoints the last entered RPM release or link operation. `link_after` proves return from link creation. It conveys no link success status. |
| `link_after` without `client_probe_enter` | This arm callback progressed through linking. Look for group/default-domain attach, supplier gating, DMA/platform setup or later add processing. |
| `client_probe_enter` | The DRM client callback was entered before OF matching. Probe or component publication can still fail. |
| `create_after registered=1` or `registered=0` | Create returned with a platform device or with NULL, respectively. A created platform device can remain deferred. |
| `populate_exit ret=0` or a negative return | The helper finished with matches queued, or reached a reported failure. This marker alone conveys no probe readiness. |

**Runtime pass.** Both `probing device qcom,smmu_sde_unsec` and `Created domain mdp_ns, secure=0`, plus `probing device qcom,smmu_sde_sec` and `Created domain mdp_s, secure=1`, before the master reaches KMS MMU init. Confirm both driver and IOMMU group links, followed by MDP mapping, revision 0x60000000, splash disabled, DRM registration on the MDP device, a usable `card0` with zero connectors, and stable ADB through capture. `Created domain` is printed just before list insertion, so use successful master/DRM progression and live links to corroborate readiness. Require no aspace, REG_DMA, domain, translation, KMS, SMMU fault or SLUB errors. These checks establish MDP-only registration and translation readiness. Physical display, GPU and protected playback await their own validation.

**Diagnostic localization.** A reliable unmatched marker pair identifies the interval of failure. Missing markers with an incomplete collector or contradictory timing leave the failure ambiguous. Preserve the complete first capture either way.

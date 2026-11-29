# Main-thread runtime review: one SS PHY provider experiment

Date: 2026-11-29. Main-thread review only; no device command was executed during this review.

Reviewed image SHA256: `3ff6adc85c7c3d86b0e09b71e4d7f8033f6e2f3cdc35f0805ea1530e7123ec49`.

## Independent review performed

- All entries of the delivered SHA256SUMS.txt verified. Inspected the shared C variable-specifier/name validators, the actual init runtime integration, provider metadata gate, conditional module-load block, and pinned automatic-snapshot wrapper.
- Independently unpacked the final boot image: kernel, compressed ramdisk and DTB match the delivered components. Compared actual CPIO entries against the previous 907 candidate: only init changes in payload/newc fields; all 32 module payloads and modules.dep remain identical.
- Independently merged the delivered packed DTB with the unmodified pinned stock overlay in a temporary host directory. Output SHA256 is `50595baed562bf75931ed6fbc3cf4d92280d32fc64fd536813e7ab3307cf0bd7`. Parsed the result and validated actual provider references: SS PHY clocks GCC185/188/189, zero-argument fixed clock, RPMh0, GCC187; resets GCC36/38; secondary SS PHY disabled; all14 IIO pairs resolve to SMB5 phandle1964; phandles unique. The supplied23 exact-C host fixtures cover the parser's reject cases.
- Correct clock object identities were previously verified from the actual packaged GCC ELF. The unchanged driver still has a normal probe-time AUX rate request. It now targets the intended primary AUX contract. This is not measured clock/PHY behavior and is precisely part of the bounded provider experiment.

## Execution scope

Authorize a separately delegated execution agent to run exactly once:

```sh
python3 /home/bruce/kernel_build/fx3_device_analysis/ssphy-clock-contract-repair-20261129/builder/reviewed_run.py ssphy-clock-repair --boot
```

Unique log tag: `usbfix-ssphy-clock-contract-repair-reviewed-20261129`.

The execution agent must use the wrapper for sole USB target7f95dee9/PEDM00/OP4E5D/kona, stock4.19.325-perf+ #155/build C.3601857-f47121-f4775e, boot_completed1 and battery preflight, image hash, absent STOP and no prior execution evidence. This review does not assert current live device state: the execution agent must establish it. The wrapper collects and parses pre reserve5/proc snapshots before temporary fastboot boot, then collects and compares post snapshots after stock recovery.

Do not clear STOP, retry, change tags/images, manually reboot, restart ADB, flash, write userdata/partitions, change charging/PD controls, manually enable PHY/clock/regulator/reset, or load other stages. Other agents remain offline only. If preflight fails, stop and report. Preserve any anomaly marker and raw capture. No second candidate or repair-and-retest is authorized.

## Required evidence

1. Valid4MiB DBGC/5.15 capture and its SHA; distinguish it from the4.19 FFS reader's own USB enumeration.
2. Existing baseline: exact173 TLMM before/after offsets with no overrides, original PDC/SPMI/core PMIC GPIO, RTC/alarmtimer and exact SID2 ADC attributes, HS/DPDM/SMB5,14 live IIO mappings against the new provider phandle, USBPD/PDPHY binding/parent associations and seven complete IRQ action/controller/count rows without corresponding lookup/request errors.
3. SS PHY runtime DT gate PASS, including exact clock/reset/provider/fixed-clock/GCC-input metadata and secondary disabled. A gate rejection is a diagnostic result; it does not imply hardware failure. Record raw values and do not force a load.
4. Module load return separately from actual unique OF-associated target and `msm-usb-ssphy-qmp` driver binding; preserve the first actual probe error or deferred reason. Check that secondary SS PHY remains excluded. No `usb_phy_init` or controller load is part of this image.
5. Restore stock #155 and boot_completed1, post evidence/parser completion and STOP status. Reserve5 reflects stock boot chronology; it is not a5.15 writer.

Acceptance is SS PHY provider registration/binding with the reviewed resource contract and a preserved baseline. Physical PHY initialization, link training, UDC, USB data transfer and PD negotiation remain untested. DWC3/EUD/IOMMU work remains under separate review.

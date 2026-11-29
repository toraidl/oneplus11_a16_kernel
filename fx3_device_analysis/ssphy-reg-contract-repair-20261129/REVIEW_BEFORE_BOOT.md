# Review before any boot: SSPHY register-contract repair

Date: 2026-11-29. This file is a review gate only. No device command has been
executed for this candidate.

Candidate image SHA256:
`7216c140777dc936578ae273212bfad5446f17611a01990081eeaf2134084db9`

## Scope authorized for a later, separate execution agent only

After main-thread review, a separate execution agent may run exactly once:

```sh
python3 /home/bruce/kernel_build/fx3_device_analysis/ssphy-reg-contract-repair-20261129/builder/reviewed_run.py ssphy-reg-repair --boot
```

Unique log tag: `usbfix-ssphy-reg-contract-repair-reviewed-20261129`.

The wrapper pins the image hash and performs the pre/post reserve5 and
`/proc/boot_dmesg` snapshot flow already used for the reviewed 3ff6 experiment.
This file does not assert current live device state; the execution agent must
establish sole-device identity, stock `4.19.325-perf+` `#155`, build
`C.3601857-f47121-f4775e`, `PEDM00/OP4E5D/kona`, `boot_completed=1`, battery
preflight, absent STOP, and no prior execution evidence.

Do not clear STOP, retry, change tags/images, manually reboot, restart ADB,
flash/write partitions, change charging/PD controls, manually enable PHY,
clock, regulator or reset, load other stages, or treat a gate rejection as
hardware failure. No second candidate or repair-and-retest is authorized.

## Required evidence if execution is later authorized

1. Valid 4 MiB DBGC/5.15 capture and SHA, distinguished from the host-side
   4.19 FFS reader enumeration.
2. Baseline preservation: exact GPIO173 TLMM before/after real-read offsets
   with no overrides; original PDC/SPMI/core PMIC GPIO; RTC/alarmtimer and
   SID2 ADC attributes; HS/DPDM/SMB5; 14 live IIO mappings to the effective
   SMB5 phandle; PDPHY binding/parent associations and seven complete IRQ
   action/controller/count rows without lookup/request errors.
3. Existing SSPHY clock/reset dynamic metadata gate PASS and secondary SS PHY
   still disabled.
4. New `SSPHY-REGCONTRACT` PASS: exact 13-entry register table, raw table,
   144 init pairs, no sentinel, bounded offsets, byte-exact init target, and
   override absent. A mismatch must skip module load with
   `runtime_regcontract_mismatch` and preserve the rest of baseline capture.
5. Module load return separately from unique OF platform matching and actual
   `msm-usb-ssphy-qmp` binding/probe result. Preserve first probe error or
   deferred reason. Do not force bind/success. No controller load or
   `usb_phy_init` is part of this image.
6. Restore stock #155, verify `boot_completed=1`, collect/post-parse evidence
   and STOP status. Reserve5 reflects stock boot chronology, not a 5.15
   writer.

## Acceptance and non-claims

Acceptance is limited to whether the unmodified driver passes the corrected
5.15 register-count/semantic contract and, if reached, what its normal probe
does with the unchanged resource contract. Physical PHY initialization, link
training, UDC, USB data transfer, PD negotiation, DP behavior, SCM/EUD/DWC3,
IOMMU, redriver and UFS remain untested and out of scope.

The only intentional runtime side effect is the unmodified driver's normal
probe behavior, including its AUX clock rate request. The candidate adds no
manual resource control.

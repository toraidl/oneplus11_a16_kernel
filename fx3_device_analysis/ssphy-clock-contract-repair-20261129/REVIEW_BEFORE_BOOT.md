# Main-thread review required before any device command

Candidate image SHA-256:
`3ff6adc85c7c3d86b0e09b71e4d7f8033f6e2f3cdc35f0805ea1530e7123ec49`

This is an offline static package. No ADB, fastboot, ARTEMIS, device identity,
prepare, snapshot, boot, or module-load command was performed. Only the
wrapper's `--help` path was executed.

## Review-sensitive points

1. The driver is unchanged. Probe still has the normal
   `clk_set_rate(aux_clk, clk_round_rate(aux_clk, ULONG_MAX))` side effect.
   The DT now points aux at GCC 185 (`gcc_usb3_prim_phy_aux_clk`, `0xf054`)
   instead of 194, and SSPHY1 is disabled, but no hardware effect is proven.
2. The fixed clock's 1000 Hz is the local 5.15 placeholder contract, not a
   physical PIPE frequency claim.
3. The USB0 controller clock correction is static only. DWC3/glue/UDC remain
   unloaded and untested.
4. The merged SMB5 phandle changed from old assumption `0x7ab` to measured
   `0x7ac`; all 14 PDPHY IIO references were rewritten and revalidated in the
   final merge. Do not substitute the old value.
5. Runtime gate fail-closes on malformed/truncated/non-NUL/extra or wrong
   provider/clock/reset/status data. If it skips SSPHY, capture continues;
   skip is not a device failure by itself.
6. No EUD, SCM node, DWC3, redriver, generic PHY, extra IOMMU, or UFS content
   was added. USB1 was not repaired or enabled.

## Exact future device commands — NOT EXECUTED

Read-only pre-capture/prepare arm (still a device operation; review first):

```sh
python3 /home/bruce/kernel_build/fx3_device_analysis/ssphy-clock-contract-repair-20261129/builder/reviewed_run.py ssphy-clock-repair
```

Single reviewed temporary boot arm:

```sh
python3 /home/bruce/kernel_build/fx3_device_analysis/ssphy-clock-contract-repair-20261129/builder/reviewed_run.py ssphy-clock-repair --boot
```

Wrapper tag: `usbfix-ssphy-clock-contract-repair-reviewed-20261129`.
The wrapper pins exactly the candidate hash above.

## Static package result

boot-v2 readback PASS; frozen Image/cmdline unchanged; CPIO differs from 907
only in `init`; 32-module payload and `modules.dep` unchanged; strict ABI/CRC
PASS (1,487 imports); peer closure revalidated; DT base+stock-DTBO variable
specifier validation PASS; 23/23 host fixtures PASS; deterministic rebuild
PASS. These are static/host checks only and do not establish bind, hardware
writes, PHY init, UDC, or USB function.

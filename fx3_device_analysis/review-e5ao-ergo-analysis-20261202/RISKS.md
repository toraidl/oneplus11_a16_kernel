# E5ao risks and controls

## Summary

The next test is a temporary boot with a guarded, single A commit. The main
new risk is that bind-time quiesce runs before userspace can set the debugfs
guard. The main hardware protection is the order: stop and verify CTL first,
drop the DSI link and require the PLL enable bit to clear, then run the normal
board-defined cold panel/PHY sequence. Any failure aborts before A.

There is no evidence of persistent panel damage. The owner reports a clean
panel after a normal reboot, and the E5am left band is a partial A update over
a black remainder. Panel recovery or a power-cycle is not the primary fix.

## Risk register

| Risk | Assessment | Control / stop condition |
|---|---|---|
| Panel or DSI link damage from cold reset | **Low but nonzero.** The sequence uses the stock ID07 reset GPIO, regulators, PHY timings and rates; it does not raise voltages or rates. The dangerous case would be resetting PHY/panel while the bootloader CTL route or PLL is still active. | Stop CTL/autorefresh and verify readback first. Drop link and require `boot_link_dropped rc=0 pll_on=0`. Abort on any mismatch. One boot only; stock reset/power values only. |
| Persistent band or panel state | **Low.** Prior bands disappeared with the boot path; the owner's normal-reboot baseline is clean. | Record full-panel video and a stock-reboot baseline. If the band persists after returning to stock #155, stop all tests and treat it as a new fault, not as a reason to repeat the image. |
| Bind-time hang before the debugfs guard | **Medium impact, unknown likelihood.** `sde_kms_fx3_cold_takeover()` runs during `msm_drm` bind, before the helper can set `enable=0/panic=0`. A host timeout cannot interrupt wedged MMIO. | Keep the 34 s host deadline and physical operator. The CTL reset has hardware timeouts and the drain is bounded to roughly two 60 Hz periods. No debug-bus dump is added. Use `boot_ctl`, `boot_ctl_stopped`, `boot_link_dropped`, and `cold_takeover_ready` to localize a stall. Force-reset if needed. |
| PLL reset while another owner still holds it | **Medium.** E5am proves the PLL enable bit can remain set when PHY is later configured. | The dispcc hold flags are included for this experiment, and the powered PLL bit is checked after link drop. `pll_on=1` aborts before KMS/A. Do not bypass the check. |
| Underflow/reset storm | **Medium.** Each underflow handler performs clock votes and a controller soft reset; repeated faults can obscure the first cause. | The guard remains enabled, and the host stops on the first `fifo_first` underflow or `handle DSI FIFO underflow`. Preserve the first raw `errors`/`fifo` values. No B frame and no retry. |
| False optical or log positive | **Medium.** A successful SETCRTC/GETCRTC does not prove transport, and a band can be misread as panel damage. | Require `cold_takeover_ready`, `panel_reset`, `pps_first rc=0`, `cold_dsi_enable rc=0`, no underflow, and full-panel video. Filter adbd command-echo lines before fault matching; retain raw logs. |
| msm_drm ABI/module load failure | **Medium until built.** The patch is dry-run applicable but uncompiled. New code adds an `of_node_name_eq` import and changes module parameters. | Build against the pinned r47 `Module.symvers`/peer symbols. Require `verify-boot`, the four-member delta gate, `offline-gate RESULT PASS`, `modinfo` with `fx3_cold_takeover`, and inspection of undefined symbols. Stop on any unexpected import or CRC mismatch. |
| Stale patch provenance | **Confirmed documentation issue.** Sol's manifest lists `6b7d3dcf...` for the msm_drm patch, but the current file is `9487b5ec...`. | Use only the staged E5ao copy and [patches/SHA256SUMS](/home/bruce/kernel_build/fx3_device_analysis/review-e5ao-ergo-analysis-20261202/patches/SHA256SUMS). Do not mix files from the two directories. |
| dispcc rebuild differs from E5an | **Low if the pinned source/toolchain is used, but important.** E5an already established the four-flag module's ABI and negative result. | Require the rebuilt module to match E5an's `3c66d376...`; otherwise stop and rerun the E5an ABI comparison rather than assuming the difference is harmless. |
| DTB/topology mismatch | **Low with no DTB change.** A different panel mode or topology would invalidate the CTL/DSC assumptions. | Keep the E5s DTB. The takeover checks the exact ID07 panel node, one CTL, two LMs/two DSCs, CTL1/INTF1 command route, no writeback, and v4.0 PHY. Any mismatch aborts. |
| Loss of first-run evidence | **Medium operational impact.** Overwriting a capture would hide the discriminating first failure. | Use a fresh UTC capture directory, preserve raw reserve5/pstore and hashes before parsing, and never overwrite a capture. |
| Recovery failure after temporary boot | **Low.** `fastboot boot` does not write the boot partition, and prior runs returned to stock #155 after force-reset. | One bounded reboot request if a fresh 5.15 shell responds; otherwise force-reset. Confirm #155, changed boot ID, unchanged slot, boot completion and clean panel within 120 s. |
| Persistent flash of the test image | **Higher and unnecessary for the next question.** It writes `/dev/block/sde11` (96 MiB), can leave the device unbootable until restored, and conflates normal-boot handoff with the software fix. | Not part of E5ao. It needs separate explicit approval, a verified stock backup, and an immediately available restore path. The helper already removes the fastboot UI, so it adds little discriminating value now. |

## Recovery facts

- Temporary `fastboot boot` leaves the boot partition untouched. The normal
  recovery path is force-reset back to the existing stock #155 system.
- The stock boot backup is
  [stock-boot-sde11.img](/home/bruce/kernel_build/fx3_device_analysis/stock-boot-sde11.img)
  with SHA-256
  `edc59e6afe62bfc2f98576b59d996b6a57226ae5afb3ca9804ac72911fdecb67`.
  It is a recovery asset, not an input to the temporary-boot image.
- If a persistent flash is ever approved later, the restore operation is
  `fastboot flash boot stock-boot-sde11.img`, followed by verification of the
  stock build/boot ID and slot. That operation is explicitly outside this
  test and must not be run implicitly.
- No bootloader relock, userdata wipe, slot change, or vbmeta/verity change is
  needed or authorized by this plan.

## Why the flash experiment is not worth doing first

The helper already removes the fastboot UI, which is the visible difference
the owner identified. E5am/E5an then fail in the kernel's cold-init/handoff
logic. A persistent normal boot would change both the boot medium and the
bootloader handoff, making a positive result hard to attribute and a negative
result hard to interpret. It also adds a persistent-write failure mode. The
Sol cold takeover is the smaller, reversible, and more informative experiment.

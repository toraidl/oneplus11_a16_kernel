# Reserve5 analysis of the modem power-on freeze (2026-12-07 ~17:35)

Source: `opporeserve5-post-freeze.raw` (64 MiB, SHA-256
`1c7bcc823d089f36ac5fbd68d66a007503f27425e1b698717c64eea2c557876b`), dumped from
`/dev/block/sdf17` (`opporeserve5`) after the user hard-rebooted. The dump is
gitignored (`*.raw`); its hash and this analysis are the tracked evidence.

## What the log shows

- The kernel log ends at **1415.284 s** with
  `init: starting service 'vendor.per_mgr'...`.
- Next record is at **2445.776 s** (`arm-smmu ... SMMU-PROBE-BREADCRUMB`), then a
  suspend/resume burst (`Resume caused by IRQ 448, hs_uart_wakeup`, WLAN wakeups)
  and finally the normal shutdown sequence from 2555 s (init SIGTERM/unmount) that
  the user triggered.
- **No** `ESOC_PWR_ON`, `qpnp_pon_modem_pwr_off`, `PON_POWER_OFF_WARM_RESET`,
  `sbl1`, SAHARA, or `qcom_esoc`/`mdm4x` message exists anywhere in the dump.
- No `BUG:`, `Oops`, `Unable to handle`, `hung_task`, RCU stall or watchdog
  message exists. Two unrelated `WARNING`s are present at 1043.0 s and 1217.4 s:
  both are `goodix_optical_fp` unbalanced `irq_set_irq_wake` / double `free_irq`
  (fingerprint HAL churn), not modem-related.

## What that means

The adb capture of the failed attempt (`p7-esoc-poweron.raw.txt`) stops right
after `rmmod_mhi_pci=0`; the next command was `rmmod mhi_dev_uci`, then
`echo start > /sys/class/remoteproc/remoteproc3/state`. Since no ESOC/pon/sbl1
message was ever logged, **the ESOC power-on path was never entered** — the
system stopped while unloading `mhi_dev_uci` (or immediately after it), with the
MHI controller still up in SBL (`mhi1_SAHARA` present, `pipe_2` open by
`mdm_helper`).

So this freeze is in the *teardown* of the UCI shim while `mhi1` is live, not in
the r4 staged bring-up, not in the warm reset, and not in BAR0 MMIO. It left no
kernel trace (hard hang), which matches an AXI/NoC-class stall or a deadlock in
module exit rather than a page fault or oops.

## Consequence for the next attempt

Do not unload `mhi_dev_uci`/`mhi_pci_generic` while a live `mhi1` controller
exists. The stock order is: warm reset first (ESOC power-on with **no** MHI PCI
driver bound), let PBL assert WAKE#, let RC2 enumerate, and only then load the
MHI driver. That also matches the report's own note (v1/v2 loaded the driver
after `msm_pcie_enumerate()` returned).

## Artifacts

- `p7-esoc-poweron.raw.txt` — the shell transcript that stops at the rmmod.
- `p6-esoc-vote.raw.txt` — the earlier `vendor.per_mgr` restart, which completed
  and did not open any esoc fd.
- `reserve5/opporeserve5-post-freeze.raw` — full 64 MiB dump (not tracked).
- `reserve5/analysis/` — `reserve5_analyze.py` refused the stock-slot geometry
  (the dump does not carry the 8-slot `Linux version` headers this phone's
  current logger writes), so the timeline above was extracted by scanning the
  embedded `<level>[ts][Tpid]` records directly.

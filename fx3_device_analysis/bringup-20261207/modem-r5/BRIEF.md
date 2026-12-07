# Modem bring-up r5 — diagnose the teardown hang and finish the ESOC power-on path

## Role

You are a senior Qualcomm Linux modem/bus bring-up engineer. The kernel side of
the SDX55M modem stack has been validated up to the SAHARA handshake; the next
step (ESOC power-on → PBL → WAKE# → enumeration → AMSS) has not been reached,
and one attempt ended in a hard hang that left no kernel trace. Diagnose it from
source and evidence, then design and run the smallest safe sequence that
finishes the bring-up.

You have full local access: this workstation, the repo, and the phone
(`adb` serial `7f95dee9` over USB, or `192.168.2.169:5555` over Wi-Fi).
`su` works on the device. The previous run's modules are already at
`/data/local/tmp/mdm/` on the device; after a reboot you must push them again
from `fx3_device_analysis/bringup-20261207/modem-fix/out/`.

## System

- OPPO Find X3 `PEDM00` (kona / SM8250), Android 17 / ColorOS 17, kernel
  `5.15.197-o-g5f6c469e916c-dirty #18`, SELinux Enforcing, KernelSU root.
- External Qualcomm **SDX55M** modem on **PCIe RC2 `1c10000.qcom,pcie`**,
  MHI over PCIe, ESOC, QRTR/Sysmon. `ro.baseband=mdm`.
- Boot ramdisk carries `mhi.ko`, `qrtr_mhi.ko`, `qcom_sysmon.ko`,
  `qmi_helpers`, `qcom_ipc_logging`, `qpnp_power_on.ko`. The four modem modules
  under test are out-of-tree and are loaded at runtime (Option B), not shipped
  yet.

## What is already proven (do not redo)

From `../modem-live-r4/REPORT.md` and the captures in that directory:

- `qcom_esoc.ko` + `fx3_esoc_subsys_shim.ko` load clean; `esoc0` = `SDX55M` /
  `0306_02.01.00`; `/dev/esoc-0` and `/dev/subsys_esoc0` appear with correct
  SELinux labels; `subsys0`/`remoteproc3` stay `offline`.
- Manual `echo 1 > /sys/bus/platform/devices/1c10000.qcom,pcie/debug/enumerate`
  brings up `0002:01:00.0 [17cb:0306]` at 8 GT/s x2, BAR0 `0x64300000+0x1000`.
- `mhi_pci_generic.ko` build `fx3-sdx55m-r4`, staged gate:
  - `max_stage=1`: PCI/MSI + config/bridge audit, zero BAR0 MMIO (`cmd=0x0406`,
    `sta=0x0010`, `br_cmd=0x0007`, window `0x64300000..0x644fffff`).
  - `max_stage=2`: `mhi1 soc=0:2056 rev=1.64`.
  - `max_stage=3`: `bhi_off=0x100`.
  - `max_stage=4`: `mhi_async_power_up` runs, `mhi1_BL` + `mhi1_SAHARA` appear,
    `/dev/mhi_0306_02.01.00_pipe_2` is created, no freeze.
- `vendor.mdm_helper` discovers the modem via `/dev/esoc-0` and sits in monitor.
- `vendor.per_mgr` restarts but never opens any esoc/subsys fd (it aborts
  initialising `qti_rmnet_peripheral` because a USB peripheral device file is
  missing, 10 attempts), so nothing votes the modem on.

## The failure to explain (`../modem-live-r4/p7-esoc-poweron.raw.txt`)

The attempt ran, in one shell:

```
rmmod mhi_pci_generic      -> rc=0
rmmod mhi_dev_uci          -> no output (shell and device died here)
echo start > /sys/class/remoteproc/remoteproc3/state   -> never executed
```

The phone hard-froze (screen dead, Wi-Fi adb offline). The user long-pressed
power to recover. Reserve5 analysis (`../modem-live-r4/RESERVE5_ANALYSIS.md`):

- kernel log stops at `1415.284 init: starting service 'vendor.per_mgr'...`,
  next record 2445.776 (suspend/resume burst), then a clean shutdown at 2555 s;
- **no** `ESOC_PWR_ON`, `qpnp_pon`, `PON_POWER_OFF_WARM_RESET`, `sbl1`, SAHARA
  or `qcom_esoc`/`mdm4x` message exists anywhere;
- no oops/BUG/hung-task/watchdog trace (only two unrelated `goodix_optical_fp`
  IRQ warnings at 1043 s and 1217 s).

So the hang is in the *unload* path (`mhi_dev_uci` while a live `mhi1` exists, or
the `mhi_pci_generic` unload that preceded it), **not** in ESOC power-on, BAR0
MMIO, or the staged bring-up.

## Your tasks

1. **Root-cause the hang from source, with evidence.** The MHI UCI shim source
   and build tooling are in `../modem-fix/src/` and `../modem-fix/tools/`; the
   upstream MHI core is `oneplus11_a16/kernel_platform/msm-kernel/drivers/bus/mhi/`.
   Explain concretely why removing `mhi_dev_uci` while `mhi1` is in `MHI_EE_SBL`
   with `mhi1_BL`/`mhi1_SAHARA` channel devices and an open `pipe_2` can hang the
   SoC (e.g. module_exit ordering vs. `mhi_unregister_controller`, misc device
   removal with open fds, `mhi_destroy_device` on a powered controller, AXI
   access to a controller that was already torn down by the preceding
   `mhi_pci_generic` unload). Cite file/line. If you cannot prove it, list the
   exact instrumentation that would.
2. **Design the next bring-up run so it never unloads anything live**, and run
   it step by step. The expected stock order is: load ESOC + shim, restart
   `vendor.mdm_helper`, trigger ESOC power-on with **no MHI PCI driver bound**
   (fresh boot, `mhi_pci_generic` never loaded), observe the PMX55 warm reset,
   WAKE# (TLMM GPIO 87 / `msm_pcie_wake` IRQ 455), RC2 enumeration, and only then
   load `mhi_pci_generic.ko max_stage=4` so its probe runs after enumeration
   returns. Then watch for the SAHARA image transfer by `mdm_helper` and the
   EE transition to AMSS.
3. If the warm-reset path itself cannot be reached from user space, prove where
   it stops (`/sys/class/remoteproc/remoteproc3/state`, `/dev/subsys_esoc0`,
   `/dev/esoc-0`, `qpnp_pon_modem_pwr_off`, `mdm_probe`/`mdm_rproc_start`, the
   ESOC request engine) and say exactly which client/service must vote, with the
   command to make it happen.
4. Deliver a report with: the freeze root cause, every step you ran with its
   output, the state after each step, and a clear go/no-go for the next run.

## Hard rules (non-negotiable)

- **One reviewed run per attempt.** Before any step that can reset or power the
  modem, state what you expect and what would make you stop.
- **Preserve first-run evidence.** New directory:
  `fx3_device_analysis/bringup-20261207/modem-r5/`. Do not overwrite anything in
  `modem-live-r4/`, `modem-fix/`, or `bringup-20261207/boot3*/`.
- **Stop at the first anomaly.** If adb stops answering, if the kernel log stops,
  or if you see anything unexpected (oops, SMMU fault, PCIe error, timeout), stop
  immediately, save what you have, and report. Do not retry blindly; the user
  must physically reboot a hung phone, so a second hang wastes the whole run.
- Do not flash anything, do not change boot images/DTB/DTBO, do not `insmod` an
  untested module into the vendor partition, do not `git add/commit/push`.
- Do not exceed 4 module loads/changes per attempt, and never `rmmod` a module
  whose devices or fds are still live.
- Read-only device inspection is always fine (`dmesg`, `/proc`, `/sys`,
  `logcat`, `/dev/block/sdf17` reserve5 reads).

## Deliverables

`fx3_device_analysis/bringup-20261207/modem-r5/REPORT.md` plus raw captures
(`*.txt`, `*.log`), `SHA256SUMS`, and any patch you produce (`patches/*.patch`)
with a `verify` section showing the module still has exact vermagic
`5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`,
zero unresolved symbols and zero CRC mismatches against
`../bringup-20261207/all-exports.symvers`.

Report back: root cause (with line numbers), what you ran, what the device shows
now, and the single next action if the bring-up is still incomplete.

# Modem `fx3-sdx55m-r4` — first live verification (partial, stages 1–4 PASS)

**Date:** 2026-12-07 17:17–17:22
**Device:** Find X3 `PEDM00` / `7f95dee9`, boot-36 (kernel `5.15.197-o-g5f6c469e916c-dirty`, same kernel as boot-21..36)
**Method:** Option B from `../modem-fix/MODEM_FIX_REPORT.md` §5 (push to `/data/local/tmp/mdm`, `insmod` from root), staged `max_stage=1..4`.

## Modules under test (hashes verified on device and host)

| module | sha256 | note |
|---|---|---|
| `qcom_esoc.ko` | `82a5bc1e…` | deps `qcom_ipc_logging,qcom_sysmon,qpnp_power_on` |
| `fx3_esoc_subsys_shim.ko` | `c7be789f…` | |
| `mhi_pci_generic.ko` | `81a03c35…` | `modinfo version = fx3-sdx55m-r4` |
| `mhi_dev_uci.ko` | `e1f9b3bf…` | |

## P0 — pre-checks (`p0-prechecks.txt`)

- vermagic exact; `ro.baseband=mdm`; no modem module previously loaded.
- upstream `mhi`, `qrtr_mhi`, `qcom_sysmon`, `qmi_helpers`, `qcom_ipc_logging`, `qpnp_power_on`, `pci_msm_drv` present.
- firmware path includes `/vendor/firmware_mnt/image`; `sdx55m/sbl1.mbn` present (547,904 B).
  **`sdx55m/edl.mbn` is missing** on this vendor image (report expected it; not needed for the BHI/SBL path, note for EDL work).
- mdm partitions resolve; DT `qcom,mdm0` = `qcom,ext-sdx55m`, link info `0306_02.01.00`; RC2 not enumerated; WiFi baseline up.

## P1 — ESOC (`p1-esoc.txt`)

- `qcom_esoc.ko` rc=0, `fx3_esoc_subsys_shim.ko` rc=0.
- `/sys/bus/esoc/devices/esoc0` present, `esoc_name=SDX55M`, `esoc_link_info=0306_02.01.00`.
- `/dev/esoc-0` (vendor_esoc_device) and `/dev/subsys_esoc0` (vendor_ssr_device) created with the expected labels; `subsys0=esoc0`; `remoteproc3=esoc0` state `offline`; no AVC.

## P2 — MHI staged gate (`p2-*.txt`, `p4-stage4.raw.txt`)

Triggered with `echo 1 > /sys/bus/platform/devices/1c10000.qcom,pcie/debug/enumerate`
after `setprop ctl.restart vendor.mdm_helper`.

| stage | result |
|---|---|
| 1 | PCI claim + MSI only, **zero BAR0 MMIO**: `audit ep=17cb:0306 cmd=0x0406 sta=0x0010 bar0=0x64300000+0x1000 br_cmd=0x0007 win=0x64300000..0x644fffff`, `stopping after stage 1` |
| 2 | `stage 2 ok: mhi1 soc=0:2056 rev=1.64` (SOC_HW_VERSION BAR0 read works) |
| 3 | `stage 3 ok: bhi_off=0x100` (`mhi_prepare_for_power_up`) |
| 4 | `mhi_async_power_up` ran; `mhi1_BL`, `mhi1_SAHARA` and `/dev/mhi_0306_02.01.00_pipe_2` appeared; **no freeze**, device alive at t+10 s and afterwards |

PCIe link: `0002:01:00.0 [17cb:0306]`, 15.752 Gb/s (8.0 GT/s x2, link limited by the RC).
No oops/panic/BUG in dmesg during any stage; `cmd=0x0406` = MEM|MASTER, bridge window covers BAR0.

## User space observed

- `vendor.mdm_helper` finds the modem via `/dev/esoc-0` (`Name:SDX55M`, `Port:/dev/esoc-0`, `Link:PCIe`), goes `POWERUP` → `monitor`.
- `pm-service` is running (pid 17561) but holds **no** `/dev/subsys_esoc0`/esoc fd, so nothing votes the modem on.
- `subsys0` / `remoteproc3` stay `OFFLINE`; no SAHARA image transfer is requested, so the modem stays in SBL waiting on `pipe_2`.
- `gsm.*` empty, no qrtr modem node — expected at this point.

## Where the chain stops

The kernel side of the fix is verified end-to-end up to the SAHARA handshake. The
remaining step is the **ESOC power-on vote**: with `subsys0` OFFLINE, `qcom_esoc`
never runs `ESOC_PWR_ON` → `qpnp_pon_modem_pwr_off(PON_POWER_OFF_WARM_RESET)`,
so the PBL never starts, WAKE# is never asserted, and `mdm_helper` is never asked
to transfer the image over `/dev/mhi_0306_02.01.00_pipe_2`.

This is a user-space/sequence gap (pm-service not voting), not a module defect:
every kernel stage the r4 build gates or defers behaved as designed.

## Suggested next run (one reviewed attempt)

1. Trigger the ESOC vote (start/restart `vendor.per_mgr` or the client that opens
   `/dev/subsys_esoc0`) and confirm `subsys0` → `ONLINE`, warm reset executed,
   WAKE# IRQ observed, PCIe re-enumerated.
2. Expect `mhi_async_power_up` → BHI `sbl1.mbn` → SAHARA transfer by `mdm_helper`
   → EE `AMSS`; then check `getprop gsm.sim.state`, qrtr node for the modem,
   `dms`/`nas` QMI over `qrtr`.
3. If the vote path is unavailable, the alternative is to drive `ESOC_PWR_ON`
   through `/dev/subsys_esoc0` directly, which needs the stock `ssr`/`esoc` client
   semantics and is riskier than restarting the service that already owns it.

## Evidence files

`p0-prechecks.txt`, `p1-esoc.txt`, `p2-stage1.txt`, `p2b-stage1-enumerate.txt`,
`p2-stage2.txt`, `p2-stage3.raw.txt`, `p4-stage4.raw.txt`, `p4-stage4-fx3.txt`,
`p5-sahara.txt`, `SHA256SUMS`.

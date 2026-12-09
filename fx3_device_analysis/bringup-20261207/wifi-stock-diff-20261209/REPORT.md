# Stock SM8250 (4.19) vs current 5.15.197 port — WLAN/CNSS diff for Find X3 (PEDM00, QCA6390)

Date: 2026-12-09. Source-only analysis, no device access. Coordinator brief: three
live failures — (1) HAL `Failed to access driver state control param / Failed to load
WiFi driver`, no `wlan0`, empty `vendor.wlan.firmware.version`, `con_mode` sysfs
present (=0) but manual write rc=1 silent; (2) s2idle WoW hang / `-110` bus-suspend
aborts / post-resume `ll_stats` timeouts; (3) reboot stall in `kernel_restart` /
`device_shutdown` after init umount timeout.

Device evidence read (not re-collected): `OVERNIGHT_FREEZE_20261209_REPORT.md`,
`kernel-fix-20261209/DATA_UMOUNT_HANG_ANALYSIS.md`, `.../umount-diag-20261209/FOLLOWUP.md`,
`live-audit-20261209/REPORT.md` + `11_stats.txt`. Extracts: `01-*.txt`, `02-*.txt`,
`03_bus_suspend_diff.txt`, `04_cnss_register_diff.txt` in this directory.

## Trees compared

| | Stock | Current port (actually built) |
|---|---|---|
| Kernel | 4.19.325 (`/home/bruce/android_kernel_oneplus_sm8250/Makefile:3-5`) | 5.15.197 (`oneplus11_a16/kernel_platform/msm-kernel/Makefile:3-5`) |
| QCACLD | `drivers/staging/qcacld-3.0` | `oneplus11_a16/vendor/qcom/opensource/wlan/qcacld-3.0` (in-tree copy `.qca6390_cnss2/` is the same source under the multi-ko layout) |
| host-cmn / DP | `drivers/staging/qca-wifi-host-cmn` | `vendor/qcom/opensource/wlan/qca-wifi-host-cmn` |
| CNSS2 | `drivers/net/wireless/cnss2` | `vendor/qcom/opensource/wlan/platform/cnss2` |
| Built artefacts | — | `cnss2.ko`, `qca_cld3_wlan.ko`, `cnss_nl.ko`, `cnss_prealloc.ko`, `cnss_utils.ko`, `cnss_plat_ipc_qmi_svc.ko`, `wlan_firmware_service.ko` in `coloros_port/.../vendor/lib/modules/5.15/`; `modules.load` order `... cnss_nl.ko, cnss2.ko, qca_cld3_wlan.ko, btpower.ko` |

Below `STOCK_*` / `CUR_*` abbreviate the paths in this table.

---

## Q1. HAL driver-load failure / `con_mode`

### Proven differences (both trees, file:line)

**1a. `con_mode` module param itself is unchanged.** Stock:
`STOCK_QCACLD/core/hdd/src/wlan_hdd_main.c:18237-38`
`module_param_cb(con_mode, &con_mode_ops, &con_mode, S_IRUSR|S_IWUSR|S_IRGRP|S_IROTH)`.
Current: identical registration at `CUR_QCACLD/core/hdd/src/wlan_hdd_main.c:20398-99`,
same `con_mode_ops` (`.set=con_mode_handler, .get=param_get_int`, CUR `:20292-95`;
STOCK `:18215-18`). The current tree also has a second definition site,
`CUR_QCACLD/core/hdd/src/wlan_hdd_main.c:20401` + `CUR_QCACLD/core/hdd/src/wlan_hdd_main_module.c:45-46`,
but the Kbuild split (`CUR_QCACLD/Kbuild:4891-4898`) compiles `wlan_hdd_main_module.o`
only as the thin module in the `CONFIG_WLAN_RESIDENT_DRIVER=y` build; the shipped
16 MiB non-resident `qca_cld3_wlan.ko` (`depends: cnss2,cfg80211`, `02-shipped-ko-evidence.txt`)
uses the `wlan_hdd_main.c` copy. The duplicate is **not** double-registered in the
shipped artefact — do not chase it first. `con_mode` sysfs appearing with value `0` is
therefore expected: `0 == QDF_GLOBAL_MISSION_MODE` in both trees
(STOCK_CMN `qdf/inc/qdf_types.h:624-635`; CUR_CMN `qdf/inc/qdf_types.h:727-738`).

**1b. The HAL "driver state control param" is `/dev/wlan`, not `con_mode` — and its
creation semantics changed completely.**

- Stock: `hdd_module_init()` *only* creates the state-ctrl device and returns
  (`STOCK.../wlan_hdd_main.c:16774-83`); the real driver load is deferred until HAL
  writes `ON` to `/dev/wlan` (`:15616-21`, inside `wlan_hdd_state_ctrl_param_write`).
  Device name is `WLAN_MODULE_NAME = module_name(THIS_MODULE)` → `wlan`
  (STOCK `:191-195`, MODNAME default `wlan` in STOCK Kbuild `:15`). Creation is
  unconditional — no build variable can stub it out.
- Current: `hdd_module_init()` (non-resident) calls `hdd_driver_load()` **immediately
  at insmod** (CUR `:18850-56`). The state-ctrl device is created only at the *end* of
  a successful load, and only if `soft_load == false` (CUR `:18518-31`); on soft
  reload it is assumed to still exist. The create function itself is compiled to a
  **no-op stub returning 0** when `WLAN_CTRL_NAME` is not defined at build time
  (CUR `:17495-17506`), and `WLAN_CTRL_NAME` is only injected by
  `ccflags-$(WLAN_CTRL_NAME)` (CUR Kbuild `:4868-70`) from the Android.mk variable
  `WIFI_DRIVER_STATE_CTRL_PARAM` (CUR `Android.mk:152-168`, comment: *"driver expects
  `/dev/<name>` for wifi driver state ctrl parameter, i.e.
  `WIFI_DRIVER_STATE_CTRL_PARAM="/dev/wlan"`"*).
- **Shipped-artefact proof:** the port `qca_cld3_wlan.ko` contains **zero** occurrences
  of `qcwlanstate`, `wlan_hdd_state %s major`, or `Failed to register qcwlanstate`
  (`02-shipped-ko-evidence.txt`, readelf/strings on the file) — i.e. the
  `WLAN_CTRL_NAME` branch (CUR `:17421-51`) was **not compiled in**. The port builds
  WLAN as external vendor modules (no `CONFIG_CNSS2/CONFIG_QCA_CLD_WLAN` in
  `kernel_platform/msm-kernel/arch/arm64/configs/vendor/kona_GKI.config`, unlike stock
  `arch/arm64/configs/vendor/kona-perf_defconfig:378,668`), bypassing Android.mk, so
  the variable was never passed. In this build `/dev/wlan` can **never** be created by
  the driver, on any boot.
- The port works around this in userspace: `init.fx3-5.15.rc:31-32`
  (`coloros_port/.../vendor/etc/init/hw/init.fx3-5.15.rc`) symlinks `/dev/wlan →
  /dev/null` when `vendor.wlan.fx3_compat_ready=1`, and `fx3-wlan-ready.sh:7-9` sets
  that property **only if `/sys/class/net/wlan0` appears within 12 s**. So on good
  boots HAL's open/write succeeds (writes discarded into `/dev/null`, harmless because
  the current driver loads at insmod anyway); on a boot where `wlan0` never appears,
  the symlink is never made and HAL gets exactly `ENOENT` —
  *"Failed to access driver state control param: No such file or directory"*.
  **The HAL error is downstream of the missing `wlan0`, not its cause.**

**1c. Why `wlan0` can be missing this boot while the module is loaded: CNSS2
registration deferral/gating is new and much stricter.**

Both trees use the same skeleton: CNSS2 `cnss_pci_probe` enumerates/power-offs the
QCA6390 (STOCK `pci.c:4975-5078`; CUR `pci.c:7228-7359`, CUR additionally sets
`CNSS_PCI_PROBE_DONE` at `:7356-57` and powers off via `cnss_pci_suspend_pwroff`
`:7354`); FW is powered/uploaded only later, in the CNSS2 event-thread handler
`cnss_pci_register_driver_hdlr → cnss_pci_dev_powerup → cnss_qca6290_powerup →
cnss_power_on_device + cnss_resume_pci_link + cnss_pci_start_mhi` (STOCK
`pci.c:2534-55, 2113-2201`; CUR `pci.c:3702-25, 3137-3247`), which finally calls
HDD `pld_pcie_probe` via `cnss_pci_call_driver_probe` (CUR `pci.c:2759-2836`,
`:2796`; STOCK equivalent in `pci.c` driver-probe path). `con_mode` plays no part in
powering the chip in either tree; `pld_set_mode(con_mode)` at load
(CUR `wlan_hdd_main.c:18501-04`; STOCK `:16486` area equivalent) only tells CNSS2
the mode *name*.

Differences in `cnss_wlan_register_driver()` (full diff: `04_cnss_register_diff.txt`):

| Behaviour | Stock (`STOCK_CNSS/pci.c:2411-2482`) | Current (`CUR_CNSS/pci.c:3544-3649`) |
|---|---|---|
| plat_priv lookup | `cnss_bus_dev_to_plat_priv(NULL)`, `-ENODEV` if null (`:2414-23`) | `cnss_get_plat_priv_by_driver_ops()`, `-EAGAIN` if not ready (`:3557-62`) |
| PCI probe gate | **none** | `-EAGAIN` unless `CNSS_PCI_PROBE_DONE` (`:3583-86`) — *new* |
| Chip-version gate | none | `-ENODEV` on mismatch (`:3613-19`); benign here, `CHIP_VERSION` defaults to ANY (`CUR_QCACLD/core/pld/src/pld_pcie.c:46-51,756-58`) |
| HW-disabled (secure SMEM) | none | defers silently, returns 0, probe postponed (`:3565-81`) — *new* |
| Cold-boot calibration | synchronous `wait_for_completion_timeout(cal_complete)` (`:2442-51`), then register | **defers to delayed work** `wlan_reg_driver_work` after `CNSS_TIMEOUT_CALIBRATION` (= QMI + 2×60 s, `main.c:1336-40`, `main.h:56`), returns 0 immediately (`:3624-40`) — *new* |

The HDD side compensates only partially: current `hdd_register_driver_retry()`
retries `-EAGAIN` 50×100 ms ≈ 5 s (CUR `wlan_hdd_main.c:18404-27`), then
`hdd_driver_load()` fails and insmod returns `-EINVAL` (CUR `:18512-16,18850-56`).
Stock has no retry loop because stock load is deferred until HAL `ON`, by which
time CNSS2 is long probed. **If the module is loaded (as reported) yet no `wlan0`
exists, registration must have returned 0 via a deferral path** (CBC delayed-work or
HW-disabled), leaving `cnss_pci_register_driver_hdlr`/powerup — and therefore
`pld_pcie_probe`/`wlan0`/FW-version — never executed, *or* the load raced past the
5 s retry window on a previous attempt and a later manual insmod succeeded only
partially. CBC is armed by DT property `qcom,wlan-cbc-enabled`
(CUR `main.c:4807-09`) + `fs_ready=1` write (CUR `main.c:4313-16`; port init writes
it at `init.fx3-5.15.rc:21-22` *before* starting the wlan module service).
Note the upstream kona cnss dtsi in the port tree has **no** `qcom,wlan-cbc-enabled`
(`vendor/qcom/proprietary/wlan-devicetree/kona-iot-vc-cnss.dtsi:46-104`), and neither
does stock (`arch/arm64/boot/dts/vendor/20061/kona.dtsi:4768-4829`) — but which dtsi
the live PEDM00 DTB was actually built from is **not** proven from source here.

**1d. Manual `con_mode` write rc=1, silent: expected code behaviour, three stacked
reasons.** `con_mode_handler` → callback → `__hdd_driver_mode_change` checks
`wlan_hdd_validate_context()` **before** the already-in-mode no-op check
(CUR `wlan_hdd_main.c:18210-12` before `:18219-23`; STOCK `:16276-78` before
`:16285-89` — identical ordering). `validate_context` returns `-EAGAIN` with only
`hdd_debug` (not `hdd_err`) logs for recovering / load-unload-in-progress / bad-state
/ FW-down (CUR `:1271-93`; STOCK `:1363-85`), plus current-only `is_wlan_disabled`
(CUR `:1295-98`). So with FW down (no probe), even writing the current value `0`
fails rc=1 with no error-level kernel log. Separately, writing `1` can never work in
either tree: `1` falls between `MISSION(0)` and `WALTEST(3)`
(STOCK_CMN `qdf_types.h:624-635`), `is_con_mode_valid(1)==false` →
`-EINVAL` "Requested driver mode is invalid" (CUR `wlan_hdd_main.c:18086-99,18214-17`;
STOCK `:16149-63,16280-83`), rate-limited `hdd_err_rl` so repeated writes go quiet.
**Do not use `con_mode=1` as a test.**

### Q1 hypotheses, ranked

1. **(Proven chain, explains HAL log) `wlan0` missing → no `/dev/null` symlink →
   HAL `ENOENT` on `/dev/wlan`.** Driver can never create `/dev/wlan` in the shipped
   build (`WLAN_CTRL_NAME` undefined, stub at CUR `:17497-17500`, artefact strings
   absent). Discriminator (device, read-only): `ls -l /dev/wlan /sys/class/net/`;
   `getprop vendor.wlan.fx3_compat_ready`. Expect: no `/dev/wlan`, empty prop.
2. **(Most likely for missing `wlan0`) CNSS2 registration deferred at insmod** —
   CBC delayed-work (CUR `pci.c:3624-40`) if live DTB has `qcom,wlan-cbc-enabled`,
   or HW-disabled deferral (`:3565-81`). Both return 0, module loaded, FW never
   powered, `wlan0` never created, `con_mode` write blocked by FW-down validate.
   Discriminators: `ls /proc/device-tree/soc/qcom,cnss-qca6390@b0000000/` (look for
   `qcom,wlan-cbc-enabled`); dmesg for `deferred for Calibration` /
   `WLAN register driver deferred` / `HW disable`; wait >130 s and re-check `wlan0`
   (CBC work timeout = QMI+120 s).
3. **(Race alternative) `CNSS_PCI_PROBE_DONE`/`plat_priv` `-EAGAIN` past the 5 s
   HDD retry window** (CUR `pci.c:3583-86`, `wlan_hdd_main.c:18404-27`), with the
   currently-loaded module being a later manual/ondemand load that then hit (2).
   Discriminator: dmesg `Retry Platform Driver Registration` / `pci probe not yet
   done` / `plat_priv is not ready`; `cat /sys/module/qca_cld3_wlan/refcnt`, module
   taint/age vs cnss2 probed time.
4. **(Ruled low) chip-version gate** — defaults to ANY (above). **Duplicate
   `module_param_cb` double-registration** — excluded by Kbuild split (above).

---

## Q2. s2idle WoW hang

### Proven differences

**2a. WoW is forced on in the port by two config defaults; neither existed in stock.**

- `gEnableLpassSupport`: stock default **0** even with LPSS (`STOCK_QCACLD/components/mlme/dispatcher/inc/cfg_mlme_generic.h:318-328`); current default **1**
  with LPSS (CUR same file `:515-525`), and the port vendor ini sets
  `gEnableLpassSupport=1` explicitly (`.../firmware/wlan/qca_cld/qca_cld3_wlan/WCNSS_qcom_cfg.ini:154`).
  Both defconfigs set `CONFIG_WLAN_FEATURE_LPSS=y` for qca6390
  (STOCK `configs/qca6390_defconfig:168,179`; CUR `:178,187`).
- Effect: `pmo_core_is_wow_applicable()` returns true on the lpass branch alone,
  even with STA disconnected and no scans (CUR `components/pmo/core/src/wlan_pmo_wow.c:304-07`;
  STOCK `:318-321` — logic identical, only the config feeding it differs).
- `gSuspendMode`: **absent in stock** (grep evidence: no `gSuspendMode` /
  `CFG_PMO_SUSPEND_MODE` anywhere under STOCK_QCACLD). Current: default 2 = WoW
  (CUR `components/pmo/dispatcher/inc/wlan_pmo_common_cfg.h:395-398`, enum
  `wlan_pmo_common_public_struct.h:182-187`), parsed at
  `components/pmo/core/src/wlan_pmo_main.c:271`. Stock `pmo_core_psoc_configure_suspend`
  gates WoW only on `pmo_core_is_wow_applicable()` (STOCK
  `wlan_pmo_suspend_resume.c:493`); current adds `&& suspend_mode == PMO_SUSPEND_WOW`
  (CUR `:492-94`). Hence the prepared workaround (`gSuspendMode=1` +
  `gEnableLpassSupport=0`) is coherent: mode 1 → `pmo_core_update_wow_enable(false)`
  → `pmo_core_psoc_bus_suspend_req` takes legacy `pmo_core_psoc_suspend_target`
  instead of `pmo_core_enable_wow_in_fw` (CUR `:970-979`). It is still **not
  live-validated** (bind mount ineffective per live-audit; ini on device still
  `gEnableLpassSupport=1`, no `gSuspendMode`).

**2b. The suspend sequence itself is near-identical; the differences are at the edges.**
Full diff in `03_bus_suspend_diff.txt`. Common spine both trees: `cdp_bus_suspend`
→ `hif_bus_early_suspend` → `ucfg_pmo_psoc_bus_suspend_req` (WoW enable in FW, waits
`PMO_TARGET_SUSPEND_TIMEOUT` = 4000 ms, CUR `wlan_pmo_common_public_struct.h:189`;
STOCK `:165` — same) → `hif_bus_suspend` → bus-vote removal (CUR `driver_ops.c:1331-1395`;
STOCK `:1137-1186`). `pmo_core_enable_wow_in_fw` is functionally identical
(CUR `wlan_pmo_suspend_resume.c:735-900`; STOCK `:738-874`), including the bounded
4 s ack wait and `qdf_trigger_self_recovery` on timeout. `dp_bus_suspend` TX drain is
the same 500 ms loop (`SUSPEND_DRAIN_WAIT 500`, CUR_CMN `dp/wifi3.0/dp_main.c:298,15389-424`;
STOCK_CMN `:213,11042-076`) — the observed `-110` (`-ETIMEDOUT`) aborts are this loop
expiring, in both trees by design. CNSS2 `cnss_pci_suspend` is likewise near-identical
(STOCK `pci.c:2814-2865`; CUR `:3881-3953`; CUR adds an MHI_INIT shortcut and a
`drv_supported` check), and HDD `bus_suspend_noirq` is logic-identical
(CUR `driver_ops.c:1447-1506`; STOCK `:1234-1299`).

Current-only additions in the suspend/resume path (new failure surface):

1. `ucfg_pmo_core_txrx_suspend/resume` wrapping `hif_disable_grp_irqs()` +
   `cdp_drain_txrx()` for `unified_d3` only (CUR `driver_ops.c:1367-72,1398-1400,1578-83`;
   `wlan_pmo_suspend_resume.c:991-1069`). Resume order is
   `hif_resume → pmo_resume_req → txrx_resume(re-enable grp IRQs) → late_resume →
   cdp_resume` (CUR `:1562-1601`); stock has no txrx step (STOCK `:1362-1394`).
   **Asymmetry:** if `pmo_resume_req` fails, `txrx_resume` is skipped (`goto out`,
   CUR `:1573-76`) and group IRQs disabled in suspend stay disabled — a plausible
   mechanism for "FW alive but completions never processed" → NETDEV WATCHDOG +
   repeated `ll_stats` WMI timeouts after resume (evidence: OVERNIGHT report §1.2).
2. Removal of `hdd_psoc_idle_timer_stop()` at suspend entry (STOCK
   `driver_ops.c:1116-17`; absent CUR `:1300-1318`), and BBM budget policy replacing
   `pld_request_bus_bandwidth` (CUR `:1391-93,1558-60`; STOCK `:1184,1354-60`).
3. `hif_try_prevent_ep_vote_access()` gate after TXRX suspend (CUR `:1381-85`; absent stock).

**2c. The trigger environment differs more than the code.** Overnight evidence:
69 s2idle attempts in 167 s driven by BT `hs_uart_wakeup` (IRQ453) every ~300 ms —
each attempt runs the full WoW enable/abort cycle, twice aborting on the 500 ms TX
drain (`-110`), third attempt logging `starting bus suspend` then silence. After BT
off: one full 95 s sleep succeeded, but `NETDEV WATCHDOG: wlan0 transmit queue 0
timed out` fired *during* suspend and post-resume `ll_stats` timed out ×3 before
kernel death. A silence after `starting bus suspend` with no `Failed to receive WoW
Enable Ack` (4 s bounded, CUR `:848-865`) localises the stall to
`hif_bus_suspend` / new `txrx_suspend` / noirq / actual freeze-with-lost-wakeup —
**not** the PMO ack wait. (Speculation, labelled: repeated WoW abort/resume cycling
under the BT storm may itself wedge FW/WMI credits; stock had no equivalent storm
source in evidence.)

### Q2 hypotheses, ranked

1. **WoW+lpass forced on (proven config diff) meeting the 500 ms drain bound under
   a wakeup storm** → abort cycling → eventual hang in/after bus suspend. Fix path
   already prepared (`gSuspendMode=1`, `gEnableLpassSupport=0`); must be made
   actually effective (ini bind) and validated.
2. **Current-only TXRX grp-IRQ suspend/resume asymmetry** (above) → post-resume FW
   silence (`ll_stats` timeouts, TX watchdog). Discriminator: enable `pmo`/`hdd`
   debug, look for `Failed pmo bus resume` without following `txrx_resume`;
   `/sys/kernel/debug/wlan` / dynamic debug of `hif_disable_grp_irqs`.
3. **Hang inside `hif_bus_suspend`/noirq with s2idle freeze** (bounded waits above
   excluded by absence of their timeout logs). Discriminator: `initcall_debug` /
   suspend trace (`CONFIG_PM_TRACE`), or last-line analysis per attempt.
4. **BT `hs_uart_wakeup` storm is an independent port bug** (already patched in
   `msm_geni_serial`, not yet flashed) that amplifies (1); not a WLAN diff per se.

---

## Q3. Reboot stall (`device_shutdown` / `kernel_restart`)

### Proven negative: WLAN/CNSS has no reboot `.shutdown` in either tree

- CNSS2 platform driver: `.probe/.remove` only (CUR `main.c:5575-85`; STOCK
  `main.c:2955-65`). CNSS2 PCI driver: `.probe/.remove` only (CUR `pci.c:7446-54`;
  STOCK `pci.c:5150-58`). Neither registers `.shutdown`, so `device_shutdown()`
  **skips CNSS2 entirely in both trees**. QCACLD registers no reboot notifier in
  either tree (grep: no `register_reboot_notifier` under HDD/PLD src in either).
- The only reboot hook is CNSS2's notifier: set `CNSS_IN_REBOOT`, delete fw_boot
  timer, complete `power_up_complete`/`cal_complete` — O(1), bounded, essentially
  identical (CUR `main.c:4553-68`; STOCK `main.c:2603-17`). Current additionally
  calls `cnss_bus_update_status(SYS_REBOOT)` (CUR `main.c:4560-61` →
  `pci.c:2902-19` → `pld_pcie_uevent`, which **no-ops** on SYS_REBOOT:
  `pld_pcie.c:293-302`). Bounded.
- PLD/HDD `.shutdown` (`pld_pcie_shutdown` CUR `pld_pcie.c:228-35,734`;
  `wlan_hdd_pld_shutdown → hdd_soc_recovery_shutdown` CUR `driver_ops.c:1943-51`;
  STOCK equivalents `pld_pcie.c:186,580` / `driver_ops.c:1702-10`) is the **SSR**
  callback, invoked only via `cnss_pci_call_driver_remove` on recovery/unregister
  (CUR `pci.c:2838-83`), never from the reboot path in either tree.

### Where unbounded waits *do* exist (remove/unregister/SSR, not reboot)

| Wait | Stock | Current | Bounded? |
|---|---|---|---|
| `cnss_driver_event_post(SYNC_UNKILLABLE)` in register/unregister | `main.c:637ff` | `main.c:1284-85` | **Unbounded** `wait_for_completion` — depends on event-thread handler finishing |
| `cnss_wlan_unregister_driver` waits `power_up_complete`, `recovery_complete` | `pci.c:2498-2531` | `pci.c:3669-3696` | Timeout-bounded, then `CNSS_ASSERT(0)` = `BUG()` in debug, `WARN_ON` in user build (CUR `debug.h:91-111`) |
| `hdd_driver_load` failure path spin `while (qdf_atomic_read(&wlan_hdd_state_fops_ref));` | `wlan_hdd_main.c:16517-19` | `wlan_hdd_main.c:18556-58` | **Unbounded busy spin** if a `/dev/wlan` opener never closes (load-failure path only) |
| `cnss_pci_remove` → `cnss_qca6290_shutdown` → MHI power-off/deinit | `pci.c:5096-5131,2203-2261` | `pci.c:7381-7423,3249-3317` | State-machine driven; `mhi_unregister_controller` calls `destroy_workqueue` (5.15 common `drivers/bus/mhi/host/init.c:1043`) which stalls if workers stuck |
| `cnss_remove` (platform) | STOCK `main.c:2933-53` | CUR `main.c:5548-73` (adds `cnss_aop_interface_deinit`, `cnss_deinitialize_mem_pool`, `cnss_dms_deinit`) | Remove-path only |

### Q3 hypotheses, ranked

1. **(Most consistent with source) Not WLAN at all.** With no `.shutdown` anywhere
   in CNSS2/QCACLD in either tree, a `device_shutdown` stall must be another
   driver's `.shutdown` (esoc/MHI bus devices, UFS, `fx3_reboot_mode` in boot
   ramdisk — the latter two outside this report's trees) or `machine_restart`
   itself. This matches DATA_UMOUNT_HANG_ANALYSIS.md §4 (stall after
   `RebootSystem()`, ~95 s excess consistent with hung-task panic + `panic=20`).
   Discriminator is the D2 plan already proposed there: reboot notifier flush in
   `oplus_kmsg_wb` + `initcall_debug` (runtime) to name the last `.shutdown`.
2. **(WLAN-adjacent, remove-path only)** If the stall actually occurs during a
   *module unload or SSR* mis-labelled as reboot, candidates are the unbounded
   `SYNC_UNKILLABLE` event wait and `destroy_workqueue` in MHI unregister — both
   present in both generations, so **not** a stock→port regression.
3. **(No evidence of regression)** No stock `.shutdown` timeout was "lost" in the
   port: there was never a CNSS2 `.shutdown` to lose (grep evidence above, both
   trees). Do not add a speculative CNSS2 `.shutdown` before D2 names the culprit.

---

## Minimal suggested fixes (sketches only — not applied)

1. **Build `/dev/wlan` in (Q1 root)**: pass the Android.mk variable through the
   external-module build. Sketch in `CUR_QCACLD/Kbuild` near `:4868`:
   ```make
   ifeq ($(WLAN_CTRL_NAME),)
   WLAN_CTRL_NAME ?= wlan
   endif
   ccflags-y += -DWLAN_CTRL_NAME=\"$(WLAN_CTRL_NAME)\"
   ```
   (single-WLAN port; drop the `init.fx3-5.15.rc` `/dev/null` symlink once the real
   node exists.) Verify: `strings qca_cld3_wlan.ko | grep qcwlanstate` non-empty.
2. **CBC deferral fail-open (Q1)**: in CUR_CNSS `cnss_cold_boot_cal_start` failure
   path (`main.c:2456-77`), for QCA6390 also schedule `wlan_reg_driver_work` with
   delay 0 (currently only QCA6174/QCN7605 at `:2466-76`), so a failed calibration
   cannot strand registration for ~120 s. Alternatively drop
   `qcom,wlan-cbc-enabled` from the live DTB if CBC is not wanted on kona.
3. **WoW workaround (Q2)**: keep `gSuspendMode=1` + `gEnableLpassSupport=0`, but
   deliver via the vendor ini actually read at load (fix the KSU bind first, per
   live-audit) — or patch the Kbuild default. Apply the already-archived
   `0002-dp_bus_suspend-recheck-tx-pending.patch` (recheck after timeout before
   aborting) as a cheap boundary fix.
4. **TXRX resume symmetry (Q2)**: in CUR `wlan_hdd_bus_resume`
   (`driver_ops.c:1570-83`), call `ucfg_pmo_core_txrx_resume()` on the
   `pmo_resume_req` failure path too (before `goto out`), so disabled grp IRQs are
   always re-enabled. One-line-class change, needs on-device suspend test.
5. **Reboot (Q3)**: no WLAN patch yet. Run D2 (`oplus_kmsg_wb` reboot-notifier
   flush + `initcall_debug`) to name the hanging `.shutdown` first.

## Risks / unknowns

- Live DTB contents unverified from source: whether `qcom,wlan-cbc-enabled` is
  present (decides Q1 hypothesis 2 vs 3), and which cnss dtsi the PEDM00 DTB used.
- HAL exact param path inferred from AOSP comment in Android.mk + port symlink hack;
  the ROM's `android.hardware.wifi@1.0-service` binary was not available to confirm
  it opens `/dev/wlan` vs the `con_mode` sysfs node. The `/dev/wlan` explanation
  fits both the log string and the symlink workaround's existence.
- Elapsed time between boot and the coordinator's HAL observations is unknown; if
  >130 s with CBC armed, hypothesis Q1-2 weakens and Q1-3 (registration error
  other than deferral, e.g. HW-disabled) rises. Dmesg strings listed per hypothesis
  discriminate cheaply.
- Stock device ini value of `gEnableLpassSupport` unknown (source default 0 proven;
  device ini could override). Port ini `=1` proven.
- Q2 hypothesis 3 (hang in hif/noirq vs lost wakeup in freeze) cannot be separated
  from source alone; needs suspend tracing on device.
- Q3: `fx3_reboot_mode`, esoc0 and UFS `.shutdown` implementations are outside the
  trees compared here; ranking 1 is by elimination within WLAN scope only.

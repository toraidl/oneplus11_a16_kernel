# v2 Hang Static Analysis (Luna MAX, codex)

Research-only: ranked hypotheses + fix plan for the v2 hard hang
(boot_id `1e30c811`, freeze at kernel T+~7-15s). No phone accessed,
no files changed.

## Assessment

Strongest suspect: new **automatic ADSP start through `remoteproc0/state`**.
W0 ends at T+6.6 s, before it can show whether the helper reached that
write; it does not prove the start ran. But v2 starts attempting it after
T+6 s, and its worker performs a synchronous sysfs write into `rproc_boot()`
with no timeout on the write itself. The helper's 8-second observer timeout
only stops waiting; it does not cancel a worker blocked in the kernel. That
timing and mechanism fit the reported T+7–15 s freeze best.

Run evidence mixed on ADB detail: W0 records adbd starting at T+5.84 s, UDC
binding at T+6.00 s, USB reaching `configured` at T+6.37 s, plus an early
shell request aborting on absent `/dev/binder` at T+6.50 s. ADB composition
was active, but the log does not establish when shell became unusable.

## Ranked v2 suspects

| Rank | Suspect and mechanism | Fit; reserve/pstore evidence to look for |
|---|---|---|
| **1** | **Helper-triggered ADSP start + PAS firmware load.** Helper reaches start path after T+6 s if firmware readable and remoteproc offline. Worker writes `start` to remoteproc state -> synchronous remoteproc/PAS start, may request `adsp.mdt`. See `slice-combined-v2/src/fx3-drm-test-v2.c:283` (start/timeout) and `:445` (trigger conditions). New fw search path in `slice-combined-v2/work/e5d9.bootconfig:1`. | Best timing fit: first new op that can block in kernel. W0 has no helper/PAS markers — unconfirmed. Grep: `FX3SEL E5D9V2 ... start_write_enter`, `start_write_rc=`, `rproc_start rc=`, `remoteproc`, `request_firmware`, `adsp.mdt`, `MBA`, PAS errors. Marker ending at `start_write_enter` with no return -> synchronous write; `request_firmware_rc=-2` -> fw lookup. |
| **2** | **Audio APR readiness check / subtree population.** `q6_dlkm` work item checks `q6core_is_adsp_ready()`, populates only if true (`slice-combined-v2/q6-apr-fixes.patch:44`, `work/source/dsp/q6-apr-compat.c:381`). | Populater probe may run pre-ADSP-UP; population should not. W0 `ocm_core_open: Unable to register CORE` at T+6.412 = early readiness check while CORE unavailable, not proof populate ran. If ADSP readies just before freeze, child probes plausible. Grep: `qcom,msm-audio-apr populater probe; waiting for ADSP-UP`, `qcom,msm-audio-apr populate rc=`, `q6core_probe avs_up rc=`, `failed to add child nodes`. Probe without population line = gate never opened. |
| **3** | **`svc_id=3` ownership change + APR service probes.** `q6core_is_adsp_ready()` restored into `q6_dlkm`, early `q6core.ko` removed, services 9-d added (`work/source/dsp/q6-apr-compat.c:217`, `work/dt/e5d9.dts:6793`). | Probe/ownership failures after ADSP/GLINK up; unlikely to freeze APPS pre-ADSP. Early CORE warning worth tracking, may be expected while down. Grep: `q6_apr_probe svc_id=3`, `svc_id=9..13`, APR probe failures, bind/defer loops. Finite probe set weaker than unbounded storm/lockup stack. |

## Lower-ranked deltas and exclusions

- **New APR service nodes:** under `qcom,apr_tal_rpmsg`; probes depend on transport up. No pre-ADSP freeze. May be downstream trigger after start marker.
- **Watchdog:** cannot explain T+7-15 s freeze (deadline 180 s). CAN explain no recovery: arming logged only to `/dev/fx3-e5bq-diag.txt` (tmpfs), not kmsg; child does not `setsid()` (init process-group cleanup may kill it); calls `sync()` before reboot. Launch context not established in saved log. Stuck kernel also kills any userspace watchdog. See `src/fx3-drm-test-v2.c:62`.
- **Bootconfig:** `audit=0` reduces work (`audit_enable()` off -> `audit_init()` early-return, no kauditd; msm-kernel `kernel/audit.c:1692`). `log_buf_len=4M` modest. Neither fits sharp T+7-15 s timing like the start path. Packed values read back OK (COMBINED-V2-REPORT.md:17).
- **Stock vendor modprobe:** W0 `exec 2` exit status 1 at T+5.807 (896-byte 4.19 rejects vs 960 strict-ABI). v1 report records identical behavior while living 200 s+. Known-common, not the v2 hang.
- **Display/GPU:** low probability. Image byte-identical to M2-proven; display nodes validated unchanged; v1 same helper + 200 s + fault-free counters (run1/NEON-DX-RUN1.md:11).
- **`pd-mapper`:** helper starts it only after successful remoteproc start. Poor initiating suspect for freeze during the write.

## v2.1 plan (endorsed direction)

1. **Watchdog durable + independent.** `armed` marker to kmsg as well as tmpfs; detach into own session or separate init service; avoid blocking `sync()` on deadline path. Keep 180 s deadline past T+165 observation.
2. **Remoteproc start default OFF.** Keep display baseline + logging; require explicit trigger (e.g. polled file in `/data/local/tmp`). Clean W0/W1 baseline before the risky write.
3. **T+20: capture, then trigger ONE start attempt.** Record helper tmpfs diagnostics + PAS traces first; retain worker enter/return status. Isolates start timing + return value.
4. **Subtree population behind separate explicit gate.** No `of_platform_populate()` until after rproc state + PAS traces captured. Add service IDs/nodes only after gated population understood.
5. **Stream kmsg from first ADB.** v2 plan already calls for it; current W0 ended pre-window. Copy `/dev/fx3-e5bq-diag.txt` at W0 and W1 (volatile `record()` output, lost across reboot).

## Next-boot capture recipe (condensed; full commands in task result)

- `serial` = PEDM00 serial; unique host outdir; start `cat /dev/kmsg` + `logcat -b all -v monotonic` streams BEFORE the big W0 pull.
- **W0 (~T+7-10 s):** keep first attempt output even if it fails; identity + `dmesg | head -60` + full `dmesg`; helper diag file.
- **W1 (T+20 s):** uptime, rproc name/state/firmware, fw path, pas traces, `qcom_q6v5` trace, disp_state, cards/pcm, rpmsg/aprbus lists, audio platform devices grep, helper file, dmesg snapshot.
- **v2.1 only:** trigger gated start ONCE after W1 saved; preserve host output + kmsg stream.
- **W2 (T+85), W3 (T+165):** uptime, `boot_completed`, cards, disp, ps (system_server/audioserver/soundtrigger/pd-mapper/adsprpcd/bootanim), `lshal -itpc | grep audio/soundtrigger`, helper diag, logcat -d, dmesg.
- W3: single authorized `adb reboot` if shell responsive; `error: closed` -> retain output, wait for 180 s watchdog; USB enumeration alone != responsive Android/adbd. After stock: verify identity, then pstore + reserve dumps.
- Reserve forensics: dd `oplusreserve2/5` to `/data/local/tmp/*.raw`, sha256, pull; host `rg` for `FX3SEL E5D9V2|watchdog|remoteproc|q6v5_pas|adsp.mdt|MBA|PAS|q6core|apr.*svc_id|msm-audio-apr|populate|soft/hard lockup|hung task|panic|Oops|BUG:|Call trace:`; validate image geometry/boot-count slot/release/active boundary first — stale-slot matches do not count; absence of panic markers does not rule out hard lock (tmpfs-only arming record; persistence depends on writer + panic path).

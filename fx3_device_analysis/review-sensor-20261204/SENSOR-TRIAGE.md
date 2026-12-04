# SENSOR-TRIAGE — sscrpcd/adsprpcd FastRPC session storm + `oplus_sensor_fb` SIGABRT

Device: OnePlus Find X3 PEDM00 (SM8250), 5.15.197 bring-up.
Boot under analysis: `slice-combined-v2.5/run2` (sscrpcd storm), comparison boot `slice-combined/run1` (adsprpcd storm variant).
Research-only review; no device interaction, no code changes, no commits.

## Verdicts (summary)

| # | Question | Verdict |
|---|----------|---------|
| 1 | What is the storm, who storms, which domain/service? | One process, `sscrpcd` pid 554 (service `vendor.sensors`), retrying `createstaticpd:sensorspd` on **domain 0 = ADSP/LPASS** at ~34 cycles/s continuously from boot start (+7.65 s) to end of capture (146 s). run1 is the same kernel session-cap exhaustion seen through `adsprpcd` pid 1569 (`createstaticpd:audiopd`). The ADSP service that never appears is the sensor service `tms/servreg` at `msm/adsp/sensor_pd`. |
| 2 | Pure ADSP-down symptom that resolves once audio PD is UP, or independent sensor gap? | **Independent sensor gap — proven with in-log evidence, not inference.** The ADSP boots and answers RPCs throughout; audio PD reaches the full PDR-level UP state at **8.733 s** in this very boot, and the sensorspd creation keeps failing with a DSP-returned `-EPERM` for another 10+ seconds afterwards; the sensor QMI service never appears through at least 79.7 s. The audio-dependency hypothesis is directly falsified by timing. |
| 3 | `oplus_sensor_fb` exit cause; does the boot_completed path depend on it? | Cause proven by tombstone: uncaught `runtime_error: FATAL: could not find sensors QMI service` from `libssc.so` `qmi_wait_for_service()` after a ~60 s wait — a downstream victim of verdict 2. No evidence that anything in the boot_completed path depends on `oplus_sensor_fb` itself; it is a leaf ODM feedback daemon. Boot incompletion in the capture is dominated by other bring-up issues; do not conflate. |

## Erratum (brief correction)

The brief describes the errno as "Operation not permitted". In the captured storm windows the userspace errno is **`Too many users` (EUSERS, kernel err -87)** everywhere: e.g. `slice-combined-v2.5/run2/logcat-all.txt:20684` and `slice-combined/run1/logcat-all.txt:21811`; "Operation not permitted" occurs **zero** times in both logcats. The `-EPERM` element is real but lives one layer down and one phase earlier: it is the value the **DSP itself returns** for the sensorspd creation invoke (`retval=-1`, i.e. -EPERM), visible in the kernel trace before session saturation — see below.

---

## 1. Storm quantification and daemon → PDR-domain → provider mapping

### 1a. run2 (sscrpcd storm) — numbers

| Metric | Value | Evidence |
|---|---|---|
| Storming process | `sscrpcd` pid **554** only (tag count 4267; no other sscrpcd pid storms in logcat) | `slice-combined-v2.5/run2/logcat-all.txt:20656-67957` |
| Init service | `vendor.sensors` started pid 554 at 7.655 s | `evidence-run2-reserve5-parsed/reserve5-log.txt:5690` (a second start request at 12.07 s is refused "already running", line 9626) |
| Retry loop | `sscrpcd daemon will restart after 25ms...` ×251, first 138.669 s / last 145.967 s (logcat ring only retains the tail) | `slice-combined-v2.5/run2/logcat-all.txt:20693` and `:67957` |
| Rate | 251 cycles / 7.298 s = **34.4 cycles/s** (~29 ms/cycle = 25 ms sleep + ~4 ms work) | same |
| Per-cycle target | `adsp_default_listener_start called for [sensorspd]` ×251; `remote_handle_open ... createstaticpd:sensorspd on domain 0` | `slice-combined-v2.5/run2/logcat-all.txt:20658`, `:20682` |
| Userspace failure | `apps_dev_init failed for domain 0, errno Too many users` | `slice-combined-v2.5/run2/logcat-all.txt:20684` |
| Kernel saturation | `fastrpc_get_info: max concurrent sessions limit (3) already reached on lpass err -87`, 106 warnings in 144.074–145.597 s ≈ **70/s** (2 dev_opens per cycle) | `slice-combined-v2.5/run2/dmesg-full.txt:9` and `:713` |
| Same saturation mid-boot | identical warnings by T554 throughout 48.04–48.39 s snapshot | `slice-combined-v2.5/run2/s3.txt:1-25` |
| Saturation onset | first warning at **18.7277 s**; 48 warnings within 18.728–19.447 s ≈ 67/s | `evidence-run2-reserve5-parsed/reserve5-log.txt:14495`, `:14807` |

"on **lpass**" in the kernel warning plus `cid=0` in every `session_alloc` proves domain 0 = ADSP/LPASS (CDSP traffic uses cid=3, e.g. vppservice/cdsprpcd at `evidence-run2-reserve5-parsed/reserve5-log.txt:10173`, `:14409`).

### 1b. run1 (adsprpcd storm variant) — numbers

| Metric | Value | Evidence |
|---|---|---|
| Storming process | `adsprpcd` pid **1569** only; zero sscrpcd lines in that boot's logcat | `slice-combined/run1/logcat-all.txt:21791-49428` |
| Retry loop | `adsp daemon will restart after 25ms` ×102, first 124.521 s / last 127.383 s = **35.6 cycles/s** | `slice-combined/run1/logcat-all.txt:21843`, `:49428` |
| Target | `createstaticpd:audiopd on domain 0` | `slice-combined/run1/logcat-all.txt:21799` |
| Failure | same `apps_dev_init failed for domain 0, errno Too many users` | `slice-combined/run1/logcat-all.txt:21811` |

Same kernel mechanism (3-session cap on lpass) — the two boots differ only in which daemon is observed storming in the late logcat window. In run2 the audio daemon instead **succeeds once** (below) and one instance crashes: `adsprpcd` pid 1452 SIGSEGV at 18.851 s (`slice-combined-v2.5/run2/logcat-all.txt:263`, tombstone `:278`).

### 1c. Daemon → PDR-domain → expected provider

| Daemon | Opens | PD it creates | Kernel PDR lookup | Expected provider service |
|---|---|---|---|---|
| `sscrpcd` (vendor.sensors) | domain 0 (ADSP) | `sensorspd` | `tms/servreg` @ `msm/adsp/sensor_pd` (DTSI `qcom,fastrpc-adsp-sensors-pdr`) | sensor service registry on ADSP — **never registers** |
| `adsprpcd` | domain 0 (ADSP) | `audiopd` | `avs/audio` @ `msm/adsp/audio_pd` (DTSI `qcom,fastrpc-adsp-audio-pdr`) | audio service — **registers** (instance 74) at 8.649–8.733 s |

Setup lines: `evidence-run2-reserve5-parsed/reserve5-log.txt:3209-3210`; both DT properties exist in the frozen stock DT `fx3_device_analysis/adc5-channel-audit-20261129/frozen-dtb-7a91c9a.effective.dts:7065-7066`, i.e. sensors-on-ADSP is the correct stock architecture for this device (not a bring-up invention).

---

## 2. Independent sensor gap — verdict with discriminating lines

### Hypothesis A: "pure ADSP-down symptom" — FALSIFIED

The ADSP boots and stays alive:

- `remoteproc remoteproc0: Booting fw image adsp.mdt, size 8220` at 8.495 s — `evidence-run2-reserve5-parsed/reserve5-log.txt:5927`
- `remoteproc remoteproc0: remote processor 17300000.qcom,lpass is now up` at 8.648 s — `:6279`; `rproc_start rc=0 state=running` — `:6288`
- The DSP answers RPCs in microseconds throughout the storm window: `glink_irq edge=lpass` + `pg_rx ... retval=...` pairs, e.g. `:14471-14474`
- The DSP successfully executes a complex static-PD creation **in the same window on the same cid=0**: `static_init_done comm=adsprpcd proc=audiopd ... invoke_rc=0 rc=0` at 18.7285 s — `:14504`

An ADSP that is down cannot create audiopd. ADSP-down is therefore not the sensor failure mechanism.

### Hypothesis B: "resolves once audio PD is UP" — FALSIFIED by in-log timing

The full PDR-level audio-UP marker set defined in `slice-combined-v2.3/run1/NEON-RC-PRESCRIPTION.md` lines 25/32 (`audio_pd_up`, `apr_allow remote-up`, `pdr_state UP ispdup=1`) **fires at 8.733 s in this boot**:

- `audio_pd_up path=msm/adsp/audio_pd ... origin=listener-result` — `evidence-run2-reserve5-parsed/reserve5-log.txt:6585`
- `apr_allow reason=remote-up hold=0 gen=0` — `:6586`
- `pdr_state cid=0 path=msm/adsp/audio_pd lookup=audio_pdr_adsprpc state=UP ispdup=1` — `:6589`
- service registration: `qrtr_ns new_server service=66 instance=18945 node=5` (node 5 = ADSP) — `:6323`; locate succeeds `pdr_locate service=avs/audio path=msm/adsp/audio_pd instance=74 rc=0` — `:6559`

Yet **every** sensorspd creation attempt before, during and after that moment fails with the DSP returning `-EPERM`:

- Post-ADSP-up attempts at 8.690 s, 8.718 s, 8.747 s …: `attach_done comm=sscrpcd ... pd=2 ... invoke_rc=-1 rc=-1` — `:6500-6501`, `:6541-6542`, `:6644`
- The response physically comes back from the DSP (transport healthy): `pg_rx tgid=554 cid=0 ... sc=0x10000 retval=-1 rsp_flags=0x0 len=24` — `:14451` (and `:14458`), followed by `attach_done ... invoke_rc=-1 rc=-1` — `:14453`
- This continues for **10+ seconds after audio PD UP** (8.65 s → 18.7 s), until session saturation (18.727 s) prevents even reaching the DSP.
- The sensor-side locator lookup never succeeds: `pdr_locate service=tms/servreg path=msm/adsp/sensor_pd instance=0 rc=-6` / `PDR: service lookup for msm/adsp/sensor_pd:tms/servreg failed: -6` — `:6562-6563` (8.733 s) and still `:10760-10761` (13.236 s). No second lifecycle ever appears in the trace.
- Cross-check at end state: the sensor QMI service is still absent at 79.7 s when `oplus_sensor_fb` gives up waiting (verdict 3).

Discriminator summary — same DSP, same seconds, opposite results:

| time | operation | result | line |
|---|---|---|---|
| 18.6940 s | sscrpcd sensorspd attach (pd=2) | `retval=-1` / `invoke_rc=-1 rc=-1` | `:14451-14453` |
| 18.6986 s | adsprpcd root attach (pd=0) | `invoke_rc=0 rc=0` | `:14477` |
| 18.7285 s | adsprpcd `createstaticpd:audiopd` | `invoke_rc=0 rc=0` | `:14504` |

Since audio was already PDR-UP for 10 s while sensorspd creation kept being actively refused by the DSP, no amount of "waiting for audio UP" can fix the sensor side. **What visibly changes after audio PD UP, observed directly in this boot: the audiopd static-PD creation succeeds (`:14504`) and the fastrpc PDR gate opens for the audio daemon (`pdr_gate ... lookup=audio_pdr_adsprpc ... ispdup=1 rc=0`, `:14490`); what does NOT change: anything at all on the sensor path** — no sensor_pd registration, no successful sensorspd creation, storm unchanged. (Note: PDR-level UP ≠ the AP-side audio stack working — `q6_pdr_dlkm` module rejection is still visible at `:4975`; the distinction does not matter here because sscrpcd talks straight to the DSP, and the DSP demonstrably accepts static-PD creation without the AP audio modules, as audiopd itself proves.)

### Hypothesis C: independent sensor gap — CONFIRMED; contributing evidence

1. **The primary failure is sensor-specific and remote**: DSP returns `-EPERM` to the sensorspd create/attach invoke from the very first post-boot attempt (`:6500-6501`), long before any session exhaustion. The failure is a DSP-side refusal of *this* PD, not a transport, session or liveness problem.
2. **SLPI never boots — total absence of probe/boot activity**: in the entire kernel trace the only mention of slpi is the DT reserved-memory parse (`:64`); there is no probe of `qcom,ssc@5c00000`, no `slpi` firmware load, no PIL/PAS activity for the sensor subsystem — even though the stock DT has both nodes `status="ok"` (`frozen-dtb-7a91c9a.effective.dts:7627-7654` `qcom,ssc@5c00000` `qcom,firmware-name="slpi"`, `:7656-7663` `qcom,msm-ssc-sensors`). If the ADSP sensor PD expects SLPI sensor-hub resources beneath it, a missing SLPI boot is exactly the kind of provisioning gap that makes the DSP refuse sensorspd creation.
3. **The -EUSERS storm is a secondary saturation effect, not the cause**: session cap exhaustion begins only at 18.7277 s (`:14495`), i.e. after ~10 s of pure remote `-EPERM` failures. Kernel-side leak mechanism is visible: pid 554 threads block in D-state inside the teardown path `fastrpc_release_current_dsp_process → fastrpc_wait_for_completion` at 14.093 s and 16.688 s (`:11729`, `:12936`) — failed half-created sensor PDs are never torn down cleanly, each stuck teardown permanently holding a session slot.
4. **Session holders at saturation onset (18.72–18.73 s)**: slot 0 — sscrpcd pid 554 churn/leak (`:14434`, `:14444`); slot 1 — adsprpcd pid 1452 root attach rc=0 (`:14462`, `:14477`, persistent daemon attach); slot 2 — adsprpcd pid 1453 audiopd static PD rc=0 (`:14484`, persistent by design). After pid 1452 dies at 18.851 s the cap never clears through end of capture (146 s) — teardown of fastrpc sessions itself funnels through the same DSP-completion wait that is demonstrably able to block forever. Churn scale: 543 `session_alloc` by sscrpcd vs 2 by adsprpcd in the trace.
5. **Noise amplifier (not causal)**: duplicated sensor service definitions — `init.oplus.sensor.rc` exists in `/system_ext`, `/vendor` and `/odm` with duplicates ignored (`:4283`, `:4434`, `:4516`); both `vendor.sensors.sscrpcd.rc` and `vendor.sensors.qti.rc` are parsed (`:4494-4495`) and two sscrpcd processes exist (pid 554 storming, pid 999 doing one quiet successful pd=0 attach at 13.24 s, `:10763-10774`).

### What would resolve when — dependency chain (analytical, flagged)

The sensor chain depends on: ADSP up (present) → DSP accepting `createstaticpd:sensorspd` (refused, sensor-specific) → sensorspd registering `tms/servreg` @ `msm/adsp/sensor_pd` (never) → QMI sensor service visible to `libssc` clients (never). Audio-PD state appears nowhere in this chain; the two static PDs are independent creations on the same DSP, proven by the simultaneous opposite outcomes in section 2B. Any fix must therefore act on sensor-specific provisioning, not on audio bring-up ordering.

---

## 3. `oplus_sensor_fb` exit — cause and boot dependency

**Cause — proven**: tombstone at `slice-combined-v2.5/run2/logcat-all.txt:5257-5302`:

- `Abort message: 'terminating due to uncaught exception of type St13runtime_error: FATAL: could not find sensors QMI service'` — line `5272`
- throw path: `libssc.so ssc_qmi_connection::qmi_wait_for_service()` → `qmi_connect()` → `ssc_connection` → `suid_lookup` → `/odm/lib64/liboplus_service.so oplus_register_sensor` → `oplus_sensor_fb_thread` — frames #06–#12, lines `5291-5297`
- timing: init starts it at 19.001 s (`evidence-run2-reserve5-parsed/reserve5-log.txt:14638`, pid 1571); SIGABRT at 79.748 s (`slice-combined-v2.5/run2/logcat-all.txt:5195`) — i.e. it waited ~60 s in `qmi_wait_for_service()` and the sensor QMI service never appeared. Reproducible across both boots: run1 crashes identically at 79.625 s with the identical abort message (`slice-combined/run1/logcat-all.txt:5214`, `:5241`).

**boot_completed dependency — none found**:
- The daemon is a triplicated non-critical leaf service (`oplus_sensor_fb` duplicate definitions ignored at `:4283`, `:4434`, `:4516`); exactly one instance ran, exactly one crash is captured, and no service is observed failing *because of* it.
- The boot indeed never completes in the capture (`BootAnimation: system is not ready` ×222 through 145.8 s, e.g. `slice-combined-v2.5/run2/logcat-all.txt:20633` and onward) and SystemServer reaches `StartISensorManagerService` at 74.970 s (`:3915`) with no completion evidence — but per the v2.x prescription chain the primary boot blocker under repair is the audio/APR path (`slice-combined-v2.3/run1/NEON-RC-PRESCRIPTION.md`); the sensor QMI absence is the same *class* of downstream symptom as `oplus_sensor_fb`, not something caused by the daemon. Treat any sensor-framework contribution to boot incompletion as unproven, not zero — there is no direct evidence either way in the capture.

---

## 4. Independent fix list (files only — no changes made)

Candidates, in priority order; each is sensor-specific and none is touched by audio bring-up ordering:

1. **SLPI remoteproc bring-up** — the complete absence of `qcom,ssc@5c00000` probe/PIL activity: check the kernel-side driver for the `qcom,pil-tz-generic`/`qcom,msm-ssc-sensors` compatibles (config/modules in the 5.15 tree and the vendor module list in `fx3_device_analysis/vendor_meta/init.target.rc` / ramdisk module load lines) and the DT node `frozen-dtb-7a91c9a.effective.dts:7627-7663`; confirm `slpi` firmware presence in the firmware search path (compare with the working adsp.mdt path used at `:5927`).
2. **sensorspd static-PD payload on the DSP filesystem** — audiopd creation proves the fastrpc file/PD-loading path works (`filelen=8 memlen=2097152` success, `:14504`); the sensorspd creation being refused `-EPERM` points at the sensor PD image/config provisioning (the `/odm`/`/vendor` dsp payloads or `.jsn` config that `vendor.sensors.sscrpcd.rc` / `vendor.sensors.qti.rc` expect, `:4494-4495`). Verify those payloads exist and are consistent with the stock signing/auth expectations.
3. **Duplicate sensor service definitions** — `init.oplus.sensor.rc` in `/system_ext/etc/init`, `/vendor/etc/init`, `/odm/etc/init` (`:4283`, `:4434`, `:4516`): dedupe so exactly one daemon owns sensorspd creation; reduces session churn amplification.
4. **fastrpc driver robustness (secondary)** — teardown of a failed remote PD must not block forever in `fastrpc_release_current_dsp_process` (`:11729`, `:12936`); the leak is what converts a sensor-specific refusal into permanent 3-session exhaustion (`drivers/misc/adsprpc` instrumentation already added under `fx3_device_analysis/review-e5bp-apr-wiretruth-20261203/src/adsprpc-e5bp.patch`). This masks root-cause visibility and should be fixed after 1–3, not instead of them.

## Evidence notes / limitations

- `evidence-run2-reserve5-parsed/` is the parsed custom-kernel tail log produced from `slice-combined-v2.5/run2/oplusreserve5d.raw` with `fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130/tools/parse_reserve5_log.py` (13001 records, `loss_summary` clean — see `evidence-run2-reserve5-parsed/reserve5-parse-report.json`). It covers early boot through ~19.5 s only; the 48 s snapshot (`run2/s3.txt`), the dmesg tail (144–146 s) and logcat (tail-retained, 138–146 s storm window) cover the later windows. All line citations `reserve5-log.txt:NNNN` refer to `evidence-run2-reserve5-parsed/reserve5-log.txt`.
- rc sign convention: in the kernel trace `invoke_rc=-1`/`retval=-1` is -EPERM returned by the DSP; the later userspace `errno Too many users` is the client-side consequence of the session cap (-EUSERS/-87). The two must not be conflated.
- No captured boot reaches full end-to-end audio playback (AP-side `q6_pdr_dlkm` rejection visible at `reserve5-log.txt:4975`); however the PDR-level audio-UP marker set did fire in run2, which is all verdict 2 requires. The independence verdict does not rely on any inference about post-UP behavior — the falsification uses only in-log timing.

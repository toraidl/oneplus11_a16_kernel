# Run 1 Diagnosis — E5D9 Combined Audio+Display Candidate (`boot_id 41e67927`)

Research-only diagnosis from run 1 evidence (`fx3_device_analysis/review-e5d9-audio-integration-v8-20261203/slice-combined/run1/`), packed binaries/DTB, prior E5D4/E5D9/v5 baselines, and kernel/audio source.

Source: antigravity `gemini-4-neon` (rerouted after Devin weekly-quota exhaustion and opencode credit exhaustion; codex quota preserved for Luna). Task: Run1 audio diagnosis + prescription (Neon).

---

## Deliverable 1: Single Most-Likely Root Cause + The One Discriminating Check

### Root Cause #1 (Primary — why ADSP never booted): **Missing `remoteproc0` start trigger (`auto_boot = false` + display-only helper + no-op `subsystem_get` stub)**
1. **PAS refuses to auto-boot Kona ADSP by design.** In `qcom_q6v5_pas.c:2270-2280` (review-e5bf-fastrpc-start-20261203/work/mod-build/qcom_q6v5_pas.c:2270), `kona_adsp_resource` hardcodes `.auto_boot = false` (confirmed live in E5D4 dmesg-first.txt:1510: `FX3E5BC pas match pas_id=1 firmware=adsp.mdt auto_boot=0`).
2. **E5C4–E5D4 and v5 only booted ADSP via the audio early helper.** In E5D4/v5, `/fx3-drm-test` (2,179,304 B, built from fx3-e5c4-start.c:188-246 in review-e5c4-audio-pdmapper-20261203/src/fx3-e5c4-start.c:188) waited for `/vendor/firmware_mnt/image/adsp.mdt`, wrote `/vendor/firmware_mnt/image` to `/sys/module/firmware_class/parameters/path`, wrote `"start\n"` to `/sys/class/remoteproc/remoteproc0/state` (E5D4 dmesg-first.txt:8734+: `rproc_start rc=0 state=running` at `T+6.87s`), and spawned `/vendor/bin/pd-mapper`.
3. **The combined image kept E5D9's display-only helper.** pack-combined.py:268-271 carried E5D9's `/fx3-drm-test` (2,178,480 B, tag `FX3SEL E5BO`) byte-identical. String inspection of the packed ramdisk binary confirms **0 occurrences** of `remoteproc`, `17300000`, `adsp.mdt`, `firmware_class`, `rproc_start`, or `pd-mapper`.
4. **Stock userspace's `boot_adsp` trigger is a no-op in v8.** Stock `init` triggers ADSP via `adsp_loader_dlkm` (`/sys/kernel/boot_adsp/boot` -> adsp-loader.c:175: `subsystem_get("adsp")`), but in the v8 merge tree subsystem_restart.h:229-232 stubs `subsystem_get()` as `static inline void *subsystem_get(...) { return NULL; }`. It never calls `rproc_boot()` or touches `remoteproc0`.
5. **Coupled secondary blocker (`firmware_class.path`):** Even once `remoteproc0/state` receives `start`, e5d9.bootconfig sets `kernel.firmware_class.path = "/vendor/firmware"` only (for KGSL `a650_*`), and built-in `fw_path[]` (drivers/base/firmware_loader/main.c:471-486 in oneplus11_a16/kernel_platform/msm-kernel) omits `/vendor/firmware_mnt/image`. Without comma-appending `/vendor/firmware_mnt/image`, `adsp_start()` will fail `request_firmware("adsp.mdt")` with `-ENOENT`.

### The One Discriminating Check
Read the PAS start trace and firmware search path exposed as module parameters by the already-shipped `qcom_q6v5_pas.ko` and `firmware_class`:
```sh
adb shell 'cat /sys/module/qcom_q6v5_pas/parameters/fx3_start_trace; echo ---; cat /sys/module/qcom_q6v5_pas/parameters/fx3_probe_trace; echo ---; cat /sys/module/firmware_class/parameters/path; echo ---; cat /sys/class/remoteproc/remoteproc0/state'
```
- `fx3_start_trace` **empty** + `fx3_probe_trace` ends in `rproc_add rc=0` + `state=offline` -> **proves `adsp_start()` was never invoked** (missing trigger; rules out PAS auth, proxy-vote, firmware-load, PDR, and SSR failures).
- `fx3_start_trace` **non-empty** ending in `request_firmware_rc=-2` -> **proves firmware search path** (`firmware_class.path` missing `/vendor/firmware_mnt/image`).

---

## Answers to Questions (a)–(g)

### (a) Ranked Hypotheses for PAS-Bound-But-Never-Booted
| Rank | Hypothesis | Status | Discriminating Evidence |
|---|---|---|---|
| **1** | **No start trigger (`auto_boot=false` + display-only helper + `subsystem_get()` no-op)** | **PROVEN** | `kona_adsp_resource.auto_boot = false` (qcom_q6v5_pas.c:2275); packed `fx3-drm-test` is E5BO display-only (0 `remoteproc`/`adsp.mdt` refs vs E5C4 helper in v5); `subsystem_get()` returns `NULL` (subsystem_restart.h:229). |
| **2** | **Firmware path excludes `/vendor/firmware_mnt/image`** | **COUPLED SECONDARY (will fail immediately once #1 triggers)** | e5d9.bootconfig:1 sets `kernel.firmware_class.path = "/vendor/firmware"` only; `fw_path_para[0..9]` supports comma-separated paths (main.c:489-520). |
| **3** | **PDR / service-locator / `pd-mapper` handshake** | **Ruled out as cause of `offline`** | PDR/QRTR/IPCRTR only exist *after* `remoteproc0` reaches `running`. Shipped `qcom_glink.ko` carries `FX3E5D9 arm=hold` (v5 QMI-first hold, proven `<100 ms` to `state=UP ispdup=1` in E5D4 RUN-1-FINDING.md:18-24). |
| **4** | **Proxy-vote / QMI SSR / PAS probe failure** | **Ruled out** | `qcom_q6v5_pas` IS bound to `17300000.qcom,lpass` and `remoteproc0` exists (`state=offline`), identical to E5D4 pre-start (`rproc_add rc=0`). |

### (b) `msm-audio-apr` UNBOUND: **NOT a GLINK Defer — Permanent Orphaned DT Subtree (+ 2 Hidden Blockers Behind It)**
The biggest non-obvious finding: will prevent `/proc/asound/cards` from ever appearing even after ADSP boots:
1. **Wrong bus / zero matching driver for `/soc/qcom,msm-audio-apr`:**
   - `qcom_apr.ko` (apr.c:602-617 in review-e5bp-apr-wiretruth-20261203/work/module-build/apr.c:602) is an **`rpmsg_driver`** matching `qcom,apr` / `qcom,apr-v2` on `/soc/qcom,glink/adsp/qcom,apr_tal_rpmsg` (`apr_audio_svc`). *That* node waiting on GLINK is expected while ADSP is down.
   - `/soc/qcom,msm-audio-apr` (`compatible = "qcom,msm-audio-apr"`) is a **platform device** previously owned by legacy `apr_dlkm.ko` (ipc/apr.c:1232-1248 in /tmp/opencode/port-merge-swe), dropped in v8 (MERGE-SWE-REPORT.md:57,135). **No module in the 125-module ramdisk matches `qcom,msm-audio-apr`** (verified in work/lists/modules.alias).
   - **Fatal consequence:** In `e5d9-effective.dtb`, `/soc/qcom,msm-audio-apr` parents the **entire Kona audio DT subtree**: `qcom,msm-audio-ion`, `qcom,voice-mhi-audio`, `qcom,q6core-audio` -> `vote_lpass_core_hw`, `vote_lpass_audio_hw`, `lpi_pinctrl@33c0000`, `bolero-cdc` (`rx/tx/va/wsa-macro`, `*_swr_master`, `wcd938x-*`, `wsa881x@*`), `sound` (`qcom,kona-asoc-snd`, `model="kona-mtp-snd-card"`). Without legacy `apr_dlkm` calling `of_platform_populate(apr_priv->dev->of_node, ...)` (ipc/apr.c:299) — or a replacement platform driver / `simple-bus` — **none of these child platform devices are ever created, even when ADSP is UP.**
2. **Hidden Blocker #2 — `aprbus` `svc_id=3` (`APR_SVC_ADSP_CORE`) driver collision:**
   - Early `q6core.ko` (sound/soc/qcom/qdsp6/q6core.c:358-367) binds `aprsvc:apr-service:4:3` via `of_match` (`qcom,q6core`), loaded before `q6_dlkm.ko`.
   - `q6_dlkm.ko`'s adapter (q6-apr-compat.c:210-226) ALSO claims `{ .domain_id = APR_DOMAIN_ADSP, .svc_id = APR_SVC_ADSP_CORE }` (3). `aprbus` binds one driver per `apr_device`, so `q6_apr_probe()` binds AFE(4)/ASM(7)/ADM(8) but **never CORE(3)**, leaving `q6_apr_devices[APR_SVC_ADSP_CORE] == NULL`. Every `apr_register("ADSP", "CORE", ...)` in dsp/q6core.c:520 and dsp/avtimer.c:149 fails returning `NULL`. Also `q6core_is_avs_up()` (dsp/q6core.c:1948-1962) calls `q6core_is_adsp_ready()` (early `q6core.ko`, succeeds) then reads `*avs_state = q6core_lcl.param` (always `0` since early `q6core.ko` never writes `q6_dlkm`'s static struct).
3. **Hidden Blocker #3 — DT `qcom,apr_tal_rpmsg` omits `LSM (0x0d)`, `MVM/CVS/CVP (0x09..0x0b)`, `USM (0x0c)`:**
   - dtb-delta only creates `apr-service@3,4,7,8` (CORE/AFE/ASM/ADM). SoundTrigger (`q6lsm.c:341,405`) requires `APR_SVC_LSM` (`0x0d`, include/ipc/apr.h:78), `voice_mhi` (voice_mhi.c:462) / `q6voice` require `MVM (0x09)`/`CVS (0x0a)`/`CVP (0x0b)`.
4. **Discriminating printk / sysfs check:** Log `dev_info` in `q6_apr_probe()` (`svc_id=%u`), `q6core_probe()` (`avs_up rc=%d`), and the new `qcom,msm-audio-apr` populater's `probe()`; inspect `/sys/bus/aprbus/devices/` and `/sys/bus/platform/devices/*q6core*` + `*sound*`.

### (c) Zero SoundWire Slaves: **Consequence of (b) first, gated by (a) second — NOT independent**
- `/soc/qcom,msm-audio-apr` never populated children, so `qcom,q6core-audio` -> `bolero-cdc` (bolero-cdc.c:1264-1303) -> `rx/tx/wsa-macro` -> `rx/tx/wsa_swr_master` were **never instantiated**, `swr_ctrl_dlkm` never probed.
- After population, `swrm_clk_request()` (swr-mstr-ctrl.c:391,497) votes `lpass_core_hw_vote` (`qcom,audio-ref-clk` over APR AFE), requiring ADSP UP.

### (d) `adsprpcd` `-EUSERS` (-87) Storm: **Pure symptom of ADSP-down**
- DT + E5D4 dmesg show `cid=0` has exactly **3** SMMU context-bank sessions. `FASTRPC_IOCTL_GETINFO` marks `chan->session[idx].used = 1` (adsprpc.c:5577-5600, 6465-6475). With ADSP offline, first 3 openers stay blocked holding all slots; second `adsprpcd` (PID 1569) hits `-EUSERS`, closes fd, sleeps 25 ms, retries ~35x/s. Not a FastRPC misconfiguration.

### (e) No-SWT-Kills vs M2: **Gate stance UNCHANGED (FAIL) — timing artifact**
- Timeline: `59.089s` aaudio `status -19`; `77.099s` SoundTriggerMiddlewareService starts; `77.102s`–`127.401s`: **13,174** `Connecting...` attempts failing `HalException: getProperties_2_3 (code -19)` — identical to M2; `117.136s` Watchdog halfway check active; logcat ended at **`127.401s`** — **50.3 s** into stall, **~19 s before** the 69 s SWT deadline (`~146 s`).
- `soundtrigger3` VINTF errors are known stock-noise (EXCLUSION.md:19-27); real blocker remains HIDL `ISoundTriggerHw` `-19` from empty `/proc/asound/cards`.

### (f) FX3MOD `896-vs-960`: **100% benign — stock 4.19 guard**
- At `T=5.879s`, second-stage `init` runs stock `init.target.rc:36` modprobe over `/vendor/lib/modules` (4.19 `.ko`, size 896), rejected by `fx3.mod_strict_abi=1` in 41 ms (identical to E5D4). Our 5.15 modules (size 960) already loaded from `/lib/modules/5.15/`. Zero skew, no fix. (Coordinator correction: earlier "transient rejects, all loaded anyway" was imprecise — the rejects were the stock 4.19 files, ours never failed.)

### (g) Ring failure + hardening
- **Root cause:** Find X3 ABL drops boot-header `extra_cmdline` (bytes 608-1632). E5D4 put `audit=0 log_buf_len=8M` in primary `cmdline` (bytes 64-576, 509/511 full in E5D9) — visible in live `/proc/cmdline`. E5D9/combined put `log_buf_len=1M` in `extra_cmdline` -> dropped; kernel fell back to `CONFIG_LOG_BUF_SHIFT=17` (128 KiB), and 139,421+ permissive AVC lines rotated it in ~1.4 s.
- **Zero-Image-rebuild fix via `bootconfig`:** `setup_boot_config()` (init/main.c:977-1008) runs before `parse_early_param()`/`setup_log_buf(0)`, bootconfig already active in primary cmdline. Add `kernel.log_buf_len = "4M"` + `kernel.audit = 0` to `e5d9.bootconfig` — keeps `94c4cc16` Image byte-identical.
- **Bootloader-proof build fix (next Image rebuild):** `CONFIG_LOG_BUF_SHIFT=21` (2 MiB; 20 = 1 MiB floor).

---

## Deliverable 2: Ranked Fix Prescription (Minimal First)

### Fix 1 — Boot ADSP (no Image rebuild; preserves M2 display/GPU)
1. **Update `e5d9.bootconfig`** (pack-combined.py:195-197):
   ```ini
   kernel.firmware_class.path = "/vendor/firmware,/vendor/firmware_mnt/image"
   kernel.log_buf_len = "4M"
   kernel.audit = 0
   ```
   Keep `/vendor/firmware` first (KGSL `a650_*`); do NOT let helper clobber path with only firmware_mnt.
2. **Add `remoteproc0` start trigger** (cleanest first):
   - **Option 1A (minimal, E5D4-proven):** merged `/fx3-drm-test` from fx3-e5c4-start.c: write `"/vendor/firmware,/vendor/firmware_mnt/image\n"` (no clobber), raise/disable 130 s `WATCHDOG_S` (or pre-create `/dev/fx3-e5bq-watchdog.cancel`) so observation passes 160 s. Keep `start_and_observe()` writing `"start\n"` to `/sys/class/remoteproc/remoteproc0/state` + early `spawn_pd_mapper()`.
   - **Option 1B (cleaner production, module-only):** `subsystem_get("adsp")` in `adsp_loader_dlkm` (dsp/adsp-loader.c:175) via `rproc_get_by_phandle()`/`rproc_boot()` (or `qcom_q6v5_pas.c auto_boot=true` + deferred FW wait). 1A lower-risk for next boot (E5D4 timing `T+6.72s` + early pd-mapper).
- **Expected:** `remoteproc0 ... is now up`; `pdr_state ... state=UP ispdup=1`; rpmsg shows `apr_audio_svc`, `IPCRTR`, `fastrpcglink-apps-dsp`; `-EUSERS` storm gone; display stays fault-free.

### Fix 2 — Populate audio DT subtree & bind `kona-mtp-snd-card`
1. **`platform_driver` matching `qcom,msm-audio-apr` in `q6_dlkm`** (q6-apr-compat.c), mirroring legacy ipc/apr.c:295-320,1232-1248: `of_platform_populate()` once ADSP/APR up (trigger from `q6_apr_probe()` or ADSP-UP notifier, matching stock `apr_adsp_up()` sequencing). NOT `simple-bus` in DT (would instantiate at T+0 pre-ADSP and hit `ADSP_STATE_READY_TIMEOUT_MS`).
2. **Resolve `svc_id=3` collision:** restore `q6core_is_adsp_ready()` inside `q6_dlkm` (dsp/q6core.c; undo 0001-q6-apr-client-compat.patch:455-505) and **drop early `q6core.ko`** from `modules.load` (sole owner: `q6-apr-client-compat` for 3,4,7,8+). Fixes `q6core_lcl.param` in `q6core_is_avs_up()` (dsp/q6core.c:1962), unblocks `ocm_core_open()` + avtimer.c:149. Add `dev_info` per `q6_apr_probe()` `svc_id`.
- **Expected:** `q6core_probe` ok, subtree populated (votes, lpi_pinctrl, bolero, macros, swr masters, wcd938x, wsa881x, sound); SWR slaves appear; `/proc/asound/cards` lists kona-mtp-snd-card.

### Fix 3 — SoundTrigger HAL + `boot_completed`
1. **DT: add `apr-service@d` (LSM 0x0d) + `@9/@a/@b` (MVM/CVS/CVP) + `@c` (USM)** under `qcom,apr_tal_rpmsg`; add `APR_SVC_ADSP_MVM/CVS/CVP` to `q6_apr_ids[]` (q6-apr-compat.c:210-218).
2. **Expected:** AudioFlinger+aaudio init clean; `getProperties_2_3` succeeds; no Watchdog stall; `boot_completed=1`.

### Fix 4 — Compile-time ring hardening (next Image rebuild)
- `CONFIG_LOG_BUF_SHIFT=21` in E5 `.config`.

---

## Deliverable 3: Next-boot capture plan (W0–W3, to T+165s)
- Stream `/dev/kmsg` from first ADB (`adb shell 'cat /dev/kmsg' > kmsg-stream.txt &`); NOT `dmesg -w` (toybox dumps-and-exits).
- **W0 (first ADB ~7-10s):** `uname -r; boot_id; dmesg | head -60` + full `dmesg` (verify `log_buf_len=4M`, `audit=0`, firmware path in `Kernel command line:` line ~108 — `/proc/cmdline` is shell-denied).
- **W1 (T+20s):** rproc state + pas traces + firmware path + rpmsg/aprbus lists + platform audio/swr lists + cards/pcm + disp_state + kgsl faultcount + `dmesg` snapshot.
- **W2 (T+85s), W3 (T+165s, past SWT ~146s):** date/uptime, `boot_completed`, cards, disp_state, ps (system_server/audioserver/soundtrigger/pd-mapper/adsprpcd/bootanim), `lshal -itpc | grep audio/soundtrigger`, logcat-all + dmesg.
- If helper watchdog unchanged (130 s): rebuild without it or `touch /dev/fx3-e5bq-watchdog.cancel` (needs root) — else reboot lands before the ~146 s SWT window closes.

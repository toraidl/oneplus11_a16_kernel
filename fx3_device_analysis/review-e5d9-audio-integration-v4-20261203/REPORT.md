# E5D9-audio integration spec v4 (offline-first + timer-owned deadline + falsification arms)

Offline spec only. No phone boot, reboot, flash, fastboot, partition
write, commit or push was performed or is authorized by the spec
session. No image is shipped by this session: this directory is an
analysis + rebuild plan, and its scripts are the executable form of
that plan for a future reviewed run — with one deliberate exception:
the three variant pairs WERE compiled in-session (real `build.sh
--full` against the configured `msm-kernel` tree), and the FULL build
logs + built `.ko` files + `Module.symvers` + `nm -u` outputs are
preserved under `work/` (git-ignored, complete locally; inventory in
Appendix D). Nothing is carried forward from v3 on trust: every count,
hash, DT value, CRC, and order in this file was re-derived offline from
the donor images and sources in this session.

v4 supersedes the v3 spec
(`fx3_device_analysis/review-e5d9-audio-integration-v3-20261203/`, intact
and unmodified) in place. v3's verdict from the independent Sol
re-audit — **NO-GO on bd3e3c1e** — is implemented below as
build-blocking fixes per FAIL, not re-litigated.

## 1. Mandate, lineage, and what v3 got wrong

Audio line **E5D9-audio** (this dir). Display E5D6
(`review-e5d6-display-prod-20261203`) is a separate line and is never
touched by this package. Base kernel Image `94c4cc16…` shared with the
E5D0/E5D1/E5D4 lines.

Sol re-audit verdicts on v3 (each row cites the v4 file:line that
implements the fix; §5–§8 carry the design):

| # | v3 FAIL (Sol) | v4 fix (§, file:line) |
|---|---|---|
| 1 | Hold/SSR P0: deadline depends on another send (log-only opener); msleep confined to wait=true never touches CORE (apr_send_pkt→rpmsg_trysend); epoch/peer/gate unserialized; resume before submit | Timer-owned deadline: PDR deadline timer armed at notifier-transaction ARRIVAL (`src/pdr_interface-e5d9.patch:113`, `mod_timer` :123) + waiter-expiry opener (`src/qcom_glink_native-e5d9.patch:503,511` — a lone expiring waiter OPENS the gate itself). No opener needs a send. Delay window keeps the gate closed so it acts on the CORE path (no msleep anywhere: `build.sh:74-86` gates added code). Shared LPASS epoch: glink counter (`src/qcom_glink_native-e5d9.patch:63-66`), PDR arrival-stamp (`src/pdr_interface-e5d9.patch:188-230`), one-lock revalidation at UP (`src/qcom_glink_native-e5d9.patch:206-256`), timed-open (`:257-274`), waiter recheck (`:503-524`); QRTR peer check at arrival (`src/pdr_interface-e5d9.patch:188-230`) + admission (`:239-283`); resume post-submit only (`src/qcom_glink_native-e5d9.patch:618-621`); unified epoch via `fx3_e5d9_ssr_event` (glink `:286-305`, PDR outage `:131-144`); sender latched ONLY inside validated UP (`:230-236`), no `register_sender` (`build.sh:85` asserts absence) |
| 2 | Falsification P1: first_frame_tx success-only; mailbox rc discarded (qcom_glink_native.c:506); no post-selection avail/rpos; no arm selection/verification; delay-vs-zero never reaches CORE | `first_frame_tx` on ATTEMPT with `tx_rc` + captured `mbox_rc` (`src/qcom_glink_native-e5d9.patch:344` captures at the :506 site, logged :609-617); `avail_b` sampled AFTER intent selection (`:450`) with `iid`, FIFO `rpos` via the E5D1 formula at first submit (:596-617); compile-time arm baked per variant (`src/audio.Kbuild:12-15`, `src/qcom_glink_native-e5d9.patch:58-60`), verified in ELF + `gate=start` (`build.sh:228-298`, `pack.py:610-617`); delay window holds CORE frames post-UP (`RUNBOOK.md` Phase F row 5) |
| 3 | DLKM binding P0 (APR/GPR ownership) + acceptance P1 (mapper order, helper vs init, FastRPC userspace, route-before-HAL, mic stimulus) | Kona ownership resolved: APR owns ADSP IPC (transport `qcom_apr.ko` ← `qcom,apr-v2` + DSP-service `audio_apr.ko` ← `qcom,msm-audio-apr`); GPR (`gpr_dlkm.ko`, `qcom,gpr`) owns NOTHING on Kona — dropped with four-point written reason (§8), no DT change. Exact 31-module manifest from Kbuild outputs + stock `modules.dep` ELF-walk (§8, App. C). Acceptance: spawn→0x40→74→UP order pinned to `dmesg-mid.txt:9580-9637`; helper-vs-init split; FastRPC PID+fd + ctx/session join (kernel `pg_rx` alone insufficient); route re-done after staging; mic with KNOWN 1 kHz/80 dB/3 s stimulus + spectral signature (RUNBOOK.md Phases 2–4) |
| 4 | Build/verifier P0 (new imports; parm-vs-parmtype; spliced dep line) + P1 (packer SHA; identical verify; cmdline/init pins; merged PAS/APR asserts) | `msleep`/`param_ops_bool`/`param_ops_uint` REMOVED from the glink patch (donor lacks them; `build.sh:74-86`, zero new glink imports proven `build.sh:228-298`); zero module params → modinfo pin is ABSENCE of `parm:`/`parmtype:` (`build.sh:228-298`, `pack.py:675-683`). Dep lines for the pair REGENERATED from rebuilt ELF (`pack.py:532-577`, provider walk over pair+peer symvers+vmlinux; oracle-proven in self-test); import CRCs pinned (`pack.py:86-91`, proven `pack.py:656-665`); donor `qmi_helpers` line never spliced (`pack.py:892-901`). Packer writes the image SHA entry (`pack.py:1158-1167`); `--verify` recomputes dep/alias identically (`pack.py:1087-1108`); cmdline pin (`pack.py:95,764-767`) + `/init` pin (`pack.py:97,813-816`); merged PAS IRQ/SMEM + APR domain/services (`pack.py:436-454`); GPR absence raw+merged (`pack.py:389-395,455-460`); negatives C+D (`pack.py:1099-1156`) |
| 5 | Compile evidence (v3 claim doubted for lack of artifacts) | Real `build.sh --full` ran in-session: three variants × two modules + provenance builds; FULL logs + built `.ko` + `Module.symvers.*` + `nm -u` outputs preserved under `work/` (ignored, complete locally; inventory App. D). The relink flaw that made v3's claim doubtful (explicit `.ko` make targets stop after MODPOST — stale binaries) is fixed (`build.sh:205-210`) and documented (§13) |

## 2. What the prior runs proved (read-only, fixed points)

- **E5D4 run 1** (`review-e5d4-audio-glinkhold-20261203/RUN-1-FINDING.md`,
  image `bd3a90ce…`): QMI-first ordering works end to end —
  `gate=start` 6.8709 s, 5× `apr_hold`, `listener_match txn=0`
  6.9670 s, `pdr_listener_result result=0 … state=0x1FFFFFFF
  origin=remote`, `pdr_state … UP ispdup=1`, `apr_allow
  reason=listener+6s` 17.1307 s, post-gate APR CORE answered `rc=0`.
  M1 (kernel ordering) is CLOSED. E5D4 is NOT a full-boot image
  (audio-diagnostic ramdisk lineage; vold/keystore2 stall blocks
  class main) and is not the runtime base. Mapper ordering anchor
  reused by v4 (RUNBOOK.md Phase 2a): `dmesg-mid.txt:9580`
  `pd_mapper spawn pid=507` → `:9606` QRTR locator `service=64
  instance=257` → `:9611` `pdr_locate … instance=74` → `:9618`
  `pdr_notifier_match … inst=74` → `:9619` listener `txn=0` →
  `:9635` `pdr_listener_result … state=536870911 origin=remote` →
  `:9637` `pdr_state … UP ispdup=1` → `:10452` `apr_allow`. The
  `0x40` in the brief is the QRTR locator service 64.
- **E5BH** (`review-e5bh-kona-audio-20261203/device-run/soundtrigger.txt`:
  `Can't find service: soundtrigger`) **+ E5AY**
  (`review-e5ay-fastrpc-bright-20261203/device-run/logcat-*.txt`:
  `system_server` pid 1985 `Could not find
  android.hardware.soundtrigger3.ISoundTriggerHw/default`): the
  downstream symptom the acceptance records prevent — audio stack
  absence blocks `system_server` (framework soundtrigger never
  appears when the HAL/card path is missing).
- **E5D0 run 2/3** (`review-e5d0-kgsl-full-20261203/RUN-*-FINDING.md`,
  image `e9207919…`): full-boot lineage — TEE/DRM/KGSL present,
  `keystore2` AIDL found, `/data` mounted, `vold`/`zygote`/
  `system_server` start. Integration base. DTB `b38ae4b5…`
  (display/GPU lineage) is kept except the reviewed LPASS+APR delta
  (§4). E5D0 ramdisk: 71 modules, zero audio transport.
- **E5D1 run 1** (`review-e5d1-audio-fifo-20261203/`): rpos frozen at
  exactly 1480 = start of the first unread APR CORE frame; IPCRTR
  NEW_SERVER + all 3 listener TX sit behind that APR frame in the
  shared FIFO. v4 reuses the E5D1 TX-side write-offset formula
  (`seq − (fifo_len − 16 − avail_after)`, with the same
  `rpos=ambiguous` fallback) for the `first_frame_tx` observable.
- **E5D3 run 1**: inconclusive by evidence loss (sscrpcd FastRPC
  storm overwrote 0–15.6 s). Lesson retained: the falsification
  matrix requires the first-missing-stage line on every row.
- **E5BH** (`review-e5bh-kona-audio-20261203/pack.py`): precedent for
  footer-aware unpack, CPIO editor reuse, and reopen-and-FAIL
  readback gates.
- **E5BQ** (`review-e5bq-audio-pd-20261203/`): stock read-only daemon
  evidence (adsprpcd + adsprpcd audiopd, init-managed, class main,
  poll-blocked healthy) and the FastRPC/PD marker vocabulary the
  acceptance records reuse; its `work/module-build/peer.Module.symvers`
  is the peer provider map for the v4 dep walk.

## 3. Offline first: the 93-module closure (re-derived, not declared)

Unchanged from v3 (method re-run by `pack.py --self-test` every run;
proof in `offline-gate.txt`):

**71 (E5D0 order preserved) + 22 (E5D1 relative order) = 93.**
The 22 in E5D1 `modules.load` index order (62–64, 66–84 skipping
excluded 65/85–88): `qcom_ipcc.ko smp2p.ko qcom_aoss.ko qcom_smd.ko
qcom_glink.ko qcom_glink_smem.ko qcom_glink_spss.ko
rproc_qcom_common.ko glink_probe.ko qrtr.ko qrtr-smd.ko
qmi_helpers.ko qcom_sysmon.ko qcom_pil_info.ko qcom_ramdump.ko
oplus_mdmrst.ko qcom_q6v5.ko qcom_q6v5_pas.ko pdr_interface.ko
frpc-adsprpc.ko qcom_apr.ko q6core.ko`. `modules.dep`/`modules.alias`
for the 20 carried modules are spliced from donor lines (byte-identical
modules); the 2 rebuilt modules' lines are REGENERATED from the rebuilt
ELF (§10); the 5 excluded lines are purged.

## 4. Reviewed LPASS+APR DT delta (donor parity, decode-validated)

Identical delta to v3 (GPR needs NO DT change — §8 drops the driver, so
there is no GPR node to add): LPASS edge label `adsp`→`lpass`; PAS node
→ `qcom,kona-adsp-pas` + short IRQ names + `stop` SMEM state +
`reg-names`/vdd adds, PIL leftovers deleted; APR child
`compatible=qcom,apr-v2`, `qcom,apr-domain=4`, cells + 4 service
children. Validated raw AND stock-DTBO-merged with the binding set
(PAS compatible/pas-id/firmware/memory-region, GLINK mboxes==IPCC 0x89
+ interrupt-parent 0x89 + interrupts, APR-child channels, 3 FastRPC
channel nodes + compute node, sound `kona-mtp-snd-card` + bindings),
PLUS the v4 merged-tree explicit PAS IRQ/SMEM + APR domain/service
assertions (`pack.py:436-454`) and raw+merged GPR absence
(`pack.py:389-395,455-460`). Validation code `pack.py:275-465`.
DTB size change recorded, not asserted (`dtb-delta.diff`).

## 5. Diagnostic hold v4 (production direction)

Rebuilt modules: **2 per variant** — `qcom_glink.ko` (hold) +
`pdr_interface.ko` (validated-UP hook + timer-owned deadline). The
other 20 additions are carried byte-identical from the E5D1 ramdisk.
Three variants from one source (`hold`/`delay`/`bypass`, Kbuild -D
selection `src/audio.Kbuild:12-15`): hold + delay differ only in the
validated-UP delay window; bypass skips only the `-EAGAIN` while
logging the identical marker set with `bypass=1`.

- **Hold position (the actual producer path, post-selection)**: LPASS +
  `apr_audio_svc` DATA is deferred AFTER intent selection (iid known,
  `avail_b` sampled post-selection) and BEFORE the FIFO submit in
  `__qcom_glink_send` — the function every APR producer traverses
  (`apr_send_pkt` runs atomic under the APR svc spinlock, `apr.c:50`,
  and calls `rpmsg_trysend` → `qcom_glink_trysend` →
  `__qcom_glink_send(wait=false)`). `!wait`/atomic callers (every CORE
  send) get `-EAGAIN` after the just-selected intent is released
  (no intent leak); their retry is caller-driven and matched by
  identity post-submit (`apr_resume … matched=1`, emitted ONLY for
  `ret == 0`). `wait==true` callers sleep bounded in process context
  with the generation guard; a lone waiter whose wait expires OPENS
  the gate itself (`reason=timeout-no-up`) instead of giving up —
  the deadline never depends on another send.
- **Timer-owned deadline (PDR side)**: armed at notifier-transaction
  arrival (`notifier_arrival` marker, BEFORE the first APR send can
  occur), firing `fx3_e5d9_timed_open` in softirq with no traffic
  required; validated UP cancels it; audio_pd outage cancels it and
  funnels into the shared epoch event. The delay window (delay
  variant only) is a second timer: the gate stays closed through the
  window (CORE frames recorded + `-EAGAIN`), then opens with
  `reason=delay-elapsed` — the delayed arm demonstrably reaches CORE.
- **UP (replaces QRTR-parser + time latch)**: `pdr_interface` stamps
  arrival epoch + QRTR peer at the two validated-UP sites
  (listener-result UP + indication UP for `msm/adsp/audio_pd`,
  `QMI_RESULT_SUCCESS`, `curr_state_valid`, `state == 0x1FFFFFFF`,
  peer == connected notifier address). The glink entry validates edge
  (`lpass`), arrival generation (== current, else
  `audio_pd_up_stale`), path, state, and latches the sender on the
  first validated UP of the generation (later different senders →
  `audio_pd_up_sender_mismatch`), all under one spinlock, then opens
  the gate once (`apr_allow reason=remote-up`) or latches + arms the
  delay timer. Any SSR re-arms the gate, drops deferred records and
  the latched sender, bumps the generation, and wakes waiters
  (`ssr_reset` marker). Exactly four added exports + four added
  imports (observed via `nm -u` delta + `__versions` entries with
  matching CRCs `0x33a026b6/0x246980e9/0xae131471/0x1f0a2fb4` — proven
  on the in-session compile, identical across all three variants);
  every other export/import/CRC is pinned unchanged
  (`module_layout` CRC `0x0222dd63`, `this_module` 960).
- **Observables**: held frames log first-unread identity
  (op/token/len) + post-selection `avail_b` + `iid` + wait/stored;
  first frame logs on ATTEMPT with `tx_rc` + captured `mbox_rc` +
  `avail_a` + E5D1-formula `rpos`; `rxd_first`/`listener_first`
  correlation markers; `notifier_arrival`/`deadline_fire`/
  `delay_armed`/`delay_fire` timer markers; stale/mismatch/peer/drop
  guards. DSP-side IRQ dispatch after the mailbox submit is NOT
  observable from this layer — scored INCONCLUSIVE, never pass.
- **Zero new imports, zero params**: no `msleep`, no `module_param`,
  no `param_ops_*`, no new `#include`s in added code (gated
  `build.sh:74-86`); timeout arithmetic uses HZ directly.

## 6. Falsification run (required before promoting the hold)

Three arms from one source (RUNBOOK.md Phase F decision table, first
matching row wins); arms differ by one baked flag, never by firmware,
modules, or trace. Promoting the hold requires the release-decision +
resumed-caller evidence in the hold arm AND the control behaving as
predicted. Row 5 (delay-vs-zero) requires the SAME first-frame
identity on both arms; the delay must show post-UP CORE holds then a
`delay-elapsed` drain.

## 7. Same-boot acceptance records (all three, one boot)

- **(a) Mapper + QRTR**: ONE `pd-mapper` PID (mechanism-c helper,
  PPID 1, pinned as the single mapper owner) + QRTR locator service
  64 (`0x40`) + PDR notifier instance 74 + `ispdup=1` + class-main
  evidence, in E5D4 order (spawn → 0x40 → 74 → UP). Helper vs init
  ownership split recorded (helper stages firmware; init registers
  the service).
- **(b) audiopd handoff**: init-managed `/vendor/bin/adsprpcd
  audiopd` PID + fd (via `/proc`), `init_enter`
  (comm=adsprpcd), process-group TX→RX by ctx/session join,
  `retval=0`, `static_init_done proc=audiopd rc=0`. Kernel
  `pg_rx`/`q6core_rx` alone is necessary but NOT sufficient —
  correlate the userspace PID+fd or FAIL (b).
- **(c) Audio path**: loaded DLKM cohort (§8) + ALSA card + declared
  audio HAL instance + active route (re-done against staged DLKMs
  if the HAL opened early) + audible playback + REAL mic capture
  with the KNOWN stimulus (1 kHz sine, 80 dB SPL @ 10 cm, 3 s;
  expected WAV signature: stimulus-windowed RMS, 1 kHz ±2% peak
  ≥20 dB above floor, no clipping).

## 8. DLKM ownership + rebuild manifest (vendor stage, after daemon handoff)

- **APR vs GPR ownership (Kona)**. APR serves Kona ADSP audio IPC:
  transport `qcom_apr.ko` (in-tree msm-kernel driver, binds
  `qcom,apr-v2` under the lpass edge, domain 4, services 3/4/7/8 —
  in the ramdisk closure) + DSP-service `audio_apr.ko`
  (`apr_dlkm`, binds `qcom,msm-audio-apr` under the sound node —
  vendor stage). GPR (`gpr_dlkm.ko`, audio-kernel `ipc/Kbuild:204`,
  binds `qcom,gpr`) serves NOTHING on Kona and is DROPPED from the
  rebuild set with four-point written reason: (1) no `qcom,gpr`
  compatible or gpr-named node in E5D0 (3548 nodes) or E5D1 (3555
  nodes) raw DT (decoded in-session); (2) no GPR channel under any
  glink edge (adsp carries APR + FastRPC only); (3) `gpr_dlkm` in
  NEITHER the stock `init.target.rc` 28-name early-init list NOR the
  stock vendor `/lib/modules` set (41 modules, no gpr binary);
  (4) Kona ADSP IPC is APR (`apr_audio_svc`, `msm/adsp/audio_pd`).
  No `compatible="qcom,gpr"` is added anywhere; any GPR node in a
  candidate tree is REJECTED (negative C). If a future (non-Kona)
  tree needs GPR, that tree carries its own reviewed delta.
- **Exact 31-module manifest** (stock evidence, re-derived offline):
  the 28 early-init names from `vendor_meta/init.target.rc:43`
  (#else branch, `.../android-firststage-inputs-20261130/meta/init.target.rc`
  identical) ∩ Kona-applicable Kbuild outputs, plus the 3
  dep-closure modules proven by the stock `modules.dep` ELF walk
  below. Full mapping in Appendix C.
- **The 3 extra deps, proven by walk not assertion**: stock
  `vendor/lib/modules/modules.dep` edges (read in-session):
  `audio_machine_kona.ko: … audio_wcd9xxx.ko audio_mbhc.ko
  audio_swr_ctrl.ko …`; `audio_wcd938x.ko: … audio_wcd9xxx.ko
  audio_mbhc.ko …`; `audio_tx_macro.ko: … audio_swr_ctrl.ko …`
  (likewise rx/va/wsa macros). Hence `audio_mbhc`, `audio_swr_ctrl`,
  `audio_wcd9xxx` load although absent from the init list. The v4
  dep derivation for the rebuilt ramdisk pair uses the same
  walk discipline (provider map over pair + peer symvers + vmlinux;
  oracle-proven in `pack.py --self-test`).
- **ABI sizes**: stock vendor (4.19) `.gnu.linkonce.this_module`
  `0x380` (896) vs integration (5.15) `0x3c0` (960) — read in-session
  via llvm-readelf. Stock 896-ABI binaries must FAIL load on the
  integration kernel (sanity captured in the run log).
- Per module (reviewed staging run): `vermagic 5.15.197-…` match,
  `this_module` 960, `module_layout` CRC `0x0222dd63`, zero
  `__versions` mismatches/unresolved vs vmlinux + peers, signature
  acceptance, aliases resolve, no duplicate exports, driver
  ownership matches the DT node. Then per module: `insmod` return,
  driver bind/probe, deferred-probe resolution, exposed
  controls/PCMs; finish with the card name from
  `/proc/asound/cards`.

## 9. FastRPC evidence rules

Keep the carried `frpc-adsprpc.ko` per-PD/error counters and the full
first-audiopd-transaction markers (E5BQ/E5BV vocabulary:
`init_enter`, `pg_wait_*`, `attach_done`, `static_init_done`).
No global throttle that hides the first transaction, no
unrestricted per-write logging. Gate asserts the marker set
present and any `adsprpc_throttle`-class string absent.

## 10. Gates (offline, must ALL pass before any run)

- Base SHAs re-read from files at build time (E5D0 `e9207919…`,
  E5D1 `1748aed4…`, shared Image `94c4cc16…`, DTBO entry-0
  `568bfdda…`, helper `97eef80b…`, fstab `572fa747…` 11129 B);
  footer-aware unpack (bootconfig split BEFORE gunzip); existing
  r47 CPIO editor path; no `BUILD[pack]`; image at HERE; SHA entry
  written by the packer into SHA256SUMS.
- 93 modules / 93 `modules.load` entries (71 E5D0 order + 22 E5D1
  relative order); carried dep/alias lines spliced from donor;
  rebuilt dep lines regenerated from ELF (provider walk, oracle
  proven); 5 excluded lines purged; export collisions 0;
  `this_module != 960` 0; `__versions` mismatches/unresolved 0;
  load-order errors 0.
- Rebuilt-pair metadata: exactly four added EXPORTs
  (`fx3_e5d9_audio_pd_up`, `fx3_e5d9_get_gen`,
  `fx3_e5d9_ssr_event`, `fx3_e5d9_timed_open`) + four added IMPORTs
  observed via `nm -u` delta + `__versions` entries with matching
  CRCs `0x33a026b6/0x246980e9/0xae131471/0x1f0a2fb4`; glink adds
  ZERO imports; everything else pinned; modinfo carries NO
  `parm:`/`parmtype:` lines; UP literals present in the pdr ELF;
  per-variant baked arm string exact (and the other arm absent).
- Payload readback: reopen the emitted image and FAIL on ANY
  payload/order/ABI/metadata/effective-DT/helper discrepancy —
  Image/DTB(delta-applied)/bootconfig(`kernel.firmware_class.path =
  "/vendor/fi…"`)/footer/helper/fstab/init(ELF `7f454c46`)/early-adb
  as pinned; 20 carried modules byte-identical to E5D1; 2 rebuilt
  to the variant tree; CPIO order/metadata otherwise identical.
- Effective-DT gate (§4 allow-list + merged PAS/APR asserts + GPR
  absence) on raw AND DTBO-merged trees; DTB PASS conditional.
- Marker asserts: hold set present (with `avail_b`+`iid`,
  `tx_rc`+`mbox_rc`+`rpos`, matched/queued resume, remote-up/
  timeout-no-up/delay-elapsed, deadline/delay arm+fire,
  stale/sender-mismatch/peer-mismatch/drop guards, arm string);
  throttle/spam set absent (both modules + adsprpc); `msleep`/
  `param_ops`/`register_sender`/stale param names absent from both
  ELFs; delay code present only in the delay variant.
- `verify.sh --self-test` (footer split + closure + DTB gaps incl.
  no-GPR + editor round trip + DT readback round trip + dep-walk
  oracle + positive control + FOUR deliberately-broken-candidate
  negative tests A/B/C/D) PASS, proof in `offline-gate.txt`.
- `pack.py --verify` is the ONE candidate verifier (reused by
  `verify.sh`); candidate SHA checked against the image entry of
  SHA256SUMS; an existing image is verified, never rejected for
  existing; dep/alias recomputed identically (no skipping).

## 11. Risks

1. **PAS DT port breadth**: unchanged from v3 (same delta, same
   validator + merged asserts). The delta — not the ramdisk — is the
   first suspect if the PAS node misbehaves (RUNBOOK.md Phase 1
   missing-`gate=start` line).
2. **Intent held across the wait**: the wait path keeps the selected
   intent marked in-use for the bounded, interruptible,
   SSR-guarded wait (≤30 s). Pre-UP traffic on `apr_audio_svc` is
   sparse; CORE callers never hold intents (release + `-EAGAIN`).
   If intent exhaustion ever appears, it surfaces as `-EBUSY`
   before the hold with the `avail_b`/`iid` evidence attached.
3. **`qcom_q6v5` `mdmreason_set` import** drags `oplus_mdmrst.ko`
   into the audio image (unavailable from vmlinux). Unchanged from
   v3; flagged for source-level decoupling in a later line.
4. **Compile-time arms**: falsification arms are separate pinned
   builds (no runtime knob — the price of the no-new-imports P0).
   The runner must boot the arm matching the run plan; the
   `gate=start` arm string + image filename + SHA entry triple-check
   this. Booting the wrong variant fails the run setup, loudly.
5. **Delay default OFF**: zero-delay hold is the default; the delay
   variant exists ONLY for the matched §6 row-5 proof.
6. **Vendor source drift** (v1 §9.5 retained): `audio-kernel`
   tracks a newer tree; Kona machine-driver compatibility is a
   build-time audit item, and the card-name + asound check is the
   acceptance. `audio_apr.ko` (`apr_dlkm`) source is not in this
   audio-kernel snapshot — its rebuild resolves to the Kona audio
   tree at staging time; the ramdisk carries only the transport
   `qcom_apr.ko`.
7. **Display line independence**: E5D0 DTB otherwise untouched;
   display verification uses ADB/logcat, never the screen.

## 12. What this spec does NOT do

No image shipped, no phone operation, no commit/push, no vendor
partition write, no kernel Image change, no display change, no
indication-path investigation. `ALLOW_RUN` authorizes NO boot — and
requires the overnight E5D9 candidate to be cleared back to stock
#155 first.

## 13. Session verification ledger (what was actually executed)

All green, this session, offline only (no phone, no commit):

- `build.sh --self-test`: patch dry-runs onto
  pristine+E5BV+E5C7+E5C9, Kbuild -D arm selection, no-new-import
  gates on added code, literal + entry asserts, ELF checker
  soundness on the donor pair (exports/CRC/`nm -u`/`__versions`/
  parm absence) — PASS (proof in `offline-gate.txt`).
- Real `build.sh --full`: three variants (hold/delay/bypass) × two
  modules + provenance builds, all with pinned clang-r450784e
  against the configured `msm-kernel` tree at
  `O=out/kona-thinlto/msm-kernel`; per-variant ELF audit (+4
  exports/+4 imports, `nm -u` deltas, `__versions` CRCs
  `0x33a026b6/0x246980e9/0xae131471/0x1f0a2fb4` identical across
  variants, zero new glink imports, no parm/par-type, vermagic
  5.15.197, this_module 960, baked arm + delay markers per
  variant) — PASS. The full log + built `.ko` + `Module.symvers.*`
  + `nm -u` outputs are preserved under `work/` (Appendix D).
  The compile caught and fixed three real defects pre-final
  (C comment `*/` terminator, unclosed record block, `-Werror`
  unused symbols in the bypass arm) plus one build-system defect
  with audit impact: explicit `.ko` make targets stop after
  MODPOST and never relink — the shipped build uses a full
  `modules` build so the `.ko` files always match the sources
  (v3's compile claim likely suffered the same staleness; v4
  preserves the artifacts that prove otherwise).
- `pack.py --self-test`: footer split, 71+22=93 closure, DTB gaps
  (APR children / edge labels / PAS compatibles / no-GPR on both
  bases), real editor round trip, real DT readback round trip
  (delta + decode-equality + effective bindings + merged PAS/APR
  asserts + GPR absence), ELF dep-walk oracle (donor lines derived
  from ELF alone), well-formed 93-module positive control
  ACCEPTED, undelta'd-DTB negative A REJECTED, 92-entry-load
  negative B REJECTED, GPR-without-compatible negative C
  REJECTED, changed-cmdline negative D1 + changed-`/init`
  negative D2 REJECTED — PASS (proof in `offline-gate.txt`).
- `verify.sh --self-test`: files + SHAs + editor path + BUILD keys
  + pins + GPR/no-import gates + both self-tests green + per-variant
  candidate verdicts/skips — PASS.

## Appendix A — closure derivation (reproducible)

```
seeds (11): qcom_glink[.ko] qcom_glink_smem qcom_glink_spss glink_probe
  qrtr qrtr-smd qmi_helpers qcom_sysmon pdr_interface frpc-adsprpc q6core
ELF-undef ∩ donor-ksymtab, transitively closed  ==  donor-modules.dep
closed over seeds  ==  23 paths
  in E5D0 base (7): mem_buf_dev minidump qcom-scm qcom_ipc_logging
    secure_buffer smem socinfo
  missing (16 = 11 seeds + 5): qcom_aoss qcom_apr
    qcom_ramdump qcom_smd rproc_qcom_common  →  87 subtotal
PAS binding (DT qcom,kona-adsp-pas + E5D4 init-load/bind, +4):
  qcom_q6v5 qcom_q6v5_pas qcom_pil_info oplus_mdmrst
DT binding (+2): qcom_ipcc (glink mbox parent phandle 0x89),
  smp2p (smp2p-adsp edge, boot-evidence carried; 92-path retired)
excluded (5): msm_qmp q6dsp-common q6afe q6asm q6adm
total: 71 + 22 = 93;  modules.load = E5D0-71 in order, then the 22
in E5D1 relative order (62,63,64,66–84).
```

## Appendix B — patch inventory (all verified at spec time)

- `src/qcom_glink_native-e5d9.patch` — v4 diagnostic hold (§5):
  shared epoch + UP/timed-open/SSR-event/get-gen exports + sender
  latch + post-selection hold branch (intent release, waiter with
  expiry-opener) + post-submit attempt/resume observables (mailbox
  rc capture) + rxd/listener/armed/start markers + early-SSR hook.
  Applies `patch --fuzz=0 -p1` onto pristine+E5BV+E5C7+E5C9 AND
  compile-verified in-session for all three `-D` variants (see §13).
- `src/pdr_interface-e5d9.patch` — validated-UP hook v4: arrival
  epoch + QRTR peer stamping, timer-owned deadline + delay timers,
  outage funnel, admission re-validation (6 hook sites, same
  compile verification).
- `src/audio.Kbuild` — builds exactly `qcom_glink.ko` +
  `pdr_interface.ko` with `-D` arm/timing selection (no params,
  no self-dependency).
- Consumed reviewed inputs: E5BV `qcom_glink_native.patch` +
  `pdr_interface.patch`, E5C7/E5C9 glink + pdr patches (from the
  E5D4 review dir, committed), peer symvers from E5BQ.

## Appendix C — DLKM manifest (stock evidence + Kbuild outputs)

28 early-init names (`vendor_meta/init.target.rc:43`, identical copy
at `android-firststage-inputs-20261130/meta/init.target.rc:43`):

| # | stock name | Kbuild output (Kona) | role |
|---|---|---|---|
| 1 | audio_q6_pdr | `q6_pdr_dlkm.o ← audio_pdr.o` (`dsp/Kbuild:166,249`) | PD restart tracking |
| 2 | audio_q6_notifier | `q6_notifier_dlkm.o` (`dsp/Kbuild:169-172,≈255`) | SSR notifier |
| 3 | audio_snd_event | `snd_event_dlkm.o ← snd_event.o` (`soc/Kbuild:168,224`) | sound events |
| 4 | audio_apr | `apr_dlkm` (binds `qcom,msm-audio-apr`; source = Kona audio tree, not in this snapshot — §11.6) | DSP-service APR |
| 5 | audio_adsp_loader | `adsp_loader_dlkm.o ← adsp-loader.o` (`dsp/Kbuild:162,246`) | ADSP image loader |
| 6 | audio_q6 | `q6_dlkm.o ← msm-audio-event-notify.o + q6_init.o` (`dsp/Kbuild:143-150,240`) | QDSP6 core |
| 7 | audio_native | asoc native (Kona machine support) | native I/O |
| 8 | audio_usf | asoc USF (ultrasound) | sensors path |
| 9 | audio_pinctrl_wcd | `pinctrl_wcd_dlkm.o ← pinctrl-wcd.o` (`soc/Kbuild:143,215`) | WCD pinctrl |
| 10 | audio_pinctrl_lpi | `pinctrl_lpi_dlkm.o ← pinctrl-lpi.o` (`soc/Kbuild:149,218`) | LPI pinctrl |
| 11 | audio_swr | `swr_dlkm.o ← regmap-swr.o + soundwire.o` (`soc/Kbuild:163-164,221`) | SoundWire core |
| 12 | audio_platform | `platform_dlkm.o` (`asoc/Kbuild`, `CONFIG_SND_SOC_QDSP6V2`) | ASoC platform |
| 13 | audio_hdmi | `hdmi_dlkm.o` (`asoc/codecs/Kbuild`, `CONFIG_SND_SOC_MSM_HDMI_CODEC_RX`) | HDMI codec |
| 14 | audio_stub | `stub_dlkm.o` (`asoc/codecs/Kbuild`, `CONFIG_SND_SOC_MSM_STUB`) | stub codec |
| 15 | audio_wcd_core | `wcd_core_dlkm.o` (`asoc/codecs/Kbuild`, `CONFIG_WCD9XXX_CODEC_CORE_V2`) | WCD core |
| 16 | audio_wsa881x | `wsa881x_dlkm.o` (`asoc/codecs/Kbuild`) | WSA881x amp |
| 17 | audio_bolero_cdc | `bolero_cdc_dlkm.o` (`asoc/codecs/Kbuild`, `CONFIG_SND_SOC_BOLERO`) | Bolero CDC |
| 18 | audio_wsa_macro | `wsa_macro_dlkm.o` (`asoc/codecs/Kbuild`, `CONFIG_WSA_MACRO`) | WSA macro |
| 19 | audio_va_macro | `va_macro_dlkm.o` (`asoc/codecs/Kbuild`, `CONFIG_VA_MACRO`) | VA macro |
| 20 | audio_rx_macro | `rx_macro_dlkm.o` (`asoc/codecs/Kbuild`, `CONFIG_RX_MACRO`) | RX macro |
| 21 | audio_tx_macro | `tx_macro_dlkm.o` (`asoc/codecs/Kbuild`, `CONFIG_TX_MACRO`) | TX macro |
| 22 | audio_wcd938x | `wcd938x_dlkm.o` (`asoc/codecs/Kbuild`, `CONFIG_SND_SOC_WCD938X`) | WCD938x codec |
| 23 | audio_wcd938x_slave | `wcd938x_slave_dlkm.o` (`CONFIG_SND_SOC_WCD938X_SLAVE`) | WCD938x slave |
| 24 | audio_extend | `oplus_audio_extend` (oplus mk, Kona-relevant set) | OPlus extend |
| 25 | audio_machine_kona | `machine_dlkm.o` (`asoc/Kbuild`, `CONFIG_SND_SOC_KONA`) | Kona machine |
| 26 | audio_max98937 | oplus/codec Max98937 amp | speaker amp |
| 27 | audio_tfa98xx-v6 | `oplus_audio_tfa98xx_v6` (oplus mk) | TFA amp |
| 28 | audio_ak4376 | oplus/codec AK4376 DAC | headset DAC |

3 dep-closure extras (present in stock `vendor/lib/modules/`, absent
from the init list, proven by the stock `modules.dep` walk in §8):
`audio_mbhc` (`mbhc_dlkm.o`, `CONFIG_SND_SOC_WCD_MBHC`),
`audio_swr_ctrl` (`swr_ctrl_dlkm.o ← swr-wcd-ctrl.o +
swr-mstr-ctrl.o`, `soc/Kbuild:154-159,227-228`),
`audio_wcd9xxx` (`wcd9xxx_dlkm.o`, `CONFIG_SND_SOC_WCD9XXX_V2`).
Total staged: 31. Separate outputs called out by the brief:
`q6_pdr_dlkm` (`audio_pdr.o`), `spf_core_dlkm` (`spf-core.o` [+
`digital-cdc-rsc-mgr.o`], `dsp/Kbuild:174,252`), `audio_prm_dlkm`
(`audio_prm.o`, `dsp/Kbuild:177-178,257-258`) — SPF/PRM pieces the
init list pulls via `audio_q6` deps. DROPPED: `gpr_dlkm.o`
(`ipc/Kbuild:204-205`, `CONFIG_MSM_QDSP6_GPR_RPMSG`) — §8 reason.

## Appendix D — work/ inventory (compile evidence, git-ignored, local only)

Preserved by the in-session `build.sh --full` (Appendix: every file
below exists locally; `work/` is ignored via `.gitignore`
`fx3_device_analysis/*/work/`):

- `logs/audio-provenance-hold|delay|bypass.log` — provenance builds
  (pristine+E5BV stack asserts) per variant.
- `logs/audio-e5d9-hold|delay|bypass.log` — FULL variant build logs
  (CC/AR/LTO/MODPOST/LD/BTF lines for the final link).
- `logs/build.log` — build completion marker.
- `audio-build-hold|delay|bypass/` — per-variant build trees
  (patched sources + objects + `Module.symvers`).
- `variants/hold|delay|bypass/qcom_glink.ko` — final hold/delay/
  bypass GLINK binaries (1055408/1055416/1038208 B).
- `variants/hold|delay|bypass/pdr_interface.ko` — final PDR
  binaries (272112/275184/272120 B).
- `variants/hold|delay|bypass/Module.symvers` — per-variant export maps
  (the +4 CRC source of truth).
- `nm-u.qcom_glink.hold|delay|bypass.txt`,
  `nm-u.pdr_interface.hold|delay|bypass.txt` — sorted undefined
  symbols per binary (the zero-new-import proof).
- `fx3-drm-test` — carried helper staged for packing.
- `base.cpio.gz`, `e5d9.cpio.gz`, `e5d9-initrd.gz`,
  `e5d9-naked.cpio.gz` (pre-bootconfig ramdisk for the offline ABI
  gate), `modules.load`, `modules.dep`, `modules.alias`,
  `transplant.json` — pack working files (variant-independent
  contents; regenerated per run).
- `selftest-*`, `dt/`, `verify-dt/`, `selftest-dt/`,
  `_old/new_*.ko`, `fdt-host/` — pack self-test + verify artifacts.

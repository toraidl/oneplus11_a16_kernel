# E5D9-audio integration spec v3 (offline-first + validated-UP hold + falsification-gated)

Offline spec only. No phone boot, reboot, flash, fastboot, partition
write, commit or push was performed or is authorized by this package.
No image was built: this directory is an analysis + rebuild plan, and
its scripts are the executable form of that plan for a future reviewed
run. All three scripts are green on `--self-test` (proof recorded in
`offline-gate.txt`); the negative tests prove the verifier rejects
broken candidates.

v3 supersedes the v2 spec
(`fx3_device_analysis/review-e5d6-audio-integration-20261203/`, intact
and unmodified) in place. v2's verdict from the independent Sol
re-audit — **NO-GO on ce915b877, six FAILs** — is implemented below as
six build-blocking fixes, not re-litigated. Nothing is carried forward
on trust: every count, hash, DT value, and order in this file was
re-derived offline from the donor images and sources in this session.

## 1. Mandate, lineage, and what v2 got wrong

Audio line **E5D9-audio** (this dir). Display E5D6
(`review-e5d6-display-prod-20261203`) is a separate line and is never
touched by this package. Base kernel Image `94c4cc16…` shared with the
E5D0/E5D1/E5D4 lines.

Sol re-audit verdicts on v2 (all six fixed in v3; each row cites the
v3 file:line that implements the fix):

| # | v2 FAIL (Sol) | v3 fix (§, file:line) |
|---|---|---|
| 1 | Closure: dropping to 92 (smp2p) UNSOUND; PAS needs IRQ phandle 0x93 + stop SMEM state; `qcom_q6v5` `mdmreason_set` import unresolved | Keep **93**; DT port gives PAS the donor short IRQ names (`qcom_q6v5_init` looks up `wdog/fatal/ready/handover/stop-ack`, `qcom_q6v5.c:613` ff.) resolving to slave-kernel phandle **0x93**, and `stop` SMEM state (`qcom_smem_state_get("stop")`, `qcom_q6v5.c:679`); `oplus_mdmrst.ko` stays (vmlinux has no `mdmreason_set`, `qcom_q6v5.c:61` is `extern`). 5 exclusions stay (§3; `pack.py:77`, `src/audio.Kbuild:1-5` carries no PIL driver) |
| 2 | DTB P0: missing donor LPASS binding properties + edge label; effective check read `qcom,glink-channels` on the parent edge; byte-identical claim unsound | Port donor LPASS node + edge label `adsp`→`lpass` (driver reads `label` into `glink->name`, `qcom_glink_native.c:2476`; hold keys on `lpass`); APR domain 4 + services 3/4/7/8 kept. Effective check reads the APR **CHILD** (`pack.py:322,348`). Exact values + phandle targets (IPCC 0x89, slave-kernel 0x93) asserted raw AND merged; 3 FastRPC channel nodes + compute node + sound refs validated; decode-equality replaces byte-identity (§4; `pack.py:217-402`) |
| 3 | Hold P0 retry/timeout + P1 SSR: CORE `!wait` path (spinlock `rpmsg_trysend`, `apr.c:50`) can never emit `apr_resume`; timeout requires an already-open gate; UP/SSR unserialized | Readiness retry in the actual producer path: hold sits in `__qcom_glink_send` (every APR frame traverses it); `!wait` producers get caller-driven retry matched by identity (`apr_resume … matched=1`, `src/qcom_glink_native-e5d9.patch:414,421`); wait path sleeps bounded in process context. Timeout **opens** the gate (`fx3_e5d9_timeout_open`, patch:266). UP takes edge+generation+sender (`fx3_e5d9_audio_pd_up`, patch:208) serialized vs SSR under one spinlock; delay stays 0; no sleeper-bypass; listener matcher correlation-only (§5) |
| 4 | Falsification P1: no matched hold-bypass; `defer_ms=0` falls back to timeout; rows lack first-unread/rpos/mailbox observables; DSP-IRQ scored as pass | One explicit bypass knob (`fx3_e5d9_hold_bypass`, default OFF, patch:118) with IDENTICAL instrumentation both arms; `defer_ms=0` → immediate `-EAGAIN` with `reason=defer-disabled` (patch:451), never a timeout fallback. Rows log first-unread identity + `avail_b` FIFO proxy + `tx_rc` mailbox submit rc; DSP-IRQ/dispatch marked unobservable → missing evidence scores INCONCLUSIVE, not pass. Row 4 needs an APR caller; row 5 needs a matched 0-vs-delayed comparison (§6, RUNBOOK.md Phase F) |
| 5 | Acceptance P1 + DLKM: mapper ownership unpinned; FastRPC/userspace handoff vague; 28+3 stock set + Kona map + per-module ABI + real ALSA/HAL/mic evidence missing | (a) mapper PID+PPID+0x40 svc+instance 74+ispdup=1+class-main with ONE pinned owner; (b) FastRPC PID+fd, ctx→session join, `retval=0` + `static_init_done proc=audiopd rc=0`, kernel-APR-reply requirement dropped; (c) 28 init-list names + 3 deps confirmed, Kona GPR/SPF ownership map, per-module ABI/vermagic/960/CRC/signature/bind/deferred-probe, load cohort → ALSA card → HAL → route → playback + REAL mic capture, staged BEFORE HAL acceptance, 896-ABI rejection (§7-8, RUNBOOK.md Phases 2-3) |
| 6 | Packer/verifier P0: no literal emission assert; CRC-map PDR-import assertion; MODDIR-prefixed root files; work/ output; REPORT-first-line SHA; verify rejects existing image; PDR Kbuild self-dep; duplicated verifier; no round-trip/negative tests | `build.sh:71-72` asserts the literal is EMITTED BY THE PATCH and `build.sh:121-180` asserts it in the ELF; import delta via `nm -u` + `__versions` (`pack.py:404-462`, `build.sh:89-119`); `root_key` vs `mod_key` (`pack.py:99-110`); `IMAGE = HERE/…` (`pack.py:41`); SHA vs image entry (`pack.py:862-875`); existing image is verified, never rejected (`verify.sh:74-81`); self-dep dropped (`src/audio.Kbuild:1-5`); ONE verifier (`pack.py:633`); real editor + DT round trips + positive control + two negative tests (`pack.py:699-845`) |

## 2. What the prior runs proved (read-only, fixed points)

- **E5D4 run 1** (`review-e5d4-audio-glinkhold-20261203/RUN-1-FINDING.md`,
  image `bd3a90ce…`): QMI-first ordering works end to end —
  `gate=start` 6.8709 s, 5× `apr_hold`, `listener_match txn=0`
  6.9670 s, `pdr_listener_result result=0 … state=0x1FFFFFFF
  origin=remote`, `pdr_state … UP ispdup=1`, `apr_allow
  reason=listener+6s` 17.1307 s, post-gate APR CORE answered `rc=0`.
  M1 (kernel ordering) is CLOSED. E5D4 is NOT a full-boot image
  (audio-diagnostic ramdisk lineage; vold/keystore2 stall blocks
  class main) and is not the runtime base.
- **E5D4 boot evidence reused by v3**: init loads modules in
  `modules.load` order; `qcom_q6v5.ko` + `qcom_q6v5_pas.ko` bind
  `17300000.qcom,lpass` (compatible `qcom,kona-adsp-pas`) at ~2.71 s;
  `remoteproc0: … is now up` at 6.87 s. Any image without the PAS
  stack cannot boot ADSP — hard functional floor (§3). On the E5D0
  base DTB the PAS node is `qcom,pil-tz-generic` with unresolvable
  IRQ names and a wrong SMEM state name: the v3 DT delta (§4)
  repairs exactly this, verified against the donor decode.
- **E5D0 run 2/3** (`review-e5d0-kgsl-full-20261203/RUN-*-FINDING.md`,
  image `e9207919…`): full-boot lineage — TEE/DRM/KGSL present,
  `keystore2` AIDL found, `/data` mounted, `vold`/`zygote`/
  `system_server` start. Integration base. DTB `b38ae4b5…`
  (display/GPU lineage) is kept except the reviewed LPASS+APR delta
  (§4). E5D0 ramdisk: 71 modules, zero audio transport.
- **E5D1 run 1** (`review-e5d1-audio-fifo-20261203/`): rpos frozen at
  exactly 1480 = start of the first unread APR CORE frame; IPCRTR
  NEW_SERVER + all 3 listener TX sit behind that APR frame in the
  shared FIFO. The hold therefore stays at the GLINK layer, keyed to
  the first listener frame actually entering the FIFO.
- **E5D3 run 1**: inconclusive by evidence loss (sscrpcd FastRPC
  storm overwrote 0–15.6 s). Storm root-caused (INIT_ATTACH_SENSORS
  to `msm/adsp/sensor_pd`, DSP retval=-1, 1905 attach/release
  cycles). Lesson for v3: the falsification matrix (§6) requires the
  first-missing-stage line on every row — lost evidence can never
  score a pass.
- **E5BH** (`review-e5bh-kona-audio-20261203/pack.py`): precedent for
  footer-aware unpack, CPIO editor reuse, and reopen-and-FAIL
  readback gates.
- **E5BQ** (`review-e5bq-audio-pd-20261203/`): stock read-only daemon
  evidence (adsprpcd + adsprpcd audiopd, init-managed, class main,
  poll-blocked healthy) and the FastRPC/PD marker vocabulary the
  acceptance records reuse.

## 3. Offline first: the 93-module closure (re-derived, not declared)

Method (all run offline in this session; `pack.py --self-test`
re-derives the closure every run, `pack.py:694-697`):

1. **Seeds (11)**: the audio transport set —
   `qcom_glink.ko qcom_glink_smem.ko qcom_glink_spss.ko
   glink_probe.ko qrtr.ko qrtr-smd.ko qmi_helpers.ko qcom_sysmon.ko
   pdr_interface.ko frpc-adsprpc.ko q6core.ko`.
2. **ELF import closure**: undefined symbols of the seeds resolved
   against the donor ramdisk `__ksymtab` export map
   (llvm-nm), closed transitively. Result: 23 paths.
3. **Donor `modules.dep` closure** of the same seeds (bare-name keys):
   identical 23 paths. Two independent methods agree.
4. Of the 23, 7 are already in the E5D0 base (`mem_buf_dev.ko`,
   `minidump.ko`, `qcom-scm.ko`, `qcom_ipc_logging.ko`,
   `secure_buffer.ko`, `smem.ko`, `socinfo.ko`). Missing: **16**.
   71 + 16 = **87 — the transport subtotal**.
5. **PAS driver stack (+4, DT binding + boot evidence)**: the 87-set
   cannot boot ADSP — nothing in it binds
   `/soc/qcom,lpass@17300000` once the DT carries the donor
   compatible (see §4; on the unpatched E5D0 tree the node binds
   nothing in the 93-set either — a dead PIL node). E5D4 dmesg
   proves init loads `qcom_q6v5.ko` + `qcom_q6v5_pas.ko` and the PAS
   driver binds lpass before `remoteproc0 … is now up`. Dep/ELF
   closure of the PAS pair adds `qcom_pil_info.ko` +
   `oplus_mdmrst.ko` (`qcom_q6v5.ko` imports `mdmreason_set`,
   `qcom_q6v5.c:61` `extern`, exported only by `oplus_mdmrst.ko`,
   not by vmlinux — hard gate requirement, not optional).
6. **DT-binding set (+2)**: `/soc/qcom,glink/adsp` carries
   `mboxes`/`interrupt-parent` = phandle `0x89` =
   `/soc/qcom,ipcc@408000` (compatible `qcom,ipcc`) → driver
   `qcom_ipcc.ko` (mailbox core is built-in, the controller is not;
   donor alias `of:N*T*Cqcom,ipcc` confirms). Without it no GLINK
   lpass mailbox resolves and the edge can never probe — hard
   requirement. `/soc/qcom,smp2p-adsp` (compatible `qcom,smp2p`,
   donor alias confirms) → `smp2p.ko`: loaded in every green audio
   boot, referenced by the audio pinctrl graph; **kept** (the
   drop-to-92 path is UNSOUND per the audit: the PAS IRQs resolve
   through the slave-kernel interrupt controller at phandle 0x93,
   `pack.py:330-341`, and smp2p is boot-evidence-carried — §11
   risk 2 retired into a surveyed constraint).
7. **Explicitly excluded** (5 of the 27 E5D1-only modules, with
   reasons recorded, never silently dropped): `msm_qmp.ko` (modem
   SSR, no audio binding); `q6dsp-common.ko`, `q6afe.ko`, `q6asm.ko`,
   `q6adm.ko` (APR DSP services — owned by the vendor DLKM rebuild
   from `audio-kernel`, §7; the ramdisk keeps only `q6core.ko`, the
   M1-proven set). `pack.py:64-80` pins the set; `splice_lists`
   (`pack.py:681-696`) asserts none leaks into `modules.dep`.

**Final: 71 (E5D0 order preserved) + 22 (E5D1 relative order) = 93.**
The 22 in E5D1 `modules.load` index order (62–64, 66–84 skipping
excluded 65/85–88): `qcom_ipcc.ko smp2p.ko qcom_aoss.ko qcom_smd.ko
qcom_glink.ko qcom_glink_smem.ko qcom_glink_spss.ko
rproc_qcom_common.ko glink_probe.ko qrtr.ko qrtr-smd.ko
qmi_helpers.ko qcom_sysmon.ko qcom_pil_info.ko qcom_ramdump.ko
oplus_mdmrst.ko qcom_q6v5.ko qcom_q6v5_pas.ko pdr_interface.ko
frpc-adsprpc.ko qcom_apr.ko q6core.ko`. E5D0's 71 order is a
subsequence of E5D1's 98 order, so appending the 22 in E5D1 relative
order preserves every provider-before-consumer edge from the proven
boot. `modules.dep`/`modules.alias` are spliced from donor lines for
the 22 (both bases use bare-name left-hand sides); the gate FAILs if
any of the 22 is missing or any excluded line leaks in.

ELF names before count: the gate asserts the exact 22-name set first;
the numbers (93/22/87) are consequences, re-checked at build time.

## 4. Reviewed LPASS+APR DT delta (donor parity, decode-validated)

Verified offline: E5D0 DTB (`b38ae4b5…`, 575725 B) vs E5D1 DTB
(`8292b299…`, 575091 B), re-derived in this session
(`pack.py --self-test` DTB lines). Deltas found by full-tree decode
comparison — and ONLY these exist between the trees on the audio
path:

1. **LPASS edge label**: E5D0 `adsp`, donor `lpass`. The native
   driver reads `label` into `glink->name`
   (`qcom_glink_native.c:2476`); the hold keys on `lpass`. On the
   unpatched tree the hold could never match — the v3 delta ports
   the donor label (`pack.py` edit 1, `DONOR`-parity text). Scoped
   by anchor (`qcom,glink-label = "lpass"` follows it); the dsps-edge
   label difference (`slpi` vs `dsps`) is surveyed but out of scope.
2. **LPASS/PAS node** (`/soc/qcom,lpass@17300000`): E5D0 carries the
   PIL lineage (`compatible = qcom,pil-tz-generic`,
   `interrupt-names = qcom,wdog/qcom,err-fatal/qcom,proxy-unvote/
   qcom,err-ready/qcom,stop-ack`,
   `qcom,smem-state-names = qcom,force-stop`, plus `mboxes`,
   `mbox-names`, `qcom,signal-aop`). Donor carries
   `compatible = qcom,kona-adsp-pas`,
   `interrupt-names = wdog/fatal/handover/ready/stop-ack`,
   `qcom,smem-state-names = stop`, plus `reg-names` and
   `vdd_cx/uV-uA` / `vdd_mx/uV-uA`. The port is functionally
   required, not cosmetic: `qcom_q6v5_init` resolves its five IRQs
   by the SHORT names (`qcom_q6v5.c:613-677`; every E5D0 name
   misses → all five `platform_get_irq_byname` fail) and acquires
   the stop state with `qcom_smem_state_get("stop")`
   (`qcom_q6v5.c:679`; `qcom,force-stop` misses → "failed to
   acquire stop state"). The `interrupts-extended` (phandle 0x93
   slave-kernel targets) is identical in both trees and is kept.
   PIL leftovers absent from the donor are deleted. Pinned donor
   text: `pack.py:174-203` (`DONOR_LPASS_BODY`), cross-checked
   property-by-property against the live donor decode at build time
   (`pack.py:280-283`).
3. **APR node** (`…/qcom,apr_tal_rpmsg`): E5D0 carries only
   `qcom,glink-channels = "apr_audio_svc"` + intents. The delta adds
   `compatible = qcom,apr-v2`, `qcom,apr-domain = 4`,
   `#address-cells = 1`, `#size-cells = 0` and the four
   service children `@3=q6core @4=q6afe @7=q6asm @8=q6adm`
   (pinned donor text `pack.py:206-232`, `DONOR_APR_BODY`).

Application is DTS text surgery (decompile → exact-count edits →
recompile, `pack.py:217-273`), NOT fdtput, because the PAS port
deletes three properties. Validation (`pack.py:275-402`,
`validate_dt`): pinned bodies must decode to the donor's live
nodes; the edge label must be `lpass`; `qcom,glink-channels` is read
on the APR **CHILD** (`pack.py:285,322`) while asserting the parent
edge never sprouts it; the 4 service children are exact; PAS/IRQ
(`interrupt-names`, slave-kernel 0x93 in `interrupts-extended`) /
SMEM (`stop`, stop-state extent) values are exact; PIL leftovers are
gone; every non-allow-listed path decodes identical to base
(decode-equality — byte-identity is NOT claimed: a recompile moves
sizes/offsets); the same delta is re-checked on the stock-DTBO
entry-0 merged trees with the binding set (PAS compatible/pas-id/
firmware/memory-region, GLINK mboxes==IPCC 0x89 + interrupt-parent
0x89 + interrupts, 3 FastRPC channel nodes + compute node identical
to donor, sound `qcom,model = kona-mtp-snd-card` + `msm-lsm-client`
+ `bolero_codec` refs — the model string exists ONLY on the
effective tree; asserting it raw was a v2 defect).

DTB size change is recorded, not asserted (`dtb-delta.diff` is
informational).

## 5. Diagnostic hold v3 (production direction)

Rebuilt modules: **2** — `qcom_glink.ko` (hold) +
`pdr_interface.ko` (validated-UP hook + sender registration).
The other 20 additions are carried byte-identical from the E5D1
ramdisk. Dropped from the default path, all verified absent by
gate: E5D4 fifo/rxd trace-throttle blocks, channel-ID caches,
adsprpc throttle, E5D1 per-write `fifo_tx`/`intent_sel`/
`intent_dsp`/`rx_done_raw` spam (a selectable bounded first-frame
FIFO+mailbox trace remains behind
`fx3_e5d9_first_frame_trace=0` default OFF, one-shot),
E5D3 q6core timer hunks (`q6core.ko` carried byte-identical from
E5D1).

- **Hold position (the actual producer path)**: LPASS +
  `apr_audio_svc` DATA is deferred BEFORE intent selection/FIFO
  write in `__qcom_glink_send` — the function every APR producer
  traverses (`apr_send_pkt` runs atomic under the APR svc spinlock,
  `apr.c:57-66`, and calls `rpmsg_trysend` → `qcom_glink_trysend`
  → `__qcom_glink_send(wait=false)`; the full design rationale is the
  comment block at the top of `src/qcom_glink_native-e5d9.patch`
  (patch:18-115)).

- **Kept from E5D4**: the LPASS/`apr_audio_svc` pre-intent-check
  position, the proven QRTR/QMI listener offsets (bytes 0–39, msg
  `0x20`, path `msm/adsp/audio_pd`) as **correlation-only**
  (`listener_first`, one-shot), first-held-APR decode (`apr_hold`,
  first 8 + count, now with `avail_b` + `wait`), first-RX_DONE
  correlation (`rxd_first`, one-shot), gate `start`/`armed`
  markers (now carrying the `bypass` flag so both arms log the same
  marker set).
- **Release (replaces QRTR-parser + time latch)**: `pdr_interface`
  calls `fx3_e5d9_audio_pd_up(edge, gen, path, state, sender)` at
  its two validated-UP sites — listener-result UP and indack UP for
  `msm/adsp/audio_pd` (`QMI_RESULT_SUCCESS`, `curr_state_valid`,
  `state == 0x1FFFFFFF`). The glink entry validates edge (`lpass`),
  generation (== current, else `audio_pd_up_stale`), path, state,
  and sender (== registered notifier, else
  `audio_pd_up_sender_mismatch`) again, all serialized with SSR
  re-arm under one spinlock, then opens the gate once (`apr_allow
  reason=remote-up`). Exactly two added exports + two added imports
  (observed via `nm -u` delta + `__versions` entries with matching
  CRCs — proven on the in-session compile: pdr `__versions`
  `0x6ad6a53a/0x97c6752a` equal glink's export CRCs); every other
  export/import/CRC is pinned unchanged vs E5D1 (`module_layout`
  CRC `0x0222dd63`, `this_module` 960).
- **Deferred APR with actual retry**: held process-context callers
  (`wait==true`) wait on the gate (bounded `fx3_e5d9_defer_ms`,
  default 30000, interruptible, SSR-generation-guarded) then proceed
  down the normal intent/FIFO path — the readiness retry happens in
  process context. `!wait`/atomic callers (every CORE send) keep
  `-EAGAIN` (E5D4-proven contract); their retry is caller-driven
  and matched by identity on re-send through the open gate
  (`apr_resume … matched=1`) — the v2 defect (resume only on the
  unreachable wait path) is gone. `fx3_e5d9_defer_ms=0` disables the
  sleep entirely (`reason=defer-disabled`), never falls back to the
  timeout value. Give-up and timeout paths emit explicit markers
  and return `-EAGAIN`; nothing fails silently.
- **Timeout + SSR explicit**: no UP within `fx3_e5d9_timeout_ms`
  (default 30000; 0 disables) OPENS the gate with
  `reason=timeout-no-up` (FAIL evidence, never silent). Any SSR
  notification re-arms the gate, drops deferred records and the
  registered sender, bumps the generation, and requires fresh UP
  validation (`ssr_reset` marker).
- **6s delay**: parameter `fx3_e5d9_up_delay_ms`, default 0 (OFF),
  applied only on the wait path after the gate opens. Enabled ONLY
  if the matched falsification run (§6) proves remote-UP alone
  insufficient. Its presence in the code is not authorization to
  use it.
- **Bypass (falsification control)**: `fx3_e5d9_hold_bypass`
  (default 0). Set to 1 and the hold is skipped while ALL
  instrumentation stays identical — the open arm differs from the
  hold arm by one module parameter, never by firmware, modules, or
  trace.

## 6. Falsification run (required before promoting the hold)

On the corrected 93-module base, run hold-enabled vs the bypass
open control (same firmware/modules/mapper/trace; only
`fx3_e5d9_hold_bypass` differs). Promoting the hold requires the
release-decision + resumed-caller evidence in the hold arm AND the
control behaving as predicted (RUNBOOK.md Phase F decision table,
first matching row wins):

1. Open arm reaches UP after APR DATA already crossed ⇒ hold
   unnecessary as specified (redesign, do not ship the hold).
2. First APR pins the FIFO (flat `avail_b`, no `tx_rc`) while the
   hold arm drains ⇒ the stall is below GLINK. Capture IPCC submit
   + receiver IRQ/dispatch if firmware telemetry exposes them; if
   it does not, score the row INCONCLUSIVE (never a pass) and
   escalate to mailbox/IRQ, not a longer hold.
3. Held arm stalls on a different first-unread frame ⇒ follow that
   frame; the specified hold gates the wrong thing.
4. APR-first entry, late/missing notifier, failed listener
   registration, timeout without APR caller, SSR re-entry: each has
   a first-missing-stage line in RUNBOOK.md; row 4 is void unless an
   APR caller is present in the trace; any of them FAILs the hold
   arm and the evidence (not the gate) decides the next step.
5. `fx3_e5d9_up_delay_ms` stays 0 unless matched arms prove UP alone
   insufficient — UP asserted, same-identity APR still lost without
   a short delay, and the delayed re-run of the SAME identity
   drains. A delayed-vs-undelayed comparison on different frames is
   void. No proof, no delay.

## 7. Same-boot acceptance records (all three, one boot)

- **(a) Mapper + QRTR**: ONE `pd-mapper` PID (mechanism-c helper,
  PPID 1 — PINNED as the single mapper owner: the donor helper
  overwrites the E5D0 firmware path but must preserve the GPU-lookup
  helper; if the mapper PID's comm/cmdline is not the stock daemon
  path, STOP) + QRTR endpoint `0x40` + PDR notifier 74 (instance
  from `pdr_notifier_match … inst=74`, bounded listener correlation
  result) + `ispdup=1` + class-main evidence. Numbers are audit
  anchors; the runner records actuals and FAILs on unexplained
  deviation.
- **(b) audiopd handoff**: init-managed `/vendor/bin/adsprpcd
  audiopd` PID + fd (via `/proc`), `init_enter` (comm=adsprpcd),
  process-group TX→RX by ctx/session join, `retval=0`,
  `static_init_done proc=audiopd rc=0`. Kernel `q6core_rx` alone is
  NOT APR-to-userspace evidence and the dropped requirement
  (kernel-APR-reply-to-userspace) stays dropped — the userspace RX
  side completes the record.
- **(c) Audio path**: loaded DLKM cohort + ALSA card + declared
  audio HAL instance + active route + audible playback + REAL mic
  capture (`tinyplay`/`tinycap` acceptable). Stock daemon/card
  references: `review-e5bq-audio-pd-20261203/stock-readonly-
  evidence.txt`, `REPORT.md` (audiopd `rc=0`,
  `kona-mtp-snd-card`).

## 8. DLKM order fix (vendor stage, after daemon handoff)

- Pin the stock early-init list: `vendor_meta/init.target.rc`
  `#else` branch, **28 names** (`audio_q6_pdr … audio_ak4376`,
  line 43, counted, not trusted from memory) + stock
  `modules.dep` closure (+ `audio_mbhc`, `audio_swr_ctrl`,
  `audio_wcd9xxx` resolve as deps of the machine/codec graph;
  31 `audio_*.ko` ship on stock `/vendor`). This dir re-reads both
  files at build time; the gate asserts the exact 28 + the dep
  closure.
- Kona contract audit against
  `vendor/qcom/opensource/audio-kernel/audio_kernel_modules.mk`
  (Kona APR/AFE/ASM/ADM + Bolero/WCD/SWR codec set — the mk file's
  `_dlkm` names map to the stock `audio_*` names per the
  GPR/SPF ownership map): the rebuilt set is the init-list names ∩
  Kona-applicable modules (GPR `audio_apr` + SPF core `audio_q6` +
  PRM `audio_q6_pdr` + `audio_adsp_loader` + platform/HDMI/stub +
  codec/machine cohort); the final count is set at build time from
  ELF names first, never pre-declared.
- Per module: `vermagic 5.15.197-…` match, `.gnu.linkonce.this_module`
  960, `module_layout` CRC `0x0222dd63`, zero `__versions`
  mismatches/unresolved vs vmlinux + peers, signature acceptance,
  aliases resolve, no duplicate exports, driver ownership matches
  the DT node. Then record, per module: `insmod` return, driver
  bind/probe, deferred-probe resolution, exposed controls/PCMs;
  finish with the card name from `/proc/asound/cards`.
- ADB staging ONLY after the candidate + permitted module-loading
  path is established (init `modules.load` order honored; no
  overlays outside the reviewed plan), and BEFORE HAL acceptance
  (carry the HAL-early-open flag; re-do the route against the staged
  DLKMs). Stock 896-ABI binaries must FAIL with the
  `this_module_size` rejection (sanity that the running kernel is
  the 5.15 integration kernel); the 896-byte rejection is captured
  in the run log.

## 9. FastRPC evidence rules

Keep the carried `frpc-adsprpc.ko` per-PD/error counters and the
full first-audiopd-transaction markers (E5BQ/E5BV vocabulary:
`init_enter`, `pg_wait_*`, `attach_done`, `static_init_done`).
No global throttle that hides the first transaction, no
unrestricted per-write logging. Gate asserts the marker set
present and any `adsprpc_throttle`-class string absent.

## 10. Gates (offline, must ALL pass before any run)

- Base SHAs re-read from files at build time (E5D0 `e9207919…`,
  E5D1 `1748aed4…`, shared Image `94c4cc16…`, DTBO entry-0
  `568bfdda…`); footer-aware unpack (bootconfig split BEFORE
  gunzip — the v1 `BadGzipFile` root cause); existing r47 CPIO
  editor path; no `BUILD[pack]` (uses `edit-initramfs.py` +
  header-size rewrite like the E5D0 flow).
- 93 modules / 93 `modules.load` entries (71 E5D0 order + 22 E5D1
  relative order); `modules.dep`/`modules.alias` spliced from donor
  lines for the 22 (bare-name LHS, both bases); 5 excluded lines
  purged; export collisions 0; `this_module != 960` 0; `__versions`
  mismatches/unresolved 0; load-order errors 0.
- Rebuilt-pair metadata: exactly two added exports
  (`fx3_e5d9_audio_pd_up`, `fx3_e5d9_register_sender`) + two added
  imports observed via `nm -u` delta + `__versions` entries with
  matching CRCs (`build.sh:85-123`, `pack.py:404-462`); all other
  exports/imports/CRCs identical to the E5D1 binaries; modinfo
  delta allow-listed to the 5 new module params.
- Payload readback: reopen the emitted image and FAIL on ANY
  payload/order/ABI/metadata/effective-DT/helper discrepancy —
  Image/DTB(read back the DELTA-applied DTB)/bootconfig/footer/
  helper(`97eef80b…`)/fstab(`572fa747…`, 11129 B)/init/early-adb
  byte-identical to E5D0 (fstab+helper asserted at the image ROOT,
  never under a module-dir prefix); 20 carried modules
  byte-identical to E5D1; 2 rebuilt to the build tree.
- Effective-DT gate (§4 allow-list) on raw AND DTBO-merged trees;
  DTB PASS is conditional on the check, never unconditional.
- Marker asserts: hold set present (with `avail_b`, `tx_rc`,
  `matched/queued`, bypass flag, `reason=defer-disabled`,
  stale/sender-mismatch guards); throttle/spam set absent (both
  modules); `adsprpc_throttle` absent; first-frame trace default
  OFF; up_delay default 0; bypass default OFF in the compiled
  defaults.
- `verify.sh --self-test` (footer split + closure + DTB gaps +
  editor round trip + DT readback round trip + positive control +
  BOTH deliberately-broken-candidate negative tests) PASS, proof
  recorded in `offline-gate.txt`.
- `pack.py --verify` is the ONE candidate verifier (reused by
  `verify.sh`); candidate SHA is checked against the image entry of
  `SHA256SUMS`, never the first line; an existing image is
  verified, never rejected for existing.

## 11. Risks

1. **PAS DT port breadth**: the port touches the ADSP power/clock
   identity of the tree (compatible + IRQ names + SMEM state name +
   regulator properties + PIL-property deletion). It is derived
   line-by-line from the donor decode and re-validated at every
   build; any property beyond the allow-list FAILs the build. If
   the bring-up gate shows the PAS node misbehaving, the delta —
   not the ramdisk — is the first suspect (RUNBOOK.md Phase 1
   missing-`gate=start` line).
2. **smp2p downgrade retired**: the drop-to-92 path is UNSOUND per
   the audit and is not offered. smp2p stays on boot-evidence +
   pinctrl-graph grounds; the audit's IRQ concern is answered by
   the slave-kernel 0x93 port, not by dropping the edge. No silent
   variant exists.
3. **`qcom_q6v5` `mdmreason_set` import** drags `oplus_mdmrst.ko`
   (modem) into an audio image. It is a hard gate requirement
   (symbol unavailable from vmlinux: `qcom_q6v5.c:61` is `extern`,
   provided only by `oplus_mdmrst.ko`). It loads but binds no audio
   node. Flagged for a source-level decoupling in a later line,
   never silently.
4. **`-EAGAIN`/blocking-defer duality**: blocking wait is bounded
   (30 s), interruptible, SSR-guarded, with `-EAGAIN` fallback
   preserving the E5D4-proven contract. Falsification (§6)
   adjudicates; duplicates would appear as resumed-caller
   anomalies and FAIL the arm.
5. **6s-delay temptation**: the parameter exists but defaults OFF;
   enabling it without the §6 matched proof FAILs review.
6. **Vendor source drift** (v1 §9.5 retained): `audio-kernel`
   tracks a newer tree; Kona machine-driver compatibility is a
   build-time audit item, and the card-name + asound check is the
   acceptance, not the build log. `q6afe/adm/asm` stay OUT of the
   ramdisk (vendor stage owns them) — if the vendor rebuild
   slips, the ramdisk does not silently substitute in-tree DSP
   services.
7. **Display line independence**: E5D0 DTB otherwise untouched;
   display verification uses ADB/logcat, never the screen.

## 12. What this spec does NOT do

No image built, no phone operation, no commit/push, no vendor
partition write, no kernel Image change, no display change, no
indication-path investigation. `ALLOW_RUN` authorizes NO boot — and
requires the overnight E5D9 candidate to be cleared back to stock
#155 first.

## 13. Session verification ledger (what was actually executed)

All green, this session, offline only (no phone, no commit):

- `build.sh --self-test`: patch dry-runs onto
  pristine+E5BV+E5C7+E5C9, Kbuild self-dependency absence, UP
  literal emitted by the patch, UP entry signature, ELF checker
  soundness on the donor pair — PASS (proof in `offline-gate.txt`).
- `pack.py --self-test`: footer split, 71+22=93 closure, DTB gaps
  (APR children / edge labels / PAS compatibles on both bases),
  real editor round trip, real DT readback round trip
  (delta + decode-equality + effective bindings), well-formed
  93-module positive control ACCEPTED, undelta'd-DTB negative A
  REJECTED at the DTB gate, 92-entry-load negative B REJECTED at
  the load gate — PASS (proof in `offline-gate.txt`).
- `verify.sh --self-test`: files + SHAs + editor path + BUILD keys
  (no `BUILD[pack]`, footer split present, root-keying present,
  image-at-HERE present, image-entry SHA present, APR-child
  effective check present), both self-tests green, candidate SKIP
  recorded (no image in spec mode) — PASS.
- Real kernel compile of the final patches (beyond the spec bar):
  both rebuilt modules build clean with pinned clang-r450784e
  against the configured `msm-kernel` tree at
  `O=out/kona-thinlto/msm-kernel`; ELF audit of that build confirms
  +2 exports / +2 imports (`nm -u` + `__versions` CRCs
  `0x6ad6a53a`/`0x97c6752a` match export-to-import) and the UP
  literal twice in the pdr ELF. The compile caught and fixed two
  real defects pre-final (declaration-after-statement placement,
  array truthiness) — the shipped hunks are the fixed ones.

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

- `src/qcom_glink_native-e5d9.patch` — v3 diagnostic hold (§5):
  state + helpers + UP entry + sender registration + timeout
  opener + retry matcher + SSR rearm + hold branch + armed/rxd/
  listener/first-frame markers + early-SSR hook. Applies
  `patch --fuzz=0 -p1` onto pristine+E5BV+E5C7+E5C9 (7 hunks) AND
  compile-verified in-session (see §13).
- `src/pdr_interface-e5d9.patch` — validated-UP hook (2 sites) +
  sender registration + PDR generation counter (5 hunks, same
  compile-verified build).
- `src/audio.Kbuild` — builds exactly `qcom_glink.ko` +
  `pdr_interface.ko` against the frozen integration output; the v2
  `pdr_interface-y` self-dependency is dropped (FAIL 6).
- Consumed reviewed inputs: E5BV `qcom_glink_native.patch` +
  `pdr_interface.patch`, E5C7/E5C9 glink + pdr patches (from the
  E5D4 review dir, committed), peer symvers from E5BQ.

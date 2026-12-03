# E5D6-audio integration spec v2 (offline-first + validated-UP hold + falsification-gated)

Offline spec only. No phone boot, reboot, flash, fastboot, partition
write, commit or push was performed or is authorized by this package.
No image was built: this directory is an analysis + build plan, and its
scripts are the executable form of that plan for a future reviewed run.

v2 supersedes the v1 spec (commit `2f3c6acf4`) in place. v1's verdicts
from the independent audit are incorporated below as build-blocking
requirements, not re-litigated. Nothing is carried forward on trust:
every count, hash, and order in this file was re-derived offline from
the donor images and sources in this session.

## 1. Mandate, lineage, and what v1 got wrong

Audio line **E5D6-audio** (this dir). Display E5D6
(`review-e5d6-display-prod-20261203`) is a separate line and is never
touched by this package. Base kernel Image `94c4cc16…` shared with the
E5D0/E5D1/E5D4 lines.

Audit verdicts on v1 (all P0s fixed in v2; ADB staging: GO with changes):

| # | v1 defect | v2 fix (§) |
|---|---|---|
| 1 | Stripped GLINK hold NO-GO as written: no matched hold-off control, no readiness-driven release | §5: release ONLY on validated audio-PD remote-UP; falsification matrix with a matched APR-fully-enabled control (§6) |
| 2 | 82-module image NO-GO: donor `modules.dep` was never closed; 11 additions need 5 more (87 metadata subtotal), and the PAS/binding set was missing entirely | §3: full ELF + dep + DT-binding closure re-derived: **93** (87 transport subtotal + 4 PAS + 2 DT-binding). Count set from result |
| 3 | E5D0 DTB lacks APR compatible/domain/service children + kona-adsp-pas; v1 had no DT delta | §4: minimal reviewed APR DT delta (E5BH precedent), validated raw AND stock-DTBO-merged |
| 4 | Packer broken: `BadGzipFile` on raw ramdisk (bootconfig footer never split), missing editor path, nonexistent `BUILD[pack]`, unconditional DTB PASS, `--verify` never opens the candidate | §8 / pack.py: footer-aware unpack, existing r47 CPIO editor, no `BUILD[pack]`, conditional DTB gate, `--verify` reopens and FAILs on any discrepancy |
| 5 | verify.sh never opened the future image | §8 / verify.sh v2: opens candidate (when built), footer split, editor-path + BUILD-key checks, conditional DTB PASS, `--self-test` proof included in this spec |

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
- **E5D4 boot evidence reused by v2**: init loads modules in
  `modules.load` order; `qcom_q6v5.ko` + `qcom_q6v5_pas.ko` bind
  `17300000.qcom,lpass` (compatible `qcom,kona-adsp-pas`) at ~2.71 s;
  `remoteproc0: … is now up` at 6.87 s. Any image without the PAS
  stack cannot boot ADSP — this is a hard functional floor (§3).
- **E5D0 run 2/3** (`review-e5d0-kgsl-full-20261203/RUN-*-FINDING.md`,
  image `e9207919…`): full-boot lineage — TEE/DRM/KGSL present,
  `keystore2` AIDL found, `/data` mounted, `vold`/`zygote`/
  `system_server` start. Integration base. DTB `b38ae4b5…`
  (display/GPU lineage) is kept byte-identical EXCEPT the reviewed
  audio delta (§4). E5D0 ramdisk: 71 modules, zero audio transport.
- **E5BH** (`review-e5bh-kona-audio-20261203/pack.py`): the precedent
  for (a) a minimal APR DT delta (compatible `qcom,apr-v2`, domain 4,
  cells, 4 `apr-service@` children), (b) effective-DT validation by
  merging stock DTBO entry #0, (c) reopen-and-FAIL readback gates.
- **E5BQ** (`review-e5bq-audio-pd-20261203/`): stock read-only daemon
  evidence (adsprpcd + adsprpcd audiopd, init-managed, class main,
  poll-blocked healthy) and the FastRPC/PD marker vocabulary the
  acceptance records reuse.

## 3. Offline first: the 93-module closure (re-derived, not declared)

Method (all run offline in this session against the donor images;
footer-aware split first — see §8):

1. **Seeds (11)**: the audio transport set v1 named —
   `qcom_glink.ko qcom_glink_smem.ko qcom_glink_spss.ko
   glink_probe.ko qrtr.ko qrtr-smd.ko qmi_helpers.ko qcom_sysmon.ko
   pdr_interface.ko frpc-adsprpc.ko q6core.ko`.
2. **ELF import closure**: undefined symbols of the seeds resolved
   against the donor (E5D1) ramdisk `__ksymtab` export map
   (llvm-nm), closed transitively. Result: 23 paths.
3. **Donor `modules.dep` closure** of the same seeds (bare-name keys):
   identical 23 paths. Two independent methods agree.
4. Of the 23, 7 are already in the E5D0 base (`mem_buf_dev.ko`,
   `minidump.ko`, `qcom-scm.ko`, `qcom_ipc_logging.ko`,
   `secure_buffer.ko`, `smem.ko`, `socinfo.ko`). Missing: **16**.
   71 + 16 = **87 — the audit's transport subtotal, reproduced
   exactly**. The 5 beyond the 11: `qcom_aoss.ko`, `qcom_apr.ko`,
   `qcom_ramdump.ko`, `qcom_smd.ko`, `rproc_qcom_common.ko`.
5. **PAS driver stack (+4, DT binding + boot evidence)**: the 87-set
   cannot boot ADSP — nothing in it binds
   `/soc/qcom,lpass@17300000` (compatible `qcom,kona-adsp-pas`).
   E5D4 dmesg proves init loads `qcom_q6v5.ko` +
   `qcom_q6v5_pas.ko` and the PAS driver binds lpass before
   `remoteproc0 … is now up`. Dep/ELF closure of the PAS pair adds
   `qcom_pil_info.ko` + `oplus_mdmrst.ko` (`qcom_q6v5.ko` imports
   `mdmreason_set`, exported only by `oplus_mdmrst.ko`, not by
   vmlinux — hard gate requirement, not optional).
6. **DT-binding set (+2)**: `/soc/qcom,glink/adsp` carries
   `mboxes`/`interrupt-parent` = phandle `0x89` =
   `/soc/qcom,ipcc@408000` (compatible `qcom,ipcc`) → driver
   `qcom_ipcc.ko` (module; mailbox core is built-in, the controller
   is not; donor alias `of:N*T*Cqcom,ipcc` confirms). Without it no
   GLINK lpass mailbox resolves and the edge can never probe — hard
   requirement. `/soc/qcom,smp2p-adsp` (compatible `qcom,smp2p`,
   donor alias confirms) → `smp2p.ko`: loaded in every green audio
   boot, referenced by the audio pinctrl graph; carried with a
   bounded downgrade path (drop only if the bring-up gate proves
   the smp2p-adsp node unbound AND harmless — §9 risk 6).
7. **Explicitly excluded** (5 of the 27 E5D1-only modules, with
   reasons recorded, not silently dropped): `msm_qmp.ko` (modem SSR,
   no audio binding); `q6dsp-common.ko`, `q6afe.ko`, `q6asm.ko`,
   `q6adm.ko` (APR DSP services — owned by the vendor DLKM rebuild
   from `audio-kernel`, §7; the ramdisk keeps only `q6core.ko`, the
   M1-proven set).

**Final: 71 (E5D0 order preserved) + 22 (E5D1 relative order) = 93.**
The 22 in E5D1 `modules.load` index order (62–64, 66–84 skipping
excluded 65/85–88): `qcom_ipcc.ko smp2p.ko qcom_aoss.ko qcom_smd.ko
qcom_glink.ko qcom_glink_smem.ko qcom_glink_spss.ko
rproc_qcom_common.ko glink_probe.ko qrtr.ko qrtr-smd.ko qmi_helpers.ko
qcom_sysmon.ko qcom_pil_info.ko qcom_ramdump.ko oplus_mdmrst.ko
qcom_q6v5.ko qcom_q6v5_pas.ko pdr_interface.ko frpc-adsprpc.ko
qcom_apr.ko q6core.ko`. E5D0's 71 order is verified to be a
subsequence of E5D1's 98 order, so appending the 22 in E5D1 relative
order preserves every provider-before-consumer edge from the proven
boot (E5D4 init-load sequence matches). `modules.dep`/`modules.alias`
are spliced from donor lines for the 22; the 5 excluded lines are
purged (gate FAILs if any remain or any of the 22 is missing).

ELF names before count: the gate asserts the exact 22-name set first;
the numbers (93/22/87) are consequences, re-checked at build time.

## 4. Minimal reviewed audio DT delta

Verified offline: E5D0 DTB (`b38ae4b5…`, 575725 B) vs E5D1 DTB
(`8292b299…`, 575091 B). The E5D0 `/soc/qcom,glink/adsp/
qcom,apr_tal_rpmsg` node carries `qcom,glink-channels =
"apr_audio_svc"` + intents but is MISSING `compatible =
"qcom,apr-v2"`, `qcom,apr-domain = 4`, `#address-cells = 1`,
`#size-cells = 0`, and all four `apr-service@` children — while the
E5D1 tree has them. Without the children, `qcom_apr.ko` binds but no
APR service device (`qcom,q6core`@3, `qcom,q6afe`@4, `qcom,q6asm`@7,
`qcom,q6adm`@8) can probe, and `q6core.ko` never attaches. E5D0's DTB
is otherwise kept byte-identical (display/GPU work stays untouched).

Delta (applied with `fdtput`/`fdtoverlay` from the pinned DTC host,
E5BH `stage_dtb` precedent — compatible/domain/cells + the 4 service
nodes, nothing else). Validation, raw AND stock-DTBO-merged
(effective, DTBO entry #0 SHA `568bfdda…`): PAS lpass node
(compatible `qcom,kona-adsp-pas`, `qcom,pas-id = 1`, firmware `adsp`,
memory-region present), mailbox/IRQ (glink/adsp `mboxes` resolves to
the ipcc controller; `interrupt-parent` + `interrupts` present),
GLINK edges (transport `smem`, label `lpass`), FastRPC (3
`qcom,msm_fastrpc_rpmsg` edges + `qcom,msm_fastrpc` compute node),
APR (compatible/domain/cells + exactly the 4 service children with
correct `reg`/`compatible`), sound-card bindings (`asoc-platform`
incl. `msm-lsm-client`, `asoc-codec` incl. `bolero_codec`,
`qcom,model = "kona-mtp-snd-card"` on the EFFECTIVE tree, both raw
trees' card-string claims ignored per the audit). Any property/node
delta beyond this allow-list FAILs the build. DTB size change is
recorded, not asserted.

## 5. Small diagnostic hold v2 (production direction)

Rebuilt modules: **2** — `qcom_glink.ko` (hold) +
`pdr_interface.ko` (validated-UP hook, 10 added lines). The other 20
additions are carried byte-identical from the E5D1 ramdisk. Dropped
from the default path, all verified absent by gate: E5D4
fifo/rxd trace-throttle blocks, channel-ID caches, adsprpc throttle,
E5D1 per-write `fifo_tx`/`intent_sel`/`intent_dsp`/`rx_done_raw`
spam (a selectable bounded first-frame FIFO+mailbox trace remains
behind `fx3_e5d6_first_frame_trace=0` default OFF, one-shot),
E5D3 q6core timer hunks (`q6core.ko` carried byte-identical from
E5D1).

- **Kept from E5D4**: the LPASS/`apr_audio_svc` pre-intent check
  position (before intent selection/FIFO write), the proven
  QRTR/QMI listener offsets (bytes 0–39, msg `0x20`, path
  `msm/adsp/audio_pd`) as **correlation-only** (`listener_first`,
  one-shot), first-held-APR decode (`apr_hold`, first 8 + count),
  first-RX_DONE correlation (`rxd_first`, one-shot), gate
  `start`/`armed` markers.
- **Release (replaces QRTR-parser + time latch)**: `pdr_interface`
  calls `fx3_e5d6_audio_pd_up(path, state)` at its two validated-UP
  sites — listener-result UP and indication UP for
  `msm/adsp/audio_pd` (`result == SUCCESS`, `state_valid`,
  `state == 0x1FFFFFFF`). The glink entry validates path + state
  again, enforces LPASS generation scope (acts only on the lpass
  edge state), opens the gate once (`apr_allow
  reason=remote-up`). Exactly one added export + one added import;
  every other export/import/CRC is pinned unchanged vs E5D1
  (`module_layout` CRC `0x0222dd63`, `this_module` 960).
- **Deferred APR with actual retry**: held process-context callers
  wait on the gate (bounded `fx3_e5d6_defer_ms`, default 30000,
  interruptible, SSR-generation-guarded) then proceed down the
  normal intent/FIFO path — the retry happens on readiness in
  process context. `!wait`/atomic callers keep `-EAGAIN`
  (E5D4-proven contract). Give-up and timeout paths emit explicit
  markers and return `-EAGAIN`; nothing fails silently.
- **Timeout + SSR explicit**: no UP within `fx3_e5d6_timeout_ms`
  (default 30000) opens with `reason=timeout-no-up` (FAIL evidence).
  Any SSR notification re-arms the gate, drops deferred records,
  bumps the generation, and requires fresh UP validation
  (`ssr_reset` marker).
- **6s delay**: parameter `fx3_e5d6_up_delay_ms`, default 0 (OFF).
  Enabled ONLY if the matched falsification run (§6) proves
  remote-UP alone insufficient. Its presence in the code is not
  authorization to use it.

## 6. Falsification run (required before promoting the hold)

On the corrected 93-module base, run hold-enabled vs
APR-fully-enabled-from-first-send (firmware/modules/mapper/trace
fixed between arms; only the hold differs). Promoting the hold
requires the release-decision + resumed-caller evidence in the
hold arm AND the control behaving as predicted:

1. Open arm gets UP after APR DATA crossed ⇒ hold unnecessary as
   specified (redesign, do not ship the hold).
2. First APR pins `rpos` while the hold arm drains ⇒ capture IPCC
   submit + receiver IRQ/dispatch (the stall is below GLINK;
   escalate to mailbox/IRQ, not a longer hold).
3. Held arm stalls on a different first unread frame ⇒ follow that
   frame (the specified hold is gating the wrong thing).
4. APR-first entry, late/missing notifier, failed listener
   registration, timeout without APR caller, SSR re-entry: each has
   a first-missing-stage line in RUNBOOK.md; any of them FAILs the
   hold arm and the evidence (not the gate) decides the next step.
5. `up_delay_ms` stays 0 unless arm(s) show UP asserted but APR
   still lost without a short delay — matched-test proof required.

## 7. Same-boot acceptance records (all three, one boot)

- **(a) Mapper + QRTR**: one `pd-mapper` PID (mechanism-c helper,
  PPID 1) + QRTR endpoint `0x40` + PDR notifier 74 + bounded
  listener correlation result + `ispdup=1` + class-main evidence.
  Numbers are audit anchors; the runner records actuals and FAILs
  on unexplained deviation.
- **(b) audiopd handoff**: init-managed `/vendor/bin/adsprpcd
  audiopd` PID + fd, `init_enter` (comm=adsprpcd), process-group
  TX→RX by ctx/session, `retval=0`, `static_init_done
  proc=audiopd rc=0`. Kernel `q6core_rx` alone is NOT
  APR-to-userspace evidence — the (b) record is incomplete without
  the userspace RX side.
- **(c) Audio path**: loaded DLKM cohort + ALSA card + declared
  audio HAL instance + active route + audible playback + recording
  (`tinyplay`/`tinycap` acceptable). Stock daemon/card references:
  `review-e5bq-audio-pd-20261203/stock-readonly-evidence.txt`,
  `REPORT.md` (audiopd `rc=0`, `kona-mtp-snd-card`).

## 8. DLKM order fix (vendor stage, after daemon handoff)

- Pin the stock early-init list: `vendor_meta/init.target.rc`
  `#else` branch, **28 names** (`audio_q6_pdr … audio_ak4376`,
  counted, not trusted from memory) + stock `modules.dep` closure
  (+ `audio_mbhc`, `audio_swr_ctrl`, `audio_wcd9xxx` resolve as
  deps; 31 `audio_*.ko` ship on stock `/vendor`).
- Kona contract audit against
  `vendor/qcom/opensource/audio-kernel/audio_kernel_modules.mk`
  (Kona APR/AFE/ASM/ADM + Bolero/WCD/SWR codec set): the rebuilt
  set is the init-list names ∩ Kona-applicable modules; the final
  count is set at build time from ELF names first, never pre-declared.
- Per module: `vermagic 5.15.197-…` match, `.gnu.linkonce.this_module`
  960, `module_layout` CRC `0x0222dd63`, zero `__versions`
  mismatches/unresolved vs vmlinux + peers, signature acceptance,
  aliases resolve, no duplicate exports, driver ownership matches
  the DT node. Then record, per module: `insmod` return, driver
  bind/probe, deferred-probe resolution, exposed controls/PCMs;
  finish with the card name from `/proc/asound/cards`.
- ADB staging ONLY after the candidate + permitted module-loading
  path is established (init `modules.load` order honored; no
  overlays outside the reviewed plan), and BEFORE HAL acceptance.
  Stock 896-ABI binaries must FAIL with the `this_module_size`
  rejection (sanity that the running kernel is the 5.15
  integration kernel).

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
  editor path; no `BUILD[pack]` (uses `pack_boot.py` +
  header-size rewrite like the E5D0 flow).
- 93 modules / 93 `modules.load` entries (71 E5D0 order + 22 E5D1
  relative order); `modules.dep`/`modules.alias` spliced for the
  22, 5 excluded lines purged; export collisions 0;
  `this_module != 960` 0; `__versions` mismatches/unresolved 0;
  load-order errors 0.
- Rebuilt-pair metadata: exactly one added export
  (`fx3_e5d6_audio_pd_up`) + one added import; all other
  exports/imports/CRCs identical to the E5D1 binaries; modinfo
  delta allow-listed to the 4 new module params.
- Payload readback: reopen the emitted image and FAIL on ANY
  payload/order/ABI/metadata/effective-DT/helper discrepancy —
  Image/DTB(read back the DELTA-applied DTB)/bootconfig/footer/
  helper(`97eef80b…`)/fstab(`572fa747…`, 11129 B)/init/early-adb
  byte-identical to E5D0; 20 carried modules byte-identical to
  E5D1; 2 rebuilt to the build tree.
- Effective-DT gate (§4 allow-list) on raw AND DTBO-merged trees;
  DTB PASS is conditional on the check, never unconditional.
- Marker asserts: hold set present; throttle/spam set absent (both
  modules); `adsprpc_throttle` absent; first-frame trace default
  OFF in the compiled defaults.
- `verify.sh --self-test` (footer split + editor round-trip +
  effective-DT check on E5D0/E5D1, no image needed) PASS, proof
  recorded in `offline-gate.txt`.

## 11. Risks

1. **Count delta vs the audit estimate (93 vs ~87)**: the +6 are
   derived, not guessed — +4 PAS (ADSP cannot boot without them,
   E5D4 dmesg-proven) +2 DT-binding (ipcc mailbox parent,
   smp2p-adsp edge). Dropping any of the 6 must re-prove ADSP
   boot + glink mailbox resolution; the build gate FAILs the
   image if the derivation table is not reproduced.
2. **smp2p downgrade path**: carried on boot-evidence, not ELF
   need. If the bring-up gate shows the smp2p-adsp node unbound
   AND harmless, v2.1 drops it (93→92) as its own reviewed delta.
3. **q6v5 `mdmreason_set` import** drags `oplus_mdmrst.ko` (modem)
   into an audio image. It is a hard gate requirement (symbol
   unavailable from vmlinux); it loads but binds no audio node.
   Flagged for a source-level decoupling in a later line, never
   silently.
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
indication-path investigation. `ALLOW_RUN` authorizes NO boot.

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
  smp2p (smp2p-adsp edge, boot-evidence carried)
excluded (5): msm_qmp q6dsp-common q6afe q6asm q6adm
total: 71 + 22 = 93;  modules.load = E5D0-71 in order, then the 22
in E5D1 relative order (62,63,64,66–84).
```

## Appendix B — patch inventory (all dry-run-verified at spec time)

- `src/qcom_glink_native-e5d6.patch` — v2 diagnostic hold (§5),
  applies `patch --fuzz=0 -p1` onto pristine+E5BV+E5C7+E5C9
  (verified against the staged tree; 7 hunks).
- `src/pdr_interface-e5d6.patch` — validated-UP hook, 2 call
  sites + extern (verified against the staged tree; 3 hunks).
- `src/audio.Kbuild` — builds exactly `qcom_glink.ko` +
  `pdr_interface.ko` against the frozen integration output.
- Consumed reviewed inputs: E5BV `qcom_glink_native.patch` +
  `pdr_interface.patch`, E5C7/E5C9 glink + pdr patches (from the
  E5D4 review dir, committed), peer symvers from E5BQ.

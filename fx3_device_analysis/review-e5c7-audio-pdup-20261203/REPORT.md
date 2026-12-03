# E5C7 Find X3 audio PD-UP DSP-side diagnostic image

Offline delivery only. No phone boot, reboot, flash, fastboot, partition write, commit or push was performed for this package.

## Deliverable

- Image: `E5C7-kona-audio-pdup.img`
- SHA-256: `f8d7bff12cb3cc29e25bf0da89c758cfa44195abcd260c109fbdce06413423bb`
- Size: 84557824 bytes
- Base: E5C4 `2671e3f16237bf8614b52eaa9c73f4335d0e52204c16c1822ada1b111d5a4632`
- Authorization: `ALLOW_RUN` pins the image hash for one reviewed temporary boot of PEDM00/OP4E5D on USB `7f95dee9`.

## Classification confirmed (answers task Q1)

E5C4 decision-tree step 2 (AP-side locator/lookup) is CLOSED: `pdr_locator_server
node=1 port=16388` (6.96 s), `pdr_locate service=avs/audio
path=msm/adsp/audio_pd instance=74 rc=0` — the stock instance 74 — both
succeed. The failure is at genuine notifier UP: `pdr_listener
path=msm/adsp/audio_pd node=5 port=3 rc=-110` (QMI txn to the ADSP servreg
timed out after 5 s) followed by the notifier callback `fastrpc_pdr_cb ...
state=DOWN ispdup=0` at 12.01 s, still DOWN through 57 s. Refinement: the
12.01 s DOWN is timeout-derived (listener txn `-110`), not a DSP-sent DOWN
indication — the DSP sent nothing addressed to it after ~6.96 s. Step 3
(genuine notifier UP) is the open item, exactly as E5C4 RUN-1-FINDING
classified. No correction to the classification; the evidence below narrows
the DSP-side cause to three testable hypotheses.

## DSP-side comparison: candidate E5C4 vs stock #155 (answers task Q2)

Stock reference is the read-only stock #155 4.19 boot captured in
`review-e5bv-audio-qrtr-20261203/run1/dmesg-post.txt` (6.64–6.66 s window)
plus `review-e5bq-audio-pd-20261203/stock-readonly-evidence.txt` and
`review-e5bn-fastrpc-pd-20261203/AUDIO-ROOT-CAUSE.md`:

| # | Stock #155 (4.19) | Candidate E5C4 (5.15) |
|---|---|---|
| ADSP PAS boot | up ~5.8 s | `powering up`, MDT ok, `ready_wait rc=0`, SSR code=1, `remote processor ... is now up` at 6.88 s — root PD UP confirmed |
| SSCTL (sysmon) | `ssctl_new_server ... slpi/cdsp/adsp SSCTL` at 6.634–6.641 s — ADSP SSCTL connects BEFORE servloc | NO `ssctl_new_server` line at all through 57 s (sysmon loaded, `sysmon_setup rc=0`) |
| servloc | `service_locator_new_server` 6.643 s | `pdr_locator_server node=1 port=16388` 6.96 s (pd-mapper, AP-local) |
| PDR notifier | registered 6.6496 s (`... is uninitialized`) | `pdr_notifier_lookup ... rc=0` 6.963 s |
| UP | service-74 announce 6.6505 s → `audio_pd ... is up on adsp` + `Q6 is Up` 6.6511 s (~1.5 ms) | listener txn `-110` at 12.01 s → DOWN; still DOWN at 57 s; `sensor_pd` locate `rc=-6` (absent) |
| APR | `apr_audio_svc` 5.979 s (before UP) | channels advertised by DSP 6.88–6.89 s, but AP-side `glink_announce`+intents+`glink_rpmsg_open` for `apr_audio_svc` only at 9.196 s |
| RX | full RX (Q6 UP, audio services) | TX-only at APR layer (`glink_tx_data fifo_rc=0`, no `glink_rx_done/apr_rx/q6core_rx`); IPCRTR RX was UNTRACED (E5BV gate is APR-only) |

Answers:

- **(a) PAS READY yes, audio_pd is a separate user-PD announcement — never
  arrived.** MDT/scm/bus/vote/regulator/auth/ready all `rc=0`; GLINK
  channels (`pcie_drv`, `mhi_sat`, `IPCRTR`, `fastrpcglink-apps-dsp`,
  `LOOPBACK_CTL`, `apr_audio_svc`) published by the DSP at 6.882–6.893 s;
  no SSR-down/crash/wdog/fatal line through 57 s. The root PD is up; the
  user PDs (`audio_pd`, `sensor_pd`) never announce.
- **(b) Ordering dependency: BOTH user PDs absent; stock brings SSCTL first.**
  Stock order is SSCTL-adsp (6.641) → servloc (6.643) → notifier (6.6496) →
  UP (6.6511). Candidate has servloc + notifier but NO SSCTL and NO UP.
  The stock sequence puts the AP↔ADSP sysmon (SSCTL) handshake before every
  PDR step — consistent with the ADSP gating user-PD startup on it.
- **(c) Notifier-vs-announcement race: EXCLUDED as the cause.** The one NS
  announcement that arrived (service 66/instance 74, node 5) DID get its
  registration (service_connected → notifier_work → listener txn); the txn
  itself got no response. Nothing was missed by late registration; the
  responder is silent. Late-UP remains possible (untested past 12 s —
  E5C7 retests), but a race did not cause the 12 s DOWN.

Leading hypotheses for E5C7 to discriminate (all zero-fstab, kernel-trace):

- **H-intent (AP→DSP data path):** E5BV GLINK tracing is APR-gated, so an
  IPCRTR intent/advertisement failure was invisible. If AP never advertised
  IPCRTR RX intents, no DSP→AP data could ever flow (QRTR hello response,
  QMI replies, indications all need intents). Note the APR announce delay
  (channels 6.89 s → intents 9.196 s) shows the announce path can lag on
  this tree. Confirm: no `glink_intent_tx ... rcid=3` although gate armed;
  kill: intent lines present and/or any `glink_rx_done ... rcid=3`.
- **H-sysmon (DSP gates user PDs on SSCTL):** stock SSCTL-adsp precedes UP
  by ~10 ms; candidate has zero SSCTL lines. If QRTR NS (E5C7-traced) shows
  the DSP announcing servreg/service-74 but never SSCTL, the handshake never
  starts AP-side (`sysmon-qmi ssctl_new_server` absent) and user PDs stay
  down by DSP policy. Confirm: servreg/74 announced, SSCTL absent, retries
  still `-110`. Next step would then be the SSCTL path, not another PDR
  retry.
- **H-late (slow DSP announcer):** DSP announces UP after 12 s; E5C4 gave up
  after one try. Confirm: any `pdr_retry pass` with `state=1` (UP) or a
  delayed `qrtr_ns new_server ... 74`. Kill: both retries end `-110`/DOWN.

## Exact change

E5C7 is a three-module tracing delta on E5C4. Zero fstab, vendor, system,
helper, Image, DTB, command-line or rc-overlay change:

1. `qcom_glink.ko`: the `fx3_apr_channel()` trace gate now also matches
   `IPCRTR` (`src/qcom_glink_native-e5c7.patch`), so every existing marker
   (`glink_intent_tx/rx_done/rx_data/rx_handoff/rx_drop/announce_enter/done/
   tx_data`) fires for IPCRTR (rcid=3) as well as `apr_audio_svc` (rcid=6);
   plus one `FX3E5C7 glink trace gate=apr_audio_svc+IPCRTR` announce marker
   proving the new build runs. No logic change: the predicate only guards
   `pr_info`/`pr_info_ratelimited` calls.
2. `qrtr.ko` (`net/qrtr/ns.c`, `src/ns-e5c7.patch`): `FX3E5C7 qrtr_ns
   new_server/del_server` logs with
   `service/instance/node/port/from_node` for every QRTR announcement —
   the decoded "who is alive" inventory E5BV never had.
3. `pdr_interface.ko` (`src/pdr_interface-e5c7.patch`): delayed listener
   re-register for DOWN services — a `timer_list` (+15 s, then +20 s, max 2
   passes) whose callback only flags and queues the existing
   `notifier_work`; the work logs `FX3E5C7 pdr_retry state ...` snapshots
   and re-runs the standard register path. Timer callback takes no lock
   (flag + `queue_work` only); `del_timer_sync` precedes work cancellation
   in release. On-device timing: DOWN ~12 s → retry 1 fires ~27 s (result
   ~32 s), retry 2 fires ~52 s (result ~57 s) — both inside the capture
   window (dmesg-follow to 126 s host).

All three rebuilt modules add ZERO undefined imports and change ZERO
exports or modversion CRCs (asserted in `build.sh` and `pack.py`; GATE4
stays green). `frpc-adsprpc.ko` and `qrtr-smd.ko` are reused byte-identically
from E5BV; the other 93 module payloads, metadata, load order, helper
(E5C4 spawn build), `fx3-early-adb`, `init`, `init.stock`, Image, DTB and
`fstab.qcom` are byte-identical to E5C4.

## Byte-difference summary vs E5C4

Verified by `pack.py` CPIO readback and summarized in `payload-readback.txt`:

- boot-v2 header: only the ramdisk-size field differs;
- kernel Image: byte-identical, SHA-256 `94c4cc162a5891b9a116fdfd3e1af230874e5a6faccf829ff9a9ba0c6143ef53`;
- DTB: byte-identical, SHA-256 `8292b299af0fc5a8460f2b665080213cda40636b8bbab1199785518cef41b3d0`;
- boot command fields: byte-identical; no bootconfig footer;
- uncompressed CPIO records: 123 -> 123;
- changed members: exactly `lib/modules/5.15/qcom_glink.ko`,
  `lib/modules/5.15/pdr_interface.ko`, `lib/modules/5.15/qrtr.ko`;
- added/removed members: none (`fstab.qcom` byte-identical to E5C4/E5BV,
  11,129 bytes; helper byte-identical to E5C4);
- all other 95 module payloads, module metadata/order and every other
  pre-existing CPIO record are byte-identical;
- represented modversion CRC entries unchanged in kind (no import added or
  removed in any rebuilt module).

## Offline gates

`python3 pack.py` completed and `offline-gate.txt` reports `RESULT PASS`
plus module audit and the two image self-checks:

- vmlinux exports 8,638; CRC entries 13,717;
- ramdisk modules 98; `modules.load` entries 98;
- export collisions: 0; built-in/module-name collisions: 0;
- `this_module` size or vermagic mismatch: 0;
- `__versions` entries: `crc_mismatch=0`, `unresolved=0`;
- unresolved undefined symbols, missing dependency closure providers and load-order errors: 0;
- unknown module options: 0.
- Provenance (build.sh): the same tree WITHOUT the E5C7 delta reproduces
  E5BV `qcom_glink.ko`, `pdr_interface.ko`, `frpc-adsprpc.ko`, `qrtr.ko`
  and `qrtr-smd.ko` with identical modinfo (minus intree/scmversion, per
  E5BV's own rule)/exports/imports/CRC maps — only benign debug_str path
  and opaque scmversion-label bytes differ.
- Module audit (pack.py): the 3 rebuilt modules differ from E5C4 ONLY by
  the documented tracing additions (imports/exports/CRC maps identical,
  E5C7 markers present); 95/98 payloads byte-identical.
- CHECK (a) PASS: `fstab.qcom` byte-identical to E5C4; zero non-block
  `first_stage_mount` sources; E5BY bind pattern absent.
- CHECK (b) PASS: helper byte-identical to reviewed E5C4 (mechanism (c)
  kept); post-switch resolution proof retained (switch_root →
  pid1_chroot → 1/root/system/bin/init → E5C4 on-device spawn+locator+lookup).

`verify.sh` additionally checks the manifest, `ALLOW_RUN` hash, shell
syntax/shellcheck, and independently reopens the published image through
`pack.py --verify`.

Build/pack provenance: `build.sh` verifies E5C4 base hash, the 2 reused
E5BV binaries and pinned kernel sources, reproduces E5BV modules (provenance
assert), then applies only the 3 E5C7 delta patches and rebuilds with the
pinned clang-r450784e toolchain. `pack.py` is the exact script that
generated this image. `verify.sh` is the exact verifier.

## One-run command

Review `ALLOW_RUN`, stock #155 recovery and `STOP_ALL_TESTS` first. Stage the image and script on the rooted OnePlus 8T host at `/data/local/tmp/fx3-e5c7/` with the same names, then execute:

```sh
sh /data/local/tmp/fx3-e5c7/run-e5c7-8t.sh
```

The runner refuses a second attempt for the same image hash. It performs the stock identity check, one `fastboot boot`, timed captures and stock recovery. `result.code=0` certifies only the harness live-and-return checks, not audio success.

## Expected runtime markers (hypothesis-killing set)

Use raw kernel timestamps and the candidate boot ID:

1. Gate proof: `FX3E5C7 glink trace gate=apr_audio_svc+IPCRTR` (new build
   running); helper `FX3E5C4 pd_mapper spawn`, locator `node=1`, locate
   `instance=74 rc=0` (E5C4 behavior kept).
2. H-intent wire truth: `glink_intent_tx ... rcid=3` (intents advertised
   for IPCRTR) and any `glink_rx_done/rx_data/rx_drop ... rcid=3`.
   Absence of intent lines with gate proven armed = H-intent CONFIRMED.
   Presence of RX lines = H-intent KILLED (path works; stall is higher up).
3. H-sysmon inventory: `FX3E5C7 qrtr_ns new_server ...` list. Expect at
   minimum the E5C4 service-66/instance-74/node-5 announcement; the
   discriminating lines are any `ssctl`/SSCTL-service or service-74
   announcement vs their continued absence. SSCTL absent + retries failing
   = H-sysmon STANDS.
4. H-late retries: `FX3E5C7 pdr_retry armed n=1 delay=15s` (~12 s),
   `fire`/`pass`/`state` (~27–32 s), second pass (~52–57 s). Any pass with
   `state=1` (UP) = late-UP CONFIRMED — keep retry/wait and move to daemon
   bring-up. Two passes ending `rc=-110`/DOWN = H-late KILLED.
5. Downstream (only if UP arrives): `pg_rx`, `static_init_done`,
   `glink_rx_done ... rcid=6`, `apr_rx`, `q6core_rx`.

## Decision tree if the run is not positive

1. **No E5C7 markers at all**: image/runner mismatch — check
   `image.sha256` vs `ALLOW_RUN` (`f8d7bff12cb3cc29e25bf0da89c758cfa44195abcd260c109fbdce06413423bb`) before any DSP conclusion.
   E5BY stays closed as a first-stage hang (fstab file-bind source), E5C0
   stays closed as a post-switch dangling probe (`Unable to read config
   file '/init.qcom.rc'` at ~3.9 s = safe no-op, E5BV-equivalent, NOT a hang).
2. **Gate armed but zero `rcid=3` intent/RX lines**: H-intent CONFIRMED —
   the AP never gave the DSP a data path on IPCRTR. Next image fixes the
   announce/intent path (why `announce_create` did not advertise for
   IPCRTR), not PDR.
3. **Intents present, RX present, but no SSCTL/service-74 and retries
   `-110`**: DSP QRTR works, ADSP withholds user PDs and SSCTL —
   H-sysmon STANDS. Next step is the SSCTL handshake (sysmon-qmi) path;
   another blind PDR retry is not useful.
4. **Retries still `-110`/DOWN with unchanged state snapshots**: DSP
   genuinely never answers addressed QMI through ~57 s. Next step is
   DSP-firmware-side (user-PD segments loaded? PD crash without SSR event?
   needs ADSP debugger/image audit), not another AP retry — report the two
   retry transcripts as the evidence.
5. **UP arrives (either pass)**: the H-late branch is confirmed; do NOT
   broaden scope in the same image. Next image keeps the retry/wait and
   moves to daemon bring-up (`adsprpcd audiopd` INIT, `pdr_gate ispdup=1`,
   APR round trip). The known 896-vs-960 `q6_pdr_dlkm` ABI mismatch stays
   out of scope until locator/PDR is green.

## Risks and blockers

- The retry adds at most two extra 5 s QMI txns on the single-thread PDR
  notifier workqueue; a wedged txn delays (not deadlocks) the queue, and
  the timer is cancelled synchronously in release. No boot-hang path is
  introduced (no fstab/import/class change; no new imports that could fail
  to resolve — asserted offline).
- IPCRTR tracing roughly doubles GLINK trace volume in the 6–12 s window
  (QRTR hello/NS/QMI); the 8 MiB log buffer and ratelimited IRQ line are
  retained, and E5C4 fit 1.53 MB at 57 s comfortably.
- If UP arrives but daemons still stall at vold/keystore/userdata, that is
  the pre-existing class-main ordering issue, isolated by this run, not
  scope for this image.
- E5C7 does not modify SSCTL/sysmon behavior, ADSP firmware, vendor audio
  DLKMs (896-vs-960 stays out of scope), or init supervision of the mapper
  (`init.svc.vendor.pd_mapper` stays empty by design).

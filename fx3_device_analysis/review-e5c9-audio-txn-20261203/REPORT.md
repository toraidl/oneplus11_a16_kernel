# E5C9 Find X3 addressed-transaction diagnostic image

Offline delivery only. No phone boot, reboot, flash, fastboot, partition write, commit or push was performed for this package.

## Deliverable

- Image: `E5C9-kona-audio-txn.img`
- SHA-256: `97ae2aebc7bdaa1d8a1b7b5bfbfe93d3b15b2b57b9135ce44215cd7984d4aca0`
- Size: 84578304 bytes
- Base: E5C4 `2671e3f16237bf8614b52eaa9c73f4335d0e52204c16c1822ada1b111d5a4632`
- Name: E5C9 (E5C8 is the GPU track; no collision).
- Authorization: `ALLOW_RUN` pins the image hash for one reviewed temporary boot of PEDM00/OP4E5D on USB `7f95dee9`.

## Classification confirmed

Sol falsified H-sysmon-as-missing-announcement on E5C7
(`run1/dmesg-mid.txt:8287`): the E5C7 run DID receive both ADSP
announcements — service=43/instance=5122/node=5/port=2 decodes to SSCTL
0x2b v2 ADSP instance 0x14 (raw instance field = (instance<<8)|version;
QMI tuple decoding per
`oneplus11_a16/kernel_platform/msm-kernel/drivers/soc/qcom/qmi_interface.c:51`),
and service=66/instance=18945/node=5/port=3 decodes to the SERVREG
notifier 0x42 v1 audio instance 74 (the stock '74 service' line refers to
the notifier instance).

The first unresolved boundary is DELIVERY AND COMPLETION of the
addressed SERVREG listener transaction: the initial QMI 0x20 txn plus both
retries timed out at 12.268/32.492/59.372 s with no matching response; AP
set DOWN after each timeout; the only IPCRTR RX_DONE matches the earlier
QRTR HELLO; the three registration frames reached AP FIFO with remote
consumption unverified. Notifier race EXCLUDED. Ranked hypotheses:
(1) addressed GLINK/QRTR delivery or ADSP request handling (first
boundary); (2) peer coordination/startup order (trace sysmon peer events;
stock external-modem esoc0 SSCTL at 12.988 s is AFTER audio UP, weakening
that prerequisite); (3) missing firmware/sub-PD PAS (low priority:
MDT/PAS/READY all rc=0, loader fails loudly on missing splits).
Stock timing: READY 5.769 s, SSCTL 6.641 s, locator 6.643 s, notifier
6.6496 s, UP 6.6511 s. Candidate: READY 6.976 s, endpoints ~2 ms later,
then nothing.

## Exact change

E5C9 is a four-module tracing delta on the verified E5C7 base. Mechanism
(c) helper-spawn, the mount-gated 6 s start floor, both +15/+20 s retries
and the +130 s watchdog are retained. Zero fstab, vendor, system, helper,
Image, DTB, command-line or rc-overlay change. Payload changes are limited
to FOUR existing modules — zero new imports, zero export/CRC drift
(asserted in `build.sh` and `pack.py`):

1. `qcom_glink.ko` (`src/qcom_glink_native-e5c9.patch`, on top of the E5C7
   gate): beside the kept `FX3E5C7 glink trace gate=apr_audio_svc+IPCRTR`
   marker, a `FX3E5C9 glink trace gate=txn corr=tx+iid+rx_done` marker
   proves the new build; new `FX3E5C9 glink_tx_corr ch=%s
   lcid/rcid/iid/len/fifo_rc` beside every E5C7-gated FIFO TX, and new
   `FX3E5C9 glink_rx_done_corr ch=%s lcid/rcid/iid/reuse/known` on every
   remote RX_DONE — FIFO TX and remote consumption join by channel name +
   intent ID + kernel timestamp. Gate unchanged (`apr_audio_svc`+`IPCRTR`
   on lpass only).
2. `qrtr.ko` (`net/qrtr/af_qrtr.c`, `src/af_qrtr-e5c9.patch`): new
   `FX3E5C9 qrtr_data_ingress ver=%u type=%u src=%u:%u dst=%u:%u len=%zu
   qmi_type=%u txn=%u msg=0x%x` for every addressed QRTR DATA frame
   before validation (QRTR version, src/dst, QMI type, txn ID, message ID
   — covers notifier 0x20/0x22 and the existing ADSP-SSCTL traffic; full
   service tuples kept by the retained E5C7 `qrtr_ns` log), plus
   `FX3E5C9 qrtr_data_route result=forward|local|drop_no_port|drop_queue`
   at each routing outcome. DATA-only gating bounds the volume; the 5-byte
   QMI peek is additionally bounded by the frame length.
3. `pdr_interface.ko` (`src/pdr_interface-e5c9.patch`, on top of the E5C7
   retry): `FX3E5C9 pdr_notifier_match` (announcement svc/inst/node/port
   vs each lookup entry + match bit); `FX3E5C9 pdr_listener_send`
   (path/node/port/txn/enable/msg=0x20) + `send_fail` (origin=local_send);
   `FX3E5C9 pdr_listener_wait` on txn timeout
   (origin=local_timeout, state=DOWN(fallback)); `FX3E5C9
   pdr_listener_result` with decoded QMI result/error/state-valid bit
   (origin=remote) on both success and remote-error paths; `FX3E5C9
   pdr_indication` (origin=remote_indication) for 0x22 indications.
   Remote state vs local timeout fallback is explicit in every line.
4. `qcom_sysmon.ko` (`src/qcom_sysmon-e5c9.patch`, new 4th rebuilt
   module): `FX3E5C9 sysmon_lookup_add` (ADSP SSCTL lookup, service 43);
   `FX3E5C9 ssctl_new_server` (full svc tuple + expected instance) with
   `FX3E5C9 ssctl_match decision=accept|reject_*` (ADSP lookup + callback
   match, with reason); `FX3E5C9 sysmon_notify_skip|sysmon_notify_attempt`
   + `FX3E5C9 sysmon_send_event dest/src/ver/ret/path` for the existing
   peer events (attempts/skips/results). ZERO new transactions — the
   notifier upcall path sends nothing new.

All four rebuilt modules add ZERO undefined imports and change ZERO
exports or modversion CRCs (asserted in `build.sh` provenance + gates and
`pack.py`; GATE4 stays green). `frpc-adsprpc.ko` and `qrtr-smd.ko` are
reused byte-identically from E5BV; the other 94 module payloads, metadata,
load order, helper (E5C4 spawn build), `fx3-early-adb`, `init`,
`init.stock`, Image, DTB and `fstab.qcom` are byte-identical to E5C4.

## Byte-difference summary vs E5C4

Verified by `pack.py` CPIO readback and summarized in `payload-readback.txt`:

- boot-v2 header: only the ramdisk-size field differs;
- kernel Image: byte-identical, SHA-256 `94c4cc162a5891b9a116fdf3e1af230874e5a6faccf829ff9ba0c6143ef53`;
- DTB: byte-identical, SHA-256 `8292b299af0fc5a8460f2b665080213cda40636b8bbab1199785518cef1a3d0`;
- boot command fields: byte-identical; no bootconfig footer;
- uncompressed CPIO records: 123 -> 123;
- changed members: exactly `lib/modules/5.15/qcom_glink.ko`,
  `lib/modules/5.15/pdr_interface.ko`, `lib/modules/5.15/qrtr.ko`,
  `lib/modules/5.15/qcom_sysmon.ko`;
- added/removed members: none (`fstab.qcom` byte-identical to E5C4/E5BV,
  11,129 bytes; helper byte-identical to E5C4);
- all other 94 module payloads, module metadata/order and every other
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
- Provenance (build.sh): the same tree WITHOUT the E5C7/E5C9 deltas
  reproduces E5BV `qcom_glink.ko`, `pdr_interface.ko`, `frpc-adsprpc.ko`,
  `qrtr.ko` and `qrtr-smd.ko` with identical modinfo
  (minus intree/scmversion)/exports/imports/CRC maps, and the pristine
  sysmon tree reproduces the E5C4 ramdisk `qcom_sysmon.ko` behavior
  identically — only benign debug_str path and opaque scmversion-label
  bytes differ.
- Module audit (pack.py): the 4 rebuilt modules differ from E5C4 ONLY by
  the documented tracing additions (imports/exports/CRC maps identical,
  E5C7+E5C9 markers present); 94/98 payloads byte-identical.
- CHECK (a) PASS: `fstab.qcom` byte-identical to E5C4; zero non-block
  `first_stage_mount` sources; E5BY bind pattern absent.
- CHECK (b) PASS: helper byte-identical to reviewed E5C4 (mechanism (c)
  kept); post-switch resolution proof retained (switch_root →
  pid1_chroot → 1/root/system/bin/init → E5C4 on-device spawn+locator+lookup).

`verify.sh` additionally checks the manifest, `ALLOW_RUN` hash, shell
syntax/shellcheck, and independently reopens the published image through
`pack.py --verify`.

Build/pack provenance: `build.sh` verifies E5C4 base hash, the 2 reused
E5BV binaries and pinned kernel sources, reproduces E5BV/E5C4 module
behavior (provenance assert), then applies only the E5C7 + E5C9 delta
patches and rebuilds with the pinned clang-r450784e toolchain. `pack.py`
is the exact script that generated this image. `verify.sh` is the exact
verifier.

## One-run command

Review `ALLOW_RUN`, stock #155 recovery and `STOP_ALL_TESTS` first. Stage the image and script on the rooted OnePlus 8T host at `/data/local/tmp/fx3-e5c9/` with the same names, then execute:

```sh
sh /data/local/tmp/fx3-e5c9/run-e5c9-8t.sh
```

The runner refuses a second attempt for the same image hash. It performs the stock identity check, one `fastboot boot`, timed captures and stock recovery. `result.code=0` certifies only the harness live-and-return checks, not audio success.

## Expected runtime markers

Capture the raw ring at first ADB and again around 65 and 90 s device
uptime with the candidate boot ID (daemon windows at device
10/20/30/45/65/90 s; host snapshots at 38/65/90/116 s; dmesg-follow to
126 s host). Logging is bounded to the named traffic (glink lpass
IPCRTR/apr channels, QRTR DATA frames, PDR listener/match/result,
SSCTL/peer events) to avoid timing perturbation. Use raw kernel
timestamps and the candidate boot ID:

1. Gate proof: `FX3E5C9 glink trace gate=txn corr=tx+iid+rx_done` (new
   build running); helper `FX3E5C4 pd_mapper spawn`, locator `node=1`,
   locate `instance=74 rc=0`, E5C7 `pdr_retry armed/fire/pass/state`
   (E5C4/E5C7 behavior kept).
2. TX/RX correlation: `FX3E5C9 glink_tx_corr ch=IPCRTR ... fifo_rc=0`
   joined by iid to `FX3E5C9 glink_rx_done_corr ch=IPCRTR ... known=1`.
3. Wire truth: `FX3E5C9 qrtr_data_ingress ... msg=0x20` (listener txn) /
   `msg=0x22` (indication) with ver/src/dst/txn; `FX3E5C9 qrtr_data_route
   result=local` (delivered) vs `forward` vs `drop_*`; E5C7 `qrtr_ns
   new_server` keeps full service tuples (SSCTL 43 / notifier 66/74).
4. PDR decode: `FX3E5C9 pdr_notifier_match ... match=1` (match trace);
   `FX3E5C9 pdr_listener_send ... txn=` + `FX3E5C9 pdr_listener_result ...
   origin=remote` (remote state, result/error/state_valid) vs `FX3E5C9
   pdr_listener_wait ... origin=local_timeout` (local DOWN fallback).
5. Sysmon: `FX3E5C9 sysmon_lookup_add self=adsp ...`;
   `FX3E5C9 ssctl_match decision=accept` (AP discovery closes);
   `FX3E5C9 sysmon_notify_attempt/skip` + `FX3E5C9 sysmon_send_event ...
   ret= path=` (peer-event attempts/skips/results, zero new txns).
6. Downstream (only if UP arrives): valid remote UP state `0x1fffffff`
   with `ispdup=1`; then audiopd INIT TX/RX and APR CORE RX.

## Decision markers

| Observation | Verdict |
|---|---|
| FIFO TX without correlated RX_DONE | Boundary stays at addressed delivery / remote consumption |
| RX_DONE with no matching wire response | DSP QRTR/QMI handling |
| Matching wire response dropped before listener completion | AP routing / decode / transaction issue |
| SSCTL callback match closes AP discovery | AP discovery done; move down the table |
| Failed / skipped peer event | Coordination candidate |
| Firmware hash / segment / PAS discrepancy | Loader candidate (timing correlations alone leave causality open) |
| Valid remote UP (`0x1fffffff`) from response or indication + `ispdup=1` | Handoff to daemon bring-up; then correlate audiopd INIT TX/RX and APR CORE RX |

The known 896-vs-960 `q6_pdr_dlkm` ABI mismatch stays out of scope until
locator/PDR is green (separate rebuild).

## Risks and blockers

- The added lines are `pr_info` on paths that already log (same gate for
  glink; DATA-only for QRTR; listener/match/result and SSCTL/peer events
  for PDR/sysmon). Log volume grows modestly on IPCRTR in the 6–60 s
  window; the 8 MiB log buffer and ratelimited IRQ line are retained, and
  E5C7 fit comfortably — logging-induced timing change is bounded to the
  named traffic.
- The PDR retry adds at most two extra 5 s QMI txns on the single-thread
  PDR notifier workqueue (kept from E5C7); a wedged txn delays (not
  deadlocks) the queue, and the timer is cancelled synchronously in
  release. Sysmon adds zero transactions and zero waits. No boot-hang
  path is introduced (no fstab/import/class change; no new imports that
  could fail to resolve — asserted offline).
- If UP arrives but daemons still stall at vold/keystore/userdata, that is
  the pre-existing class-main ordering issue, isolated by this run, not
  scope for this image.
- E5C9 does not modify SSCTL/sysmon behavior, ADSP firmware, vendor audio
  DLKMs (896-vs-960 stays out of scope), or init supervision of the mapper
  (`init.svc.vendor.pd_mapper` stays empty by design).

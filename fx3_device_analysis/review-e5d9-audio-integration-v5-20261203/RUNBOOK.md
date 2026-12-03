# E5D9 v5 offline checks and future acceptance

This tree is blocked for combined deployment by the Kona APR ownership conflict in REPORT.md. The existing hold, delay and bypass images are offline diagnostics. This file records acceptance conditions for a later separately reviewed run.

## Offline review

Run the build, all three pack commands and verifier from REPORT.md. Keep each candidate image SHA, the ELF/CRC evidence, the per-arm readback and the raw test output. The build command rebuilds the GLINK/PDR transport pair and the pack command uses the pinned E5D0 Image. A combined build requires a separate verified single-owner vendor audio cohort and an updated ramdisk closure.

## Hold falsification

Use the three separately pinned images and record the exact image SHA and matching baked arm marker. On each eligible boot capture raw kmsg starting at link startup. Keep the boot ID and one consistent timebase.

| Observe | Required evidence |
|---|---|
| LPASS start | `gate=start`, baked arm, timeout and delay values. Record channel markers for IPCRTR and `apr_audio_svc`. A deadline is already armed at GLINK start. |
| Mapper then notifier | A single helper-spawned `/vendor/bin/pd-mapper` PID, QRTR locator service 64/0x40, PDR instance 74, listener TX and validated UP, in that order. CORE can try to send before notifier discovery. |
| Hold and FIFO write | Post-selection `avail_b` and `iid`. Record first attempt `tx_rc`, `submitted` and `mbox_rc`. On FIFO publication record the write extent `seq` and consumer position `rpos`. `submitted=0` means the mailbox result is unavailable. `rpos=-1` means consumer position is ambiguous. |
| Same-generation retry | H/D require `apr_resume matched=1` after the whole FIFO submission and a response for the same destination, opcode and token. The bypass arm records would-hold attempts with `bypass=1`. |
| SSR | A reset changes generation. Pending older UP must produce no release in the new generation. Keep the new connection, UP and release evidence together. |

- Hold H should release on validated `remote-up`. H is inconclusive if CORE never attempts a send, and fails if valid APR DATA reaches the FIFO before UP. `timeout-no-up` records failure of the readiness path.
- Bypass O should reveal whether APR DATA before UP pins the LPASS FIFO. If O reaches UP after successful pre-UP APR DATA with no FIFO stall, the experiment has failed to support the need for a hold. If the FIFO pins, compare the consumer offset to the written frame extent. A kernel mailbox return establishes the mailbox API result. DSP IRQ dispatch needs separate telemetry.
- Compare H and D only when they see the same first APR identity. D needs an `apr_hold up=1` within the delay window, `delay-elapsed`, the matching submit and a CORE response. An unexercised post-UP delay window is inconclusive.
- Record the first missing prerequisite on failure. Keep first-run evidence by image SHA and retain the raw traces before any further decision.

## Same-boot audio acceptance after the ownership blocker is closed

1. Record the helper mapper spawn/exec and verify the one live mapper PID, executable and PPID. Then join locator 0x40 → notifier 74 → listener transaction → UP/ispdup on the same boot. E5D4 anchors are `run1/dmesg-mid.txt:9580,9605,9611,9618,9619,9637` under the E5D4 review. The v4/v5 helper owns the early spawn. Init declares `vendor.pd_mapper` as class core. Capture its status separately and fail if it also starts a second mapper. Verify class-main progression independently.
2. Identify the init-managed `/vendor/bin/adsprpcd audiopd` PID and record the open ADSP FastRPC fd from that PID's fd table. Join `init_enter`, process-group TX and RX by TGID, ctx/session and matching operation, then `retval=0` and `static_init_done proc=audiopd rc=0`. Require the daemon and kernel records to agree.
3. Verify the single APR owner and load the audited 5.15 vendor closure in order from its rebuilt ELF graph. Record module load, effective DT binding, probe completion, ALSA `kona-mtp-snd-card`, exposed PCMs and the declared HAL instance. If HAL opened before module staging, set up and verify the route again with the staged driver cohort.
4. Record audible speaker output through `tinyplay` or the HAL test path. Use an external 1 kHz sine at 80 dB SPL measured 10 cm from the selected mic, with 3 s stimulus in a 5 s 48 kHz/16-bit mono capture. Save the WAV and raw capture log. The stimulus window should show a 1 kHz ±2% peak at least 20 dB above the measured baseline and a peak below −3 dBFS. Confirm the acoustic input route and retain the waveform and spectrum. The earlier and later portions provide the baseline noise measurement.
5. Verify SoundTrigger HAL publication, framework SoundTrigger middleware and system_server/boot progression on the same boot. Preserve the first-run trace and confirm return to the stock identity using the separately reviewed recovery procedure.

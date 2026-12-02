# E5BF / A4 Kona ADSP start diagnostic

The E5BE early snapshot shows `remoteproc0` bound to
`17300000.qcom,lpass` with firmware `adsp.mdt` and state `offline`.
Its last preserved collection loses ADB near device uptime 27.79 s.
The saved data contains no start-write receipt. It contains
`firmware_rc=-1` and a live cmdline without the packed
`firmware_class.path` or `log_buf_len` extensions. The vendor path
parameter getter returns -1 for an empty path list. Treat the reported
timing of the loss as an observation and the failing kernel stage as
unknown. [E5BE evidence](../review-e5be-fastrpc-sysmon-20261203/device-run)

## Packed changes

- The PAS module retains the E5BE probe traces, optional sysmon defer,
  and the PAS auth/READY error exits. A Kona-only read-only module
  parameter, `fx3_start_trace`, records entry and return for Q6 prepare,
  power/clock and regulator votes, firmware request, MDT loading, PAS
  auth/reset, READY wait and metadata cleanup. Kona ADSP always uses the
  five-second READY limit and a finite RMB poll when an RMB exists.
- The helper opens PID 1's current root on each preflight poll.
  After a readable ELF `adsp.mdt` appears under
  `/vendor/firmware_mnt/image`, it sets the firmware-class path and
  reads the value back. It writes checkpoint data at device uptime
  +10/+18/+24 s to `/dev/fx3-e5bf-diag.txt`. The file includes boot ID,
  firmware readiness, current rproc state, and probe/start traces.
  After +25.5 s, one child can write `start` to the exact offline ADSP
  rproc after the firmware, firmware path and rproc checks pass. The
  preflight ends at +44 s. The child records the sysfs return and state.
  The independent observer polls the trace at 100 ms and marks
  `actual_start_result=pending` after eight seconds if the write has
  yet to return. An SMC already in secure firmware has no safe
  cancellation path from this helper. Neither the observation cap nor
  READY's five-second timeout can make a hung secure call return.
- Kernel Image, DTB, both boot-v2 command fields and every other CPIO
  entry compare byte-for-byte with E5BE. `vendor`, `odm`, boot and
  reserve5 have no write steps in this bundle.

## Offline verification and one boot

Run `./build-modules.sh` and `python3 pack.py` in this directory.
ThinLTO used the matching vendor output, frozen kernel Module.symvers
and filtered peer Module.symvers. Readback compares both boot-v2
command fields and confirms exactly two CPIO content replacements.
PAS retains 128 imported CRCs and one exported CRC. GATE1–6 passes
with 90 modules and 5,997 matching import CRCs. Run
`sha256sum -c SHA256SUMS` from this directory. See
[payload-readback.txt](payload-readback.txt),
[offline-gate.txt](offline-gate.txt) and [SHA256SUMS](SHA256SUMS).

Place `E5BF-fastrpc-start.img`, `ALLOW_RUN` and
`work/run-e5bf-8t.sh` in `/data/local/tmp/fx3-e5bf/` on the rooted
8T OTG host. Review the existing STOP disposition and verify completed
stock #155 on PEDM00/OP4E5D. Run once as root on the 8T.

    /system/bin/sh /data/local/tmp/fx3-e5bf/run-e5bf-8t.sh

The runner attempts host +10/+18/+24 s captures and continues through
+58 s. A live candidate triggers additional same-boot dmesg and rproc /
rpmsg snapshots. Capture is bounded at +62 s, then a separate 60 s
stock wait begins after reboot dispatch. Keep `diag-*.txt`, their
`.status` and `.err` files, `root-diagnostics.txt`, `snap-*.txt`,
`dmesg-*.txt` and the run and recovery logs. Preserve partial data on
disconnect. The /dev diagnostics disappear at reset.

Use `fw_path_readback rc=0` and `start_write_enter` to establish the
attempt. Use the last matching `*_enter`/`*_rc` pair and the actual
`start_write_rc` to locate failure or success. If start returns zero
and state is `running`, check for an ADSP/lpass rpmsg binding and
successful FastRPC transport. Character device presence alone was
already observed on E5BE. Harness result 0 means the runner saw both
the candidate and the stock return without a captured kernel fault.
If reboot is unacknowledged and the phone remains unresponsive, the
operator controls force reset. This candidate was verified offline.

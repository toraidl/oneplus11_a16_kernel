# E5BC A2 FastRPC probe diagnostic

Packed E5BA reached 5.15 and stock #155 returned. Its early snapshot
shows bound IPCC, ADSP SMP2P and AOP QMP, with lpass still deferred
and an empty reason. The first dmesg contains only the last 250 ms
around T+7.2 s of kernel time. This capture cannot identify the
first failing PAS call or verify how the bootloader passed the
extra command line, since the shell read of /proc/cmdline failed.
The reported stock firmware/transport restart is separate evidence
for the stock path.

E5BC preserves packed E5BA's Image, DTB and both boot-v2 cmdline
fields. Its ramdisk changes exactly three files.

- qcom_q6v5_pas.ko logs match data, SCM readiness, firmware name,
  memory, DMA setup, XO, regulator names and acquisition, power domains,
  QMP, Q6V5 init, GLINK/SMD/sysmon/SSR and rproc_add. The E5BA auth
  and READY error handling and helper-owned start are carried forward.
- qcom_q6v5.ko logs each of the five IRQ lookup and request results,
  followed by the SMEM stop-state lookup. An IRQ lookup returns a
  positive Linux IRQ number on success. Request results use zero.
- The root helper keeps the A start gate and uses PID 1 root-relative
  diagnostics at T+8, +18 and +34 s while waiting, around a start if
  reached, and at timeout. It gathers deferred devices, SCM and PAS
  driver directories, SCM and lpass driver links, XO/RPMh clock rows,
  relevant regulator and interrupt rows, lpass uevent/modalias,
  live cmdline and firmware path. Each path reports errno and content.

Both rebuilt modules expose a read-only fx3_probe_trace parameter
containing their latest Kona ADSP attempt independent of printk.
An explicit -EPROBE_DEFER records the specific step with dev_err_probe.
GLINK/SMD/SSR markers indicate that their setup calls ran, and channel
binding still needs RPMsg evidence.

The helper writes the diagnostic text to /dev/fx3-e5bc-diag.txt in the
running boot's tmpfs. The 8T runner saves it in the snapshots and as
root-diagnostics.txt before reboot. The capture includes boot ID,
timestamps and the operation results. It adds no explicit probe retry.

## Offline verification

Run ./build-modules.sh and python3 pack.py to rebuild. The two modules
retain their packed E5BA imports, export CRCs and dependency lists.
The added diagnostic imports resolve against the frozen kernel. The
exact CPIO replacements, both boot command-line fields and the packed
Image and DTB are checked by pack.py. See payload-readback.txt,
offline-gate.txt and SHA256SUMS.

## One temporary boot

Copy E5BC-fastrpc-probe.img, ALLOW_RUN and work/run-e5bc-8t.sh to
/data/local/tmp/fx3-e5bc/ on the 8T OTG host. After reviewing the active
STOP record, run there as root.

    /system/bin/sh /data/local/tmp/fx3-e5bc/run-e5bc-8t.sh

The runner sends the pinned candidate once and gives stock #155 a fresh
60 seconds after reboot dispatch. Return the new run's
root-diagnostics.txt, its .err file if populated, the early snapshot
and run.log. Use the first negative stage to select the supplier fix.

- scm_available=-517 means inspect the SCM driver binding and its DT node.
- clk_xo=-517 means inspect the RPMh clock provider and clock specifier.
- irq_wdog_lookup=-517 means inspect the PDC IRQ domain and the watchdog
  specifier. A request failure uses the corresponding request step.
- vdd_cx or vdd_mx=-517 means verify the matching RPMh regulator before
  deciding whether to revert the compatibility vote properties.
- rproc_add=0 and bound=0 move the investigation to the single start,
  then ADSP RPMsg. Check the actual firmware path in the root capture.

The present device evidence does not select one of these supplier edits.
E5BC was built and verified on the host. Runtime probe and FastRPC
results require the next reviewed boot.

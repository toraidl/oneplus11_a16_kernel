# E5BE A3 ADSP and FastRPC

The operator's E5BC trace reached SCM, XO, both regulators, all five
Q6V5 IRQs, and SMEM stop setup. PAS then stopped at
sysmon_setup=-517. The deferred-device reason reported that same step.

In the vendor source, sysmon creates its QMI client before making the
asynchronous SSCTL lookup. qmi_handle_init converts an unavailable
AF_QIPCRTR socket family (-EAFNOSUPPORT) to -EPROBE_DEFER. The frozen
E5BC kernel has CONFIG_QRTR unset and its packed ramdisk supplies no QRTR
module. This accounts for the defer at local QMI initialization without
requiring the remote SSCTL service to have advertised itself.

## PAS delta

- Only Kona ADSP treats sysmon -EPROBE_DEFER as optional. PAS logs
  sysmon_setup=-517 and sysmon_optional=1, warns, stores NULL, and goes
  on to SSR setup and rproc_add. The optional return does not set a
  deferred-probe reason. Other errors and other targets retain their
  existing probe behavior.
- qcom_sysmon_shutdown_acked(NULL) returns false, so the existing
  Q6V5 stop path can use its SMP2P handshake. The removal function
  already accepts NULL. The PAS txn_id reader now returns -ENODATA
  when sysmon is absent. SSCTL shutdown acknowledgement and transaction
  ID are unavailable on this path.
- E5BC's trace, one-shot helper, auth/READY error handling, Image,
  DTB and both boot-v2 command-line fields are reused. The packed
  ramdisk changes only lib/modules/5.15/qcom_q6v5_pas.ko. The module
  keeps its E5BC vermagic, dependencies, import and export CRCs.
  See src/qcom_q6v5_pas.c.patch and payload-readback.txt.

## Offline verification and one run

Rebuild with ./build-modules.sh and python3 pack.py. GATE1–6, the exact
one-entry CPIO delta, boot-v2 payload readback, and SHA256SUMS passed.

Copy E5BE-fastrpc-sysmon.img, ALLOW_RUN and work/run-e5be-8t.sh
to /data/local/tmp/fx3-e5be/ on the 8T. Review the active STOP record
and confirm the Find X3 is on stock #155. Run once as root on the 8T.

    /system/bin/sh /data/local/tmp/fx3-e5be/run-e5be-8t.sh

The runner retains the E5BC capture behavior and gives stock a fresh
60 seconds after reboot dispatch. The baked helper still writes
/dev/fx3-e5bc-diag.txt. The runner copies it to root-diagnostics.txt.

Look for sysmon_optional=1, rproc_add=0 and bound=0 in the PAS trace,
the lpass driver symlink and the ADSP remoteproc entry. The next
milestones are the helper's start result, adsp.mdt boot, state=running,
and an ADSP fastrpcglink-apps-dsp endpoint linked to the RPMsg driver.
Check for opened rpmsg channel for lpass and confirm the daemon reaches
the transport. A character device alone does not establish transport.
An auth failure or missing READY should surface as a negative start
return with the associated kernel message. Save root-diagnostics.txt,
dmesg, the early snapshot and the run log for the same boot.

This candidate has host verification only. A successful ADSP RPMsg
probe would leave separate validation for QMI/PDR and higher audio
services. E5BD is a separate image to run after E5BE has returned
to stock.

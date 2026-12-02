# E5BA FastRPC transport

E5az booted with IPCC and SMP2P bound. The reported deferred-device reason
for lpass, turing and ssc was the unbound stock AOP mailbox supplier at
`c300000.qcom,qmp-aop`. E5BA addresses that probe dependency and the
separate FastRPC RPMsg domain lookup.

## Packed changes

- The E5ay ramdisk gains `qcom_ipcc.ko`, `smp2p.ko`, and `msm_qmp.ko`.
  The startup order is `mdt_loader → qcom_ipcc → smp2p → qcom_aoss →
  msm_qmp → … → qcom_q6v5_pas`. Changes to `modules.dep` are derived
  from the staged ELF files.
- The DTB removes `mboxes` and `mbox-names` under lpass, turing, and
  ssc. These stock PIL mailboxes are unused by the Kona PAS probe.
  Turing is disabled for the ADSP run. Lpass keeps the stock CX/MX
  vote values and supply phandles, with property names the new PAS
  parser consumes. The GLINK SSR label stays `lpass`. See
  [delta.diff](dtb/delta.diff).
- PAS keeps the two nonfatal auth-error branches and also returns an error
  from the READY-timeout branch through its existing cleanup path.
  Kona ADSP auto-start is disabled. The attach path uses its existing
  cleanup on a failed READY wait. Runtime crash and shutdown paths can
  still panic and are stop conditions.
- The vendor FastRPC client recognizes both `lpass` and `adsp` as CID 0.
  This keeps GLINK and FastRPC's SSR subscription on `lpass` and lets
  the RPMsg client bind to that edge. Only the two named modules were
  rebuilt with the vendor ThinLTO/CFI configuration.
- The boot-v2 extra command line contains
  `firmware_class.path=/vendor/firmware_mnt/image log_buf_len=16M`.
  The root helper opens PID 1's current root for each poll, validates
  the firmware parameter and MDT magic, and waits for
  `17300000.qcom,lpass` with firmware `adsp.mdt`. It writes `start` once
  when the remoteproc is offline and all checks pass within 45 s.
  It logs the resulting state. The helper has no brightness action.

## Offline verification

- Image 83,369,984 bytes, below 96 MiB. Kernel Image matches the frozen
  E5aw SHA-256 `94c4cc16…`. Both boot-v2 command-line fields, kernel,
  DTB, ramdisk, and CPIO member changes were read back from the image.
- GATE1–6 passed with 90 modules, 5,981 import CRCs, and zero unresolved
  symbols or load-order errors. The two rebuilt modules have the same
  import CRC sets as packed E5ay. The external module build uses the
  frozen target's Module.symvers and the deduplicated peer symbol table.
- Run `sha256sum -c SHA256SUMS` in this directory. See
  [payload readback](payload-readback.txt) and [ABI gate](offline-gate.txt).
  Rebuild with `./build-modules.sh`, then
  `python3 ../build-pid1-diag.py fastrpc`.

## One temporary boot

Copy `E5BA-fastrpc.img`, `ALLOW_RUN`, and
`work/run-e5ba-8t.sh` to `/data/local/tmp/fx3-e5ba/` on the 8T
OTG host. After the active STOP record has been reviewed, run there as root:

```sh
/system/bin/sh /data/local/tmp/fx3-e5ba/run-e5ba-8t.sh
```

The runner validates the image pin and Find X3 identity, sends one
temporary boot, and gives stock #155 a fresh 60 seconds after reboot
dispatch. It collects targeted sysfs, dmesg/logcat, and pstore when
readable. There is no partition write or reserve5 clear. Pull only the
new run directory if evidence is needed.

On the candidate, look for bound IPCC/SMP2P/AOP and lpass drivers, then
`FX3SEL E5BA fw_ready`, `rproc_start rc=0`, and lpass `state=running`.
The ADSP `fastrpcglink-apps-dsp` endpoint should bind to
`qcom,msm_fastrpc_rpmsg` and log `opened rpmsg channel for lpass`.
A matching CID 0 response establishes traffic if captured. An RPMsg
probe error, negative start return, panic, or missing stock return
requires the first capture to be retained for review. Harness result
zero only covers live candidate ADB and verified stock recovery.
Candidate boot and transport remain unverified on hardware.

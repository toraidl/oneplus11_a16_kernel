# Provider-only control: reviewed bounded device validation

DIAGNOSTIC_ONLY. Retains v30h TLMM scan suppression and cached-direction overrides. No original TLMM, complete GPIO, PDPHY, UDC or gadget acceptance is implied.

The reviewed SMB5 image is a77043f27dcce12e936ade05ddc0077b3719b9657aab852c64eda4a68e842d0a. The provider-only image is 516774c3d318a03e5b1b859ec118ec323a704554a76f64f440d311a43f6276c6. Actual CPIO comparison confirms only init differs between them: the single SMB5 load is replaced by an explicit marker. All 28 module payloads and every other entry are byte-identical, inheriting the reviewed 1261-import audit. Boot-v2 component readback passed. pair-evidence.json and SHA256SUMS are under candidate/.

Main thread reviewed the original 54-file manifest, actual init/provider order, alarmtimer selection source and live stock preflight (7f95dee9, PEDM00/OP4E5D, kona, 4.19.325-perf+, boot_completed=1, battery100, root STOP absent). The device owner must repeat preflight immediately before each run.

Approved first command, at most once:

```sh
bash /home/bruce/kernel_build/fx3_device_analysis/exp-boot1/run-safe-ffs-test.sh /home/bruce/kernel_build/fx3_device_analysis/smb5-provider-stage-20261129/candidate/usb-cascade-repair.img smb5-rtc-adc-providers-only-20261129 300
```

Only after valid 5.15 capture, explicit provider-only marker, unchanged base/TLMM chain verified, RTC/alarmtimer and target PM8150B ADC5 IIO bound, plus safe stock recovery and boot completion, approve the second command at most once:

```sh
bash /home/bruce/kernel_build/fx3_device_analysis/exp-boot1/run-safe-ffs-test.sh /home/bruce/kernel_build/fx3_device_analysis/smb5-provider-candidate-20261129/candidate/arm-a-smb5-provider/usb-cascade-repair.img smb5-rtc-adc-consumer-20261129 300
```

Preserve host-only reserve5/proc pre/post snapshots and actual identity sidecars each run. Failure to capture, unresolved provider, unexpected reset, unsafe recovery, pre-existing or newly created STOP, or new device anomaly blocks the second run; preserve STOP and report. No flash, partition writes, provider force-bind, writer/UFS additions or USB descendants. No more GPIO scans. Base-chain runner success alone does not establish provider/SMB5 acceptance.

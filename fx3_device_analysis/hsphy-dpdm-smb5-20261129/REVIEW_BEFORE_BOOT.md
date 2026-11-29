# Review before any device run

This directory contains offline diagnostic candidates only. No candidate was
booted in this task. The existing SMB5 capture still means `rc=0` plus driver
registration but unbound; it does not mean the SMB5 probe ran successfully.

## Host-side snapshots first

Before each later run, re-identify the phone as PEDM00 / OP4E5D / kona on the
expected serial and verify it is the sole intended target. Confirm the local
`STOP_ALL_TESTS` marker is absent. Save fresh host-side pre-snapshots into the
same run directory before invoking the existing runner:

```sh
RUN_DIR=/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-hsphy-provider-reviewed-20261129
mkdir -p "$RUN_DIR"
adb -s 7f95dee9 exec-out su -c 'cat /dev/block/sdf17' > "$RUN_DIR/oplusreserve5-pre.raw"
adb -s 7f95dee9 exec-out su -c 'cat /proc/boot_dmesg' > "$RUN_DIR/proc-boot_dmesg-pre.raw"
python3 /home/bruce/kernel_build/fx3_device_analysis/hsphy-dpdm-smb5-20261129/builder/host_pre_snapshot_gate.py arm-a-hsphy-provider-only usbfix-hsphy-provider-reviewed-20261129
```

For arm B, repeat with run ID `usbfix-hsphy-smb5-reviewed-20261129` and arm
`arm-b-hsphy-then-smb5`. The gate reads only host files and marker state,
checks the 64 MiB reserve5 snapshot, nonempty boot log, and exact image hash,
then prints the runner command. It never invokes adb or fastboot.

The provider-only run must finish and its capture be reviewed before a
separate SMB5 run is considered. Do not treat an earlier run's pre-snapshot as
the next run's pre-state. The earlier provider-only run's missing pre-snapshot
remains an archival gap; it is not filled by this candidate.

## Exact runner commands (text only; not executed)

```sh
timeout 330s bash /home/bruce/kernel_build/fx3_device_analysis/exp-boot1/run-safe-ffs-test.sh /home/bruce/kernel_build/fx3_device_analysis/hsphy-dpdm-smb5-20261129/candidates/arm-a-hsphy-provider-only/usb-cascade-repair.img usbfix-hsphy-provider-reviewed-20261129 300
```

```sh
timeout 330s bash /home/bruce/kernel_build/fx3_device_analysis/exp-boot1/run-safe-ffs-test.sh /home/bruce/kernel_build/fx3_device_analysis/hsphy-dpdm-smb5-20261129/candidates/arm-b-hsphy-then-smb5/usb-cascade-repair.img usbfix-hsphy-smb5-reviewed-20261129 300
```

Expected image SHA-256 values:

- Arm A, HS-PHY provider only: `3e276e0a6e5c0619fa727b6e225b702b6295265f157e1da89d32199252e60be1`
- Arm B, HS-PHY then SMB5: `cbc34c9402d48676eeaf933ce65290caf3d6c9599c533b8b605d1a60c3042451`

The next acceptance gate is HS-PHY platform bind plus an actual DPDM
regulator class object associated with `/soc/hsphy@88e3000`. Arm B should
then be reported separately for SMB5 load rc, driver registration, bind, and
deferred-list result. No USB2 PHY init, PDPHY, UDC, or data-path success is
implied by those provider results.

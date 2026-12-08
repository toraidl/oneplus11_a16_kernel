# Stage B packed boot image (built offline, not flashed)

Produced by `../pack-stage-b-boot.py` from the boot-45 baseline with the Stage B
gauge module. The image itself is **not** committed (91 MB); only its hash and
validation record are.

| Item | Value |
| --- | --- |
| base | boot-45, `e706f0f9…` |
| output | `boot-stage-b.img`, 91,086,848 B |
| output SHA-256 | `d591bc4024c7da44bd728f7595e26b75a6f18cd3a1c695fe686da94047ba29fa` |
| headroom to the boot cap | 9,576,448 B |
| kernel payload | unchanged, `6f1c834c…` |
| DTB tail | unchanged |
| changed ramdisk members | exactly `lib/modules/5.15/fx3-bq28z610-bms.ko` |
| new module | `9d3ae6f0…`, 454,784 B, vermagic exact |

Repack validated by the packer's own readback plus an independent parse: the
kernel payload hashes to `6f1c834c…`, the ramdisk decompresses, every cpio entry
parses through the trailer, and the gauge member hashes to the new module.

Gates that passed: member count and order unchanged, only the gauge member
changed, `modules.load` keeps the gauge row immediately before
`qpnp-smb5-main.ko`, no `modules.dep` row for the gauge, header `dtb_size` still
matches the tail, total size under the 100,663,296 B cap.

Not done here: flashing, fastbootd, device-side readback. The post-flash gate is
`cat /sys/bus/i2c/devices/3-0055/identity_snapshot`; see
`../stage-b-build/CHECKLIST.md`.

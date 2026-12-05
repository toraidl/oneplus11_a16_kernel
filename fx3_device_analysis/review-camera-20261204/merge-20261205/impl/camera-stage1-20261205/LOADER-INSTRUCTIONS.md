# Coordinator staging instructions for camera-stage1-20261205

Do not place these two ELFs in the top-level `/data/local/tmp/fx3mods/*.ko` glob.
The loader pinned in the candidate expects exactly:

- `/data/local/tmp/fx3mods/camera-stage1-20261205/camcc-sm8250.ko` — 509584 bytes, sha256 `11151a1849c561a0ed4fa1469b950999e0f617dcb004af4faff1da34d410b93f`
- `/data/local/tmp/fx3mods/camera-stage1-20261205/camera.ko` — 46413152 bytes, sha256 `c7fe85a0fdaf22d04e6ff7cd69673e1be8ede5355a038ab6ee59ddd869988c25`

Precheck `/data` space: the final pair is 46,922,736 bytes; temporary-plus-final staging needs about 94 MiB before log headroom.

Example publish flow (coordinator executes; this implementation did not):

```sh
adb -s 7f95dee9 shell 'df -k /data; mkdir -p /data/local/tmp/fx3mods/.camera-stage1-20261205.tmp'
adb -s 7f95dee9 push camera-stage1-20261205/camcc-sm8250.ko /data/local/tmp/fx3mods/.camera-stage1-20261205.tmp/
adb -s 7f95dee9 push camera-stage1-20261205/camera.ko /data/local/tmp/fx3mods/.camera-stage1-20261205.tmp/
adb -s 7f95dee9 shell 'cd /data/local/tmp/fx3mods/.camera-stage1-20261205.tmp && stat -c "%s %n" camcc-sm8250.ko camera.ko && sha256sum camcc-sm8250.ko camera.ko'
# Stop if any size/hash differs or if the final target already exists with different bytes.
adb -s 7f95dee9 shell 'test ! -e /data/local/tmp/fx3mods/camera-stage1-20261205 && mv /data/local/tmp/fx3mods/.camera-stage1-20261205.tmp /data/local/tmp/fx3mods/camera-stage1-20261205'
```

If the final target already exists, verify both exact sizes/hashes there and use it only when both match; otherwise stop and preserve the mismatch evidence rather than overwriting it.

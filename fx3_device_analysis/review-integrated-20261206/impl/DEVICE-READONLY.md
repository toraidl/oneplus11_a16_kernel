# Read-only target and heartbeat check

No state-changing command was issued. No image was booted.

- ADB endpoint: `192.168.144.247:5555`
- Device identity: product/device `OP4E5D`, board `kona`, model family
  `PEDM00` / Find X3.
- Build fingerprint:
  `OnePlus/PEDM00/OP4E5D:17/CP2A.260605.016/C.3601857-f47121-f4775e:user/release-keys`
- Read boot ID: `c294170a-53d0-404d-98ca-8e9d06e50799`
- Read uptime: `1126.39 s` at identity capture; `1126.39 s` at the following
  heartbeat-file read began.

The following data-side files were present and readable:

- `/data/local/tmp/fx3mon/fx3-heartbeat.sh` (1,338 bytes)
- `/data/local/tmp/fx3log/capture.sh` (5,710 bytes)
- `/data/local/tmp/fx3log/heartbeat.log` (11,260 bytes)
- `capture.sh:134` contains the heartbeat launch:
  `( sh /data/local/tmp/fx3mon/fx3-heartbeat.sh >/dev/null 2>&1 & ) &`
- The last eight saved heartbeat lines still refer to the earlier boot ID
  `06568873` and end at uptime 1035.97 s. They are archived prior-boot
  evidence, not current-boot heartbeat activity.

The integrated ramdisk does not replace `capture.sh` or remove/truncate the
heartbeat directory or log. It does not embed a second copy of the heartbeat
script; the existing data-side startup path was confirmed, and a second
launcher could create duplicate heartbeat writers.

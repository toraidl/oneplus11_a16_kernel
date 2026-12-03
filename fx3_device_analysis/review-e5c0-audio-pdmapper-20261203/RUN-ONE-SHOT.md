# E5C0 one-run runbook

Standing constraints: one reviewed temporary boot only; no flash, partition write, bootloader/vbmeta change or retry loop. Preserve first-run evidence and do not overwrite captures.

## Preconditions

1. Confirm the target is stock #155 PEDM00/OP4E5D, boot completed, bootloader unlocked, USB serial `7f95dee9`.
2. Confirm no active `STOP_ALL_TESTS` on the 8T host and that stock recovery is understood.
3. Copy exactly these names to the rooted OnePlus 8T host:
   - `/data/local/tmp/fx3-e5c0/E5C0-kona-audio-pdmapper.img`
   - `/data/local/tmp/fx3-e5c0/ALLOW_RUN`
   - `/data/local/tmp/fx3-e5c0/run-e5c0-8t.sh`
4. Image SHA-256 must be `7f4f37fc0d3539b0c294868309b889b3cfef1388ab5df97e12f447a887418fab` (84557824 bytes); `ALLOW_RUN` must contain exactly that hash plus image name.

## Execute

```sh
sh /data/local/tmp/fx3-e5c0/run-e5c0-8t.sh
```

Do not rerun after a failed or partial attempt: the runner creates an attempt directory keyed by the image hash and intentionally refuses a second attempt. Collect the printed `run-…` evidence directory back to the host workspace before analysis.

## Minimum evidence to preserve

- `run.log`, `result.code`, all identity files, `fastboot-boot.txt`;
- raw `dmesg` snapshots/follow capture and logcat;
- all `daemon-*/init-state.txt` (now including `vendor.pd_mapper` state, init PID, `ro.boottime`), `ps.txt`, FastRPC fd captures and service properties;
- helper `/dev/fx3-e5bq-diag.txt` snapshots;
- pstore/reserve5 captures and stock-return identity.

## Required extraction after the run

Search raw kernel log and logcat for:

```text
Parsing file /init.qcom.rc
Unable to read config file '/init.qcom.rc'
processing action (post-fs)
starting service 'vendor.pd_mapper'
init.svc.vendor.pd_mapper
ro.boottime.vendor.pd_mapper
pd-mapper
pd_mapper
NEW_SERVER|new_server|service_locator
0x40
pdr_locator_server
pdr_locate
avs/audio
msm/adsp/audio_pd
pdr_notifier|fastrpc_pdr_notifier_cb
ispdup
QRTR|qrtr|QCSI|qcsi|servreg
\.jsn|json
avc:  denied
linker|ld\.so|CANNOT LINK EXECUTABLE
```

Acceptance requires the mapper PID plus first-start timestamp (`init.svc_debug_pid.vendor.pd_mapper`, `ro.boottime.vendor.pd_mapper`), service-locator `0x40` v1 i1 publication, `pdr_locate service=avs/audio path=msm/adsp/audio_pd … rc=0` (stock instance 74), and genuine notifier `ispdup=1`. If the `Unable to read config file '/init.qcom.rc'` line persists, the probe still misses post-switch: preserve that line plus the post-fs/late-fs action ordering as the import-path verdict before deciding E5C1. If the mapper starts without publishing, the `.jsn` parser/linker/QCSI/AVC captures above are mandatory before deciding the next image.

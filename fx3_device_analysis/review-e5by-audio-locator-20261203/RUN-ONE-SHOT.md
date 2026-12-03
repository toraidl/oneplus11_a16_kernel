# E5BY one-run runbook

Standing constraints: one reviewed temporary boot only; no flash, partition write, bootloader/vbmeta change or retry loop. Preserve first-run evidence and do not overwrite captures.

## Preconditions

1. Confirm the target is stock #155 PEDM00/OP4E5D, boot completed, bootloader unlocked, USB serial `7f95dee9`.
2. Confirm no active `STOP_ALL_TESTS` on the 8T host and that stock recovery is understood.
3. Copy exactly these names to the rooted OnePlus 8T host:
   - `/data/local/tmp/fx3-e5by/E5BY-kona-audio-pdmapper.img`
   - `/data/local/tmp/fx3-e5by/ALLOW_RUN`
   - `/data/local/tmp/fx3-e5by/run-e5by-8t.sh`
4. Image SHA-256 must be `ac577a2997095e9e7d185ef4af4e27e07047311c1e99c787816fe1f98f51b5cd`; `ALLOW_RUN` must contain exactly that hash plus image name.

## Execute

```sh
sh /data/local/tmp/fx3-e5by/run-e5by-8t.sh
```

Do not rerun after a failed or partial attempt: the runner creates an attempt directory keyed by the image hash and intentionally refuses a second attempt. Collect the printed `run-…` evidence directory back to the host workspace before analysis.

## Minimum evidence to preserve

- `run.log`, `result.code`, all identity files, `fastboot-boot.txt`;
- raw `dmesg` snapshots/follow capture and logcat;
- all `daemon-*/init-state.txt`, `ps.txt`, FastRPC fd captures and service properties;
- helper `/dev/fx3-e5bq-diag.txt` snapshots;
- pstore/reserve5 captures and stock-return identity.

## Required extraction after the run

Search raw kernel log and logcat for:

```text
vendor.pd_mapper
pd-mapper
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

Acceptance requires the mapper PID/start timestamp, service-locator `0x40` v1 i1 publication, `pdr_locate service=avs/audio path=msm/adsp/audio_pd … rc=0`, and genuine notifier `ispdup=1`. If the mapper starts without publishing, the `.jsn` parser/linker/QCSI/AVC captures above are mandatory before deciding the next image.

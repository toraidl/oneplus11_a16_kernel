# E5C4 one-run runbook

Standing constraints: one reviewed temporary boot only; no flash, partition write, bootloader/vbmeta change or retry loop. Preserve first-run evidence and do not overwrite captures.

## Preconditions

1. Confirm the target is stock #155 PEDM00/OP4E5D, boot completed, bootloader unlocked, USB serial `7f95dee9`.
2. Confirm no active `STOP_ALL_TESTS` on the 8T host and that stock recovery is understood.
3. Copy exactly these names to the rooted OnePlus 8T host:
   - `/data/local/tmp/fx3-e5c4/E5C4-kona-audio-pdmapper.img`
   - `/data/local/tmp/fx3-e5c4/ALLOW_RUN`
   - `/data/local/tmp/fx3-e5c4/run-e5c4-8t.sh`
4. Image SHA-256 must be `2671e3f16237bf8614b52eaa9c73f4335d0e52204c16c1822ada1b111d5a4632` (84557824 bytes); `ALLOW_RUN` must contain exactly that hash plus image name.

## Execute

```sh
sh /data/local/tmp/fx3-e5c4/run-e5c4-8t.sh
```

Do not rerun after a failed or partial attempt: the runner creates an attempt directory keyed by the image hash and intentionally refuses a second attempt. Collect the printed `run-…` evidence directory back to the host workspace before analysis.

## Minimum evidence to preserve

- `run.log`, `result.code`, all identity files, `fastboot-boot.txt`;
- raw `dmesg` snapshots/follow capture and logcat;
- all `daemon-*/init-state.txt` (including `vendor.pd_mapper` state, init PID, `ro.boottime`), `ps.txt`, FastRPC fd captures and service properties;
- helper `/dev/fx3-e5bq-diag.txt` snapshots (E5C4 spawn markers live here);
- pstore/reserve5 captures and stock-return identity.

## Required extraction after the run

Search raw kernel log, helper diag sink, and logcat for:

```text
FX3E5C4 pd_mapper spawn
pd_mapper stat rc=0
pd_mapper exec_enter
FX3E5C4 pd_mapper exec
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

Acceptance requires the mapper PID (from `FX3E5C4 pd_mapper spawn` plus `ps` showing `/vendor/bin/pd-mapper` parented to init) and, on the QRTR layer, service-locator `0x40` v1 publication, `pdr_locate service=avs/audio path=msm/adsp/audio_pd … rc=0` (stock instance 74), and genuine notifier `ispdup=1`. Note the deliberate divergence: `init.svc.vendor.pd_mapper` is expected to stay EMPTY because the mapper runs outside init supervision (see REPORT.md); the PID/QRTR/PDR evidence is authoritative, not the init property. If only `pd_mapper stat rc!=0` or `exec_rc` lines appear, the spawn path failed before exec: preserve the helper diag plus `stat`/`avc`/`linker` lines before deciding the next image. If the mapper starts without publishing, the `.jsn` parser/linker/QCSI/AVC captures above are mandatory before deciding the next image.

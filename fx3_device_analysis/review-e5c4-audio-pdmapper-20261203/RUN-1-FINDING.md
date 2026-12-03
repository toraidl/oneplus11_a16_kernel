# E5C4 run 1: locator works, audio PD reports DOWN — DSP side silent

Image `2671e3f16237bf8614b52eaa9c73f4335d0e52204c16c1822ada1b111d5a4632`.
Booted once from stock #155 (`e6a63b20...`); candidate
`5.15.197-o-g5f6c469e916c-dirty` (`9064e32e...`) lived past 57 s
device uptime with ADB. The +130 s watchdog rebooted and stock #155
(`96692349...`, `#155`) returned. No partition was written.

## What passed (the locator breakthrough)

- Helper spawned stock `/vendor/bin/pd-mapper` at 6.925 s (t_ms=6909,
  pid 518, PPID 1, user system). Process confirmed alive at 57 s.
- `pdr_locator_server node=1 port=16388` at 6.96 s — kernel QRTR
  service discovery works.
- `pdr_locate service=avs/audio path=msm/adsp/audio_pd instance=74
  rc=0` at 6.96 s — the exact expected lookup succeeds, matching
  stock's instance 74.
- The mechanism-(c) bet paid off: no fstab change, no hang, full
  E5BV-class evidence plus the locator.

## What failed (new layer: DSP audio PD DOWN)

- `pdr_state cid=0 path=msm/adsp/audio_pd lookup=audio_pdr_adsprpc
  state=DOWN ispdup=0` at 12.01 s. The locator resolves the service,
  but the DSP-side audio PD never reports UP.
- Consequently: no `pg_rx`, no `static_init_done`, 4 `pg_tx` from the
  sensors daemon all `-110`; no `glink_rx_done`, no `apr_rx`, 5
  q6core retries all `rc=-110 state=0`. The firmware audio service is
  not answering because its PD is DOWN on the DSP — not because the
  AP can't reach it.
- `pdr_locate service=tms/servreg path=msm/adsp/sensor_pd
  instance=0 rc=-6` — sensors PD also absent (`-6` = no such service
  yet).
- Late window lost in the watchdog reboot as usual.

## Classification

Per the REPORT decision tree: locator discovery now SUCCEEDS (step 2
closed); lookup succeeds; the failure is at genuine notifier UP —
the ADSP firmware has not brought `msm/adsp/audio_pd` UP by 12 s
(and still DOWN through 57 s). On stock #155 the UP arrives at
6.651 s, ~0 ms after the notifier connects. Possible causes: (a) the
ADSP firmware boot on the candidate is incomplete/slower (6 s gate vs
stock timing? remoteproc `state=running` was confirmed, audio PD still
DOWN); (b) the audio PD on the DSP depends on something the candidate
doesn't provide (a GLINK edge, a sensor/audio sub-PD ordering, modem
coordination); (c) the notifier registration vs DSP announcement race.

## Next

Hand this to the audio worker with the mid-window evidence. The
questions are now DSP-side, not AP-side:

1. Compare ADSP firmware boot completion on candidate vs stock: does
   the candidate's ADSP reach the same `PAS READY`/sub-PD state as
   stock by 12 s? What brings `audio_pd` UP on stock at 6.651 s?
2. Is there an ordering dependency (sensors PD? modem?) — candidate
   shows both audio AND sensor PDs absent.
3. Consider longer waits / re-locate retries past 12 s, and tracing
   the notifier callback for DOWN vs never-called.

Do not retry E5C4 as-is for the UP acceptance; a re-run is only useful
with new DSP-side tracing or a timing/ordering change. Keep mechanism
(c) — it works.

## Preserved

`run1/identity-pre.txt`, `run1/image.sha256`,
`run1/fastboot-boot.txt`, `run1/identity-candidate.txt`,
`run1/dmesg-mid.txt` (1.53 MB), `run1/counts-mid.txt`,
`run1/mapper-ps.txt`, `run1/uptime-mid.txt`,
`run1/identity-after.txt` (stock). Late-window captures empty.

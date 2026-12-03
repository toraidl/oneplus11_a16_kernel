# E5BV run 1: IPCRTR binds, but no locator, no PDR UP, no APR RX

Image `cda6e6028f1f520d92b3cd0f2864275f346b86bf38cdd0054c143adb0ea60e35`.
One temporary boot from stock #155 (`ff066177...`); candidate
`5.15.197-o-g5f6c469e916c-dirty` (`efc098f8...`) lived to ~70 s device
uptime with ADB; the +130 s watchdog then rebooted and stock #155
(`52ea83c1...`, boot_completed=1) returned normally. No partition was
written. The late (~100 s) window was lost when ADB dropped during the
watchdog reboot; the 70 s `dmesg-mid.txt` (1.59 MB) is the primary
evidence.

## What passed

- `qrtr.ko`/`qrtr-smd.ko` load from init; `FX3E5BV qrtr_smd_bound
  channel=IPCRTR net_id=2` at 7.08 s; the ADSP IPCRTR rpmsg device
  binds `qcom_smd_qrtr`. The QRTR transport gate from the Sol analysis
  is cleared.
- `pdr_add_lookup enabled for avs/audio (audio_pdr_adsprpc,
  msm/adsp/audio_pd)` at 2.94 s. ADSP firmware start path works:
  `start_write_rc=0`, `state=running` (~7.06 s).
- APR channel opens (`APR channel=apr_audio_svc domain=4 pdr=none`);
  24 CORE APR TX all `send_rc=0` with `fifo_rc=0`; APR announce at
  9.42 s publishes 20x512 intents (`announce_done`). TX after announce
  still goes out cleanly.

## What failed (all through 70 s)

- **No QMI service-locator discovery**: `pdr_locator_server=0`,
  `pdr_locate=0`. The `pdr_state`/`pdr_gate`/`pg_wait_done`/
  `static_init_done` markers never appear. IPCRTR is bound but the
  locator never resolves `avs/audio`, so there is no `audio_pd UP`
  (`ispdup=1` never observed).
- **No APR reply at any layer**: `glink_rx_done=0`, `glink_rx_data=0`,
  `glink_rx_handoff=0`, `apr_rx=0`, `q6core_rx=0`. All 6 q6core retries
  return `rc=-110 state=0`. FIFO TX succeeds but remote consumption is
  never confirmed — the firmware audio service never answers, consistent
  with audio PD never reporting UP.
- **FastRPC symmetry**: 6 `pg_tx` (all from tgid=537, the sensors
  daemon, both `INIT_ATTACH_SENSORS` and audio create-static shapes)
  all `rc=-110`, zero `pg_rx`. Sensors PD calls fail the same way as
  audio.
- **Daemons**: `vendor.adsprpcd`, `vendor.adsprpcd_audiopd`,
  `adsprpcd_audiopd` all state empty through 70 s; `vendor.sensors`,
  `vold`, `keystore2`, `keymaster` running. `logcat` is dominated by
  vold waiting on `keystore2/IKeystoreService`. No soundcards
  (`--- no soundcards ---`).
- **Vendor audio DLKM ABI**: `FX3MOD reject q6_pdr_dlkm:
  this_module_size=896 expected=960` — the stock vendor audio modules
  (`audio_q6_pdr` et al.) refuse to load against the 5.15 ABI, so even
  a CORE reply could not register a card without rebuilt DLKMs.

## Classification (per REPORT decision tree, step 2/4)

This is **locator-discovery absent with IPCRTR bound** (tree step 2),
not a host GLINK delivery loss: TX reaches FIFO cleanly post-announce
but there is never an `RX_DONE`, and the PDR locator never reports a
server. The next inspection is the original provider of QMI Service
Locator `0x40` and its ordering in the stock configuration/boot logs —
kernel QRTR name service vs the QMI service locator are different
layers, and something the stock stack provides (servreg daemon?
modem/Q6 coordination? SELinux/userspace QRTR node?) is missing.

## Preserved

`run1/identity-pre.txt`, `image.sha256`, `fastboot-boot.txt`,
`identity-candidate.txt`, `dmesg-early.txt` (1.33 MB),
`dmesg-mid.txt` (1.59 MB), `init-early.txt`, `init-mid.txt`,
`diag-early.txt`, `uptime-mid.txt`, `logcat-mid.txt`,
`identity-after.txt` (stock), `dmesg-post.txt`. Late-window captures
are empty (ADB dropped during watchdog reboot).

## Next

1. Hand the mid-window evidence to the audio worker: trace why
   `pdr_locator_server` never appears despite IPCRTR bound — compare
   stock #155 boot logs for the `0x40` locator provider and ordering,
   and check what serves `msm/adsp/audio_pd` UP on stock.
2. The vendor `q6_pdr_dlkm` (and sibling audio DLKMs) need a 5.15 ABI
   rebuild before any card/LSM work; scope separately from the CORE
   round trip.
3. Keep the QRTR/GLINK/PDR instrumentation; a re-run is only useful
   after the locator-path change.

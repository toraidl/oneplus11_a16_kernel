# E5C7 run 1: IPCRTR alive, locator resolves, but no SSCTL and no audio PD UP

Image `f8d7bff12cb3cc29e25bf0da89c758cfa44195abcd260c109fbdce06413423bb`.
Booted once from stock #155 (`d8a72c33...`); candidate
`5.15.197-o-g5f6c469e916c-dirty` (`320523ae...`) lived past 63 s
device uptime with ADB. The +130 s watchdog rebooted and stock #155
(`b8ed6336...`, `#155`) returned normally. No partition was written.

## What passed

- **IPCRTR wire is alive both directions.** `glink trace gate`
  armed for `apr_audio_svc+IPCRTR`; announce at 6.978 s, intents
  published, 5 TX `fifo_rc=0`, inbound DATA + handoff + `RX_DONE`
  (`reuse=1 known=1`). The earlier "total DSP silence" verdict is
  corrected: QRTR/QMI traffic flows.
- **QRTR name service sees 9 announcements** from the DSP (node=5):
  services 66/43/15/51/24/4101/769, plus service 64 (0x40) from
  node=1 (the AP-side locator publication). No service-74 audio
  announcement, **no SSCTL announcement at all**.
- Locator + lookup still work (`pdr_locator_server`,
  `pdr_locate instance=74 rc=0`, same as E5C4).
- Delayed listener re-registration fires as designed (+15 s, +20 s,
  `pass`, `connected=1`) — the machinery works, but the state it
  reads stays DOWN.

## What failed

- `pdr_state … msm/adsp/audio_pd … state=DOWN ispdup=0` at 12.27 s,
  32.49 s and 59.37 s. Retries confirm it is stable DOWN, not a race.
- Only `cmd=9` payloads observed on IPCRTR (9 samples, all cmd=9);
  no service-74 announce, no SSCTL, no audio PD UP through 63 s.
- APR/q6core unchanged: all retries `-110 state=0`, no `apr_rx`.

## Classification

H-sysmon STANDS (per the package's kill/confirm table): the DSP
publishes its QRTR services, the AP locator/lookup path works, but
the ADSP never announces the sysmon control service (SSCTL) and never
brings the `audio_pd` user PD UP. The next step is DSP-firmware-side:
what gates the ADSP's SSCTL/user-PD announcement on stock (where UP
arrives at 6.651 s), and what the candidate's ADSP boot is missing
(firmware file? PAS/auth for a sub-PD? modem coordination? a GLINK
edge the candidate doesn't publish?).

## Next (Sol diagnosis -> Spark execution)

Hand the mid-window evidence to the audio analyst: `run1/dmesg-mid.txt`
(1.43 MB), `run1/counts-mid.txt`, plus the E5C4/E5BV baselines. Ask
for the stock-vs-candidate ADSP boot comparison (SSCTL at 6.641 s on
stock vs zero lines on candidate) and a minimal next change for Spark
to build (E5C9; E5C8 is GPU). Do not retry E5C7 as-is for UP.

## Preserved

`run1/identity-pre.txt`, `run1/image.sha256`,
`run1/fastboot-boot.txt`, `run1/identity-candidate.txt`,
`run1/dmesg-mid.txt` (1.43 MB), `run1/counts-mid.txt`,
`run1/uptime-mid.txt`, `run1/uptime-late.txt`,
`run1/identity-after.txt` (stock). Late-window captures empty.

# Audio Q6/APR/audio-PD analysis (Codex Sol 6.2, read-only)

## Verdict

Hold E5BQ for the audio-PD acceptance run. Its earlier ADSP start is a
valid timing experiment for APR and `sscrpcd`, but the image retains a
local gate that prevents `audiopd` INIT from reaching the DSP. The image
hash matches `e43dd324...`; the source review is local only.

## What E5BP establishes

- APR stops before `apr_callback`. The 20-byte GET_STATE uses stock
  routing and token 0; `send_rc=0` only proves GLINK accepted the local
  transmit. The `apr_rx` marker is at callback entry, before length
  checks/dispatch/token matching. Its absence through ~30 s leaves two
  possibilities: the firmware produced no APR reply, or the reply was
  withheld/lost in the channel RX intent, FIFO or endpoint path. An
  early-probe race alone does not explain the later timeouts.
- Stock ordering: APR channel opens, then firmware audio PD reports UP,
  then the Kona card registers, then the two host daemons start. OEM
  `apr_adsp_up: Q6 is Up` is an audio-notifier event separate from a
  CORE reply. Stock gates its CORE client on that state; it does not
  prove firmware answers CORE before audio-PD UP. `adsprpcd audiopd` is
  unnecessary for the initial firmware PD-UP event.
- The absent daemons are explained by init progress: `vendor.sensors`
  is early_hal at 7.353 s; both `adsprpcd` services are class main; the
  trace enters `vdc cryptfs mountFstab` at 7.530 s and vold waits for
  keystore2; vendor Keymaster SIGABRT and keystore2
  HARDWARE_TYPE_UNAVAILABLE. No adsprpcd start event. E5BH earlier did
  start the daemon and hit a userspace buffer-registration failure, a
  separate path. The missing ALSA card is expected without matching
  machine/Listen drivers.

## Two E5BQ issues

1. **PDR gate.** The nonfatal service-locator patch restores context
   banks, but audio INIT still requires PDR UP. The frozen kernel has
   QRTR disabled, `IPCRTR` unbound, PDR setup `-517`. If `audiopd`
   starts and reaches static INIT, `fastrpc_init_create_static_process()`
   calls `fastrpc_mmap_remove_pdr()`; with `ispdup=0` it returns
   `-ENOTCONN` before heap allocation or the process-group invoke
   (`static_init_done proc=audiopd invoke_rc=-38 rc=-107`, no
   `pg_wait_enter`). Earlier ADSP start does not change this AP-side
   gate. Restore matching QRTR and QRTR_SMD transport, bind IPCRTR, get
   a real QMI service-locator lookup and `avs/audio` -> audio_pd UP.
2. **`pg_wait_done isworkdone=0` can accompany a normal reply.** It
   prints a local variable; the normal synchronous path sets
   `ctx->is_work_done` and may exit without updating it. `ctx->retval`
   starts at -1. Log the actual context completion flag and correlate
   FastRPC TX/RX by context ID, handle and scalar; a matching RX with
   -1 is a DSP rejection.

`sscrpcd` used minor 1, `INIT_ATTACH_SENSORS`, flags=0x3, pd=2, no
payload. Its 18 s interval was mostly waiting for the FastRPC channel;
the first failure was ~0.8 ms after channel open and ~10.5 ms after
remoteproc UP. A remote readiness race is plausible; device-node denial
is implausible for this call. The separately observed Keymaster crash
does not identify its cause.

## First-run decision tree

- Helper: firmware path/start_enter/start_write_rc=0/state=running/PAS
  READY; record the actual start time.
- `IPCRTR` bound, locator resolves `avs/audio`, `audio_pdr_adsprpc`
  reports UP: issue one stock-shaped token-zero CORE 0x1290c after
  observed UP and after APR RX intents are advertised.
- `apr_tx send_rc=0` but still no `apr_rx`: capture AP RX intent
  advertisement, actual FIFO send return, DSP RX_DONE for the request,
  inbound TX_DATA channel/intent/length and callback handoff. RX_DONE
  without inbound DATA shifts to firmware routing/readiness; inbound
  DATA without `apr_rx` localizes to host GLINK/RPMSG delivery.
  `announce_create` runs after driver probe, so the first q6core probe
  can send before AP base intents are advertised.
- `apr_rx` appears: follow APR dispatch/q6core_rx. `0x1290d token=0
  rc=0` proves the state query; nonzero state proves readiness.
- No daemon start and the same vold/keystore wait: continue the
  Keymaster/keystore userspace diagnosis.

After the first CORE reply, query 0x1292c for the firmware service table
(fallback 0x12905), confirm LSM 0x0d, then validate one OEM-compatible
LSM session with the AFE path. Only then scope a minimal Listen
frontend/card; `controlC0`, the Listen capture PCM and a successful
SoundTrigger `getProperties_2_3` are separate acceptance points.

## Next image

Keep E5BQ's mount-gated early start and token-zero request; add/restore
a real QRTR/QRTR_SMD transport and PDR notification (IPCRTR bound,
service-locator lookup, `avs/audio` UP) and/or GLINK RX intent/FIFO/
RX_DONE tracing. Preserve the genuine PDR gate and the /data boot
sequence. Do not run E5BQ as-is for the audiopd acceptance.

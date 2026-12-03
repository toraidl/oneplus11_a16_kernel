# Audio Q6/APR/PD root cause (Devin SWE-2.1 Max, read-only)

Analysis of E5BI/E5BK/E5BN plus read-only stock #155. No files or
device state were modified by the analyst. Two independent blockers;
the `sscrpcd` 0x20c allocation is a sensors-PD red herring.

## 1. APR token mismatch is a live suspect

- `q6core_query()` returns the `apr_send_pkt()` error directly. The
  observed `-110` is therefore a timeout, not a local TX failure:
  `rpmsg_trysend()` accepted the packet. It does not prove the ADSP
  received it, nor that the RX path ran.
- E5BK/E5BN set a nonzero token and `q6core_callback()` drops every
  response whose `data->hdr.token != core->token`.
- The stock OEM q6core sends CORE GET_STATE with `src_port=0`,
  `dest_port=0`, **`token=0`** and a zeroed header (OEM
  `audio-kernel/dsp/q6core.c:558-565`, `:1142-1148`).
- A firmware reply with token 0, or any token other than the local
  nonzero value, is deliberately discarded and looks identical to "no
  reply". Current logs cannot distinguish no RX, APR validation drop,
  or q6core token drop.

## 2. FastRPC audio PD is still broken

- 5.15 `adsprpc.c:8254-8274` jumps to `bail` on any
  `fastrpc_setup_service_locator()` error, before
  `of_platform_populate()`.
- The frozen kernel has no QRTR/service locator; the parent probe
  returns `-517` then `-17`, `adsp_sessions=0`, and the ADSP
  context-bank children are never populated.
- Stock 4.19 logs the service-locator failure and continues to child
  population (`adsprpc.c:5190-5209`), so cb10/11/12 and the audio PD
  work.
- E5BN's 0x20c allocation is from `sscrpcd` (`pd=2`, sensors static PD),
  not the audio daemon. It proves the memory gate and part of the ADSP
  FastRPC transport, not `msm/adsp/audio_pd` or `adsprpcd audiopd`.

## 3. Stock #155 timing (read-only)

- ADSP up ~5.8 s; FastRPC rpmsg opens 5.974 s; `apr_audio_svc` 5.979 s.
- `msm/adsp/audio_pd` uninitialized 6.871 s; `apr_adsp_up: Q6 is Up`
  and `msm/adsp/audio_pd (audio_pdr_adsprpc) is up on adsp` at 6.876 s.
- Kona machine registration ~7.528 s.
- `adsprpcd` and `adsprpcd audiopd` start ~9.2 s, after the firmware
  audio PD is already up. The audio PD is a firmware/static-PD service,
  not something the host daemon starts.
- Both daemons open `/dev/adsprpc-smd-secure`; the init file is
  `/vendor/etc/init/vendor.qti.adsprpc-service.rc`.

## 4. Opcode/transport comparison

The opcode values match the stock 4.19 q6core:
GET_STATE `0x0001290c`/`0x0001290d`, GET_VERSIONS
`0x00012905`/`0x00012906`, GET_FWK_VERSION `0x0001292c`/`0x0001292d`.
The difference is the client/transport contract (legacy APR client,
`APR_SVC_ADSP_CORE`, token 0), not the opcode. The channel is the same
`apr_audio_svc` rpmsg channel.

## 5. Shortest path (not the full OEM machine port)

1. **APR wire-truth diagnostic**: log TX header/token and
   `rpmsg_trysend()` rc in `apr_send_pkt()`; log every
   `apr_callback()` length/header; log `apr_do_rx_callback()` validation
   failures and service dispatch; log every `q6core_callback()`
   opcode/token before filtering. Run one variant with token 0
   matching the stock OEM behavior. Capture early dmesg,
   `/proc/interrupts`, rpmsg/aprbus, remoteproc.
2. **FastRPC context-bank/audio-PD diagnostic**: make the
   service-locator failure nonfatal (or otherwise populate children),
   log `fastrpc_setup_service_locator` rc, `of_platform_populate` rc,
   each `fastrpc_cb_probe` label/pd-type/shared-cb/session count, and
   `adsprpcd audiopd` INIT flags/attrs/size/invoke rc/pd/cid.
   Success: `adsp_sessions > 0`, cb10/11/12 present, audiopd INIT
   clean, audio-PD evidence.
3. Then determine whether CORE answers without the audio PD (token 0)
   or only after audio-PD INIT.
4. Query the firmware service table (FWK version, legacy GET_VERSIONS)
   and confirm LSM `0x0d` before porting LSM.
5. Only then port the legacy stack in order: APR/q6core control,
   q6afe, q6asm/q6adm, q6lsm, msm-lsm-client, PCM/routing/Kona,
   codec/SoundWire/Bolero.

## 6. ABI blockers for the later port

`ipc/apr.c`, `ipc/apr_tal_rpmsg.c`, `dsp/q6*.c`,
`asoc/msm-lsm-client.c`, `msm-pcm-q6-v2.c`,
`msm-pcm-routing-v2.c`, `asoc/kona.c` plus Bolero/WCD/SoundWire.
Known blockers: legacy Qualcomm headers/APIs (`scm.h`,
`service-locator.h`, `ion_kernel.h`), ASoC `cpu_dai`/component/DAI
layout, `snd_pcm_add_usr_ctls`/compat_ioctl, compressed-audio UAPI,
SoundWire types, `snd_soc_component_read32`, ION→dma-buf/cma/heap.

## 7. Next image recommendation

Build a diagnostic-only image from E5BN:
- `qcom_apr.ko`/`q6core.ko` with the APR TX/RX/q6core callback logging
  and a token-0 variant (module parameter or second build).
- `frpc_adsprpc.ko` with nonfatal service-locator handling and
  context-bank/INIT logging; no functional audio-PD change beyond
  allowing population.
- Keep the GLINK fix, Q6 retries, 8 MiB log, +130 s watchdog; capture
  early before the historical ~69 s ADB loss.
- Do not port the OEM machine yet.

This is the highest-value next result: one real APR CORE round trip and
one real `adsprpcd audiopd` INIT. The full sound card/LSM port follows
only after those are proven.

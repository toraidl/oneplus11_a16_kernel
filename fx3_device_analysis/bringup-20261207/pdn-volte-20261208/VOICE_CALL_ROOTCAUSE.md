# Voice-call failure root cause on merged persistent vendor image (2026-12-08)

## Persistent data/IMS status

Merged vendor image `e627c9377aad22ce74dc38f5d32d0f9e2bf855c72deebe8d1d2de5aac1ebac1a` was flashed by the coordinating thread. On a clean boot, with no manual insmod:

- `rmnet.ko` and ioctl-capable `fx3_mhi_net.ko` loaded automatically.
- Internet data initially passed on `rmnet_data2`; ping `223.5.5.5` succeeded 2/2.
- The ordinary Internet PDN was later torn down with `CONNECTIVITY_SERVICE_UNWANTED` because WiFi was connected. This is normal Android network re-evaluation and is **not** the voice failure cause.
- The IMS PDN remained/formed separately as `DN-102-C` on `rmnet_data1`: IPv6-only, validated, with P-CSCF addresses `240e:67:b000::9:1`, `240e:2d:8000::8170`, `240e:67:b000::6:1`, `240e:67:b000::4:1`.
- `isImsRegistered=true` appeared after IMS startup completed; therefore the earlier `getImsRegistrationTechnology=3` versus missing `isImsRegistered=true` was a timing/callback observation, not proof of fake registration.

## Controlled MO test

A controlled outgoing call to carrier service `10000` was placed at 14:46:41. It reached IMS dialing/alerting, then terminated at 14:46:49.

Important sequence from `voice-persist-20261208/mo-test1/`:

1. `ImsVoiceModule` received dial request for `10000`, `CALL_TYPE_VOICE`, domain automatic.
2. QMI voice call reached `ALERTING` at 14:46:49.217.
3. Android audio HAL then tried to start voice usecase:
   - `adev_set_parameters: call_state=2;call_type=LTE;vsid=297816064`
   - `voice_start_usecase: enter usecase:voicemmode1-call`
   - `voice_start_usecase: cannot start channel: Broken pipe`
   - `update_calls: voice_start_usecase() failed for usecase: 41`
4. Immediately afterwards qcril ended the call:
   - `call failure cause 333`
   - mapped to extended IMS failure `1046`
   - framework termination: `ImsReasonInfo {401 : CODE_MEDIA_INIT_FAILED, 0, Internal Codec Failure}`

## Root-cause statement

The remaining call failure is **local audio/media initialization failure**, not lack of IMS PDN, not lack of IMS registration, and not the earlier rmnet data-plane problem.

The precise failing boundary is the voice audio usecase/channel startup in userspace audio HAL / kernel audio-control path:

```text
voice_start_usecase: cannot start channel: Broken pipe
update_calls: voice_start_usecase() failed for usecase: 41
ImsReasonInfo: CODE_MEDIA_INIT_FAILED / Internal Codec Failure
```

The modem/IMS signaling path is otherwise working well enough to originate and alert. RTP/audio cannot be proven until this usecase starts successfully.

Additional suspicious audio-HAL lines: `Invalid snd_device = three-mic`, missing mixer controls `MuteDetectVoiceResult` and `AUDDET_VOICE_ENA`. These may be independent OPPO customization mismatches, but the hard failure is the broken voice channel.

## What is not the cause

- `CONNECTIVITY_SERVICE_UNWANTED` on the default Internet PDN: normal because WiFi is preferred; IMS uses its own `rmnet_data1` network.
- Missing IMS registration: registration did become true, though later than the first failed user attempt.
- APN/rmnet PDN failure: fixed persistently; IMS PDN is up and validated.

## Device state after test

While attempting post-call P-CSCF ping checks, USB adb disappeared and WiFi ping also failed. USB still enumerated but adb did not. This matches the known idle/screen-off blackout/USB-loss environmental hazard; it occurred after the evidence above was captured. No conclusion should be drawn that the audio test itself bricked the device, but manual power recovery is required before further testing.

## Next implementation direction

Inspect the 5.15 audio machine/driver control surface used by ColorOS audio HAL for voice calls, especially the mixer/control or PCM/compress channel behind `voicemmode1-call` / usecase 41. Compare stock 4.19 audio device nodes and mixer controls with this port. Preserve focus on:

- voice call RX/TX channel creation (`voice_start_usecase` / `cannot start channel`),
- VOEM/MM voice usecase mapping,
- `three-mic` backend/snd_device mismatch,
- whether required voice mixer controls or PCM devices are absent because of missing/incorrect ASoC machine glue or audio kernel modules.

Evidence extracts:
- `voice-persist-20261208/mo-test1/qcril-voice-window.txt`
- `voice-persist-20261208/mo-test1/ims-framework-window.txt`
- `voice-persist-20261208/mo-test1/audio-window.txt`
- full raw capture `voice-persist-20261208/mo-test1/logcat-all.txt` (large)

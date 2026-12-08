# boot47 VoiceMMode1 hostless validation

Date: 2026-12-08
Image: `boot-integrated-47-voice-hostless.img`
Image SHA-256: `7be6bd76cff140ec40ed72905a80a644a52855c175c9cbf14f58a79e96963e9e`
Module: `platform_dlkm.ko` SHA-256 `65bce139f440a8a980a3b985b06f64e26aa9439ed80ac812dd737bafbbb8aaa6`

## Result

**The hostless patch was not validated or falsified.** Two controlled IMS MO calls still failed with qcril cause 333 / IMS 401 media-init failure, but the failure occurred **before the audio HAL entered `voice_start_usecase`**. Therefore the patched VoiceMMode1 PCM start path was never exercised.

The old failure signature did **not** appear:

- no `voice_start_usecase: cannot start channel: Broken pipe`
- no `update_calls: voice_start_usecase() failed for usecase: 41`
- no new voice/q6asm/APR error in the kernel dmesg delta

However, the reason is not proof that the kernel patch works: there was also no `voice_start_usecase: enter usecase:voicemmode1-call` at all.

## Cold-boot modem/signal control

The cold boot from bootloader restored the NR measurement path:

- framework NR signal was valid, for example `ssRsrp=-87/-81`, `level=2`
- modem/IMS registration became valid: `isImsRegistered=true`, `getImsRegistrationTechnology=3`, IMS radio `.state = REGISTERED`
- IMS PDN `rmnet_data1` was CONNECTED/VALIDATED with IPv6 and P-CSCF addresses

This supports the earlier conclusion that the previous `RSRP=-32768` / `level=0` condition was collateral damage from the hang/forced power cycle, not a persistent 5.15 NR measurement defect.

A direct ICMPv6 ping to a P-CSCF still reported `Network is unreachable`; this was **not** treated as decisive because IMS registration was simultaneously successful and IPv6 P-CSCF reachability/ICMP policy is not equivalent to SIP registration health.

## Controlled call evidence

### mo-test1, screen initially off

Dial host time: 15:31:54.414.

Observed chain:

1. qcril emitted active voice-media parameters:
   - `vsid=297816064;call_state=2;call_type=NR5G`
   - `AudioSystem::setParameters return status: 0`
2. `com.qti.phone`/`NetworklessManager` logged the same parameters.
3. The call reached `CALL_ALERTING`.
4. Within about 0.5 s it ended with:
   - `call failure cause 333`
   - `CALL_FAIL_MEDIA_INIT_FAILED`
   - `ImsReasonInfo {401 : CODE_MEDIA_INIT_FAILED, 0, Internal Codec Failure}`
5. No `AudioController: setParameters` line appeared.
6. No `AudioFlingerExtImpl ... keyvalue call_state=2` line appeared.
7. No `audio_hw_primary: adev_set_parameters: enter: call_state=2...` line appeared.
8. Consequently no `voice_start_usecase` line appeared.

### mo-test2, screen forced awake

Dial host time: 15:35:04.653. The result was the same:

- qcril emitted `call_state=2;call_type=NR5G` twice and `AudioSystem::setParameters` returned 0
- `NetworklessManager` saw the parameters
- no `AudioController` anywhere in the boot47 log
- no AudioFlinger/HAL `call_state` forwarding
- no VoiceMMode1 mixer route activation (`VoiceMMode1` mixer controls remained `Off`)
- qcril/modem again ended the call with cause 333 / IMS 401 before local voice media initialization

At 15:35:07.722 Telecom/AudioPolicy finally transitioned out of call mode (`adev_set_mode: mode 0 , prev_mode 2`). This may indicate stale or delayed in-call audio-mode state, but even that mode transition only invoked `voice_extn_stop_call`; it did not start VoiceMMode1.

## Current root-cause boundary

The current breakpoint is **before kernel/Q6 voice APR**:

```text
qcril/NetworklessManager sees call_state=2;call_type=NR5G
  -> AudioSystem::setParameters returns 0
  -> but AudioController/AudioFlinger/audio_hw_primary never receive or log it
  -> audio HAL never starts voicemmode1-call
  -> modem declares MEDIA_INIT_FAILED / Internal Codec Failure
```

This means the next investigation should target the Android/Qcom userspace audio-parameter forwarding path, especially why `AudioController` is absent in `com.qti.phone` and why qcril's successful-looking `AudioSystem::setParameters` never reaches AudioFlinger or `audio_hw_primary`.

Only after restoring this chain:

```text
adev_set_parameters: enter: call_state=2;call_type=...
voice_start_usecase: enter usecase:voicemmode1-call
```

can the boot47 hostless PCM patch be meaningfully judged. If it then passes `pcm_start` but the call still fails, the next kernel-side breakpoint remains `voc_start_voice_call()`/Q6 voice APR/voice MHI as previously predicted.

## Evidence

- `boot47-validation/mo-test1/`
- `boot47-validation/mo-test2-awake/`

Important files:

- `pre-call-state.txt`, `post-call-state.txt`
- `logcat-all.raw.txt`
- `logcat-audio-window.txt`
- `logcat-radio-window.txt`
- `tinymix-incall-t1.txt`, `tinymix-incall-t4.txt`
- `dmesg-before.full.txt`, `dmesg-after.full.txt` where present

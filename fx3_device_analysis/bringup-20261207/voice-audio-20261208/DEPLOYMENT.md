# VoiceMMode1 hostless boot-47 deployment candidate

Status: built and packed, not flashed, not yet call-tested.

## Patch applied
- Source tree: `/tmp/opencode/audio16-src`
- File: `asoc/msm-pcm-voice-v2.c`
- Change: in `msm_pcm_playback_prepare()`, for `is_voicemmode1(prtd)` set `runtime->stop_threshold = runtime->boundary`.
- Backup preserved as `/tmp/opencode/audio16-src/asoc/msm-pcm-voice-v2.c.before-voice-hostless`.

## Build
Incremental whole-module rebuild using the original kernel/module command files:
- `platform_dlkm.ko` sha256 `65bce139f440a8a980a3b985b06f64e26aa9439ed80ac812dd737bafbbb8aaa6`
- prior `platform_dlkm.ko` sha256 `12bf90fc5bdc25f930c31e8dfbfdc0b41a58d743059eeae394fb7059380fef48`
- vermagic `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`
- Build command files/logs: `work/compile-voice.log`, `work/archive-platform.log`, `work/lto-platform.log`, `work/link-platform.log`
- Note: a full external-module `make` entered unrelated OPLUS smartpa/ak4376/tfa98xx objects and failed there before reaching `asoc`; the required object and module were instead rebuilt using the exact original `.cmd` commands. No unrelated audio object was changed.

## Boot image candidate
- Base: `boot-integrated-46-seamless.img` sha256 `1a3f09ad181657da3ba4f7804b992299337df571a1932b7a70d5f6eb3a6a90da`
- Output: `boot47-voice-hostless/boot-integrated-47-voice-hostless.img`
- Output sha256: `7be6bd76cff140ec40ed72905a80a644a52855c175c9cbf14f58a79e96963e9e`
- Size: `90996736`
- Readback validation: pass; only cpio entry changed is `lib/modules/5.15/platform_dlkm.ko`
- Boot46 embedded old platform module sha256 `75cb808f89a9517750cc59eb8fdbbbe3722237e50ae4d618444195c84fddd727`
- New platform module sha256 `65bce139f440a8a980a3b985b06f64e26aa9439ed80ac812dd737bafbbb8aaa6`
- Validation JSON: `boot47-voice-hostless/validation.json`

## Remaining deployment/test
1. Flash boot-47 in one coordinated boot-image update; do not mix this with vendor reflash logic.
2. Boot and confirm `uname -r` remains `5.15.197-o-g5f6c469e916c-dirty`, `platform_dlkm` loads, normal audio playback still works.
3. Wait for IMS PDN/registration if available; then perform controlled MO call.
4. Capture pre/post dmesg increment and logcat window. Pass criteria: no `cannot start channel: Broken pipe`, no immediate qcril cause 333/media-init 401; call reaches ACTIVE or at least proceeds beyond media startup.
5. If START passes but call still fails, inspect first Q6 voice APR/MHI error (`voc_start_voice_call()` return is currently ignored and is the next likely breakpoint).
6. Separately cold-boot test the invalid NR signal measurement (`RSRP -32768` / framework `ssRsrp -140 level 0`). Do not conflate it with this audio patch.

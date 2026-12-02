# E5BH PEDM00 audio APR/Q6 bring-up

E5BH validates the ADSP audio control transport on the E5BF boot path.
The stock ALSA card, Listen PCM and successful SoundTrigger
`getProperties_2_3` remain open. This is an audio-only intermediate
candidate for locating the next runtime dependency.

## Stock versus E5BF

| Layer | Stock #155 | E5BF and offline check |
|---|---|---|
| ADSP PAS | Stock PIL boots `adsp.mdt`. | E5BF records `start_write_rc=0`, `state=running` and zero prepare, request, MDT, auth/reset and READY returns. Result 0 confirms recovery. The partial audio logs do not establish APR or FastRPC data transfer. |
| APR | The stock DT has `apr_audio_svc` on the ADSP GLINK edge plus the `qcom,msm-audio-apr` platform hierarchy. The stock provider exposes a legacy APRv2 client API. | The DT carries both layouts but the stock channel node has no compatible for the 5.15 APR RPMSG driver. The E5BF packed module set has neither APR nor the Q6 service drivers. |
| ALSA | `kona-mtp-snd-card`, `controlC0`, stock PCM and Listen 1–7 endpoints. The sound node is under `qcom,msm-audio-apr/qcom,q6core-audio`. | Effective E5BF DT with stock DTBO #0 contains the same sound model, `msm-lsm-client` platform phandle, Bolero and the stock DAI topology. No matching machine, Listen or codec modules are packed. |
| HAL and configuration | Stock uses vendor SoundTrigger, mixer controls, and hardware-specific calibration/backend. Stock evidence includes `adsprpcd_audiopd` running. | Continue using the stock vendor/odm files. The runner inventories actual HAL, mixer, ACDB and SoundTrigger paths and reads the mixer if a card exposes one. Presence of an APK, library, DT node or lshal entry is insufficient to show backend initialization. |

The 5.15 OPlus audio tree has GPR, and its platform module initializer
contains no legacy PCM/LSM registration. The locally extracted Find X3
OEM audio release has APRv2, q6lsm, msm-lsm-client and the complete
Kona machine. Its build against the frozen 5.15 ABI fails at the old
ASoC DAI/component layouts, ION APIs, vendor compressed-audio UAPI,
legacy service locator/SSR, and codec/SoundWire interfaces. Direct
replacement with the GPR modules would leave the stock ALSA/mixer
contract unsatisfied. See [legacy-port-evidence.txt](legacy-port-evidence.txt)
and the [stock audio probe](../review-e5ax-qcom-heap-20261202/STOCK-AUDIO-DSP-PROBE.txt).

## Image delta

E5BH adds `qcom_apr.ko`, `q6core.ko`, `q6dsp-common.ko`,
`q6afe.ko`, `q6adm.ko` and `q6asm.ko` after the existing
FastRPC/PDR provider entries. It uses 5.15's APRv2 service ABI and
restricts DT changes to the existing `apr_audio_svc` child of the
ADSP GLINK edge. Its child IDs are CORE 3, AFE 4, ASM 7 and ADM 8.
No DAI frontend, capture or playback route is created by this delta.

The APR driver creates a PDR session only when a child declares a
protection domain. This channel-level diagnostic leaves the service
nodes PD-independent and reads the AVCS state and service version
table. Those read-only transactions supply evidence about whether
the firmware responds over APR, independently of PAS READY.
The q6core marker for LSM means the version table listed service
0x0d. It does not represent an LSM session or a SoundTrigger call.
APR and CORE bound-check responses and correlate replies by token.

Kernel Image, both boot-v2 command fields, E5BF helper, PAS,
FastRPC and all pre-existing module binaries match E5BF byte for
byte. The existing ADSP helper still owns firmware path setup
and the single manual ADSP start. The stock audio platform
hierarchy and all display DT nodes compare equal before and after
applying stock DTBO #0. No changes are made to stock partitions,
vendor, odm or the display pipeline.

## Runtime markers and next action

| Same-boot evidence | Interpretation and next step |
|---|---|
| `start_write_rc=0`, `state=running`, PAS auth and READY rc 0 | Verify E5BF's ADSP behavior in this run. Missing markers route the investigation back to the preserved E5BF start trace. |
| `apr_audio_svc` on the RPMSG bus, driver `qcom,apr`, and `FX3E5BH APR channel=apr_audio_svc domain=4 pdr=none` | The audio RPMSG channel and APR driver bound. If the endpoint is absent with ADSP running, check the `msm_glink` platform bind, lpass SSR event and RX IRQ/SMEM FIFO. If the endpoint exists but does not bind, check its live compatible, domain and module load. |
| `aprsvc:apr-service:4:{3,4,7,8}` entries and respective driver symlinks under `/sys/bus/aprbus/devices` | Four host-side drivers bound. Binding alone supplies no DSP reply. |
| `FX3E5BH q6core_get_state rc=0 state=<nonzero>` | An actual CORE response shows the ADSP audio service is up. For a timeout, inspect APR TX/intent availability, reply opcode/token and audio PD readiness. An explicit unsupported command has its own error and a successful version reply can independently prove a round trip. |
| `FX3E5BH LSM service version rc=0` | LSM appears in the DSP service version table. If CORE replies but the table omits LSM, check the loaded firmware service set and the stock audio-PD startup before porting the Listen frontend. |
| `controlC0_char_rc=0`, `kona-mtp-snd-card`, `Listen N Audio Service` | These remain acceptance criteria for the stock machine/PCM port. After CORE works, port the OEM machine/LSM/routing plus required codec and audio dma-buf mappings. Validate native ALSA numbering, mixer names and ioctls against stock before testing recognition. |
| Handset SoundTrigger HAL enumerates through lshal and framework exposes populated module properties | Verify a successful `getProperties_2_3` or populated middleware module properties. HAL registration alone does not give that result. Persistent `getProperties_2_3 (code -19)` with the correct card/Listen devices would shift attention to the matching mixer, ACDB/backend and audio-PD/daemon logs. |

## Build, verification and operator run

Run `./build-modules.sh` and `python3 pack.py` here. The builder uses
the E5BF kernel's ThinLTO module configuration, Module.symvers and
peer exports. `sha256sum -c SHA256SUMS` verifies the image, DTB,
ramdisk, runner and six modules. See [payload-readback.txt](payload-readback.txt),
[offline-gate.txt](offline-gate.txt), [SHA256SUMS](SHA256SUMS) and
[dtb-delta.diff](dtb-delta.diff).

Copy the image, `ALLOW_RUN` and `work/run-e5bh-8t.sh` to
`/data/local/tmp/fx3-e5bh/` on the rooted 8T. Confirm stock #155
finished booting on PEDM00/OP4E5D and review the existing STOP
disposition. Run once as root.

    /system/bin/sh /data/local/tmp/fx3-e5bh/run-e5bh-8t.sh

The runner keeps the E5BF early start samples and records audio
snapshots at first candidate ADB and host +38/+65/+92 s. Each
snapshot records before/after boot ID and collection status.
It includes `/dev/snd`, ALSA cards/PCM, mixer reads, AP and DSP
services, filtered dmesg/logcat and `getProperties_2_3` log evidence.
Retain `audio-*`, `diag-*`, `dmesg-follow.txt` and `run.log`.
The capture cap is 120 s and the stock recovery window is 60 s
after reboot dispatch. There was no device operation in this build.

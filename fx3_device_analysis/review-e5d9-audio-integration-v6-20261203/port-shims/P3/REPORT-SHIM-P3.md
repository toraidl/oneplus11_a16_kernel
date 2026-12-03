# P3 ASoC DAI/PCM/routing 5.15 port report

## Scope and verification

Ported the 11 assigned files in the scratch tree `/tmp/opencode/port-P3`; the
origin Find X3 tree was not modified.  No kernel, committed workspace, phone,
or other-group files were touched.  No commits were made.

Each translation unit was built individually with the v6 probe environment:
`oneplus11_a16/kernel_platform/msm-kernel`, the copied v5 `vendor-out`, Android
Clang r450784e, `ARCH=arm64 LLVM=1 LLVM_IAS=1`, `MODNAME=audio`,
`TARGET_BUILD_VARIANT=user`, `KCFLAGS='-ferror-limit=0 -DOPLUS_ARCH_EXTENDS'`.
All 11 final object builds exit 0 and contain zero compiler errors.  Final
logs are beside the patches as `build-<file>.log`.

| # | File | Patch | Result |
|---|---|---|---|
| 01 | `asoc/msm-dai-fe.c` | `01-msm-dai-fe.c.patch` | `make_exit=0`, 0 errors |
| 02 | `asoc/msm-dai-q6-hdmi-v2.c` | `02-msm-dai-q6-hdmi-v2.c.patch` | `make_exit=0`, 0 errors |
| 03 | `asoc/msm-dai-q6-v2.c` | `03-msm-dai-q6-v2.c.patch` | `make_exit=0`, 0 errors |
| 04 | `asoc/msm-dai-stub-v2.c` | `04-msm-dai-stub-v2.c.patch` | `make_exit=0`, 0 errors |
| 05 | `asoc/msm-pcm-routing-v2.c` | `05-msm-pcm-routing-v2.c.patch` | `make_exit=0`, 0 errors |
| 06 | `asoc/msm-pcm-routing-devdep.c` | `06-msm-pcm-routing-devdep.c.patch` | `make_exit=0`, 0 errors |
| 07 | `asoc/msm-pcm-voice-v2.c` | `07-msm-pcm-voice-v2.c.patch` | `make_exit=0`, 0 errors |
| 08 | `asoc/msm-pcm-voip-v2.c` | `08-msm-pcm-voip-v2.c.patch` | `make_exit=0`, 0 errors |
| 09 | `asoc/msm-transcode-loopback-q6-v2.c` | `09-msm-transcode-loopback-q6-v2.c.patch` | `make_exit=0`, 0 errors |
| 10 | `asoc/msm-pcm-q6-v2.c` | `10-msm-pcm-q6-v2.c.patch` | `make_exit=0`, 0 errors |
| 11 | `asoc/msm-pcm-q6-noirq.c` | `11-msm-pcm-q6-noirq.c.patch` | `make_exit=0`, 0 errors |

## API porting decisions

### `aif_name` removal

5.15 `struct snd_soc_pcm_stream` retains `stream_name` but not Qualcomm's
downstream `aif_name`.  The AIF name is not decorative: the DAI probe routines
use it to connect the automatically created DAI stream widgets to the routing
component's `SND_SOC_DAPM_AIF_IN/OUT` widgets.  Dropping the routes would leave
the DAPM graph incomplete.

The patches preserve the mapping by adding a small per-file static
`stream_name -> aif_name` table and lookup helper, then replacing direct
`playback.aif_name`/`capture.aif_name` uses with that lookup.  This covers 181
FE mappings, 199 Q6 mappings, 4 HDMI/DisplayPort mappings, and 8 stub mappings.
The tables are file-local because the mappings are defined by those files and
no new cross-file interface is required.  The two incomplete-array `sizeof`
diagnostics were cascading errors and disappeared once initializers became
valid.

### DAI operations

`digital_mute` was replaced by the real 5.15 `mute_stream` callback in
`msm-dai-q6-v2.c`.  The ported callback accepts the additional stream argument;
the existing code is direction-independent, so behavior is unchanged.

### Component PCM operation model

5.15 removed the component-level `const struct snd_pcm_ops *ops` member.  The
routing, voice, VoIP, Q6 PCM, and Q6 noirq components now use the real 5.15
`snd_soc_component_driver` callbacks (`open`, `close`, `ioctl`, `hw_params`,
`prepare`, `trigger`, `pointer`, `copy_user`, `mmap`).  Thin component wrappers
preserve the existing substream-only implementations without restructuring the
drivers.

`pcm_new`/`pcm_free` became `pcm_construct`/`pcm_destruct`, including their
component-first signatures.  The transcode compressed operations were likewise
moved from downstream `struct snd_compr_ops` to 5.15 `struct snd_compress_ops`
and `.compress_ops`, with component-first wrappers.

`compat_ioctl` was not carried into these ops.  In 5.15, PCM compat ioctl
translation is performed by the ALSA core before it reaches the component's
normal `ioctl` callback.  The removed downstream callbacks here merely forwarded
to the same ioctl implementation, so the normal callback is the appropriate
representation.  The old static compatibility functions remain only as
`__maybe_unused` dead compatibility references in the Q6 PCM files; they are no
longer wired into an ops table.

### PCM volume and user-control helpers

`struct snd_pcm_volume`, `struct snd_pcm_usr`, `snd_pcm_add_volume_ctls()`, and
`snd_pcm_add_usr_ctls()` are Qualcomm downstream ALSA-core additions absent from
the pinned 5.15 core.  These are required by `msm-pcm-q6-v2.c` and
`msm-pcm-q6-noirq.c` for the stock Android mixer ABI (`Playback N Volume`,
`Capture N Volume`, and `* User kcontrol` before the drivers rename/app-configure
the controls).

The patches add a local, static implementation in each of those two files.  It
preserves the callback-private data layout, kcontrol naming, access bits,
integer ranges, `snd_ctl_new1()`/`snd_ctl_add()` registration and private-free
ownership.  It does not write the removed `vol_kctl`/`usr_kctl` fields in
`struct snd_pcm_str`; nothing in these drivers depends on those core back-links.
This is a shim because the helper API is genuinely absent from the target.

### Compress offload UAPI extensions

`msm-transcode-loopback-q6-v2.c` requires Qualcomm codec IDs and metadata keys
missing from 5.15 `compress_params.h`/`compress_offload.h`: AC3 `0x15`, EAC3
`0x19`, TRUEHD `0x24`, render modes, render-mode key 6, render-window key 8,
start-delay key 9, latency-mode key 12, and legacy/low latency values.  These
values were copied from the stock 4.19 Qualcomm UAPI and are local to the one
assigned consumer.  This preserves the numeric ABI for this kernel-internal
consumer, but it does **not** resolve the global userspace UAPI collision called
out in the v6 report (notably stock DTS passthrough `0x0f` versus upstream ALAC
`0x0f`).  A cohort-level UAPI translation decision is still required.

### hwdep interface IDs

`SNDRV_HWDEP_IFACE_AUDIO_BE` is another downstream userspace ABI constant
absent from 5.15.  `msm-pcm-routing-devdep.c` and `msm-pcm-q6-noirq.c` define it
locally as 27, matching the stock enum position immediately after
`SNDRV_HWDEP_IFACE_FW_FIREFACE` (26).  This is a shim and should move to a
coordinated downstream UAPI compatibility header if the cohort adopts one.

### Routing fixes

* Removed the always-false `cal_data == NULL` test; `cal_data` is a static
  array, not a pointer.  The corresponding now-unused label was removed only in
  that topology helper.
* Removed duplicated `const` qualifiers in two OPLUS feedback-control arrays.
* The PRI TDM switch control and DAPM switch are now compiled only when both
  `OPLUS_ARCH_EXTENDS` and `OPLUS_FEATURE_AUDIO_FTM` are present.  Their get/put
  functions are already inside the FTM guard; the previous user-variant
  configuration referenced nonexistent symbols.

### DAI-link CPU names

The removed `cpu_dai_name` member was referenced only in debug text in the
transcode and PCM files.  The debug output now uses the first entry of the 5.15
`cpus` component array when present.  No binding or matching behavior changed.

### Delay-block callback

`msm-pcm-q6-v2.c` used the removed downstream component `.delay_blk` operation.
There is no equivalent component or PCM callback in the pinned 5.15 API.  The
field cannot be wired without changing core ALSA/ASoC code, so the port leaves
`msm_pcm_delay_blk()` unreferenced (`__maybe_unused`) and documents this as a
behavioral gap.  Compile-only porting cannot preserve that path through a
file-local shim; a deliberate design decision is needed (core downstream revert,
DAI `.delay` redesign, or acceptance of the loss).

## Proposed shared compatibility header

No shared header was created, per instructions.  If the coordinator wants one
for the cohort, the minimum useful content is:

```c
/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef __MSM_AUDIO_5_15_COMPAT_H
#define __MSM_AUDIO_5_15_COMPAT_H

/* Qualcomm downstream userspace ABI values absent from stock 5.15 UAPI. */
#ifndef SNDRV_HWDEP_IFACE_AUDIO_BE
#define SNDRV_HWDEP_IFACE_AUDIO_BE     27
#endif
#ifndef SNDRV_HWDEP_IFACE_AUDIO_CODEC
#define SNDRV_HWDEP_IFACE_AUDIO_CODEC  28
#endif

#ifndef SND_AUDIOCODEC_AC3
#define SND_AUDIOCODEC_AC3              ((__u32)0x00000015)
#endif
#ifndef SND_AUDIOCODEC_AC3_PASS_THROUGH
#define SND_AUDIOCODEC_AC3_PASS_THROUGH ((__u32)0x00000016)
#endif
#ifndef SND_AUDIOCODEC_EAC3
#define SND_AUDIOCODEC_EAC3             ((__u32)0x00000019)
#endif
#ifndef SND_AUDIOCODEC_DSD
#define SND_AUDIOCODEC_DSD              ((__u32)0x00000022)
#endif
#ifndef SND_AUDIOCODEC_TRUEHD
#define SND_AUDIOCODEC_TRUEHD           ((__u32)0x00000024)
#endif

#ifndef SNDRV_COMPRESS_RENDER_MODE_AUDIO_MASTER
#define SNDRV_COMPRESS_RENDER_MODE_AUDIO_MASTER 0
#define SNDRV_COMPRESS_RENDER_MODE_STC_MASTER   1
#define SNDRV_COMPRESS_RENDER_MODE_TTP          2
#endif
#ifndef SNDRV_COMPRESS_RENDER_MODE
#define SNDRV_COMPRESS_RENDER_MODE       6
#define SNDRV_COMPRESS_RENDER_WINDOW     8
#define SNDRV_COMPRESS_START_DELAY       9
#define SNDRV_COMPRESS_LATENCY_MODE     12
#endif
#ifndef SNDRV_COMPRESS_LEGACY_LATENCY_MODE
#define SNDRV_COMPRESS_LEGACY_LATENCY_MODE 0
#define SNDRV_COMPRESS_LOW_LATENCY_MODE    1
#endif

#endif /* __MSM_AUDIO_5_15_COMPAT_H */
```

The PCM volume/user-control helper is deliberately **not** proposed as a shared
macro header because it contains real allocation/control-registration logic.
If more than these two files need it, it should become one non-static audio-core
implementation with exported symbols or a consciously duplicated static helper.

## Remaining risks

1. These are translation-unit compile gates only.  They do not prove link-time
   symbol closure, MODPOST success, module load ordering, DAPM runtime behavior,
   or audio functionality.
2. The local compress/hwdep constants preserve stock numeric values but do not
   solve the system-wide userspace UAPI collision strategy.
3. The unimplemented `.delay_blk` behavior is the largest known functional loss
   in this group.
4. The AIF mapping tables preserve the source metadata, but runtime validation
   of the resulting DAPM paths still requires a full link and machine-driver
   probe.

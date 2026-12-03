# P4 audio port report — 5.15 build shims

Group P4 files (10): `asoc/msm-pcm-afe-v2.c`, `asoc/msm-pcm-dtmf-v2.c`,
`asoc/msm-pcm-hostless.c`, `asoc/msm-pcm-host-voice-v2.c`,
`asoc/msm-pcm-loopback-v2.c`, `asoc/msm-lsm-client.c`,
`asoc/msm-compress-q6-v2.c`, `dsp/audio_calibration.c`,
`asoc/codecs/wcdcal-hwdep.c`, `dsp/codecs/audio_wmapro.c`.

Result: **all 10 translation units compile to `.o` with zero errors under
`-Werror`** in the v6 probe environment. Baseline was 159 compiler errors
across these 10 TUs (per `logs/failing-translation-units.tsv`,
single-owner column); the full-tree error count went from 886 measured in
`logs/single-owner.log` to 727 with only P4 fixed, and every non-P4 TU
keeps its exact baseline error count (spot-checked: msm-dai-q6-v2 217,
q6asm 37, avtimer 9, routing-v2 8).

## Verification method

- Origin tree (read-only, untouched):
  `/home/bruce/oplus_kernel_sm8250/android_kernel_modules_and_devicetree_oppo_sm8250-oppo-sm8250_u_14.0.0_oppo_find_x3/vendor/qcom/opensource/audio-kernel/`
- Work tree: `/tmp/opencode/port-P4/` (`cp -a` of the origin tree; only the
  10 assigned files edited).
- Build: fresh `vendor-out` rsync from
  `review-e5d9-audio-integration-v5-20261203/work/dlkm-probe/vendor-out/`,
  pins verified (`.config`
  `1be9c51b…12ec1`, `Module.symvers` `b728e000…79ea90f`), top `Kbuild` and
  `oppo/` staging identical to `probe.sh single-owner`, same clang
  (`r450784e`), same `KCFLAGS='-ferror-limit=0 -DOPLUS_ARCH_EXTENDS'`,
  full `modules` build with `-k -j10`, then per-TU error grep.
- Compiler: 5.15 kernel `oneplus11_a16/kernel_platform/msm-kernel`,
  `LLVM=1 LLVM_IAS=1`, `ARCH=arm64`.
- No commits, no phone, no target-tree edits, no new shared headers
  created (proposed below instead, as instructed).

## What changed per file

| File | Errors before | Technique |
| --- | --- | --- |
| `dsp/codecs/audio_wmapro.c` | 1 | always-true range check `<= 13376 \|\| > 0` corrected to `&&` (else-branch now reachable; matches intent of sibling range checks) |
| `dsp/audio_calibration.c` | 2 | added missing `#include <linux/compat.h>` for `compat_ptr` |
| `asoc/codecs/wcdcal-hwdep.c` | 3 | added `<linux/compat.h>`; defined `SNDRV_HWDEP_IFACE_AUDIO_CODEC` as `SNDRV_HWDEP_IFACE_LAST + 2` (exact 4.19 Qualcomm ABI: `AUDIO_BE` right after `FW_FIREFACE`, then `AUDIO_CODEC`) |
| `asoc/msm-pcm-hostless.c` | 2 | `pm_qos_remove_request` → `cpu_latency_qos_remove_request`; expanded `.ops` into component driver (`.prepare`) |
| `asoc/msm-pcm-afe-v2.c` | 5 | `rtd->cpu_dai` → `asoc_rtd_to_cpu(rtd, 0)` (3 sites); expanded `struct snd_pcm_ops` into component driver (open/copy_user/hw_params/trigger/close/prepare/mmap/pointer); `.pcm_new` → `.pcm_construct` |
| `asoc/msm-pcm-dtmf-v2.c` | 2 | same component-driver expansion (open/copy_user/hw_params/close/prepare/trigger/pointer); `.pcm_new` → `.pcm_construct` |
| `asoc/msm-pcm-host-voice-v2.c` | 2 | same expansion (open/hw_params/prepare/trigger/pointer/copy_user/close); `.pcm_new` → `.pcm_construct` |
| `asoc/msm-pcm-loopback-v2.c` | 10 | component-driver expansion (open/close/prepare/trigger); `.pcm_new` → `.pcm_construct`; carried the 4.19 `snd_pcm_add_volume_ctls` + `snd_pcm_add_usr_ctls` implementations file-locally (minus the `streams[].vol_kctl/usr_kctl` bookkeeping whose `snd_pcm_str` fields don't exist in 5.15); replaced 4 now-redundant `rtdcom_lookup`s with the passed-in component |
| `asoc/msm-lsm-client.c` | 20 | file-local `PCM_RUNTIME_CHECK` (identical to 4.19 `snd_BUG_ON(!(sub) \|\| !(sub)->runtime)`); 6× `access_ok(VERIFY_WRITE, a, s)` → `access_ok(a, s)`; carried `snd_pcm_add_usr_ctls` file-locally; component-driver expansion incl. `.ioctl` with `in_compat_syscall()` dispatch to the preserved compat handler; `.pcm_new` → `.pcm_construct` |
| `asoc/msm-compress-q6-v2.c` | 112 (+3 structural) | stock-ABI carry block + component compress ops; see below |

Patches `01–10` in this directory are `diff -u` of origin vs port tree per
file; `logs/` holds per-file build excerpts (each shows its `CC [M]` line,
0 errors, and the produced `.o`) plus the full `build-full.log`.

## msm-compress-q6-v2.c in detail

The 5.15 UAPI dropped the Qualcomm compress ABI, so the file carries it
locally (all guarded, all with stock numeric values):

- Missing codec IDs defined with stock values: MP2 `0x13`, AC3 `0x15`,
  WMA_PRO `0x17`, DTS `0x18`, EAC3 `0x19`, DSD `0x22`, APTX `0x23`,
  TRUEHD `0x24`; `ALAC`/`APE` restored to stock `0x20`/`0x21` via
  `#undef`+redefine (5.15 reuses those numbers for other codecs; this TU
  only ever exchanges them with the stock HAL).
- Missing render/clock modes (`*_AUDIO_MASTER/STC_MASTER/TTP`,
  `*_NONE/AUTO`) and metadata keys (`MIN/MAX_BLK_SIZE`, `PATH_DELAY`,
  `RENDER_MODE`, `CLK_REC_MODE`, `RENDER_WINDOW`, `START_DELAY`,
  `ENABLE/ADJUST_SESSION_CLOCK`, `IN_TTP_OFFSET`, `DSP_POSITION`).
- `COMPRESSED_PERF_MODE_FLAG` restored to stock `0x0002` (the in-file
  `#ifndef … 0` fallback made perf-mode detection dead code).
- Stock `union snd_codec_options` (68 B), `struct snd_codec` (124 B),
  `struct snd_compr_params` (136 B), `struct snd_codec_metadata` (32 B)
  shadowed as `msm_stock_*` with `static_assert` sizes/offsets measured
  against the 4.19 Qualcomm UAPI. Driver internals (`codec_param`,
  `gapless_state.codec_options`, media-format blocks) run on the stock
  layout with **zero logic changes**.
- Measured fact that makes this work: stock and 5.15
  `snd_compr_params` are both 136 bytes, so the 5.15 core copy succeeds;
  only the options/tail interpretation differs. The new
  `msm_compr_params_to_stock()` translates positionally
  (common prefix + `no_wake_mode` are offset-identical; stock option
  bytes 64..68 and `compr_passthr`/`flags` overlap the 5.15 `reserved[]`
  words). If the in-tree UAPI is later ported to the stock layout, only
  the three tail lines of that function need updating (documented
  in-code).
- ASoC: old `struct snd_compr_ops` table → `struct snd_compress_ops`
  with component-first signatures (bodies unchanged; `cstream->private_data`
  is still the rtd); `.compr_ops` → `.compress_ops`; `.pcm_new` →
  `.pcm_construct`; 7× `dai_link->cpu_dai_name` →
  `dai_link->cpus->dai_name` (debug prints only).
- `msm_compr_set_next_track_param` is preserved but **non-static and
  unregistered**: 5.15 dropped `SNDRV_COMPRESS_SET_NEXT_TRACK_PARAM` and
  the `set_next_track_param` op, so no core path calls it. Kept for a
  future core shim (gapless next-track options), documented in-code.

## Known functional gaps (not fixable from these files)

1. **Custom `'U'` PCM ioctls (LSM, etc.).** 4.19 core routed unknown
   `'U'`/`'C'` PCM ioctls to `substream->ops->ioctl/compat_ioctl`. 5.15
   `snd_pcm_ioctl` rejects non-`'A'` magics with `-ENOTTY` and
   `snd_pcm_ioctl_compat` returns `-ENOIOCTLCMD` for them, so HAL ioctls
   on PCM nodes never reach the ported `.ioctl` handlers. The handlers
   are registered with correct 5.15 signatures (plus 32-bit dispatch via
   `in_compat_syscall()`), but end-to-end delivery needs a core-level
   shim (restore the `'U'` dispatch to `snd_soc_pcm_component_ioctl` or
   move these ioctls to hwdep/control nodes).
2. **Compress `SET_PARAMS`/`GET_PARAMS`/`SET_NEXT_TRACK_PARAM` sizes.**
   Harmless today because both param layouts are 136 bytes (measured),
   and the translator is written for that; if HAL and kernel UAPI ever
   disagree in size, the fault moves to the core copy, outside module
   scope.
3. **`snd_pcm_volume`/`snd_pcm_usr` kctls** no longer have ALSA-core
   back-pointers (`vol_kctl`/`usr_kctl`); double-add is not detected via
   core state anymore (same call-once flow as stock, so no behavior
   change in practice).
4. **`SNDRV_HWDEP_IFACE_AUDIO_CODEC/BE` values** are ABI (27/28); if the
   integrator assigns different numbers in-tree, the file-local defines
   must follow (hence the shared-header proposal below).

## Proposed shared compat header (not created, per instructions)

Several P4 gaps are shared with other groups' files: `snd_pcm_add_*_ctls`
(also `msm-pcm-q6-v2.c`, `msm-pcm-q6-noirq.c`), `PCM_RUNTIME_CHECK` (also
`msm-cpe-lsm.c`), `SNDRV_HWDEP_IFACE_AUDIO_*` (also
`msm-pcm-routing-devdep.c`, `msm-pcm-q6-noirq.c`, `q6afecal-hwdep.c`) and
the stock compress carry (also `msm-transcode-loopback-q6-v2.c`). The
integrator-owned header below consolidates the file-local carries in this
submission; each P4 file would then drop its local copy for an include.
Content (complete, as proposed):

```c
/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * audio-qcom-compat.h — PROPOSED integrator-owned compat header.
 * Consolidates the 4.19 Qualcomm carries currently duplicated
 * file-locally in the P4 ports. Not created by P4; content only.
 */
#ifndef _AUDIO_QCOM_COMPAT_H
#define _AUDIO_QCOM_COMPAT_H

#include <linux/build_bug.h>
#include <linux/compat.h>
#include <linux/stddef.h>
#include <linux/string.h>
#include <linux/types.h>
#include <sound/asound.h>

/* ---- 1. Codec hwdep interface numbers (4.19 Qualcomm ABI) ---- */
#ifndef SNDRV_HWDEP_IFACE_AUDIO_BE
#define SNDRV_HWDEP_IFACE_AUDIO_BE	(SNDRV_HWDEP_IFACE_LAST + 1)
#endif
#ifndef SNDRV_HWDEP_IFACE_AUDIO_CODEC
#define SNDRV_HWDEP_IFACE_AUDIO_CODEC	(SNDRV_HWDEP_IFACE_LAST + 2)
#endif

/* ---- 2. PCM runtime check (4.19 sound/core/pcm_local.h) ---- */
#ifndef PCM_RUNTIME_CHECK
#define PCM_RUNTIME_CHECK(sub) snd_BUG_ON(!(sub) || !(sub)->runtime)
#endif

/* ---- 3. PCM volume / user kctls (4.19 Qualcomm, minus the
 *         streams[].vol_kctl/usr_kctl back-pointers absent in 5.15) ---- */
#define AUDIO_QCOM_MAX_USR_CTRL_CNT 128

struct snd_pcm_volume_elem {
	int volume;
};

struct snd_pcm_volume {
	struct snd_pcm *pcm;
	int stream;
	struct snd_kcontrol *kctl;
	const struct snd_pcm_volume_elem *volume;
	int max_length;
	void *private_data;
};

struct snd_pcm_usr_elem {
	int val[128];
};

struct snd_pcm_usr {
	struct snd_pcm *pcm;
	int stream;
	struct snd_kcontrol *kctl;
	const struct snd_pcm_usr_elem *usr;
	int max_length;
	void *private_data;
};

/* (static-inline implementations of snd_pcm_add_volume_ctls() and
 * snd_pcm_add_usr_ctls() replicate sound/core/pcm_lib.c from 4.19:
 * pcm_volume_ctl_info/max 0x2000, per-stream "Playback|Capture %d Volume"
 * and "Playback|Capture %d User kcontrol" naming, private_free = kfree.
 * See 05-msm-pcm-loopback-v2.c.patch / 06-msm-lsm-client.c.patch for the
 * exact bodies to inline here.) */

/* ---- 4. Stock Qualcomm compress UAPI carry ----
 * (codec-ID/mode/metadata-key defines, msm_stock_snd_enc_* /
 * msm_stock_snd_dec_* structs, union msm_stock_codec_options (68 B),
 * struct msm_stock_snd_codec (124 B), struct msm_stock_compr_params
 * (136 B), struct msm_stock_codec_metadata (32 B), static_asserts and
 * msm_compr_params_to_stock(). See 07-msm-compress-q6-v2.c.patch for
 * the exact block to move here verbatim.) */

#endif /* _AUDIO_QCOM_COMPAT_H */
```

The bodies referenced above are in the patches in this directory and move
verbatim (modulo `static` → `static inline`). No P4 file depends on
another group's file, and no committed file was touched.

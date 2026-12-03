# P2 audio-kernel 5.15 port — report

Sub-agent deliverable for the 13 assigned translation units. Offline task:
no phone, no commits, no delegation. Origin tree
(`android_kernel_modules_and_devicetree_oppo_sm8250-oppo-sm8250_u_14.0.0_oppo_find_x3/vendor/qcom/opensource/audio-kernel`)
was only read and copied; `diff -rq` confirms the only differences between
the origin tree and the edit tree (`/tmp/opencode/port-P2`) are the 13
assigned `.c` files. No shared header, Kbuild, committed file, or other
group's file was modified.

## Method

`probe.sh` was reused exactly per the brief: a scratch copy of the tree,
`vendor-out/` rsynced from
`review-e5d9-audio-integration-v5-20261203/work/dlkm-probe/vendor-out/`
(sha-pinned `.config`/`Module.symvers`), `AUDIO_ROOT=<scratch>`,
`PATH` with `clang-r450784e` + `kernel-build-tools`, same `make -C
.../msm-kernel O=... M=...` invocation with
`KCFLAGS='-ferror-limit=0 -DOPLUS_ARCH_EXTENDS'`, `-k -j10`. The only
difference from `probe.sh` is the make goal: a single `<subdir>/<file>.o`
instead of `modules`, so each log is per-file evidence. Iteration driver:
`/tmp/opencode/p2-build.sh` (scratch harness only, not a deliverable).

11 of 13 units build with ONLY the per-file patch applied
(`P2_TEMP_COMPAT=0`). Two units (`swr-mstr-ctrl.o`, `msm_audio_ion.o`)
additionally need the shared-include removals SH-02/SH-03; those were
applied to the scratch copy only (`P2_TEMP_COMPAT=1`, see script) to
prove the `.c` patches, and are proposed verbatim below for integration.
Every build below ended `make_exit=0` with `-Werror` active and the `.o`
produced.

## Per-file results

| # | File | Patch | Baseline errors | Technique |
| --- | --- | --- | --- | --- |
| 01 | `soc/pinctrl-lpi.c` | `01-pinctrl-lpi.c.patch` | 1 (`core.h` not found; `pinctrl-utils.h` behind it) | Real 5.15 APIs only |
| 02 | `soc/pinctrl-wcd.c` | `02-pinctrl-wcd.c.patch` | 1 (same) | Real 5.15 APIs only |
| 03 | `soc/regmap-swr.c` | `03-regmap-swr.c.patch` | 1 (`soc/internal.h` not found) + 2 latent via `soundwire.h` | Real APIs + per-file guarded ABI block (SH-01 content) |
| 04 | `soc/soundwire.c` | `04-soundwire.c.patch` | 5 (2 header + 3 `swr_device_id`) | Per-file guarded ABI block only (SH-01 content); pre-existing local `#define SOUNDWIRE_NAME_SIZE 32` hoisted above the header include |
| 05 | `soc/swr-mstr-ctrl.c` | `05-swr-mstr-ctrl.c.patch` | 3 (2 header + `soc/qcom/pm.h`) + 7 latent (`pm_qos_*`, `PM_QOS_CPU_DMA_LATENCY`, `msm_cpuidle_get_deep_idle_latency`) | Real 5.15 `cpu_latency_qos_*` API; needs shared SH-02 |
| 06 | `ipc/apr.c` | `06-apr.c.patch` | 1 (`soc/qcom/scm.h` not found) | One-line include swap; header is unused by this TU (no `scm_*` reference) |
| 07 | `dsp/audio_notifier.c` | `07-audio_notifier.c.patch` | 1 (`soc/qcom/service-notifier.h` not found) | Local on-wire PDR state constants; SSR path via existing 5.15 `soc/qcom/subsystem_notif.h` untouched |
| 08 | `dsp/audio_pdr.c` | `08-audio_pdr.c.patch` | 1 (`soc/qcom/service-locator.h` not found) | Backend reimplemented on 5.15 `linux/soc/qcom/pdr.h`; public `audio_pdr.h` API unchanged |
| 09 | `dsp/avtimer.c` | `09-avtimer.c.patch` | 9 (`timespec`, 4 timekeeping helpers, 2 `devm_ioremap_nocache`) | Real 5.15 `ktime_get_*_ts64()` + `struct timespec64` + `devm_ioremap()` |
| 10 | `dsp/msm_audio_ion.c` | `10-msm_audio_ion.c.patch` | 1 (`linux/ion_kernel.h` not found) | DMA-BUF system heaps; needs shared SH-03 |
| 11 | `dsp/q6asm.c` | `11-q6asm.c.patch` | 37 (30 `timeval`/`timespec` + 7 compress-UAPI) | `struct timespec64` + `ktime_get_ts64()`; stock DSP/HAL codec IDs, metadata layout, timestamp flag retained locally under `#ifndef` |
| 12 | `dsp/rtac.c` | `12-rtac.c.patch` | 5 (`kzfree`) | Drop-in `kfree_sensitive()` (same zero-then-free semantics) |
| 13 | `dsp/voice_mhi.c` | `13-voice_mhi.c.patch` | 7 (`enum MHI_CB`, `MHI_VOTE_DEVICE`) | Real 5.15 `enum mhi_callback`, voteless `mhi_device_get_sync/put()` |

Notes per file:

- **01/02 (pinctrl):** 5.15 moved `pinconf_generic_dt_node_to_map_group()`
  into public `pinconf-generic.h` and replaced `pinctrl_utils_free_map`
  with `pinconf_generic_dt_free_map()` (same signature). `pctldev->desc`
  needs the private `drivers/pinctrl/core.h`, so all descriptor accesses
  were converted to driver-state copies (`pindesc`/`pads`/`npins` stored
  at probe) via public `pinctrl_dev_get_drvdata()`; `pctldev->dev` uses
  became the stored `state->dev`. Added the missing
  `<linux/gpio/driver.h>` include. `gpiochip_add_pin_range()` signature
  is unchanged in 5.15.
- **03 (regmap-swr):** `drivers/base/regmap/internal.h` is private, so
  `map->format.{reg,val,pad}_bytes` reads were replaced with
  `regmap_get_val_bytes()` (public) plus a small per-map cache populated
  from the public `regmap_config` in `__regmap_init_swr()` /
  `__devm_regmap_init_swr()` (16 slots, mutex-guarded; table never
  shrinks — negligible for a handful of audio devices; a re-created map
  reuses its slot by pointer match). The `gather_write`/`read` paths
  additionally use the core-passed `reg_size` as the address width.
- **05 (swr-mstr-ctrl):** `pm_qos_{add,update,remove}_request()` with
  `PM_QOS_CPU_DMA_LATENCY` became
  `cpu_latency_qos_{add,update,remove}_request()` (same class —
  `cpu_latency_qos_*` *is* the CPU-DMA-latency class in 5.15).
  `msm_cpuidle_get_deep_idle_latency()` (from 4.19-only `soc/qcom/pm.h`)
  has no 5.15 equivalent; the wake-hold path now requests `0` (strongest
  constraint, safe direction: keeps CPUs out of deep idle during
  SoundWire traffic) and still releases to `PM_QOS_DEFAULT_VALUE`.
  Power behavior is slightly more conservative than stock; see Risks.
- **07/08 (notifier/PDR):** the 4.19 service-locator/service-notifier
  split is replaced by one `pdr_handle` + `pdr_add_lookup("avs/audio",
  "msm/adsp/audio_pd")` (the 5.15 in-tree convention, cf. `adsprpc.c`,
  `qcom-ngd-ctrl.c`). `audio_pdr.h` function signatures are unchanged, so
  `audio_notifier.c` logic is preserved; per-domain callbacks use the same
  `SERVREG_NOTIF_*` values on the private per-domain `srcu_notifier_head`
  chains, and framework UP/DOWN still fans out on `audio_pdr_cb_list`.
  Initial state is DOWN until the first PDR status callback (the old
  synchronous current-state query has no 5.15 counterpart; UP is replayed
  through the existing notifier chains when it arrives). On lookup failure
  the module still signals FRAMEWORK_DOWN and returns the error, as stock.
  `pdr_handle_alloc()` stub (helpers disabled) returns NULL and is handled
  (`-ENODEV`).
- **10 (msm_audio_ion):** allocation via `dma_heap_find()` on
  `"system-uncached"` (stock allocated uncached, `flags=0`) with fallback
  to `"system"`, then `dma_heap_buffer_alloc(heap, len, O_RDWR, 0)`.
  `dma_buf_get_flags()` semantics are unchanged (heaps without a
  `get_flags` op leave flags at 0 = uncached → `DMA_ATTR_SKIP_CPU_SYNC`,
  matching stock). `dma_buf_vmap/vunmap()` converted to the 5.15
  `struct dma_buf_map` API (`dma_buf_map_set_vaddr()` used for assignment
  since `DMA_BUF_MAP_INIT_VADDR` is declaration-only). One deliberate
  micro-fix: `msm_audio_ion_map_kernel()` now pairs a failed `vmap` with
  `dma_buf_end_cpu_access()` (stock leaked the begin/end pairing). SID
  appending, cache ops, mmap, and probe logic are untouched.
- **11 (q6asm):** debug latency stamps use `struct timespec64` from
  `ktime_get_ts64()`; prints use `%lld`/`(long long)` for `time64_t`
  with `/1000` for usec. Stock numeric IDs retained:
  AC3=`0x15`, DTS=`0x18`, EAC3=`0x19`, TRUEHD=`0x24`
  (5.15 renumbered `0x0F`/`0x10` to ALAC/APE and dropped the rest);
  `COMPRESSED_TIMESTAMP_FLAG`=`0x0001`; 32-byte DSP metadata header kept
  as local `struct q6asm_codec_metadata` (5.15 renamed the UAPI struct to
  `snd_compr_metadata` with a different key/value layout that does not
  match the DSP buffer format). All guarded with `#ifndef` to defer to an
  integration-wide compat UAPI header if one is adopted.
- **12 (rtac):** mechanical `kzfree` → `kfree_sensitive` (10 sites).

## Proposed shared fixes (NOT created — for integration)

### SH-01: `include/soc/soundwire.h` — downstream SoundWire bus ABI

The 4.19 `linux/mod_devicetable.h` defined `SOUNDWIRE_NAME_SIZE` (32) and
`struct swr_device_id`; 5.15 only has the upstream `sdw_device_id` ABI.
Consumers in this group (`regmap-swr.c`, `soundwire.c`, `swr-mstr-ctrl.c`)
and others (`wcd938x.c`, `wcd938x-slave.c`, `wsa881x.c`) need them. Each P2
`.c` already carries the identical guarded block below before its
`<soc/soundwire.h>` include, so this header fix is an optional dedup —
applying it is safe (guards match, first definition wins):

```c
#include <linux/mod_devicetable.h>
#include <linux/irqdomain.h>

/* 5.15: downstream SoundWire bus ABI dropped from mod_devicetable.h. */
#ifndef SOUNDWIRE_NAME_SIZE
#define SOUNDWIRE_NAME_SIZE	32
#endif
#ifndef __AUDIO_P2_SWR_DEVICE_ID_DEFINED
#define __AUDIO_P2_SWR_DEVICE_ID_DEFINED
struct swr_device_id {
	char name[SOUNDWIRE_NAME_SIZE];
	kernel_ulong_t driver_data;
};
#endif
```

(`kernel_ulong_t` is typedef'd in 5.15 `linux/mod_devicetable.h` itself.)

### SH-02: `soc/swr-mstr-ctrl.h` — drop dead 4.19-only include

```diff
-#include <soc/qcom/pm.h>
```

Nothing in `swr-mstr-ctrl.h`/`swr-mstr-ctrl.c` uses `lpm_get_latency()`,
`msm_cpuidle_get_deep_idle_latency()`, or `struct latency_level` anymore
(the one `msm_cpuidle_*` call site is ported to `cpu_latency_qos_*` with a
literal `0` in `05-swr-mstr-ctrl.c.patch`). Verified by successful build
with the include removed.

### SH-03: `include/dsp/msm_audio_ion.h` — drop dead 4.19-only include

```diff
-#include <linux/msm_ion.h>
```

No `msm_ion.h` symbol is referenced anywhere in this header (nor does the
4.19 origin tree even ship `include/linux/msm_ion.h` — only UAPI
variants). Verified by successful build with the include removed. All
`msm_audio_ion_*()` consumers link against `dsp/msm_audio_ion.c` (P2),
whose ION dependency is ported to DMA heaps in-patch.

## Verification evidence

All runs: `make -C .../msm-kernel O=<out> M=<audio> ... <target>.o`,
`make_exit=0`, `-Werror` on, `.o` emitted. Full per-file logs in `logs/`.
Scratch dirs persist under `/tmp/e5d9-oppo-p2.*` for audit.

| Log | Target | Scratch | Compat |
| --- | --- | --- | --- |
| `01-pinctrl-lpi.log` | `soc/pinctrl-lpi.o` | `/tmp/e5d9-oppo-p2.KUBKsP` | none |
| `02-pinctrl-wcd.log` | `soc/pinctrl-wcd.o` | `/tmp/e5d9-oppo-p2.gwdd2q` | none |
| `03-regmap-swr.log` | `soc/regmap-swr.o` | `/tmp/e5d9-oppo-p2.Y2upVW` | none |
| `04-soundwire.log` | `soc/soundwire.o` | `/tmp/e5d9-oppo-p2.nZEBVl` | none |
| `05-swr-mstr-ctrl.log` | `soc/swr-mstr-ctrl.o` | `/tmp/e5d9-oppo-p2.SAuhKs` | SH-02 temp |
| `06-apr.log` | `ipc/apr.o` | `/tmp/e5d9-oppo-p2.piajAZ` | none |
| `07-audio_notifier.log` | `dsp/audio_notifier.o` | `/tmp/e5d9-oppo-p2.w1Mk7G` | none |
| `08-audio_pdr.log` | `dsp/audio_pdr.o` | `/tmp/e5d9-oppo-p2.DlSMhH` | none |
| `09-avtimer.log` | `dsp/avtimer.o` | `/tmp/e5d9-oppo-p2.sjGDcN` | none |
| `10-msm_audio_ion.log` | `dsp/msm_audio_ion.o` | `/tmp/e5d9-oppo-p2.0k5zpm` | SH-03 temp |
| `11-q6asm.log` | `dsp/q6asm.o` | `/tmp/e5d9-oppo-p2.D0jXCw` | none |
| `12-rtac.log` | `dsp/rtac.o` | `/tmp/e5d9-oppo-p2.SffWbZ` | none |
| `13-voice_mhi.log` | `dsp/voice_mhi.o` | `/tmp/e5d9-oppo-p2.avNuny` | none |

## Risks / notes for integration

1. QoS value change (05): wake-hold requests `0` instead of the deep-idle
   exit latency — functionally safe, marginally higher idle power. If a
   5.15 deep-idle latency source is later identified, only the one
   `cpu_latency_qos_update_request()` call site changes.
2. PDR semantics (08): first service state is DOWN until the PDR status
   callback fires; clients are replayed via existing chains. The
   `pdr_add_lookup()` path `"avs/audio"`/`"msm/adsp/audio_pd"` must exist
   in the device PDR server, else the domain stays DOWN (same visible
   state as a locator failure on stock).
3. Heap names (10): `"system-uncached"`/`"system"` are always registered
   by the in-tree `system_heap` driver; qcom DT heap names are not
   required.
4. UAPI IDs (11): stock numeric codec IDs are intentionally preserved for
   DSP FW/HAL; do NOT replace with 5.15 `SND_AUDIOCODEC_*` values (which
   collide: stock DTS `0x18` vs 5.15 ALAC `0x0F` slot reuse).
5. No MODPOST/link coverage: per-file `.o` builds only; symbol closure
   against `q6_pdr_dlkm`/`q6_notifier_dlkm` and DLKM packaging remain for
   the combined-image stage.

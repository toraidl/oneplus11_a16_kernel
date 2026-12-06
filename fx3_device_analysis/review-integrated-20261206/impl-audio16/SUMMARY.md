# 16-audiofix: remove the CFI-fatal indirect call in the TFA dailink path

## Why the GPL audio build hung the boot

The kernel is built with strict CFI (`CONFIG_CFI_CLANG=y`, permissive off).
`machine_dlkm`'s `kona_extend_dai_links()` obtained
`extend_codec_i2s_be_dailinks` through `symbol_request()` and called it
indirectly. With the original non-GPL export the lookup failed and the function
returned early, so the indirect call never ran. With `EXPORT_SYMBOL_GPL` the
lookup succeeds, but `__symbol_get()` returns the function body address
(`.text+0x160`) instead of the CFI jump-table entry (`.text+0x128`); the
`__cfi_slowpath_diag` check before `blr x21` fails and the kernel panics with
`CFI failure (target: …)` inside `machine_dlkm` probe, i.e. before bootanim.
That is why `audio_extend_dlkm` 4ea7294f alone reproduces the early-adb hang.

## Change

- `kona.c`: drop `symbol_request()` / `devm_add_action_or_reset()` and call
  `extend_codec_i2s_be_dailinks(links, count)` directly (audio_extend_dlkm is
  loaded before machine_dlkm, #98/#99 vs #125/#126).
- `audio_extend_drv.c`: replace the five `snd_soc_lookup_component(NULL, …)`
  checks with `snd_soc_find_dai_with_mutex(&dlc)`; keep
  `EXPORT_SYMBOL_GPL(extend_codec_i2s_be_dailinks)`.

| module | SHA-256 | notes |
|---|---|---|
| `machine_dlkm.ko` | `f1892ae4b369071276e15391e2463840555034883c4765be0612249ca2b25fdf` | direct `UND` on `extend_codec_i2s_be_dailinks`, no `__symbol_get` |
| `audio_extend_dlkm.ko` | `ab5c0ec530e0e79c86008986cff9737de1de8e3776643fa202a790d9e4ae70b8` | `snd_soc_find_dai_with_mutex` 0x3c2e7a78 |
| `q6_dlkm.ko` | `fe1e991af2e31b0e7f329ce28a0f2cf229e7f453ed13bdddb96059c739ac054c` | unchanged from impl-gpl |

All three: vermagic `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload
modversions aarch64`, `module_layout` 0x0222dd63, `extend_codec_i2s_be_dailinks`
0x89e875f9.

## Image

`boot-integrated-16-audiofix.img`, SHA-256
`80fe1dad687dee60e030b07797414eaf8f76e8fa5d22f1e3405c3342e2050a8e`, 99,819,520 B.
Coordinator re-check: 164 CPIO records, order unchanged, exactly the three
modules above differ from `11-gaugeonly`; kernel `6f1c834c…` and the DTB are
byte-identical.

Known caveat: the static `modules.dep` was not regenerated, so the offline gate
reports one `LINK-PROBLEM (machine_dlkm.ko -> extend_codec_i2s_be_dailinks <-
audio_extend_dlkm.ko)` / `provider_not_in_dep_closure 8->9`. The runtime loader
insmods `audio_extend_dlkm` before `machine_dlkm` by explicit order, so this is
a metadata gap, not a load-order failure.

## Device gates

1. No CFI panic: no `CFI failure` / `kona_extend_dai_links` in kmsg, and the
   early-adb stage must progress to the boot animation.
2. DAI replaced: `use nxp stereo dailink replace` in the log, `tfa98xx` present
   under `/sys/kernel/debug/asoc/{dais,components}`, `/proc/asound/cards` shows
   `kona-mtp-snd-card`.
3. Sound: `tinymix -D 0` lists the TFA controls, `tinyplay` of a 1 kHz wav is
   audible (or the audio HAL path plays).

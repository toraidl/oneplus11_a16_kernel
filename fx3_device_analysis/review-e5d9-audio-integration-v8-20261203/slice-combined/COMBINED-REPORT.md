# E5D9 combined audio and display package (gate closure)

**PASS offline: `boot.img` packed and all offline gates green.** No phone, boot or flash action was taken, nothing was committed or pushed, and no worker was delegated. The first preflight, which failed before packaging, is preserved as [COMBINED-REPORT-preflight-FAIL.md](COMBINED-REPORT-preflight-FAIL.md) and [offline-gates.log](offline-gates.log).

| Item | Value |
| --- | --- |
| Candidate | [boot.img](boot.img) |
| SHA-256 | `9ffdf18c57146bdf2f51c400d03c1898915d3da6fa85cd30ac991a18b7804714` |
| Size | 94,879,744 B (90.48 MiB); 5,783,552 B headroom under the 96 MiB boot partition (100,663,296 B) |
| Base | E5D9 display image `1a22b9068dd7371d50b73aa4295ec99e4d9c92a1f8a62924980db72ef8de4d8e` (80,572,416 B) |
| Kernel Image | byte-identical to E5D9/E5D6, `94c4cc162a5891b9a116fdfd3e1af230874e5a6faccf829ff9a9ba0c6143ef53` |
| DTB | `264045c1921dab6110ba22d4332cb2db9144490020759d653ada9d9ce600d567` (was `75cf7557…`) |
| Ramdisk | 71 E5D9 modules + 54 new = 125; every E5D9 member except `modules.load/dep/alias` is byte-identical, including `init`, `fstab.qcom`, helper, `msm_drm.ko`, `msm_kgsl.ko`; bootconfig footer byte-identical |
| Header | size fields and one token differ: `log_buf_len=16M` replaced by `log_buf_len=1M`; all other bootargs identical and in order |

## What was built or decided

- [pack-combined.py](pack-combined.py) (`--build`, `--verify`) assembles the image. [verify.sh](verify.sh) runs the checksum manifest, shell and Python syntax checks, and `pack-combined.py --verify`. The packed readback is [payload-readback.txt](payload-readback.txt).
- DTB, display-diag, transports and providers are covered below. `max98937_dlkm.ko` stays excluded: `filp_open`, `kernel_read` and `kernel_write` are unexported, and PEDM00 uses the NXP TFA path. No core exports were added.

## DT provenance and gate (a)

The unchanged v5 `stage_dtb()` (from [v5 pack.py](/home/bruce/kernel_build/fx3_device_analysis/review-e5d9-audio-integration-v5-20261203/pack.py)) was applied to the E5D9 DTB (`75cf7557c5bb300086b89aeb8c6ba3bd5acc67308302eaad2a93cd9fd812979c`). It rewrites the LPASS node to `qcom,kona-adsp-pas` with donor short IRQ and state names, relabels the glink edge `lpass`, and gives the APR child `qcom,apr-v2`, domain 4 and services 3, 4, 7, 8. v5 `validate_dt()` passed on the raw tree and on the tree merged with stock DTBO entry 0 (`515bcac5…` before, effective model `kona-mtp-snd-card`). Every node outside the allow-list decodes identical to E5D9, so display nodes are intact. `qcom,sde-ubwc-version` is still `0x40000000` at `/soc/qcom,mdss_mdp@ae00000`. Packed readback re-derives this DTB independently and requires equality with the image section. The `dtc` graph-port warnings are pre-existing in the E5D9 source tree.

## Gate (b): six unresolved imports

All six were closed by three tiny stub providers ([providers/](providers/)). Each module keeps the stock provider name so the consumers' `modinfo depends` resolves. They build with `-Werror` and strict MODPOST ([providers/build.sh](providers/build.sh)).

| Import | Consumer | Provider | Behavior and justification |
| --- | --- | --- | --- |
| `__mhi_driver_register` | `q6_dlkm.ko` (`voice_mhi.o`) | `mhi.ko` stub | Returns 0. The E5 kernel has `CONFIG_MHI_BUS` unset and the Find X3 has no PCIe MHI device. The stock bus accepts a registration and never calls probe when no device exists. The donor DT does have `qcom,voice-mhi-audio`, so `voice_mhi_probe` runs, and success is the faithful result. An `-ENODEV` return would abort that probe midway with the APR registration and DMA map left behind. |
| `mhi_driver_unregister` | `q6_dlkm.ko` | `mhi.ko` | No-op, the counterpart of the registration above. |
| `mhi_device_get_sync` | `q6_dlkm.ko` | `mhi.ko` | Returns `-ENODEV`. `mhi_dev` is only set by the never-called MHI probe, so the call is unreachable. It fails safe if it were reached. |
| `mhi_device_put` | `q6_dlkm.ko` | `mhi.ko` | No-op, unreachable for the same reason. |
| `get_boot_mode` | `tfa98xx-v6_dlkm.ko` | `boot_mode.ko` stub | Returns 0, the OPLUS "normal" boot mode (CRC `0xd827893f` matches the stock-kernel declaration). `ftm_mode` is only compared with `BOOT_MODE_FACTORY` in five TFA special cases, none of which applies to a normal Android boot. |
| `switch_headset_state` | `mbhc_dlkm.ko` | `touchpanel_common_driver.ko` stub | No-op (CRC `0x031df206` matches the stock-kernel declaration). Stock only tells the touchscreen controller that a headset was plugged in. No touchpanel driver exists in this image, so the hint has no consumer. |

**CRC consequence.** The merge build declared stock-kernel CRCs for the four MHI symbols, taken from a kernel with a real MHI bus. The E5 tree's `mhi.h` yields different CRCs. Rewriting CRCs was rejected. Instead the consumers were rebuilt strictly against the stub providers' own symvers ([build-consumers.sh](build-consumers.sh)). Only `q6_dlkm.ko` differs in `__versions`, in exactly those four entries. [logs/rebuild-equivalence.txt](logs/rebuild-equivalence.txt) shows that for all 29 modules, exports and import sets equal the merge-stage modules and no section differs beyond `.BTF`, `.rodata`, strings and LTO names.

**Build tree.** The rebuild used the pinned kernel tree `/tmp/e5d9-v8-kernel-out`. Its `vmlinux` is `e301aa127094b0c4226fb79b5f3b4f2b0b53b0bcda638233e6c4f88a5c48bb92`, its Image is `94c4cc16…`, and `Module.symvers` is `b728e000…`, the same as the merge. The release is `5.15.197-o-g5f6c469e916c-dirty`. The in-tree `vmlinux` under `review-e5aw-dmaheap-20261202/kernel` was rebuilt during this session's earlier slices (`6018…`, Image `d143…`), so it is no longer the pin. That tree gave a larger `.BTF` because its base BTF differs from the pinned one; the pinned tree gives a smaller `.BTF` for every module. The tree and build settings are otherwise the same as the merge: Android clang r450784e, `-Werror`, no `KBUILD_MODPOST_WARN`, `max989xx` removed from the top-level Kbuild. The strict build exits 0 with no warnings ([logs/strict-build.log](logs/strict-build.log)).

**The 29 module hashes changed.** The shipped bytes are the rebuild, not the merge manifest bytes. The differences are the BTF base, build-path strings in `.rodata`, and LTO name suffixes. Every module still carries vermagic `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`.

## Transport verdict (22 v5 modules, probe release `g8b939bb`)

**Verdict: reuse the v5 transports byte-identical and add only the three providers. No transport rebuild.**

1. **Not built in.** `CONFIG_QCOM_APR`, `CONFIG_QRTR` and `CONFIG_MHI_BUS` are unset in the pinned `.config`. `apr_send_pkt` and `q6core_is_adsp_ready` have no symbol in the pinned `vmlinux` or `System.map`, and the merge `Module.symvers` has no entry for them. `q6_dlkm` must load them from `qcom_apr.ko` and `q6core.ko`.
2. **The loader ignores the release.** `same_magic()` in the E5 tree's `kernel/module.c` (line 1362) returns 1 unconditionally (`/* fx3: accept any vermagic */`). Release strings are therefore not compared. `CONFIG_MODVERSIONS=y` is still enforced by per-symbol CRC.
3. **CRCs are checked and match.** The offline gate against the pinned `vmlinux` reports `GATE4 __versions entries=8275 crc_mismatch=0 unresolved=0` across all 125 modules. This includes `q6_dlkm` against `qcom_apr` and `q6core`, and the v5 transports against `vmlinux`.
4. **Load path.** The ramdisk `init` is stock Android first-stage init (`init.stock` carries libmodprobe: `/lib/modules/`, `modules.alias`, `modules.dep`, `modules.load`). It loads by `modules.load` order and does not compare vermagic. The kernel's `finit_module` path does, and accepts any release. In the new `modules.load`, the 22 transports keep their v5 donor order at positions 72-93. Then come the three providers, then the 29 v8 modules in dependency order. `qcom_q6v5_pas` (ADSP boot) precedes `q6_dlkm`, and the providers precede their consumers.
5. **Precedent.** E5D9 already ships 56 modules with release `g8b939bb`, including `msm_drm.ko` and `msm_kgsl.ko`. In M2 the GPU worked and `dumpsys` showed display ([RUN-2-FINDING](/home/bruce/kernel_build/fx3_device_analysis/review-e5d9-display-apriv-bracket-20261203/RUN-2-FINDING.md)). The E5D4 audio probe loaded these transports the same way.

Residual risk: the transports carry `g8b939bb` debug and BTF while the Image is `o-g5f6c469`. The CRC gate proves interface equality, not behavioral equality of the two builds. The first boot is the test.

## Display-diag

Closed, no work needed. `fx3_disp_state` is already in the ramdisk `msm_drm.ko` (`116b6368…`), and the packed readback shows every E5D9 member, including `msm_drm.ko` and `msm_kgsl.ko`, is byte-identical. [DIAG-PORT-REPORT.md](../slice-display-diag/DIAG-PORT-REPORT.md)

## Gate log and readback

[logs/offline-gate-final.log](logs/offline-gate-final.log), run by `offline-gate.py` against the pinned `vmlinux` and `modules.builtin` on the ramdisk extracted from `boot.img` (the tool cannot gunzip a bootconfig footer, so the footer is split first):

```
ramdisk modules: 125; modules.load entries: 125
GATE1 export collision vmlinux∩modules = 0; module∩module = 0
GATE2 module name ∈ modules.builtin ∪ built-in param prefixes = 0 []
GATE3 this_module!=960 or vermagic-flag mismatch = 0
GATE4 __versions entries=8275 crc_mismatch=0 unresolved=0
GATE5 unresolved_undefined=0 provider_not_in_dep_closure=0 load_order_errors=0
GATE6 unknown module options = 0
RESULT PASS
```

Compared with the preflight (`RESULT FAIL (12)`: six unresolved imports and six unresolved CRC records), both are now zero. `validate_dt` exit 0 is part of `--verify`. `verify.sh` ends with `VERIFY PASS`.

## 29 v8 audio modules and 3 providers (shipped bytes)

Files are in [ko/](ko/).

| Module | SHA-256 |
| --- | --- |
| `adsp_loader_dlkm.ko` | `6c2713aea84a9fe27102a4181953a6ad940dd3250e982111ce6c6a4553f7b04a` |
| `ak4376_dlkm.ko` | `b270274714a7f0ebd45f2d1130ff1384014536793e01a4fdb223d2609dbe81c1` |
| `audio_extend_dlkm.ko` | `9ae9627448f8de413309ce6eece0a3f95721d620b3f7e8d61a4d97ad12b3b7fd` |
| `bolero_cdc_dlkm.ko` | `9ade31b4631ec86e553a2c4c01d5210a8d8f77551083fd35b3c26ceef2faf86d` |
| `boot_mode.ko` | `f803fb7cb03d7b37406509aa36969466ccc0bab7bc8e831ee8f2e2728fe76816` |
| `hdmi_dlkm.ko` | `36d42f6cfb22ab23d8c1c8f25bf3cdfe550e7d0daeeaef3fa4eaa1c3017c2e7e` |
| `machine_dlkm.ko` | `8233d815cf5856195df8269ad1871da536b857d04127a294eb0244d67694f802` |
| `mbhc_dlkm.ko` | `9d242cf81cd2e368c7aa62461248916cae9a79279822807f9e19ecbfb199b5b1` |
| `mhi.ko` | `7e02bd648ef6c3b345804269357272089a647546e864c7b8a9662952486c2571` |
| `native_dlkm.ko` | `146afb9abfd5447a560a2eeec06e21695ee751cf4e23802612374976ff495c22` |
| `pinctrl_lpi_dlkm.ko` | `9a89fb0ea97828b095609d5ffc4d5e91c35008da35be5e4cd89f82c63448d700` |
| `pinctrl_wcd_dlkm.ko` | `42d17b31d707c2fbf8d3231130d155b8ea7aac5345bf85657bbbd0ee476e6c1f` |
| `platform_dlkm.ko` | `a5cd9fa8f4d615c24c43fa18c454334e3085b5eb86982bdefbd90d83e667b8ac` |
| `q6_dlkm.ko` | `29a6ab436b9074af9480f58353d6bff1c9baa7d570d82601b5d85bc3906cbece` |
| `q6_notifier_dlkm.ko` | `cf063dac6f916598489141b978af6432c5f0dbc42167be52f5084dc527897496` |
| `q6_pdr_dlkm.ko` | `d3d31483364b4617097a5b788f1ade7852c30d4a409df2eddfa3e78eb9ef559f` |
| `rx_macro_dlkm.ko` | `ed0ae1487ba0cc5d2606d14519a24b703e1d9ef948620903b3acdd46b2689ff7` |
| `snd_event_dlkm.ko` | `8add52d9ea31926c216c771d366b0e7c247c3e27224ad1bdd851992d4993c9b6` |
| `stub_dlkm.ko` | `327a00f65b869717d96b5c60d0ee45ca2fcef56801403013eaf223d726fbbe05` |
| `swr_ctrl_dlkm.ko` | `5ceaed904be042045f95900b106d3eb0ee80086ac6b10565533f56efe37c8488` |
| `swr_dlkm.ko` | `68f20e5fbbffe883534cdaf3f39f504303d03c0691269a8218a115ba6e48f4cc` |
| `tfa98xx-v6_dlkm.ko` | `b1affa865c30e6bfaff1cf3b1cc3797322187ba159ea26f7534862440d485674` |
| `touchpanel_common_driver.ko` | `d5f57e59dbfcb6d8b7871d42bc1e3d5931e27caca291bb0f46ab7ecc6bd4cb32` |
| `tx_macro_dlkm.ko` | `a26926dd4b12598448c948d3d902ab0ec9ad56a50884437190ba4cd2e6e177bc` |
| `usf_dlkm.ko` | `7f120de799041ad6efab9268da99dcb720dcf4b4fa35b5f6520558ba01f19eec` |
| `va_macro_dlkm.ko` | `c8e0884d8a990eb1490c7d48907e6894a1bb5434e3c6320ba949d6d34c5ed153` |
| `wcd938x_dlkm.ko` | `3e8d88fc43f92df6d927520a71f27bb7f5bd114da66fb37d853a5b7eaf9a636f` |
| `wcd938x_slave_dlkm.ko` | `654b02ae4e0cb6e970695948af293aa4e891c812b9040c87cdbc48cf7cd92bf1` |
| `wcd9xxx_dlkm.ko` | `81044f8ea97052c1babf614e868b023fcdef719326add20979ec823cc3b5425b` |
| `wcd_core_dlkm.ko` | `d6de535a1c62ce9cab345a4bab51ee380ea71e35a901ea722752ffe638f74205` |
| `wsa881x_dlkm.ko` | `75241616f6cd397e29261a484fb49f8a2740d3ccb5e71303a0412390cabc4fd1` |
| `wsa_macro_dlkm.ko` | `397cd4790393a03d999d4739c45880f120ed5f4b229680e10c67755874253dd0` |

## First-boot checklist (candidate `9ffdf18c…4714`)

This candidate is offline-verified only; flashing needs the standing Find X3 authorization and a tested path back to stock #155. One reviewed run per image.

1. **Identity.** Confirm the flashed image SHA-256 is `9ffdf18c57146bdf2f51c400d03c1898915d3da6fa85cd30ac991a18b7804714` (94,879,744 B), PEDM00 and slot identity, and boot ID. Preserve `/proc/cmdline` (expect one `log_buf_len=1M`, no `16M`) and the earliest kernel log. Keep the E5D9 STAGE8/APRIV telemetry.
2. **Kona card registration.** Native APR owns `apr_audio_svc`, ADSP is up, and `/proc/asound/cards` lists `kona-mtp-snd-card`. Capture `/proc/asound/pcm` and the module-load, deferred-probe and error lines. Expect `voice_mhi` to log a successful MHI registration with no device (stub), and tfa98xx to log `ftm_mode=0`. Check `lsmod` for `mhi`, `boot_mode` and `touchpanel_common_driver`.
3. **SoundTrigger.** The SoundTrigger HAL publishes and `getProperties` succeeds. Observe past the previous 69 s `SoundTriggerMiddlewareService` (SWT) stall, and confirm `system_server` survives with no SoundTrigger watchdog kill.
4. **Boot completion.** `getprop sys.boot_completed` returns `1` on that boot.
5. **Display poll.** Poll `/sys/module/msm_drm/parameters/fx3_disp_state` across a display update and check that kickoff and PP-done counters advance. Optical output was unverified in M2.

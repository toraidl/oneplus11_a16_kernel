# MERGE-SWE audio cohort report — v8 stage 1

Date: 2026-12-04  
Workspace evidence directory: `fx3_device_analysis/review-e5d9-audio-integration-v8-20261203/slice-merge/`  
Merged scratch tree: `/tmp/opencode/port-merge-swe/`

## Verdict

**FAIL against the requested strict PASS criterion, with a narrow and precisely identified blocker.**

The merge and compile stage is otherwise maximal and successful:

* all **30/30** requested 27+3 cohort modules were compiled and materialized as `.ko` audit artifacts;
* every `.ko` has the required E5 vermagic `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`;
* there are **zero compiler errors** in the final clean `-Werror` build;
* legacy `apr_dlkm` is not built and no generated module depends on it;
* `q6_dlkm` depends on `qcom_apr` and `q6core` with the required native APR CRCs;
* the anticipated WCD938x ten-import failure set is **not present** in this final merged tree; those providers now resolve inside the cohort;
* strict MODPOST fails on **exactly three unexpected symbols**, all in `max98937_dlkm`: `filp_open`, `kernel_read`, and `kernel_write`.

Because those three symbols are outside the allowed expected-missing list, this stage must not be called a strict pass. They were not hidden or forced away. `KBUILD_MODPOST_WARN=1` was used only after the strict scan so that all 30 ELF artifacts could be materialized and audited; `max98937_dlkm.ko` remains non-loadable on the unmodified E5 kernel.

## Correct E5 build authority

The literal suggestion to use `review-e5d8-display-no-preempt-20261203/work/vendor-out/` or an E5D9 probe `vendor-out` was not usable as final authority: those probe outputs carry the wrong release `5.15.197-g8b939bbf6d30-dirty`.

The build therefore used the established E5AW target tree:

* tree: `/home/bruce/kernel_build/fx3_device_analysis/review-e5aw-dmaheap-20261202/kernel`
* `include/generated/utsrelease.h`: `5.15.197-o-g5f6c469e916c-dirty`
* `vmlinux` SHA-256: `e301aa127094b0c4226fb79b5f3b4f2b0b53b0bcda638233e6c4f88a5c48bb92`
* v7 packed-image authority SHA-256 recorded for the matching `arch/arm64/boot/Image`: `94c4cc162a5891b9a116fdfd3e1af230874e5a6faccf829ff9a9ba0c6143ef53`

No artifact with `g8b939bbf6d30` vermagic is present in `ko/`.

## Merge inventory and precedence

The fresh tree was copied from the pristine donor `vendor/qcom/opensource/audio-kernel`; the OPPO companion audio directory was copied as `oppo/`. The dirty `/tmp/opencode/port-merge` tree was not copied wholesale.

Applied inputs:

1. v6 P1, excluding `10-wcd-dsp-mgr.c.patch` and `11-kona.c.patch` because P1b supersedes them;
2. all seven v6 P1b file patches;
3. all v6 P2, P3, P4, and P5 patches;
4. v8 `slice-machine/01-kona-registration.patch`;
5. v8 `slice-machine/02-kona-factory-links.patch`;
6. v8 `slice-pcm-dai/20-konaauto.conf.patch`; v8 PCM/DAI patches 01–19 are byte-identical to already-applied v6 P3/P4 patches and were recorded as deduplicated rather than reapplied;
7. v8 `slice-apr-deps/patches/0001-q6-apr-client-compat.patch`.

`patch-apply.log` in this directory records the exact application order. No `.rej` or `.orig` files were produced.

## Integration changes beyond the named patches

The following same-file integration repairs were required for a correct E5 build:

* carried forward the v6 merge integration adjustments not represented in the per-file patch inventory: exported q6asm/SmartPA functions made non-static where required, WCD938x MICBIAS widget conversion, `snd_info_create_module_entry()` conversion, central SoundWire/regmap declarations, and simplified OPPO companion Kbuilds;
* excluded `ipc/` from the top-level module recursion so legacy `apr_dlkm` is not produced;
* retained Max989xx in the maximal cohort even though it exposes the remaining file-I/O blocker;
* added `CONFIG_ARCH_KONA=y` to the external-module make command because the donor techpack Kbuild still keys off that legacy symbol while the E5 `.config` does not define it;
* restored only interface headers absent from the E5 tree into the audio-local include namespace (downstream SoundWire/pinctrl/socinfo/ramdump/FSA/msm-ext-display/Oplus project/qti-power/ION UAPI headers); no E5 kernel source file was edited;
* extended the APR client shim with `apr_get_subsys_state`, `apr_start_rx_rt`, and `apr_end_rx_rt` redirects. The RT start/end operations validate their handle and return success as a no-op because native 5.15 `qcom_apr` does not expose the 4.19 transport thread RT-vote operation. This is a documented functional limitation, not a CRC rewrite;
* removed the `arch_setup_dma_ops()` call in `wcd-dsp-mgr.c` because the helper is core-private/unexported on 5.15 and OF-probed platform devices already receive DMA configuration from the core;
* fixed the `swrm_enable_slave_irq()` `temp` declaration so it exists only when the OPLUS stability branch using it is compiled;
* applied the minimal Type-C compile repair evidenced by the contemporaneous codec scratch: MBHC now reads the `usb_typec_mode` IIO channel rather than the removed `POWER_SUPPLY_PROP_TYPEC_MODE` property, and FSA notification comparison uses `TYPEC_ACCESSORY_*` values. This was not a wholesale merge of the unlanded codec slice; it is the smallest same-file/header repair needed to compile the already-landed MBHC cohort.

The final shared interface/header set was copied back into `fx3_device_analysis/review-e5d9-audio-integration-v6-20261203/port-shims/shared/`, including the q6 APR compatibility header, missing E5 downstream interface headers, SoundWire/regmap declarations, and an `audio-qcom-compat.h` extended with the deduplicated DTS codec ID and compressed timestamp flag.

## Build command shape

The final clean build used Android clang r450784e / clang 14.0.7 and the following command shape:

```sh
make -C /home/bruce/kernel_build/fx3_device_analysis/review-e5aw-dmaheap-20261202/kernel \
  M=/tmp/opencode/port-merge-swe \
  ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- \
  CONFIG_ARCH_KONA=y MODNAME=audio AUDIO_ROOT=/tmp/opencode/port-merge-swe \
  TARGET_BUILD_VARIANT=user \
  KCFLAGS='-ferror-limit=0 -Werror -DOPLUS_ARCH_EXTENDS' \
  KBUILD_EXTRA_SYMBOLS=/tmp/opencode/port-merge-swe/e5-provider.symvers \
  -k -j10 --output-sync=target modules
```

`build-final.log` is the complete clean-build evidence. It contains the input pins, strict build, and the subsequent warning-mode artifact link. The strict result is the authoritative result; warning mode was used only because MODPOST is global and otherwise would prevent even the passing 29 modules from being written for audit.

The supplemental `e5-provider.symvers` declares provider modules not built by this invocation: `qcom_apr`, `q6core`, `mhi`, `boot_mode`, `fsa4480-i2c`, `pdr_interface`, `pinctrl-msm`, and `touchpanel_common_driver`. These are dependency metadata, not probe `.ko` artifacts.

## Exact strict link result

Strict clean build:

```text
ERROR: modpost: "kernel_write" [oppo/codecs/max989xx/max98937_dlkm.ko] undefined!
ERROR: modpost: "kernel_read"  [oppo/codecs/max989xx/max98937_dlkm.ko] undefined!
ERROR: modpost: "filp_open"   [oppo/codecs/max989xx/max98937_dlkm.ko] undefined!
strict_build_exit=2
```

There were no other strict MODPOST errors and no suppressed unresolved-symbol warning in the final clean log.

### Classification against the allowed list

Allowed expected missing set:

1. `wcdcal_get_fw_cal`
2. `wcd_mbhc_init`
3. `wcd_mbhc_deinit`
4. `wcd_mbhc_stop`
5. `wcd_mbhc_start`
6. `wcd_mbhc_get_impedance`
7. `wcd_cls_h_init`
8. `wcd_cal_create_hwdep`
9. `wcd_clsh_set_hph_mode`
10. `wcd_cls_h_fsm`

Observed missing from that set: **none**.

The reason is not CRC rewriting or suppression: the cohort now compiles the provider modules (`mbhc_dlkm`, `wcd_core_dlkm`, and related codec support) after the Type-C/IIO compile repair, so strict inter-module MODPOST resolves those imports. `wcd938x_dlkm.ko` has dependency metadata `wcd9xxx_dlkm,mbhc_dlkm,wcd_core_dlkm,swr_dlkm`.

Observed NXP OEM lookup failure: **none**.

Unexpected missing:

| Module | Symbols | Precise cause |
|---|---|---|
| `oppo/codecs/max989xx/max98937_dlkm.ko` | `filp_open`, `kernel_read`, `kernel_write` | Max98937 persists speaker calibration directly to `/mnt/vendor/persist/media/spkr_calib_l.bin` and `spkr_calib_r.bin` using kernel file I/O. The E5 kernel image does not export these three symbols to external modules (consistent with export trimming/core file-I/O policy). There is no exported same-signature replacement that can read/write arbitrary persist paths. Correct repair requires a kernel/core export change or moving calibration persistence to userspace; hiding the failure or silently dropping persistence would be a forced/unsafe port. |

## APR ownership proof

`dsp/q6_dlkm.ko` dependency string:

```text
mhi,q6_notifier_dlkm,qcom_apr,snd_event_dlkm,q6core
```

No module in the output depends on `apr_dlkm` or `audio_apr`; `ipc/apr_dlkm.ko` was not built.

Required native import CRCs in `q6_dlkm.ko`:

| Symbol | CRC |
|---|---:|
| `__apr_driver_register` | `0xda1ec41e` |
| `apr_driver_unregister` | `0x5ae40f26` |
| `apr_send_pkt` | `0x9a4d5908` |
| `q6core_is_adsp_ready` | `0x7e52e977` |

`apr_send_pkt` and `q6core_is_adsp_ready` are undefined imports in `q6_dlkm.ko`, not duplicate exports. The donor `q6core.c` duplicate definition/export was removed by the APR slice and remains absent.

## Module inventory and per-module proof

Every row below has vermagic exactly:

```text
5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64
```

| `.ko` path under `ko/` | SHA-256 | depends | strict MODPOST |
|---|---|---|---|
| `asoc/codecs/bolero/bolero_cdc_dlkm.ko` | `0b715e4c5a8d531391fdc6ad893f866ef0c8af726d53e5f7368c04f72705c723` | `snd_event_dlkm, q6_dlkm` | PASS |
| `asoc/codecs/bolero/rx_macro_dlkm.ko` | `c42bca464b3efaa0d7f9e706ea71fa4009f60c6dfcc4fb0f9d9ff5996d86d248` | `bolero_cdc_dlkm, swr_ctrl_dlkm, wcd_core_dlkm` | PASS |
| `asoc/codecs/bolero/tx_macro_dlkm.ko` | `519703acd06c0152d079f26406ee133f440410c721675d7f14ab24a47fcd6252` | `bolero_cdc_dlkm, swr_ctrl_dlkm, wcd_core_dlkm` | PASS |
| `asoc/codecs/bolero/va_macro_dlkm.ko` | `9f9c8cc3319000cafa63b7ec2af38642947c6c3c27e506bb64213daaaac3bd0f` | `bolero_cdc_dlkm, q6_dlkm, swr_ctrl_dlkm, wcd_core_dlkm` | PASS |
| `asoc/codecs/bolero/wsa_macro_dlkm.ko` | `eedef5eb9bc2e608163d3ec6d7a8f57cb8f0aea528d5e84f1a5f75200ca272b3` | `bolero_cdc_dlkm, swr_ctrl_dlkm, wcd_core_dlkm` | PASS |
| `asoc/codecs/hdmi_dlkm.ko` | `08a7d719649b33e6bbd7587aeb24c8c3d7ffcf55e826bd021826ae5860cb26e1` | `-` | PASS |
| `asoc/codecs/mbhc_dlkm.ko` | `24567978198754f4090dbb81a688f1e167ec9debc399403d4fbb84767b4dbddc` | `touchpanel_common_driver` | PASS |
| `asoc/codecs/stub_dlkm.ko` | `2b17e1b514ef1b6c92228f9d233bcb50d63c6f702480be97aec5c6d0b31c338c` | `-` | PASS |
| `asoc/codecs/wcd938x/wcd938x_dlkm.ko` | `43095f49fdff9ab298f4556033eb27b1479929c0757bf13a94a77e08e214a935` | `wcd9xxx_dlkm, mbhc_dlkm, wcd_core_dlkm, swr_dlkm` | PASS |
| `asoc/codecs/wcd938x/wcd938x_slave_dlkm.ko` | `8f86836f51778f228b879b97dd1f9ec5d82e799e498332031b92c243b74a8506` | `swr_dlkm` | PASS |
| `asoc/codecs/wcd9xxx_dlkm.ko` | `ecc67d4668e55c0f4a1fad243e46f3410ae79fb337588c422d806fa66235d4e9` | `q6_dlkm` | PASS |
| `asoc/codecs/wcd_core_dlkm.ko` | `6f28c7481f042a8504814d1d6566d2f0950075e9165f38cfdbd496f700c6ecd4` | `pinctrl-msm` | PASS |
| `asoc/codecs/wsa881x_dlkm.ko` | `1dd36313008391e4afd1929e6d046f191dff971d76faa9294036c0591ac8c0ce` | `swr_dlkm, wcd_core_dlkm` | PASS |
| `asoc/machine_dlkm.ko` | `fd99adcbab5a77b61b4bbb0b344fa574340b8e24abcda3cfec5c4030407b47f4` | `snd_event_dlkm, wcd_core_dlkm, wcd938x_dlkm, wsa881x_dlkm, swr_dlkm, q6_dlkm, bolero_cdc_dlkm, wsa_macro_dlkm` | PASS |
| `asoc/platform_dlkm.ko` | `f4ea03dd23af3d52b216d7b0b8a00df7ff61d0bdedfaa2798fa0937816335ec1` | `q6_dlkm` | PASS |
| `dsp/adsp_loader_dlkm.ko` | `0ad0f8f1fbdd91bd56dde553e98a9216bd3b894c9097b11f36a3f81c8c219ce1` | `q6_dlkm` | PASS |
| `dsp/codecs/native_dlkm.ko` | `75a3c70a06fb9da8466b7dbd3c1635e639ac64503e4e91517dccde365bd35a7f` | `q6_dlkm, platform_dlkm` | PASS |
| `dsp/q6_dlkm.ko` | `40cc1c8086ef449cab4c5a0394219b21fa2d3dce0c57b8681ac2fe2aabd9674d` | `mhi, q6_notifier_dlkm, qcom_apr, snd_event_dlkm, q6core` | PASS |
| `dsp/q6_notifier_dlkm.ko` | `205cf8a37b1341bc955236eec78968f4e33f5d7ac4e58336e80d6b31498e143b` | `q6_pdr_dlkm` | PASS |
| `dsp/q6_pdr_dlkm.ko` | `8404b26b78197e065b3663d7dd1f6277546af2548754f702465bc090cadd494a` | `pdr_interface` | PASS |
| `dsp/usf_dlkm.ko` | `b82dce35ad514e1af847f9631877775193a1f584e7fad598955508ff1c9e9c93` | `q6_dlkm` | PASS |
| `oppo/codecs/ak4376/ak4376_dlkm.ko` | `21e9629c1daeffd5c6bfc46ceb590904e2ee189c90bfe5c6728b7e566d7ba314` | `-` | PASS |
| `oppo/codecs/max989xx/max98937_dlkm.ko` | `6d6e5c431ba64d893139398d5de97ca61927005e74c4a7e5bafd3193d5acfe3f` | `q6_dlkm` | FAIL: filp_open, kernel_read, kernel_write |
| `oppo/codecs/tfa98xx-v6/tfa98xx-v6_dlkm.ko` | `638ee0fd9562739939abe102f20f09540fe910e475c714c373d5189c6cf448ec` | `q6_dlkm, boot_mode` | PASS |
| `oppo/driver/audio_extend_dlkm.ko` | `1c9348f663f4f05ed33cb6fba45eedd093955e1c8d7d8edc97aaceb29b80a169` | `-` | PASS |
| `soc/pinctrl_lpi_dlkm.ko` | `a7749e35a382fc4eeeae5474f7fe143335ab8224acf23e5ead9c29f841dc5692` | `snd_event_dlkm, q6_dlkm, q6_notifier_dlkm` | PASS |
| `soc/pinctrl_wcd_dlkm.ko` | `770ecb2ec22db2b855fe56afe9f855a5b7fdfef003d2352b32aa09ed2bc8918e` | `-` | PASS |
| `soc/snd_event_dlkm.ko` | `dcaed683f7e912ddfcd4bdfe713e78f253de337a658bee8f36adb0bab0a033aa` | `-` | PASS |
| `soc/swr_ctrl_dlkm.ko` | `607e1ee9d342edf666f8dcdc76bc5e65487f9fe5f631906f60d226ac420f7974` | `q6_dlkm, swr_dlkm` | PASS |
| `soc/swr_dlkm.ko` | `775f4d8329e013f34bc14f3a98029c7e4ed50030869f863c5f0087131dbf59fb` | `-` | PASS |

Machine-readable details are in `manifest.json`; a flat audit table is in `vermagic-audit.txt`.

## Manifest delta versus v6

v6 produced 24 modules and explicitly dropped `machine_dlkm`, `mbhc_dlkm`, `wcd938x_dlkm`, `wcd9xxx_dlkm`, `max98937_dlkm`, `platform_dlkm`, and `native_dlkm`, while still building legacy `apr_dlkm`.

This merge:

* adds/builds `machine_dlkm`, `mbhc_dlkm`, `wcd938x_dlkm`, `wcd9xxx_dlkm`, `max98937_dlkm`, `platform_dlkm`, and `native_dlkm` artifacts;
* removes legacy `apr_dlkm` from the cohort;
* changes `q6_dlkm` ownership to `qcom_apr` + `q6core`;
* increases the artifact count from 24 to the full requested 30-module 27+3 cohort;
* leaves exactly one module non-loadable under strict E5 symbol resolution: `max98937_dlkm`.

## Remaining runtime/API caveats

These are not hidden by the link result and must carry into the next integration stage:

* q6 APR RT thread voting is a validated no-op because native 5.15 `qcom_apr` exposes no equivalent transport operation;
* the Type-C/IIO repair is compile-integrated but needs runtime validation against the final DT/IIO channel naming and the sibling codec work;
* v8 PCM/DAI core ALSA gaps documented by the slice remain runtime/API concerns even though compile/link now succeeds: missing 5.15 `.delay_blk`, vendor `'U'` PCM ioctl filtering, absent compress next-track core operation, and compressed codec-ID collision;
* `max98937` calibration persistence is the strict blocker described above.

## Output inventory

* `ko/` — 30 `.ko` audit artifacts in source-tree layout;
* `manifest.json` — machine-readable hashes, vermagic, dependencies, strict-link classification, APR CRC proof;
* `vermagic-audit.txt` — flat per-module audit table;
* `build-final.log` — complete final clean strict build plus warning-mode artifact link;
* `patch-apply.log` — exact patch order and dedup records;
* `e5-provider.symvers` — supplemental external provider CRC metadata;
* `integration-check.txt` — module-selection and duplicate-export spot check;
* this file — merge and audit report.

## Boundaries

No boot image was packed. No git commit or push was made. No phone or device was touched. No secrets were accessed. No further delegation was started.

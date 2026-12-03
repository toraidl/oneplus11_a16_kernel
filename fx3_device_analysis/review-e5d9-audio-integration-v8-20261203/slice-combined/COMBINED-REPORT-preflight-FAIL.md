# E5D9 combined audio and display package

**FAIL at offline preflight.** The pinned display DTB fails the v5 LPASS/APR binding gate. The 29-module cohort also needs providers absent from both the display ramdisk and the v5 transport ramdisk. Packaging stopped before writing `boot.img`. The checksum manifest covers the report and gate log.

## Kernel and display provenance

| Payload | Bytes | SHA-256 |
| --- | ---: | --- |
| E5D9 display boot image | 80,572,416 | `1a22b9068dd7371d50b73aa4295ec99e4d9c92a1f8a62924980db72ef8de4d8e` |
| Extracted Image, byte-identical to E5D6 | 41,875,968 | `94c4cc162a5891b9a116fdfd3e1af230874e5a6faccf829ff9a9ba0c6143ef53` |
| Extracted DTB, byte-identical to E5D6 | 575,725 | `75cf7557c5bb300086b89aeb8c6ba3bd5acc67308302eaad2a93cd9fd812979c` |
| Extracted `msm_kgsl.ko` | 39,902,016 | `d6a9bd8f1d2e596a3a5d16329d7ab47cf63512fd47ca163d983b35b3cb19a1b0` |
| Extracted `msm_drm.ko` | 40,025,632 | `116b63682192c019939c38f3cf9ce619b96a88854cce6e9bdad4a1c2ba27f685` |

The pinned KGSL module is the E5D9 revision with production APRIV enabled (`0x21ca` to `0x29ca`), protected-mode bracketing around the `0x50e` write, and `perfcounter=0` in the M2 run. The DTB carries display UBWC `0x40000000`. M2 established Adreno 650 and SurfaceFlinger composition from logs. Optical output and kickoff/PP-done counters remained unverified in M2. [Baseline readback](/home/bruce/kernel_build/fx3_device_analysis/review-e5d9-display-apriv-bracket-20261203/payload-readback.txt), [M2 findings](/home/bruce/kernel_build/fx3_device_analysis/review-e5d9-display-apriv-bracket-20261203/RUN-2-FINDING.md)

**Display diagnostic already present in the pinned ramdisk.** The extracted `msm_drm.ko` contains `fx3_disp_state`, its getter, and the kickoff and PP-done fields. Its hash matches the E5BH display module with the parameter registered as `0444`. The slice's rebuilt standalone Image (`c21ebacba5f1f5d65acafe5dbc6db1cf2642ba15dfd0ce1c3fa5b62a58faca25`) carries no additional instance of this module parameter. The original E5D9 Image and `msm_drm.ko` are the selected inputs. [Display diagnostic port report](/home/bruce/kernel_build/fx3_device_analysis/review-e5d9-audio-integration-v8-20261203/slice-display-diag/DIAG-PORT-REPORT.md), [Strings proof](/home/bruce/kernel_build/fx3_device_analysis/review-e5d9-audio-integration-v8-20261203/slice-display-diag/strings-proof.txt)

## Failing gates

| Gate | Evidence |
| --- | --- |
| v5 raw and effective audio DT binding | `validate_dt()` exits 1 with `LPASS node != donor decode`. The raw E5D9 display DTB and its stock-DTBO-entry-0 merge describe LPASS as `qcom,pil-tz-generic` with legacy IRQ and stop names. The APR child lacks `qcom,apr-v2`, domain 4, and service nodes 3, 4, 7, 8. The stock overlay provides the Kona sound model and leaves these native transport bindings missing. |
| Provider inventory | E5D9 has zero of the v5 packer's 22 transport additions. For diagnosis, an unpacked CPIO with all 71 E5D9, 22 v5 hold and 29 v8 modules still lacks `mhi` for `q6_dlkm.ko`, `boot_mode` for `tfa98xx-v6_dlkm.ko`, and `touchpanel_common_driver` for `mbhc_dlkm.ko`. The merge's auxiliary symvers provides declarations for these imports. |
| Combined ABI | The 122-module diagnostic CPIO returns six unresolved imports and their six unresolved CRC records, so `offline-gate.py` exits 1. The available E5AW `vmlinux` hash is `60187109d114cdea715f19afaaf165fb59f15226184315c57efebdf99d0b17be`, while the merge pins `e301aa127094b0c4226fb79b5f3b4f2b0b53b0bcda638233e6c4f88a5c48bb92`. The adjacent working Image also differs from the packed E5D9 Image. The CPIO audit is diagnostic. The v7 audit against the original pinned ELF independently records the missing MHI and boot-mode providers. |
| New module release | The 29 v8 ELFs pass the exact target release. All 22 prospective v5 hold transport additions carry `g8b939bbf6d30`, including `qcom_apr.ko` and `q6core.ko`. The pinned E5D9 ramdisk itself already has 56 modules with that release, including its display and KGSL modules. An exact-release requirement for additional transport modules needs target-release builds of those providers. |
| Candidate verifier, size and ring proof | Blocked before packaging. Candidate `verify.sh` and packed readback were unrun. The preliminary CPIO measured 52,272,185 bytes, which projects to 90.34 MiB with the E5D9 Image, DTB and page padding before any missing providers are added. |

The unchanged v5 `stage_dtb()` applied to a scratch copy of the E5D9 DTB passes the raw and stock-overlay checks and preserves UBWC `0x40000000`. That control demonstrates a precise DT repair if an audio DTB delta is authorized. The preserved E5D9 DTB still fails. [v5 packer](/home/bruce/kernel_build/fx3_device_analysis/review-e5d9-audio-integration-v5-20261203/pack.py), [v7 provider audit](/home/bruce/kernel_build/fx3_device_analysis/review-e5d9-audio-integration-v7-20261203/REPORT.md), [Gate log](/home/bruce/kernel_build/fx3_device_analysis/review-e5d9-audio-integration-v8-20261203/slice-combined/offline-gates.log)

**Ring buffer evidence.** The pinned boot header's extra command line already contains a single `log_buf_len=16M`. A scratch header round-trip replaced it with one `log_buf_len=1M` and preserved all remaining argument tokens and their order. The baseline's nominal setting and M2's observed 128 KiB ring differ. A future run should record the effective `/proc/cmdline` and preserve the initial kernel log to test whether the 1 MiB setting reaches the running kernel and retains STAGE8.

## 29-module staged inventory

All rows passed the per-file size and SHA-256 comparison against the merge manifest, strict-MODPOST classification, and actual `modinfo` checks. All 29 report `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`. The stage contains no `g8b939bb` probe ELFs. `q6_dlkm.ko` declares native `qcom_apr` and `q6core`, and the cohort declares no `apr_dlkm` dependency.

`max98937_dlkm.ko` was excluded because strict MODPOST fails on `filp_open`, `kernel_read` and `kernel_write`. PEDM00 uses the NXP TFA amplifier path. No core exports were added. [Merge manifest](/home/bruce/kernel_build/fx3_device_analysis/review-e5d9-audio-integration-v8-20261203/slice-merge/manifest.json), [Strict build log](/home/bruce/kernel_build/fx3_device_analysis/review-e5d9-audio-integration-v8-20261203/slice-merge/build-final.log)

| Merge-relative path | Staged SHA-256 |
| --- | --- |
| `asoc/codecs/bolero/bolero_cdc_dlkm.ko` | `0b715e4c5a8d531391fdc6ad893f866ef0c8af726d53e5f7368c04f72705c723` |
| `asoc/codecs/bolero/rx_macro_dlkm.ko` | `c42bca464b3efaa0d7f9e706ea71fa4009f60c6dfcc4fb0f9d9ff5996d86d248` |
| `asoc/codecs/bolero/tx_macro_dlkm.ko` | `519703acd06c0152d079f26406ee133f440410c721675d7f14ab24a47fcd6252` |
| `asoc/codecs/bolero/va_macro_dlkm.ko` | `9f9c8cc3319000cafa63b7ec2af38642947c6c3c27e506bb64213daaaac3bd0f` |
| `asoc/codecs/bolero/wsa_macro_dlkm.ko` | `eedef5eb9bc2e608163d3ec6d7a8f57cb8f0aea528d5e84f1a5f75200ca272b3` |
| `asoc/codecs/hdmi_dlkm.ko` | `08a7d719649b33e6bbd7587aeb24c8c3d7ffcf55e826bd021826ae5860cb26e1` |
| `asoc/codecs/mbhc_dlkm.ko` | `24567978198754f4090dbb81a688f1e167ec9debc399403d4fbb84767b4dbddc` |
| `asoc/codecs/stub_dlkm.ko` | `2b17e1b514ef1b6c92228f9d233bcb50d63c6f702480be97aec5c6d0b31c338c` |
| `asoc/codecs/wcd938x/wcd938x_dlkm.ko` | `43095f49fdff9ab298f4556033eb27b1479929c0757bf13a94a77e08e214a935` |
| `asoc/codecs/wcd938x/wcd938x_slave_dlkm.ko` | `8f86836f51778f228b879b97dd1f9ec5d82e799e498332031b92c243b74a8506` |
| `asoc/codecs/wcd9xxx_dlkm.ko` | `ecc67d4668e55c0f4a1fad243e46f3410ae79fb337588c422d806fa66235d4e9` |
| `asoc/codecs/wcd_core_dlkm.ko` | `6f28c7481f042a8504814d1d6566d2f0950075e9165f38cfdbd496f700c6ecd4` |
| `asoc/codecs/wsa881x_dlkm.ko` | `1dd36313008391e4afd1929e6d046f191dff971d76faa9294036c0591ac8c0ce` |
| `asoc/machine_dlkm.ko` | `fd99adcbab5a77b61b4bbb0b344fa574340b8e24abcda3cfec5c4030407b47f4` |
| `asoc/platform_dlkm.ko` | `f4ea03dd23af3d52b216d7b0b8a00df7ff61d0bdedfaa2798fa0937816335ec1` |
| `dsp/adsp_loader_dlkm.ko` | `0ad0f8f1fbdd91bd56dde553e98a9216bd3b894c9097b11f36a3f81c8c219ce1` |
| `dsp/codecs/native_dlkm.ko` | `75a3c70a06fb9da8466b7dbd3c1635e639ac64503e4e91517dccde365bd35a7f` |
| `dsp/q6_dlkm.ko` | `40cc1c8086ef449cab4c5a0394219b21fa2d3dce0c57b8681ac2fe2aabd9674d` |
| `dsp/q6_notifier_dlkm.ko` | `205cf8a37b1341bc955236eec78968f4e33f5d7ac4e58336e80d6b31498e143b` |
| `dsp/q6_pdr_dlkm.ko` | `8404b26b78197e065b3663d7dd1f6277546af2548754f702465bc090cadd494a` |
| `dsp/usf_dlkm.ko` | `b82dce35ad514e1af847f9631877775193a1f584e7fad598955508ff1c9e9c93` |
| `oppo/codecs/ak4376/ak4376_dlkm.ko` | `21e9629c1daeffd5c6bfc46ceb590904e2ee189c90bfe5c6728b7e566d7ba314` |
| `oppo/codecs/tfa98xx-v6/tfa98xx-v6_dlkm.ko` | `638ee0fd9562739939abe102f20f09540fe910e475c714c373d5189c6cf448ec` |
| `oppo/driver/audio_extend_dlkm.ko` | `1c9348f663f4f05ed33cb6fba45eedd093955e1c8d7d8edc97aaceb29b80a169` |
| `soc/pinctrl_lpi_dlkm.ko` | `a7749e35a382fc4eeeae5474f7fe143335ab8224acf23e5ead9c29f841dc5692` |
| `soc/pinctrl_wcd_dlkm.ko` | `770ecb2ec22db2b855fe56afe9f855a5b7fdfef003d2352b32aa09ed2bc8918e` |
| `soc/snd_event_dlkm.ko` | `dcaed683f7e912ddfcd4bdfe713e78f253de337a658bee8f36adb0bab0a033aa` |
| `soc/swr_ctrl_dlkm.ko` | `607e1ee9d342edf666f8dcdc76bc5e65487f9fe5f631906f60d226ac420f7974` |
| `soc/swr_dlkm.ko` | `775f4d8329e013f34bc14f3a98029c7e4ed50030869f863c5f0087131dbf59fb` |

## First-boot checklist for a later verified candidate

1. Record the approved candidate SHA, PEDM00 and slot identity, and boot ID. Preserve the earliest kernel log and `/proc/cmdline`. Confirm one effective `log_buf_len=1M` and capture E5D9 STAGE8/APRIV telemetry.
2. Confirm native APR owns `apr_audio_svc`, ADSP comes up, and `/proc/asound/cards` shows `kona-mtp-snd-card`. Capture `/proc/asound/pcm` and the registration logs, including any deferred probe or module load error.
3. Confirm the SoundTrigger HAL publishes and a real `getProperties` call succeeds. Capture an interval exceeding the prior 69-second SWT stall and confirm the same `system_server` survives without a SoundTrigger watchdog kill.
4. Confirm `getprop sys.boot_completed` returns `1` on that boot. Capture SurfaceFlinger and read `/sys/module/msm_drm/parameters/fx3_disp_state` across a display update to see whether kickoff and PP-done counters advance.

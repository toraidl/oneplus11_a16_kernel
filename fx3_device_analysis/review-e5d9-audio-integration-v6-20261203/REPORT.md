# E5D9 Kona audio cohort probe

**PORT-BIGGER-THAN-SHIMS.** The Find X3 ColorOS 14 source fails on the pinned E5 5.15 kernel with and without the vendor APR driver. The APR-free build attempted all 30 expected vendor module targets. Twenty-five failed in compilation and five reached intermediate ThinLTO objects. Kbuild exited 2 before MODPOST in both probes. The package contains a blocked single-owner manifest, the offline audits and the updated DLKM runbook. Combined-image packaging is gated on a completed source port.

## Pinned build and failure inventory

The probe used the Find X3 tree `android_kernel_modules_and_devicetree_oppo_sm8250-oppo-sm8250_u_14.0.0_oppo_find_x3/vendor/qcom/opensource/audio-kernel` and the four companion vendor targets in the same checkout at `vendor/oplus/kernel_4.19/audio`. The base was `oneplus11_a16/kernel_platform/msm-kernel` at `8b939bbf6d3011c609584555ff690bd1f53af696`, with the existing workspace changes and the v5 probe output copied to scratch. The compiler was Android Clang `r450784e` 14.0.7, arm64 ThinLTO. The `.config` SHA-256 was `1be9c51b559fc69d0110954ddebfc6e0996b2ea74f973a3754538c4d16212ec1` and `Module.symvers` SHA-256 was `b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f`. The script checks both pins. The external Kbuild wrapper selects the existing Kona configuration. `-k` and `-ferror-limit=0` collect independent compiler failures. A missing include still stops parsing its translation unit.

| Probe | C targets attempted | C targets failed | Compiler errors | Final `.ko` files |
| --- | ---: | ---: | ---: | ---: |
| OPPO Qualcomm tree with vendor APR | 115 | 51 | 847 | 0 |
| APR-free target set with `audio_extend`, Max98937, TFA98xx-v6 and AK4376 | 120 | 54 | 905 | 0 |

The [failure index](logs/failing-translation-units.tsv) lists every failing translation unit with its diagnostic count and first line in the corresponding [baseline log](logs/baseline.log) or [single-owner log](logs/single-owner.log). The [module ledger](logs/module-probe.tsv) maps every remaining stock filename to its actual Kbuild target, failed source files and last completed stage. The five intermediate objects were `adsp_loader_dlkm`, `usf_dlkm`, `snd_event_dlkm`, `stub_dlkm` and `wcd_core_dlkm`. The logs cover the observable compile failures. Any errors behind fatal includes and at MODPOST remain undiscovered by these two probes.

### Missing includes

The Find X3 companion 4.19 source contains the headers below under `include/` unless a different path is given. Those headers were inspected for provenance. The probe used only the pinned 5.15 kernel headers and the OPPO external audio headers.

| First include site | Failed include | Pinned 5.15 surface or required change |
| --- | --- | --- |
| `soc/pinctrl-wcd.c:18`, `soc/pinctrl-lpi.c:24` | `core.h` | The OPPO entries for `core.h` and the following `pinctrl-utils.h` are relative symlinks into `kernel/msm-4.19/drivers/pinctrl`. Both resolve to missing targets in the external layout. 5.15 provides private headers in `drivers/pinctrl/`. Verify layout and exports before adapting the include path. |
| `soc/regmap-swr.c:13` | `soc/internal.h` | OPPO ships a relative symlink into `kernel/msm-4.19/drivers/base/regmap/internal.h`. 5.15 has its own `drivers/base/regmap/internal.h`. |
| `dsp/audio_pdr.c:8` | `soc/qcom/service-locator.h` | No direct counterpart. Port `get_service_location` and the service-notifier lifecycle to the 5.15 PDR/QMI interface in `include/linux/soc/qcom/pdr.h`. |
| `dsp/audio_notifier.c:9` | `soc/qcom/service-notifier.h` | No direct counterpart. Retain notifier registration, replay and PD/SSR ordering when porting. |
| `dsp/msm_audio_ion.c:19` | `linux/ion_kernel.h` | ION allocation needs a 5.15 DMA-heap backend. Preserve DMA-BUF attachment, IOMMU mapping, cache and release semantics. |
| `soc/swr-mstr-ctrl.h:11` | `soc/qcom/pm.h` | No direct counterpart. Audit the required SoundWire power-management behavior. |
| `asoc/codecs/wcd9xxx-soc-init.c:7` | `sound/wcd-dsp-mgr.h` | Absent from 5.15. The companion 4.19 kernel supplies the interface used by `asoc/codecs/wcd-dsp-mgr.c` and `wcd9xxx-soc-init.c`. The first compile of the manager itself stops at the earlier ramdump include. |
| `asoc/codecs/wcd-dsp-mgr.c:13` | `soc/qcom/ramdump.h` | 5.15 provides `include/soc/qcom/qcom_ramdump.h` and a different interface. |
| `asoc/codecs/msm_hdmi_codec_rx.c:12` | `linux/msm_ext_display.h` | 5.15 provides `include/linux/soc/qcom/msm_ext_display.h`. Check interface and provider availability. |
| `asoc/codecs/bolero/bolero-clk-rsc.h:10` | `dt-bindings/sound/qcom,bolero-clk-rsc.h` | Absent from 5.15. The missing constants stop Bolero CDC, the clock resource driver and all four macro drivers. |
| `asoc/kona.c:39`, `asoc/codecs/wcd938x/wcd938x.c:23` | `dt-bindings/sound/audio-codec-port-types.h` | Absent from 5.15. Preserve stock DT port identifiers in the port. |
| `asoc/codecs/audio-ext-clk-up.c:15` | `dt-bindings/clock/qcom,audio-ext-clk.h` | Absent from 5.15. Preserve stock DT clock identifiers and verify the consumer. |
| `ipc/apr.c:26` | `soc/qcom/scm.h` | Baseline only. 5.15 provides `include/linux/qcom_scm.h`. The APR-free probe excludes this translation unit. |

### Interface failures with headers resolved

- `dsp/audio_calibration.c` and `asoc/codecs/wcdcal-hwdep.c` lack an explicit `linux/compat.h` for `compat_ptr`. The WCD device also needs the private `SNDRV_HWDEP_IFACE_AUDIO_CODEC` ABI. `asoc/msm-pcm-routing-devdep.c` fails on `SNDRV_HWDEP_IFACE_AUDIO_BE`.
- `asoc/msm-compress-q6-v2.c` and `asoc/msm-transcode-loopback-q6-v2.c` require the stock Qualcomm variants of `include/uapi/sound/compress_params.h` and `compress_offload.h`. The 5.15 headers lack AC3, EAC3, DTS, DSD and TRUEHD plus render and clock modes, `snd_codec_metadata`, flags and codec option fields. Numeric IDs also collide across versions. For example, stock DTS passthrough uses `0x0f` and 5.15 uses `0x0f` for ALAC. Preserving Android userspace behavior requires explicit ioctl and codec translation or a port of the stock ABI with size and layout checks.
- `asoc/msm-dai-fe.c`, `msm-dai-q6-v2.c`, `msm-dai-q6-hdmi-v2.c`, `msm-dai-stub-v2.c`, the routing and PCM clients, `msm-lsm-client.c`, and `oppo/driver/audio_extend_drv.c` hit ASoC and ALSA differences in `include/sound/soc.h`, `soc-dai.h`, `soc-component.h`, `compress_driver.h` and `pcm.h`. Examples include the removed stream `aif_name`, single DAI fields, component `.ops` and `.pcm_new`, `compat_ioctl`, PCM volume and userspace controls, and the old `access_ok` signature. These affect PCM probe, routing and userspace calls.
- `asoc/codecs/wcd-mbhc-v2.c`, `wcd-mbhc-adc.c`, `wcd938x/wcd938x-mbhc.c`, `wsa881x.c` and the OEM AK4376 hit removed `snd_soc_component_read32`, jack flags, ALSA info helpers or `digital_mute`. See `include/sound/soc-component.h`, `jack.h`, `info.h` and `soc-dai.h`.
- `soc/soundwire.c`, `include/soc/soundwire.h` and WCD938x slave use `struct swr_device_id` and `SOUNDWIRE_NAME_SIZE` from the 4.19 `include/linux/mod_devicetable.h`. The 5.15 header omits this downstream bus ABI. Updating the header alone would also leave device-ID sizing and module alias generation to audit.
- `dsp/avtimer.c`, `dsp/q6asm.c`, `dsp/rtac.c` and `dsp/voice_mhi.c` hit timekeeping, `kzfree` and MHI callback/voting changes. `dsp/codecs/audio_wmapro.c` also fails on an always-true range comparison.
- `oppo/codecs/max989xx/max98937.c` uses removed address-limit calls `get_fs`/`set_fs` and `KERNEL_DS`. Both Max98937 and `oppo/codecs/tfa98xx-v6/tfa98xx_v6.c` pass `struct file_operations` where 5.15 `include/linux/proc_fs.h` requires `struct proc_ops`. TFA also hits a VLA, `pr_warning` and the removed `FW_ACTION_HOTPLUG` firmware flag.

## Single APR owner

E5D4 run 1 loaded `qcom_apr.ko` at 2.750275 s. The stock 28-module modprobe batch exited 1 at 5.081448 s. The trace shows individual module-size rejections for other stock modules around that call. The APR service 3 device then probed at 6.882603 s. At 17.131300 s the in-tree APR driver dispatched the CORE response `0x1290d`, and `q6core` reported `rc=0 state=1` on the same attempt. This is evidence of successful CORE transport through `qcom_apr`; the batch's exit status does not identify a specific `apr_dlkm` rejection. [E5D4 run 1 trace](../review-e5d4-audio-glinkhold-20261203/run1/dmesg-mid.txt#L9406)

The [manifest](cohort-manifest.json) retains the early `qcom_apr.ko` and `q6core.ko`, and drops stock `audio_apr.ko` (ELF name `apr_dlkm`). The stock count was 28 init targets and three additional closure members. With APR removed the vendor inventory is **27+3**, or 30 vendor modules plus the already-carried APR owner. GPR is absent. The target inventory preserves stock init order for comparison. The audited vendor load order is unset.

The [ELF and DT audit](logs/elf-dt-and-load-order.log) reopened the SHA-pinned v5 hold image and its actual ramdisk. `pdr_interface`, `qcom_apr` and `q6core` occupy load positions 90, 92 and 93. The offline gate passed all 93 existing modules and 6,196 CRC entries, including provider coverage and load order. The packed `qcom_apr` provides `apr_send_pkt` at `0x9a4d5908`, which matches the packed `q6core` import. The stock `apr_dlkm` export has CRC `0xd93f171c` and signature `int apr_send_pkt(void *, uint32_t *)`. The in-tree function takes `struct apr_device *` and `struct apr_pkt *`.

The raw packed DT and the DT with stock overlay #0 merged both expose `qcom,apr-v2` on `apr_audio_svc`, domain 4. `qcom_apr` creates the service devices for CORE, AFE, ASM and ADM using their child nodes. The packed alias for CORE matches `q6core`. The AFE, ASM and ADM devices have no matching client ELFs in v5's 93-module list. The stock `qcom,msm-audio-apr` subtree is separate and includes the Kona machine node. The vendor `ipc/apr.c:295–313` schedules `of_platform_populate()` on that subtree. The source port must preserve the required platform-device population through a separate owner that does not bind the APR RPMSG channel.

Stock ELF imports identify four direct consumers of `apr_dlkm`. `audio_adsp_loader` uses APR state accessors, `audio_platform` uses real-time RX and subsystem state, and `audio_q6` and `audio_usf` use the legacy register/send/reset API. The packed v5 exports and vmlinux lack the old API. The OPPO probe's partial `adsp_loader_dlkm.lto.o` and `usf_dlkm.lto.o` independently reproduce the imports. Adapting these callers requires registration, callback dispatch, routing, state and reset semantics over the existing APR transport. A symbol alias would pass the wrong types and leave the other functions unresolved. [Partial ELF imports](logs/partial-elf-apr-imports.log)

## Effort to get back to a combined build

Estimated **9–17 engineer-days for a first offline cohort and gate**, assuming the stock UAPI and DT can be preserved on the E5 base. Rough allocation is 2–4 days for the APR consumer API and platform-device population, 2–4 for PDR/SSR and the audio DMA-BUF backend, 4–7 for ASoC/UAPI, SoundWire and codecs, and 1–2 for MODPOST, combined image closure and readback. Unseen downstream errors can increase that estimate. The [runbook](RUNBOOK.md) records the requirements for a combined build and the reproducible probe commands.

# P1b audio-kernel 5.15 port report

## Scope and result

The read-only Find X3 origin at `/home/bruce/oplus_kernel_sm8250/android_kernel_modules_and_devicetree_oppo_sm8250-oppo-sm8250_u_14.0.0_oppo_find_x3/vendor/qcom/opensource/audio-kernel` was copied to `/tmp/opencode/port-P1b/audio-kernel`. Only the eight assigned C translation units were ported there. The P1b diffs and shared headers are in this directory and `../shared/`.

All eight targeted object builds completed with exit code 0 and no compiler diagnostics under Clang r450784e 14.0.7, `-Werror`, and the pinned v5 `vendor-out`. The `.config` and `Module.symvers` hashes matched the P1 probe. This is object-level compile evidence only. Kona still has a target-kernel API linkage gap and ASoC behavior that the 5.15 headers/core cannot represent; do not treat the Kona object build as a complete module integration or behavior-equivalence result.

No origin source, target-kernel source, or other group's P1/P3/P5 files were modified. No phone, ADB, commit, or push was used.

## Per-file work and verification

Each final log is under `logs/`; previous pass logs are retained there as well. The targeted command was:

```sh
make -C /home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel \
  O=/tmp/opencode/port-P1b/vendor-out \
  M=/tmp/opencode/port-P1b/audio-kernel ARCH=arm64 LLVM=1 LLVM_IAS=1 \
  CROSS_COMPILE=aarch64-linux-gnu- MODNAME=audio \
  AUDIO_ROOT=/tmp/opencode/port-P1b/audio-kernel TARGET_BUILD_VARIANT=user \
  'KCFLAGS=-ferror-limit=0 -DOPLUS_ARCH_EXTENDS' -B -k -j1 \
  --output-sync=target <target-object>
```

| File | Port | Target object result |
| --- | --- | --- |
| `asoc/codecs/bolero/bolero-cdc.c` | Replaced removed `snd_soc_component_read32()` with the target component read API and `snd_info_create_subdir()` with `snd_info_create_module_entry()`. | `bolero-cdc.o`: exit 0, zero diagnostics; `logs/bolero-cdc.final.log` |
| `asoc/codecs/bolero/bolero-clk-rsc.c` | No C-source edit was needed after supplying the shared Bolero clock binding. | `bolero-clk-rsc.o`: exit 0, zero diagnostics; `logs/bolero-clk-rsc.final.log` |
| `asoc/codecs/bolero/rx-macro.c` | Ported component reads; wrapped the old two-argument digital-mute callback in the 5.15 `mute_stream` callback signature. | `rx-macro.o`: exit 0, zero diagnostics; `logs/rx-macro.final.log` |
| `asoc/codecs/bolero/tx-macro.c` | Ported component reads and replaced removed `SND_SOC_DAPM_MICBIAS_E` with the target supply widget carrying the same event callback/flags. | `tx-macro.o`: exit 0, zero diagnostics; `logs/tx-macro.final.log` |
| `asoc/codecs/bolero/va-macro.c` | Ported component reads and the MICBIAS event widget using the supply widget API. | `va-macro.o`: exit 0, zero diagnostics; `logs/va-macro.final.log` |
| `asoc/codecs/bolero/wsa-macro.c` | Ported component reads; wrapped digital mute as `mute_stream`. | `wsa-macro.o`: exit 0, zero diagnostics; `logs/wsa-macro.final.log` |
| `asoc/codecs/wcd-dsp-mgr.c` | Switched from the absent 4.19 ramdump header to target `soc/qcom/qcom_ramdump.h`, included the DMA API declaration, and adapted the segment submission to `qcom_dump()`. | `wcd-dsp-mgr.o`: exit 0, zero diagnostics; `logs/wcd-dsp-mgr.final.log` |
| `asoc/kona.c` | Ported runtime DAI access to `asoc_rtd_to_cpu/codec()`, converted static DAI links to component arrays and aux/codec-conf members to `.dlc`, and adapted component lookup, info entries and QoS calls. See residual behavior/API gaps below. | `kona.o`: exit 0, zero diagnostics; `logs/kona.final.log` |

`bolero-clk-rsc.c` is intentionally absent from the source-diff list because only the newly supplied binding was needed for it to compile.

## Shared headers and value rationale

- `../shared/qcom,bolero-clk-rsc.h` assigns `TX_CORE_CLK` through `VA_CORE_CLK` values 0–3 and the NPL clocks values 4–7, with `MAX_CLK` 8. The Bolero clock manager's `clk_src_name[MAX_CLK]` initializer in origin `asoc/codecs/bolero/bolero-clk-rsc.c` fixes the core-then-NPL indexing and uses `TX_NPL_CLK - TX_CORE_CLK` as the NPL offset. The Kona overlay `vendor/qcom/proprietary/devicetree-4.19/21027/kona-audio-overlay.dtsi` confirms the eight corresponding `clock-names` and clock references, and uses `TX_CORE_CLK` as the default ID. The binding therefore matches the driver's array/index contract and its DTS use; the 5.15 clock framework continues to resolve provider clocks by name.
- `../shared/sound/wcd-dsp-mgr.h` is the full public manager contract copied from `/home/bruce/android_kernel_oneplus_sm8250/include/sound/wcd-dsp-mgr.h`, not a lifecycle-only stub. Its enums, callback structures and prototypes are consumed by the manager and its codec clients.
- `../shared/dt-bindings/sound/audio-codec-port-types.h` supplies the existing origin binding used by Kona. It is included after the Bolero declarations and its `DMIC0`–`DMIC7` macros are undefined immediately to avoid collision with the Bolero enum names.

## Residual risks and integration blockers

1. **Kona online/offline symbol is unresolved.** The target headers and pinned `Module.symvers` do not provide `snd_soc_card_change_online_state()`. The source retains an explicit declaration so the requested object-only compile can run. `llvm-nm -u kona.o` confirms this symbol remains undefined, and it is absent from the pinned symbol table. Final module linking requires a compatible ALSA-core implementation/export or a separately reviewed replacement. No safe source-only equivalent was found in the target tree.
2. **Kona asynchronous DPCM operations have no target field/core path.** The old `async_ops` initializers for prepare and hw-params were removed because the target `snd_soc_dai_link` and its core do not expose that facility. Target callbacks may now run synchronously. This is not proven behavior-equivalent and needs an ASoC-core design decision before accepting Kona.
3. **Kona dynamic-backend and QoS semantics differ.** `dynamic_be` was mapped to the closest available `dynamic` field, but the target uses `dynamic` for FE routing as well as DAPM decisions. The old affine CPU-latency request targeted CPUs 1 and 2; the target API supports only a global `cpu_latency_qos` request, so the port retains the latency value but loses affinity targeting. Both mappings need review against the intended runtime behavior.
4. **Ramdump collection semantics changed.** Target `qcom_dump()` publishes a devcoredump via `dev_coredumpm()` and waits for the dump callback completion. This differs from the legacy `do_ramdump()` device flow, so userspace collection, timeout/lifetime and SSR work blocking have not been validated.
5. **Only translation-unit builds were requested and run.** No module link, load, or runtime/device behavior was tested. In particular, the unresolved Kona symbol prevents claiming a completed audio module integration.

## Output inventory

Source diffs: `bolero-cdc.c.patch`, `rx-macro.c.patch`, `tx-macro.c.patch`, `va-macro.c.patch`, `wsa-macro.c.patch`, `wcd-dsp-mgr.c.patch`, and `kona.c.patch`. The canonical clock binding, manager header, and required codec-port binding are in `../shared/`. Final and iteration logs are in `logs/`.

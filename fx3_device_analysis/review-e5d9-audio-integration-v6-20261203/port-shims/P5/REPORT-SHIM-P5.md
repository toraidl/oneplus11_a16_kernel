# P5 assigned audio translation units: 5.15 port report

## Scope and result

Work was limited to the assigned translation units in `/tmp/opencode/port-P5/audio-kernel`, copied from the read-only Find X3 audio source plus its OPPO companion audio directory. The pinned build inputs were the v5 `vendor-out`, `.config` SHA-256 `1be9c51b559fc69d0110954ddebfc6e0996b2ea74f973a3754538c4d16212ec1`, `Module.symvers` SHA-256 `b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f`, and Android Clang r450784e 14.0.7.

Seven of ten assigned objects compile with zero compiler errors under the pinned 5.15 `-Werror` build: WCD938x MBHC, WCD938x slave, WSA881x, AK4376, Max98937, TFA98xx-v6, and `audio_extend_drv`. The three remaining objects expose missing integration-wide interfaces: WCD938x's audio port type binding, Qualcomm MBHC jack status bits, and Qualcomm Type-C audio mode/property definitions. No shared header was created. The SoundWire fallback block follows P2's SH-01 proposal exactly; it is repeated only in P5-owned source files.

The standard targeted command shape was:

```sh
make -C /home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel \
  O=/tmp/opencode/port-P5/vendor-out \
  M=/tmp/opencode/port-P5/audio-kernel ARCH=arm64 LLVM=1 LLVM_IAS=1 \
  CROSS_COMPILE=aarch64-linux-gnu- MODNAME=audio \
  AUDIO_ROOT=/tmp/opencode/port-P5/audio-kernel TARGET_BUILD_VARIANT=user \
  'KCFLAGS=-ferror-limit=0 -DOPLUS_ARCH_EXTENDS' -B -k -j1 --output-sync=target \
  <target-object>
```

Each final per-file log in `logs/` records its exact target command, compiler output, exit status, and diagnostic count. The successful WCD938x slave and WSA881x checks used a no-`-B` targeted make after an immediately preceding forced compile had emitted `CC [M]` with no compiler errors; this avoids a Kbuild nested `-B` no-rule diagnostic after the object was produced.

## Per-file findings

| File | Error class and change | Verification | Open risk |
| --- | --- | --- | --- |
| `asoc/codecs/wcd938x/wcd938x.c` | Added the P2 SH-01 guarded downstream SoundWire ID definition and mapped `snd_soc_component_read32` to 5.15's value-returning `snd_soc_component_read`. Kept the stock audio codec port binding include because this file uses its `CLSH`, `HPH_L/R`, `COMP_L/R`, `LO`, `DMIC0`, `MBHC`, and `ADC1` identifiers. | `asoc/codecs/wcd938x/wcd938x.o`: exit 2, one fatal error; `dt-bindings/sound/audio-codec-port-types.h` is absent. | Exact port-type values must be recovered from the stock binding/DT interface before this unit can build; removing the include would leave identifiers undefined. |
| `asoc/codecs/wcd938x/wcd938x-mbhc.c` | Replaced all removed `snd_soc_component_read32` calls with `snd_soc_component_read`. | Object: exit 0, zero compiler errors. | Compile-only; codec register behavior and MBHC acceptance are not device-tested. |
| `asoc/codecs/wcd938x/wcd938x-slave.c` | Added the P2 SH-01 guarded SoundWire ID definition before the legacy SoundWire header. | Object: exit 0, zero compiler errors. | The structure is the removed downstream ABI; module alias generation and runtime binding still require integration-level audit. |
| `asoc/codecs/wcd-mbhc-adc.c` | Added a translation-unit alias from the removed value-returning accessor used by the shared MBHC inline helper to `snd_soc_component_read`. | Object: exit 2, one compiler error: `SND_JACK_UNSUPPORTED` is absent. | The jack status value must match Qualcomm's ALSA userspace/input ABI; it is not defined in the available source or 5.15 headers. |
| `asoc/codecs/wcd-mbhc-v2.c` | Added the same accessor alias for the shared MBHC inline helper. | Object: exit 2, 64 compiler errors. Sixty are missing jack status identifiers (`SND_JACK_ANC_HEADPHONE`, `SND_JACK_MICROPHONE2`, `SND_JACK_OC_HPHL/HPHR`, `SND_JACK_UNSUPPORTED`); four are missing Type-C audio mode/property identifiers. | Do not assign guessed jack bits. The delayed USB power-supply read also lacks a 5.15 property equivalent in the available `power_supply.h`/`qti_power_supply.h`; provider semantics need confirmation. |
| `asoc/codecs/wsa881x.c` | Added P2's SH-01 SoundWire ABI block; changed `snd_soc_component_read32` to `snd_soc_component_read`; replaced absent `snd_info_create_subdir()` with the 5.15 `snd_info_create_module_entry()`; declared the existing SoundWire regmap backend entry point and lockdep wrapper locally. | Object: exit 0, zero compiler errors. | The regmap backend symbol must be provided by the P2 `regmap-swr.c` port at integration. The SoundWire bus and info entry behavior are compile-verified only. |
| `oppo/codecs/ak4376/ak4376.c` | Replaced removed component read calls. Migrated the removed `.digital_mute` op to 5.15 `.mute_stream` using the same callback and stream argument. | Object: exit 0, zero compiler errors. | Playback mute behavior is compile-only; validate on the integrated codec/card. |
| `oppo/codecs/max989xx/max98937.c` | Removed `get_fs()`/`set_fs(KERNEL_DS)` and switched calibration file transfers to `kernel_read()`/`kernel_write()`. Used `proc_ops` for procfs builds and retained `file_operations` for debugfs builds. | Object: exit 0, zero compiler errors. | Existing code ignores short read/write results; this port preserves that behavior. Calibration file permissions and contents need runtime validation. |
| `oppo/codecs/tfa98xx-v6/tfa98xx_v6.c` | Replaced a C VLA with a fixed 1024-byte buffer, renamed `pr_warning` to `pr_warn`, selected `proc_ops`/`file_operations` by the active interface, and replaced removed `FW_ACTION_HOTPLUG` with 5.15 `FW_ACTION_UEVENT`. | Object: exit 0, zero compiler errors. | Verify userspace firmware fallback and proc/debugfs behavior in the integrated build. |
| `oppo/driver/audio_extend_drv.c` | Replaced `rtd->codec_dai` with `asoc_rtd_to_codec()`, old link codec fields with `codecs[]`, and private `soc_find_component()` with exported `snd_soc_lookup_component()`. | Object: exit 0, zero compiler errors. | DAI-link mutation and component lookup order are compile-only; runtime card construction is not exercised. |

## Proposed shared compatibility content (not created)

### SoundWire downstream ID ABI (P2 SH-01)

P2 has already established this guarded source block for the same 5.15 gap. The same block is present in P5's WCD938x, WCD938x slave, and WSA881x sources. A common header could consolidate it later; no such header was created here.

```c
#include <linux/mod_devicetable.h>
#include <linux/irqdomain.h>

#ifndef SOUNDWIRE_NAME_SIZE
#define SOUNDWIRE_NAME_SIZE 32
#endif
#ifndef __AUDIO_P2_SWR_DEVICE_ID_DEFINED
#define __AUDIO_P2_SWR_DEVICE_ID_DEFINED
struct swr_device_id {
	char name[SOUNDWIRE_NAME_SIZE];
	kernel_ulong_t driver_data;
};
#endif
```

The target 5.15 `linux/mod_devicetable.h` provides `kernel_ulong_t` but not this downstream SoundWire device ID. The fixed name length matches the original bus implementation's `SOUNDWIRE_NAME_SIZE 32`. Module alias behavior remains for the integration audit.

### SoundWire regmap declaration used by WSA881x

The P2 port supplies `__devm_regmap_init_swr()` in its SoundWire regmap backend. If more consumers need this declaration, the following header is a complete proposal; it was not created:

```c
/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef _SOC_REGMAP_SWR_H
#define _SOC_REGMAP_SWR_H

#include <linux/regmap.h>
#include <soc/soundwire.h>

struct regmap *__devm_regmap_init_swr(struct swr_device *swr,
				      const struct regmap_config *config,
				      struct lock_class_key *lock_key,
				      const char *lock_name);

#define devm_regmap_init_swr(swr, config) \
	__regmap_lockdep_wrapper(__devm_regmap_init_swr, #config, swr, config)

#endif /* _SOC_REGMAP_SWR_H */
```

### Jack and Type-C gaps

No complete compatibility definition is proposed for the Qualcomm `SND_JACK_*` bits: none of the supplied source/header trees contains their numeric ABI values. Guessing values could change Android userspace and input-event behavior. Likewise, 5.15 exposes `QTI_POWER_SUPPLY_TYPEC_*` mode values, but the target power-supply API lacks `POWER_SUPPLY_PROP_TYPEC_MODE`; the provider's property and notifier contract must be established before a safe port can be written.

The absent `dt-bindings/sound/audio-codec-port-types.h` also remains unresolved because the exact port constants are not present in the pinned target headers. Preserve that binding's identifiers and values from the stock DT/header source when integrating.

## Output inventory and boundaries

Patches are provided for all ten assigned source files. All ten have one final per-file build log under `logs/`. The origin tree and sibling groups were not edited. No device access, commit, or push was performed.

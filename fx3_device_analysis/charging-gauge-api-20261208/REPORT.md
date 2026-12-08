# Find X3 gauge/provider narrow API and consumer-side Kbuild gate

**Status: strict offline consumer-side gate PASSES; hardware remains closed.**
This delivery removes the gauge slice's dependency on the private 4.19 charger
header, defines a narrow typed boundary, ports the gauge/BQ28Z610-family
consumer source to it, and links one external module against the exact pinned
5.15 output.  It does **not** claim hardware readiness, runtime telemetry,
authentication, fast-charge state, or a real provider implementation.

## Inputs and immutability

- 4.19 reference: `/home/bruce/android_kernel_oneplus_sm8250/drivers/power/oplus`, read-only.
- target source/output: `review-ksu-20261205/build-v3.2.2/e5-src` and `out-ksu`, mounted read-only by bubblewrap during Kbuild.
- Image `6f1c834c…`, `.config` `b845bd3f…`, Module.symvers `88cb481038…`; identical before/after in `evidence/input-identities.txt` and `input-hashes-after.txt`.
- release/vermagic `5.15.197-o-g5f6c469e916c-dirty`; `.config` keeps MODVERSIONS, CFI_CLANG and ThinLTO.
- no device, adb/fastboot, insmod/install, packaging, kernel-source edit, signing-key handling, or push.

## Enumerated dependency surface

The full inventory is in `evidence/dependency-surface.txt`.  In short:

1. **Gauge-owned:** `oplus_gauge` global main/sub/platform/external-auth slots, the complete `oplus_gauge_operations` callback table, BQ/SH chip state, previous samples, per-cell voltages, DOD0/QMax/BCC caches, capacity percentages, command maps, GPIO/pinctrl state and tracking state.
2. **Provider facts:** authentication state plus parallel-control mode for the 2S SOC combiner; engineering/PTCRB and RF/FTM mode; ship mode; design capacity; UI SOC and charging-match temperature; BCC-done state; VOOC/VOOCPHY/PPS/UFCS session presence, start/in-progress/dummy/type, bus-read gate and BCC current/temp-range state; seal/unseal and tracking sinks.
3. **Incidental wide-header pulls:** the private charger object and its USBPD/SVID/Type-C/power-role/OTG/JEITA/voter/work/proc/control surfaces are not gauge inputs.  `struct usbpd_svid_handler` and `enum power_supply_typec_power_role` are therefore no longer included or cloned.  No enum cast crosses to `enum typec_role`.

The 2S rule is preserved in `module/oplus_gauge.c`: no sub-gauge means main SOC; exactly `PARALLEL_MOS_CTRL` plus a typed **unauthenticated** result means main SOC; otherwise the weighted main/sub calculation with nonzero-remainder round-up is unchanged.  Unknown is not collapsed into unauthenticated.

## Narrow typed API

`module/fx3_gauge_api.h` defines complete typed structs for:

- authentication/readiness (`fx3_gauge_auth_readiness`),
- platform state (engineering/PTCRB/RF-FTM/ship mode),
- charger policy facts (parallel mode, design capacity mAh, UI SOC, charging temperature deci-°C, BCC status),
- VOOC/VOOCPHY/PPS/UFCS session snapshots and BCC state,
- a bounded tracking event,
- canonical gauge telemetry in µV/µA/deci-°C with current positive into pack/cell, validity bits and monotonic millisecond freshness.

Producers bind typed callbacks through `fx3_gauge_api_bind()`.  Binding first acquires the Phase 4.1 registry lease for the same provider ID, so the API builds on the registry lifecycle rather than creating a parallel lifetime mechanism.  No private pointer or copied private struct crosses the boundary.  Unbound data is explicitly unavailable; no measurement is synthesized.  The only provider-absent compatibility default retained is the upstream VOOC `force_allow_reading=true` bus gate, documented in `fx3_gauge_api.c`; this is a bus-gate default, not telemetry.

## Hardware closure

The module registers only a lifecycle declaration for `FX3_PROVIDER_ID_GAUGE`; `check_ready` always returns `-EAGAIN` and no hardware provider is published as ready.  The BQ source contains no OF match table, I2C ID table, `MODULE_DEVICE_TABLE`, `module_i2c_driver`, `i2c_add_driver`, `.probe=` assignment, or live registration function.  The probe body remains compile-visible for review but is unreferenced.  Because `3-0055` is already owned by `fx3-bq28z610-bms`, this module must not bind 0x55.

At runtime the module therefore cannot: match or probe 0x55, allocate/install `gauge_ic`, start gauge work, expose a battery supply, produce real telemetry, authenticate a pack, program seal/sleep/balancing state, claim VOOC/PPS/UFCS state, or update firmware.  Passive I2C/OF imports remain because legacy helper code is compile-visible and exported RC/SFR entry points are preserved, but they have no live device object or probe path.  Source audit: `evidence/probe-closure-source-audit.txt`; ELF audit below.

## Build and strict verification

Build command shape is in `scripts/build-module.sh`; the exact compile lines in `evidence/kbuild.log` contain `-flto=thin` and `-fsanitize=cfi`, and the final link uses `fx3_oplus_gauge.lto.o`.  The registry was rebuilt against the same pinned output solely to supply its real exported lifecycle CRCs through `KBUILD_EXTRA_SYMBOLS`; no fallback/fake symbols were added.

Artifact (not committed): `artifacts/module-scratch/fx3_oplus_gauge.ko`, SHA-256 `b7eb77f7403fc6d2bf41943df82bf7bdcba43eb8dd44589c3603549f71bec2c0`.

`scripts/verify-module.sh` passes (see `evidence/module-verify-checks.txt`):

- 48 modversion imports; every one, including `module_layout`, exists with exactly matching CRC in the authoritative kernel or rebuilt registry `Module.symvers` (`evidence/module-crc-comparison.txt`).
- registry imports are exactly acquire/release/register/publish/unregister; `depends` is exactly `fx3_provider_registry`.
- all namespaces empty; strict modpost has no unresolved symbols.
- exports exactly six: typed API `fx3_gauge_api_bind/unbind/get_telemetry` plus preserved legacy `oplus_gauge_init`, `zy0603_check_rc_sfr`, `zy0603_reset_rc_sfr`.
- vermagic exact; ELF64 AArch64 relocatable; GPL; no aliases/firmware/softdeps.
- no `i2c_add_driver`, `i2c_del_driver`, `i2c_driver`, or `of_device_id` symbol in the ELF.
- CFI check/slowpath symbols present; ThinLTO object link confirmed.

## Honest limits and next step

This is a compile/ELF boundary proof, not a runtime provider proof.  No real typed producer was bound, so callback lifetime/CFI behavior with an external provider remains untested; `fx3_gauge_api_get_telemetry()` currently returns `-ENODATA` because the module owns no hardware.  Incidental device-info proc registration was not carried into this slice.  The single next step is implement a real board/charging facade provider that registers/publishes through the Phase 4.1 registry and binds typed auth/platform/charge/fastcharge/track callbacks, then run an offline typed lifecycle/CFI test before any hardware probe design is considered.

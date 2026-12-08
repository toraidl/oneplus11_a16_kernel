# Find X3 typed board/charging facade implementation

**Status: facade implementation and offline module gate PASS; typed runtime remains blocked by a pre-existing gauge-side CFI type-erasure defect.**  No device, adb/fastboot, insmod, packaging, DT, kernel-source edit, signing key, hardware probe, or push was used.  All evidence in this delivery is offline.

## Scope and pinned inputs

Implemented only under `fx3_device_analysis/charging-facade-20261208/`:

- `module/fx3_facade_core.c` — hardware-free `FX3_PROVIDER_ID_BOARD` lifecycle provider, typed fact store, gauge typed callbacks, bounded tracking sink, telemetry cache.
- `module/fx3_facade_gauge_link.c` — separate gauge-link lifetime owner.
- `module/fx3_charging_facade.h` — typed provisioning/inspection API; no private charger pointer, no copied private charger struct, no cross-enum cast.
- `host-test/` — pthread shim and deterministic lifecycle test compiling the real registry source, the real merged gauge API source, and both real facade sources.
- `scripts/` — reproducible host test, strict external Kbuild, CFI type probe and ELF/ABI verification.
- `evidence/` — text evidence only.  `.ko` outputs stay in ignored `artifacts/`.

Pinned target input was unchanged before and after the build:

- source `/home/bruce/kernel_build/fx3_device_analysis/review-ksu-20261205/build-v3.2.2/e5-src`
- output `/home/bruce/kernel_build/fx3_device_analysis/review-ksu-20261205/build-v3.2.2/out-ksu`
- Image `6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5`
- `.config` `b845bd3f76719b789027cbc75c4044914adc1ed0c684841c66c52982823f6d01`
- Module.symvers `88cb4810380895c5a796989f415fb3b92b47ffbbcd042e1326de07ea73d351c3`
- release/vermagic `5.15.197-o-g5f6c469e916c-dirty`

The 4.19 reference tree was read-only and used only for the already-enumerated fact semantics.  The facade copies of `fx3_gauge_api.h` and `fx3_provider_registry.h` are byte-identical to the typed public headers in the merged gauge delivery; hashes are in `evidence/hardware-closure-source-audit.txt`.

## What the facade really provides today

The module itself provisions nothing.  The exported provisioning functions are the future integration seam for real source-owner modules.  A host fixture proves the mechanics but is not a hardware claim.  Provisioning validates type shape, nonzero monotonic-millisecond sample timestamps, enum ranges, SOC range, telemetry validity-bit consistency, and nondecreasing per-fact freshness.  Clearing a fact does not resurrect an older sample: the last timestamp remains fenced for the life of that registration.

Item by item under the current hardware-free state:

| Fact / operation | Actually provided now | Reported unavailable now |
| --- | --- | --- |
| Provider lifecycle | BOARD registration, publication in a deliberately not-ready state, activation, readiness that can return `-EAGAIN`, lease acquisition through `fx3_gauge_api_bind()`, release, drain, re-registration | no automatic ready or hardware readiness claim |
| Authentication/readiness result | typed storage/copy of a real future sample, including UNKNOWN versus UNAUTHENTICATED versus AUTHENTICATED and source timestamp | no authentication result is invented; direct query is `-ENODATA` |
| Platform state | typed storage/copy of engineering/high-temp-aging, PTCRB, RF/FTM and ship-mode booleans with freshness | all unavailable as one typed snapshot (`-ENODATA`); they are not defaulted to false by the facade |
| Design capacity, UI SOC, charging temperature, BCC-done | typed charge snapshot in mAh, integer percent, deci-°C and raw legacy BCC status with freshness | unavailable as `-ENODATA`; the existing legacy integer adapters necessarily print 0 when unbound, but no facade constant such as 3800/50/25 is emitted |
| VOOC/VOOCPHY/PPS/UFCS sessions | typed snapshot with present/started/in-progress/dummy/type/bus-read/BCC max-min-exit mA and temperature-range validity | no session, protocol or BCC state is claimed; query is `-ENODATA` and legacy booleans are false only because no valid snapshot exists |
| Bus-read write control | deliberately no `set_bus_reading_allowed` implementation because the facade owns no bus or VOOC mux | the gauge API retains its documented provider-absent compatibility gate; the facade does not claim a hardware write |
| Tracking/seal events | fixed 16-entry circular ring, sequence numbers, receive timestamps, overwrite accounting, 1024-byte bounded crux payload, seal/unseal counters | overwritten entries return `-ENODATA`; no unbounded allocation or synthetic event |
| Facade telemetry cache | typed source-provisioned pack/cell voltage µV, signed current µA positive into pack/cell, temperature deci-°C, SOC/capacity validity bits and source freshness | no sample means `-ENODATA`; validity-mask/bit inconsistency, zero timestamp, SOC>100, unknown bits or zero full/design capacity are rejected |
| Gauge-owned hardware telemetry | unchanged | `fx3_gauge_api_get_telemetry()` still returns `-ENODATA`; facade input does not become gauge-owned telemetry |

## Why there are two modules

A one-module implementation would be unload-broken.  `fx3_gauge_api_bind()` acquires a registry lease and that lease pins the provider owner module.  If the facade created that lease from its own module init and only released it in module exit, the self-pin would prevent the kernel from ever reaching that exit.  The delivery therefore splits lifetime ownership:

1. `fx3_charging_facade.ko` registers/publishes BOARD but remains `-EAGAIN` until activated.
2. `fx3_charging_facade_gauge_link.ko` activates the facade.  Its exit deactivates and unbinds, dropping the lease before the core can unload.
3. The link depends on the core; the core depends on the gauge API and registry.  Ordered unload is link first, then core.

This is not a second provider and not a second owner of any hardware address.

## Host lifecycle proof

Command:

```sh
fx3_device_analysis/charging-facade-20261208/scripts/run-host-test.sh
```

Result: `HOST-FACADE-LIFECHECK PASS 124/124 checks` (`evidence/host-test.log`).  The test compiles the unchanged merged `fx3_provider_registry.c`, unchanged merged `fx3_gauge_api.c`, and real facade core/link sources with a pthread kernel shim.  It is deterministic host evidence, not kernel runtime evidence.

Covered behavior and races:

- absent BOARD bind is `-ENODEV`; publication before activation defers acquisition with `-EAGAIN` and leaves output leases untouched;
- activation binds through the real registry lease; duplicate activation is `-EALREADY`;
- every unprovisioned fact group is `-ENODATA`, with caller output not rewritten by the facade;
- invalid NULL/zero-time/out-of-range/stale samples are rejected; stale remains stale across invalidation;
- provisioned host fixtures preserve exact values, units, sign and source timestamps through both direct typed queries and the real gauge legacy adapters;
- facade data never becomes gauge-owned hardware telemetry;
- 21 events exercise the 16-entry ring, four/five overwrite transitions, sequence lookup, fixed 1023-byte string bound and seal/unseal accounting;
- three reader threads (1500 iterations each) race one provisioner (600 iterations) through the real gauge callback path and complete without deadlock; the only lock ordering used is gauge API lock -> facade snapshot lock, with no facade call back into the gauge API;
- a direct lease plus the typed binding each pin the owner once; a going owner cannot be newly pinned;
- core unregister waits in drain while the direct lease is live, new acquisition is `-ESHUTDOWN`, release completes drain, the ID re-registers, facts/events do not leak into the new registration;
- ordered gauge-link exit drops the typed lease and leaves the owner unloadable in the host module model.

Not covered: real kernel scheduling, memory ordering, module-loader locking, or runtime CFI.  The pthread completion/module-refcount model proves the intended lock ordering and drain protocol only.

## Strict offline module gate

Commands:

```sh
fx3_device_analysis/charging-facade-20261208/scripts/build-module.sh
fx3_device_analysis/charging-facade-20261208/scripts/verify-module.sh
```

**Gate result: PASS** (`evidence/module-verify-checks.txt`).  The registry and gauge peer modules were rebuilt against the same pinned output only to supply real CRC databases through `KBUILD_EXTRA_SYMBOLS`; no fallback or invented symbols were used.  Built artifacts (not committed):

- `fx3_charging_facade.ko` SHA-256 `8e0d3eb017758f7a7ac318254a5f30070a3bd9a9e8814bef08cc7c757a3eebef`
- `fx3_charging_facade_gauge_link.ko` SHA-256 `094116ca723d482c39d0ac6e8b9fe256d357e8b9db6c9aaa4f4ccb281864ea5a`

Verified points:

- core has 14 modversion imports, link has 4; every import including `module_layout` exists with exact CRC in the pinned kernel or real peer Module.symvers;
- core imports exactly registry register/publish/unregister plus gauge bind/unbind; link imports exactly facade activate/deactivate;
- all import namespaces are empty; strict modpost has no unresolved symbols;
- exact vermagic on both modules; GPL v2; no aliases, firmware tags or softdeps;
- core depends exactly on `fx3_provider_registry,fx3_oplus_gauge`; link depends exactly on `fx3_charging_facade`;
- core exports exactly the 11 typed provisioning/lifecycle/inspection functions; link exports nothing;
- undefined runtime imports are only memory/locking/time/CFI plus typed lifecycle peers;
- no I2C/OF/platform driver symbols, hardware registration imports, GPIO/regmap/SPI/USB/power-supply imports, or 0x55 references;
- compile lines contain ThinLTO, CFI and cross-DSO CFI; both links use `.lto.o` objects;
- both outputs are ELF64 AArch64 relocatable modules.  As with the previous deliveries, plain external `modules` output is unsigned because this Kbuild signs at install time; no install/signing step was run.

The hardware-closure audit is `evidence/hardware-closure-source-audit.txt`.  The modules provably cannot probe or bind `3-0055`, instantiate an I2C/OF/platform device, read or write a gauge/charger register, expose a power supply, enable charging, control a mux, program firmware, authenticate a pack, or claim VOOC/PPS/UFCS state.

## CFI erratum that still blocks typed runtime

The offline objects are CFI-instrumented, but the host type probe exposed a boundary defect in the **already merged gauge API**, outside the new facade source:

- `fx3_gauge_api.c:fx3g_query()` reads typed ops members through offset arithmetic, casts them to `int (*)(void *, void *)`, and invokes that erased pointer.
- Clang CFI requires exact function type match unless pointer generalization is enabled.  The pinned compile lines have `-fsanitize=cfi -fsanitize-cfi-cross-dso` and do **not** have `-fsanitize-cfi-icall-generalize-pointers`.
- `host-test/cfi_type_probe.c`, built with the same clang generation, proves the exact typed indirect call succeeds (`typed_rc=0`) while the struct-pointer-to-void-pointer erased form traps (`erased_rc=132`, illegal instruction).  See `evidence/cfi-type-probe.log`.

Therefore the four query callbacks can be CFI-trapped by the existing gauge API even though the facade callback types are correct.  This is not a facade fabrication or CRC failure and cannot be repaired honestly inside the facade without adding exactly the forbidden function-pointer cast.  The smallest boundary repair is a follow-up revision to `fx3_gauge_api.c` that replaces `fx3g_query()` type erasure with four statically typed query helpers (auth/platform/charge/fastcharge), leaving exported types/CRCs unchanged.  Until that erratum is merged, kernel runtime of the typed query path must be considered blocked even though the offline module gate passes.

## Single-owner retirement step for the 0x55 shim

This facade adds no driver or owner for `888000.i2c` address 0x55.  The live stopgap remains the existing `fx3-bq28z610-bms` bound at `3-0055`.

When the real gauge implementation is admitted, the exact manifest-level retirement is: remove the `lib/modules/5.15/fx3-bq28z610-bms.ko` CPIO/vendor module member **and** remove its matching `fx3-bq28z610-bms.ko` row from `modules.load` and `fx3-bq28z610-bms.ko:` row from `modules.dep` in the same packaging manifest generation that introduces the real gauge.  In the existing integrated pack script those rows are inserted by `transform_load()` and `transform_dep()` and validated as exactly one row immediately before `qpnp-smb5-main.ko`; the retirement must delete those insertions/validation rather than merely unloading the module after boot.  Only after the image no longer contains that owner may a real gauge driver probe 0x55.  No packaging or device change was made here.

## Smallest next step toward a hardware probe design

First correct the gauge-side CFI type erasure and rerun this host lifecycle test plus the strict peer gate.  Then design the smallest read-only probe as a separate delivery: effective-DT confirmed 0x55 client, stopgap retired at manifest level, one threaded I2C identity/continuous-read test with no seal/unseal/write/program operation, passive transfer-error capture, freshness/validity tagging, and explicit rollback to the stock #155 path.  High-power charging, authentication claims, firmware operations and VOOC/PPS/UFCS state remain out of scope.

## Remaining blockers

1. **CFI runtime blocker:** merged gauge `fx3g_query()` function-pointer erasure must be replaced with statically typed dispatch before any kernel runtime typed callback test.
2. **No real source modules:** provisioning API has no live callers, so all facts remain unavailable by design.
3. **0x55 ownership:** stopgap `fx3-bq28z610-bms` remains the sole owner until retired at manifest level.
4. **No hardware evidence:** no chip identity, authentication, telemetry validity, GENI transfer behavior, or module insertion is claimed.

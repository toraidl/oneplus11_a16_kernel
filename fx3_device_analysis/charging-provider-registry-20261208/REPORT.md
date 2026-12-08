# Find X3 Phase 4.1 provider registry implementation

**Status: offline implementation and verification complete.**  No provider is registered by the module itself, no hardware operation exists, and no phone, module insertion, packaging, adb/fastboot, DT, I2C/SPMI/PMIC/USB/power-supply, firmware, or charging-state action was used or added.

## Scope and authoritative inputs

Implemented in this worktree only, under `fx3_device_analysis/charging-provider-registry-20261208/`:

- `module/fx3_provider_registry.c` / `.h` — external kernel module source and public typed API.
- `module/Makefile` — one-object external Kbuild, producing only `fx3_provider_registry.ko` when copied to scratch.
- `host-test/` — deterministic pthread host shim and lifecycle test that compiles the same actual registry C source.
- `scripts/` — reproducible host-test, strict external Kbuild, and offline ELF/ABI verification commands.
- `evidence/` — text logs and inspection output only.

Authoritative kernel build input was the corrected boot-28 output, not the e5d9 control:

- source: `/home/bruce/kernel_build/fx3_device_analysis/review-ksu-20261205/build-v3.2.2/e5-src`
- output: `/home/bruce/kernel_build/fx3_device_analysis/review-ksu-20261205/build-v3.2.2/out-ksu`
- Image SHA-256 `6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5`
- `.config` SHA-256 `b845bd3f76719b789027cbc75c4044914adc1ed0c684841c66c52982823f6d01`
- `Module.symvers` SHA-256 `88cb4810380895c5a796989f415fb3b92b47ffbbcd042e1326de07ea73d351c3`
- release `5.15.197-o-g5f6c469e916c-dirty`

The three input hashes were checked before the build and re-hashed after it; see `evidence/kbuild.log` and `evidence/input-hashes-after.txt`.  Both shared kernel trees/outputs were read-only through bubblewrap during the module build.  Only this delivery directory was writable.  No key was copied or read by the implementation scripts.

## Implemented lifecycle semantics

The registry is bounded to eight named typed IDs (`SMB5`, `MP2650`, `GAUGE`, `USBPD`, `BOARD`, `USBTEMP`, `BOOT`, `VOOC`).  These are lifecycle slot labels only; they do not bind hardware or imply presence.  The registry mutex is statically initialized with `DEFINE_MUTEX`.  All public operations are sleepable.  The public header documents producer ownership, consumer obligations, callback restrictions, and errno.

Implemented operations:

1. `fx3_provider_register()` validates descriptor/output/callback/ID, copies the descriptor into a newly allocated inactive entry, publishes the entry in the slot under the registry mutex, and returns an opaque producer token only on success.  An occupied or draining ID returns `-EEXIST`.  Nothing auto-registers.
2. `fx3_provider_publish()` makes an initialized registered provider acquirable.  It is idempotent while valid and one-way until unregister.
3. `fx3_provider_acquire()` validates the ID/output, selects a published non-draining entry under the registry mutex, performs `try_module_get()` under that mutex for a non-NULL owner, and references the entry.  It then drops the registry mutex before invoking the typed readiness callback.  The callback result propagates unchanged; any readiness or pin failure releases the temporary reference and never writes a callable lease.  NULL owner is the built-in-provider case and takes no module reference.
4. `fx3_provider_check_ready()` invokes the typed callback under a live lease, outside the registry mutex.  Invocation is serialized per provider entry by a sleepable mutex, so the callback never runs under the registry mutex.  Its return value propagates unchanged.
5. `fx3_provider_release()` captures stable local entry/owner copies, drops the per-lease module pin and lease storage, then drops the entry reference.  It uses no state after freeing lease storage.
6. `fx3_provider_unregister()` atomically hides the entry, keeps its ID occupied while draining, waits outside the registry mutex for active leases, removes the slot, frees the entry, and then permits re-registration.  Producer context may be freed only after unregister returns.

The module exports exactly the six API functions.  It has no operation vector, hardware match table, alias, firmware reference, policy, synthetic charging state, or provider instance.

## Host lifecycle check

Command:

```sh
fx3_device_analysis/charging-provider-registry-20261208/scripts/run-host-test.sh
```

The script compiles `module/fx3_provider_registry.c` unchanged with the pthread shim and runs it on the host.  This is explicitly **not kernel runtime evidence** and performs no hardware action.  Full output: `evidence/host-test.log`.

Result:

```text
HOST-LIFECHECK PASS 65/65 checks
```

Covered cases:

- absent IDs initially return `-ENODEV`, demonstrating no automatic registration;
- registered but unpublished provider returns `-EAGAIN`;
- NULL/bad descriptor, output, callback, token/lease, and out-of-range IDs return documented `-EINVAL`/`-ERANGE`;
- duplicate active registration returns `-EEXIST`;
- acquire-time and explicit readiness callback errno (`-ENODATA`, `-EAGAIN`) propagate unchanged; failed acquire leaves output untouched;
- NULL/built-in owner works without a module reference;
- a lease takes exactly one fake owner-module pin, blocks host-simulated unload, releases it, and a going module cannot be pinned;
- unregister with an active lease blocks in drain, new acquire returns `-ESHUTDOWN`, same-ID registration returns `-EEXIST`, release completes the drain, post-drain acquire returns `-ENODEV`, and the same ID re-registers successfully.

## Strict external module build

Command shape, exactly represented in `scripts/build-module.sh` and logged in `evidence/kbuild.log`:

```sh
make -C /home/bruce/kernel_build/fx3_device_analysis/review-ksu-20261205/build-v3.2.2/e5-src \
  O=/home/bruce/kernel_build/fx3_device_analysis/review-ksu-20261205/build-v3.2.2/out-ksu \
  M=/home/bruce/.t3/worktrees/kernel_build/t3-c1ce43df-0875e94f0030971e/fx3_device_analysis/charging-provider-registry-20261208/artifacts/module-scratch \
  ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- V=1 -j12 modules
```

The command ran inside bubblewrap with `/` read-only and only the delivery directory writable.  Toolchain:

```text
Android (8508608, based on r450784e) clang version 14.0.7
LLD 14.0.7 (compatible with GNU linkers)
```

The compile command in `evidence/kbuild.log` contains `-flto=thin -fsplit-lto-unit -fsanitize=cfi -fsanitize-cfi-cross-dso`; the link uses `fx3_provider_registry.lto.o`.  Modpost consumed the authoritative output `Module.symvers` and completed without unresolved-symbol errors.  No `KBUILD_EXTRA_SYMBOLS` or fallback symbol database was used.

Built artifact (binary intentionally not committed):

- path: `fx3_device_analysis/charging-provider-registry-20261208/artifacts/module-scratch/fx3_provider_registry.ko`
- SHA-256: `14c7f69f52df978360c3d4a29504737e9f789be9fb69dfd72664eb58463dd8f6`
- ELF: 64-bit LSB relocatable, ARM aarch64, BuildID `c9c9492f8e8eaa5f8a46d462bff67a94acdc1276`
- vermagic: `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`
- scmversion recorded by Kbuild: `g5b529cba5ea8`

## ELF, CRC, namespace, CFI, ThinLTO, and dependency verification

Command:

```sh
fx3_device_analysis/charging-provider-registry-20261208/scripts/verify-module.sh
```

Result: all checks passed; full output is in `evidence/verify-command.log` and `evidence/module-verify-checks.txt`.  Important evidence:

- every one of the 14 modversion imports, including `module_layout`, exists in the authoritative out-ksu `Module.symvers` with an exactly matching CRC (`evidence/module-imports.raw`);
- all import namespace fields are empty; the authoritative config has no `CONFIG_MODULE_USE_SYMBOL_NAMESPACES` entry, and no namespace fallback or missing-namespace allowance was used;
- undefined runtime imports are limited to core memory/locking/completion/module/CFI/UBSAN symbols; there are no hardware, OF/DT, platform, I2C/SPMI, PMIC, USB, power-supply, firmware, GPIO, or regmap imports;
- exports are exactly `fx3_provider_register`, `fx3_provider_publish`, `fx3_provider_acquire`, `fx3_provider_check_ready`, `fx3_provider_release`, and `fx3_provider_unregister`;
- `modinfo` has GPL license, empty `depends`, and no alias/firmware/softdep fields;
- the module defines generated `__cfi_check` and imports `__cfi_slowpath_diag`; disassembly has two CFI slowpath call sites immediately before two indirect `blr` readiness-callback calls (`evidence/module-objdump.txt`);
- build evidence proves ThinLTO flags and the `.lto.o` link path;
- authoritative signing policy remains `CONFIG_MODULE_SIG=y`, `CONFIG_MODULE_SIG_ALL=y`, SHA1, `CONFIG_MODULE_SIG_FORCE` unset.  The scratch `.ko` has no appended signature because this kernel's Kbuild signs external modules in `modules_install`, not in the plain `modules` final link; no install/packaging step was run and no signing key was copied or handled.

## Remaining concrete limits

1. This is offline evidence only.  The module was never inserted, and no phone/runtime kernel, bootloader, adb, fastboot, or hardware state was touched.
2. The pthread test exercises the real registry C control flow under a host model of mutex/completion/slab/module references.  It is deterministic lifecycle evidence, not proof of kernel scheduling, locking, memory ordering, or load behavior.
3. Opaque tokens/leases must obey the documented ownership contract.  As with normal kernel object APIs, use of a non-live token/lease or concurrent double-release is a caller use-after-free bug that cannot be made safe by dereference validation.
4. A readiness callback must not unregister its own token, recursively check the same entry, release the invoking lease, or wait on teardown; the header documents this drain-deadlock rule.
5. Acquire validates readiness once at acquisition.  Readiness can change immediately afterwards; consumers must re-check through `fx3_provider_check_ready()` and propagate errors for later operations.
6. There is still no hardware provider, hardware operation vector, admission policy, power-supply integration, charging enablement, or device validation in Phase 4.1.

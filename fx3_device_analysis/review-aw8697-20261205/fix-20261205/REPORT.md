# AW8697 `shmem_aops` fix — offline candidate (2026-12-05)

## Result

**PASS (offline only).** The fixed `aw8697.ko` and `haptic_feedback.ko` build
cleanly against the exact 5.15 KSU kernel symbol set, have no reference to
`shmem_aops`, and are packed into a candidate image that keeps the reviewed
base image byte-identical apart from the two modules and the module metadata
rows.

- Candidate image:
  `/home/bruce/kernel_build/fx3_device_analysis/review-aw8697-20261205/fix-20261205/boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix-aw8697-fix.img`
- Size: `99246080` bytes (`1417216` bytes below the `100663296` cap)
- SHA-256: `d1edde6e8bc590bf492b14bc9c1cf1a5483773220d7352c6a3c689accdbd3688`
- Base image SHA-256: `31bff422c55f3921ff2448d2560fef0159e3ad678aadc776780f53584d0318e2`
- Device access: **none**. Nothing was booted, flashed, pushed or written to a device.

## Root cause (confirmed, not assumed)

The unresolved symbol does not come from the AW8697 driver itself. It comes
from an arm64 inline helper reached by the driver's `mmap` file operation:

```text
aw8697_file_mmap() / aw_file_mmap()
  -> calc_vm_flag_bits(filp, MAP_SHARED)            include/linux/mman.h
  -> arch_calc_vm_flag_bits(file, flags)            arch/arm64/include/asm/mman.h
  -> shmem_file(file)                               include/linux/shmem_fs.h
  -> shmem_mapping(file->f_mapping)                 include/linux/shmem_fs.h
  -> &shmem_aops                                    (unexported on the target kernel)
```

- The target source tree has `EXPORT_SYMBOL(shmem_aops)` at
  `.kernel-sources/e5-src/mm/shmem.c:3851`, but the running KSU Image's
  `Module.symvers` (sha256 `b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f`)
  does not contain it. The packaged module was built against a different
  symbol set, so `insmod` fails with `Unknown symbol shmem_aops (err -2)`.
- The reference is invisible to GNU `nm` on the thin-LTO objects: the `.o` files
  are LLVM bitcode. `llvm-nm --undefined-only aw8697.o` shows `shmem_aops`, and
  the relocation lands in `aw8697_file_mmap` at `+0x158`, comparing
  `mapping->a_ops` with `&shmem_aops`.
- The earlier offline build only passed modpost because
  `evidence/Module.symvers.supplement` injected a fake `shmem_aops` CRC. That
  made modpost succeed but could never make the module load on the running
  kernel. The fix removes the reference instead of faking the symbol.

## Fix (minimal, two sites)

Removed `calc_vm_flag_bits(filp, MAP_SHARED)` from the `mmap` vm_flags
calculation in:

- `src/aw8697.c` — `aw8697_file_mmap()`
- `src/haptic_hv.c` — `aw_file_mmap()`

The replacement is:

```c
vm_flags_t vm_flags = calc_vm_prot_bits(PROT_READ|PROT_WRITE, 0);
```

This is semantically identical for this device:

- `calc_vm_flag_bits(filp, MAP_SHARED)` translates only `MAP_GROWSDOWN`,
  `MAP_LOCKED` and `MAP_SYNC`; `MAP_SHARED` itself is not among them, so the
  generic part is zero.
- The arm64 arch part returns `VM_MTE_ALLOWED` only when
  `system_supports_mte()` is true **and** `shmem_file(file)` is true. The file
  here is the private `/dev/awinic_haptic` misc device, not a shmem file, so it
  is zero on this device (SM8250 has no MTE) and would be zero on MTE hardware
  for this file as well.
- `calc_vm_prot_bits(PROT_READ|PROT_WRITE, 0)` still produces
  `VM_READ | VM_WRITE`; `PROT_BTI`/`PROT_MTE` are not requested.

The existing `pgprot_val(vma->vm_page_prot) != pgprot_val(vm_get_page_prot(vm_flags))`
sanity check is therefore unchanged in behavior. No other source change was
made; the patch is 2 files / 2 expression changes plus explanatory comments
(`evidence/aw8697-shmem-aops.patch`).

`haptic_hv.c` is patched for build hygiene, but `haptic.ko` is **not**
packaged: it registers the same `awinic,aw8697_haptic` compatible as the stock
driver and can win probe ordering.

## Build

- Kernel tree: `.kernel-sources/e5-src`
- Release: `5.15.197-o-g5f6c469e916c-dirty`
- Kernel `Module.symvers`: `b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f`
  (the running KSU Image's set)
- Clang: `clang-r450784e` (14.0.7), `LLVM=1 LLVM_IAS=1`, `ARCH=arm64`
- Command: `make -C .kernel-sources/e5-src M=<src> ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- modules`
- No `KBUILD_EXTRA_SYMBOLS`, no supplemental `Module.symvers`.
- modpost completed with no errors; both modules were linked and BTF-encoded.

## Offline validation

### Module ABI

| Module | Size | SHA-256 | Undefined | Version records | Unresolved | CRC mismatches | `shmem` refs | Vermagic |
|---|---:|---|---:|---:|---:|---:|---:|---|
| `haptic_feedback.ko` | 336632 | `b7dca6895369078b5fa1efa9b9e0f5912fcfc2acb48b8f79785e5711d0b0bb83` | 41 | 42 | 0 | 0 | none | exact |
| `aw8697.ko` | 1477096 | `155c9111be2a4a40f0c0bfe439c0acba5f5a1d6392926a48706f79b22856d8b4` | 88 | 89 | 0 | 0 | none | exact |

Every undefined symbol has a `__versions` record whose CRC matches the target
kernel's `Module.symvers`; there is no undefined symbol without a version
record. `shmem_aops` is absent from both the undefined list and the
`__versions` section. `haptic.ko` (built but not packaged) also has no
`shmem_aops` reference.

Exact vermagic:
`5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`.

The fixed `aw8697.ko` is smaller than the old broken build (1,477,096 vs
1,544,696 bytes). `.text` shrinks by only 80 bytes and `__versions` by 64; the
rest is `.BTF`, which drops from 71,361 to 6,990 bytes because the removed
`shmem_mapping()` inline no longer pulls the `address_space` type graph into
the module BTF. Code/rodata/data layout is otherwise unchanged.

### Image / CPIO

The candidate is rebuilt from the mandatory base
`31bff422c55f3921ff2448d2560fef0159e3ad678aadc776780f53584d0318e2`
(stage13 touch+neon4, KSU v3.2.2 Image
`6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5`, verified
KGSL fix `a688a05500fd431da5f3591917ac2cdc2e6fcbb6166a3d37f716e1afc476bf1b`).
All checks below pass (full detail in `validation.json` and
`validation/image-validation.json`):

- kernel/Image, DTB, bootconfig footer and bootconfig payload byte-identical;
- `msm_kgsl.ko` byte-identical;
- all 157 pre-existing CPIO records byte-identical (raw metadata and padding);
- CPIO member order preserved; the only additions are the two modules,
  inserted immediately before `TRAILER!!!`;
- only `modules.load` and `modules.dep` change, by the exact appended rows;
- the only boot-header byte differences are the ramdisk-size bytes 16–18
  (byte 19 is unchanged because both sizes share the same high byte);
- second and recovery_dtbo sections remain empty;
- section extents exactly consume the image; image is page-aligned and
  `99246080 <= 100663296` bytes;
- no `haptic.ko` member in the candidate.

CPIO membership: 157 base records -> 159 candidate records.

### Module load order

`lib/modules/5.15/modules.load` gains, at the end:

```text
haptic_feedback.ko
aw8697.ko
```

`lib/modules/5.15/modules.dep` gains:

```text
haptic_feedback.ko:
aw8697.ko:
```

`haptic.ko` is deliberately absent.

## Runtime checklist

See `RUNTIME-CHECKLIST.md`. Expected on a successful boot:

- `dmesg` has no `Unknown symbol` / `shmem_aops` error for `aw8697`;
- `/dev/awinic_haptic` exists;
- `/sys/class/leds/vibrator` exists;
- a physical 200–300 ms vibration is felt via the Android vibrator manager or
  the driver sysfs interface.

## Unverified (offline work cannot prove these)

- live `insmod` / module-layout acceptance by the running kernel;
- I2C probe at `0x5a` on `i2c@a8c000` and DT/GPIO/pinctrl binding;
- availability of the RTP firmware files requested by the driver
  (`240ms_RTP.bin`, effect bins, etc.) in `/vendor/firmware` or `/odm/firmware`;
- actual physical vibration and absence of regressions;
- no runtime side effects of loading `haptic_feedback.ko` first.

## Reproduction

```sh
cd /home/bruce/kernel_build/fx3_device_analysis/review-aw8697-20261205/fix-20261205
./build.sh          # rebuild modules against .kernel-sources/e5-src
./validate_modules.py
./pack_aw8697_fix.py
./finalize.py
```

## Constraints honored

No adb/fastboot/device access; no flashing or partition writes; no service
changes; no git push; one candidate only. The old deliverable under
`review-aw8697-20261205/src`, `bundle/` and the old image is untouched.

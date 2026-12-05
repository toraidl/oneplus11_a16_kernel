# HANS kernel module for the Find X3 (PEDM00, SM8250) 5.15 port

**Deliverable:** `fx3_device_analysis/review-hans-20261205/`
**Date:** 2026-12-05
**Scope:** build, validate and package `oplus_hans.ko` offline against the
pinned 5.15 target output, on the verified KSU v3.2.2 + KGSL boot base.
No device, adb, fastboot, flashing or partition write was performed.

---

## 1. Summary

The OPlus userspace daemon exits because the generic-netlink family
`oplus_hans` is never registered: the HANS kernel module is not built and not
packaged in the 5.15 port. The vendor source builds cleanly against the target
5.15 kernel with **one** build-system/portability change (include path for the
kernel-internal binder/sched headers) and **one** non-functional metadata line
(`MODULE_DESCRIPTION`). No netfilter, cgroup, binder or genl API port was
needed: the vendor source already carries the 5.15/GKI code paths and the
target tree exports the exact vendor hooks it registers.

| Item | Value |
|---|---|
| Module | `out/oplus_hans.ko`, 1,376,328 B |
| Module SHA-256 | `a9c1b070f86466c7f3f0e8e75c6e28ddd81d065b5d2b5d8b56318971b166684d` |
| Vermagic | `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64` |
| Versioned symbols | 51, all CRC-matched (incl. `module_layout=0x0222dd63`) |
| Unresolved symbols | 0 |
| Symbols from other modules | 0 (`depends:` empty) |
| Boot candidate | `boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix-hans.img`, 99,254,272 B |
| Boot candidate SHA-256 | `1cbd734f5f9a11285c2f721671d71fe021de32aa26ec4e609a3a5e77a0222b5c` |
| Validation | 19/19 module checks PASS, 19/19 pack checks PASS |

## 2. Root cause (confirmed from the device evidence)

- `/system_ext/bin/hans` logs `HANS createRcvThread: genl_get_family_id failed`
  every 5 s: `genl_ctrl_resolve("oplus_hans")` cannot find the family.
- The family only exists once `oplus_hans.ko` runs `genl_register_family()`.
- On the device there was no `hans` module in `lsmod`, no `hans.ko` in
  `/data/local/tmp/fx3mods`, no `hans` member in the 5.15 ramdisk and no
  `/proc/net/netlink` match — the module is simply absent from the port.
- `init.svc.hans=restarting` and `persist.sys.system.abnormalboot=...:zygote
  reboot by zygote_secondary` follow from the daemon never completing its
  handshake; `system_server` then dies in `OplusHansManager` because
  `IOplusOsenseCommonManager` is null (the daemon's side of the contract is
  missing).

The kernel sources exist in the vendor tree
(`oneplus11_a16/vendor/oplus/kernel/hans/`), whose `Kbuild` builds
`oplus_hans.ko` from `hans_help.o hans.o hans_netfilter.o` under
`CONFIG_OPLUS_FEATURE_HANS=m`, and `hans.h` defines
`HANS_FAMILY "oplus_hans"` / `HANS_FAMILY_VERSION 1`. The fix is to build and
ship that module; no kernel Image rebuild is required or performed.

## 3. Source and build

Vendor sources were **copied, not edited in place**:

```
vendor/oplus/kernel/hans/{hans.c,hans.h,hans_help.c,hans_netfilter.c,Kbuild}
        -> review-hans-20261205/src/
```

`hans_help.c` and `hans_netfilter.c` are byte-identical to the vendor copies.
Only `hans.h`, `Kbuild` and `hans.c` differ; both changes are in
`patches/` and were re-applied to a pristine copy with `patch -p5` to prove
they reproduce `src/` exactly.

Build recipe (`build.sh`):

```
export PATH=<oneplus11_a16>/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PATH
export ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu-
make -C /home/bruce/kernel_build/.kernel-sources/e5-src \
     O=/tmp/e5d9-v8-kernel-out M=$PWD/src \
     CONFIG_OPLUS_FEATURE_HANS=m modules
```

Target identity actually used:

| | |
|---|---|
| Kernel source | `/home/bruce/kernel_build/.kernel-sources/e5-src` |
| Kernel output | `/tmp/e5d9-v8-kernel-out` (symlink to `.kernel-sources/e5d9-v8-kernel-out`) |
| `kernel.release` | `5.15.197-o-g5f6c469e916c-dirty` |
| `Module.symvers` SHA-256 | `b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f` (pinned, verified) |
| `vmlinux.symvers` SHA-256 | `88cb4810380895c5a796989f415fb3b92b47ffbbcd042e1326de07ea73d351c3` |
| Toolchain | clang-r450784e, `LLVM=1 LLVM_IAS=1` |
| Config | `CONFIG_OPLUS_FEATURE_HANS=m` (out-of-tree) |

The **first, simplest build** (`logs/build-01.log`) failed on exactly one
thing: `hans.h` used vendor in-tree relative includes
(`../../kernel/sched/sched.h`, `../../drivers/android/binder_{internal,alloc}.h`)
which do not resolve outside the vendor tree. That is the only compile error
encountered; there were no type/API errors in `hans.c`, `hans_help.c` or
`hans_netfilter.c`. `logs/build-02.log` is the clean build, `build-03.log` the
final rebuild after the description line was added. MODPOST emitted no
warnings.

Build tree state: the shared `e5-src` checkout is used by other agents and its
git HEAD moved while this review ran; the ABI contract is therefore pinned by
`kernel.release` + the `Module.symvers`/`vmlinux.symvers` hashes above, not by
HEAD. All 51 version CRCs were verified against that exact table.

## 4. Patches (minimal, documented)

`patches/0001-hans-outoftree-include-path.patch`

```
hans.h:  "../../kernel/sched/sched.h"                  -> <kernel/sched/sched.h>
         "../../drivers/android/binder_internal.h"     -> <drivers/android/binder_internal.h>
         "../../drivers/android/binder_alloc.h"        -> <drivers/android/binder_alloc.h>
Kbuild:  + ccflags-y += -I$(srctree)
```

The vendor build is in-tree, so the relative paths worked. An external module
build needs the kernel source root on the include path; `-I$(srctree)` is the
exact equivalent and keeps the includes pointing at the *target tree's*
internal headers (required for `struct binder_proc`/`binder_alloc` layout).

`patches/0002-hans-module-description.patch`

```
hans.c:  + MODULE_DESCRIPTION("OPLUS HANS freeze/network generic-netlink channel");
```

Non-functional metadata so `modinfo` reports a description; no code, ABI or
behaviour change.

## 5. 5.15 / GKI API assessment

No API port was required. Verified against the target tree headers:

| Use | Target 5.15 tree | Result |
|---|---|---|
| `struct genl_family` / `genl_ops.doit` | present as used; `.resv_start_op` correctly absent at <6.1 | OK |
| `genl_register_family` / `genlmsg_unicast` / `nla_put` | exported | OK |
| `android_vh_binder_preset/trans/reply/alloc_new_buf_locked`, `android_vh_do_send_sig_info` | `DECLARE_HOOK` present with matching prototypes; `__tracepoint_*`/`__traceiter_*` exported GPL | OK |
| `binder_alloc_handler(size, size_t *free_async_space, int is_async)` | 5.15 signature branch already in vendor source | OK |
| `struct binder_proc` (`tsk`, `threads`, `todo`, `inner_lock`, `proc_node`), `struct binder_alloc` (`free_async_space`, `pid`) | present in `binder_internal.h` / `binder_alloc.h` | OK |
| `frozen()`, `freezing()`, `cgroup_task_frozen()` | present | OK |
| `nf_register_net_hooks`, `ipv6_find_hdr`, `rtnl_lock`, `strlcpy` | exported | OK |
| `CONFIG_CFS_BANDWIDTH` | **not set** in target: `is_belong_cpugrp()` compiles to `false`, so cpuctl reporting paths are no-ops | OK (by design) |

## 6. Validation (`validation.json`, 19/19 PASS)

- **Vermagic:** exact match, `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`.
- **Identity:** `modinfo` → `name: oplus_hans`, `description: OPLUS HANS freeze/network generic-netlink channel`, `license: GPL v2`, `author: zhoukun1`, `depends:` empty.
- **Family:** standalone string `oplus_hans` present in the binary (genl family name; version 1, one op `HANS_CMD_GENL`, maxattr 1).
- **`__versions`:** 51 entries, 51 CRC matches, 0 mismatches, 0 symbols unknown to the target table. `module_layout` = `0x0222dd63` (matches target). Full list in `validation.json → modversions.entries`.
- **Unresolved symbols:** 0 missing. Every `U` symbol resolves to a `vmlinux` export in the target `Module.symvers`; **symbols provided by other modules: none** (`depends:` empty), so the module can load before any other `.ko`.
- **Shipped cohort:** 128 `.ko` in the base ramdisk, 2,582 distinct versioned symbols; **0 CRC conflicts** between this module and the shipped cohort.
- **ELF:** AArch64 relocatable (`EM_AARCH64`), non-empty.

Because the base image ships two vermagic cohorts
(51 × `5.15.197-o-g5f6c469e916c-dirty`, 77 × `5.15.197-g8b939bbf6d30-dirty`),
the module was built to match the first, i.e. the kernel that actually runs
from this Image.

## 7. ABI is proven against the kernel Image in the candidate

The base boot image contains kernel Image
`6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5`. The build
output that produced that Image is
`review-ksu-20261205/build-v3.2.2/out-ksu` (its `arch/arm64/boot/Image` hashes
to `6f1c834c...`). Its `vmlinux.symvers` is **byte-identical** to
`/tmp/e5d9-v8-kernel-out/vmlinux.symvers` (both
`88cb4810380895c5a796989f415fb3b92b47ffbbcd042e1326de07ea73d351c3`), and all 51
of our CRCs match that table. So the module was built against the exact
kernel symbol ABI embedded in the boot candidate, not merely against a
same-release tree.

## 8. Boot candidate packaging (`pack-validation.json`, 19/19 PASS)

Base: `review-launcher-20261205/kgsl-fix/boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix.img`
(SHA-256 `31bff422...`, 98,844,672 B, verified before and after).

Added/replaced CPIO members:

| Member | Change |
|---|---|
| `lib/modules/5.15/oplus_hans.ko` | **new**, 1,376,328 B, mode 0644 root:root, metadata cloned from `fx3e5d8_observer.ko`, inserted before `TRAILER!!!` |
| `lib/modules/5.15/modules.load` | `+ oplus_hans.ko` (last line) |
| `lib/modules/5.15/modules.dep` | `+ oplus_hans.ko:` (last line) |

Verified byte-identical: kernel Image `6f1c834c...`, DTB `3157c2de...`,
bootconfig footer `87929f6a...`, bootconfig payload, `msm_kgsl.ko`
`a688a055...`, and every other CPIO record. The only header bytes changed are
the ramdisk-size field (offsets 16–19). `second`/`recovery_dtbo` stay empty.

| | |
|---|---|
| Output | `boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix-hans.img` |
| Size | 99,254,272 B (cap 100,663,296; headroom 1,409,024 B) |
| Growth vs base | 409,600 B (the 1.38 MB module gzips to 411,370 B, plus 2 pages of alignment) |
| SHA-256 | `1cbd734f5f9a11285c2f721671d71fe021de32aa26ec4e609a3a5e77a0222b5c` |

Module load order: `oplus_hans.ko` is appended last in `modules.load` and has
no dependencies, so first-stage init loads it after the existing list; it does
not reorder or alter any prior module load.

## 9. Runtime checklist

`RUNTIME-CHECKLIST.md` is the exact, single-boot procedure (9 gates,
read-only commands only, no service stop/start). It covers:

1. boot completed / zygote running;
2. `lsmod | grep oplus_hans` + module refcount + `hans_core_init` in dmesg;
3. `/proc/net/netlink` NETLINK_GENERIC row + `LOOP_BACK` handshake in dmesg;
4. `init.svc.hans=running`, clean `persist.sys.system.abnormalboot`;
5. zero `genl_get_family_id failed`, stable `pidof hans`;
6. ≥10 min with no `FATAL EXCEPTION IN SYSTEM PROCESS: HansMainHandler`, no
   zygote restart, stable `pidof system_server`;
7. KSU: `/system/bin/su -c id` → root;
8. KGSL loaded and responsive;
9. display/audio unchanged.

**Important caveat on the `/proc/net/netlink` check:** this 5.15 tree's
`netlink_native_seq_show()` prints `sk`, numeric `Eth`, `Pid`, `Groups`, … and
**no family-name column**, so a literal `grep oplus_hans` on
`/proc/net/netlink` cannot match even when the family exists (the same is true
of the pre-fix device capture, so that evidence alone was inconclusive). The
checklist therefore requires the NETLINK_GENERIC row *and* uses the daemon's
own successful family resolution — `hans_handler: --> LOOP_BACK` in dmesg plus
`init.svc.hans=running` — as the authoritative family/handshake proof.

## 10. Risks and limits

- **Unsigned module.** `CONFIG_MODULE_SIG=y` but `CONFIG_MODULE_SIG_FORCE` is
  not set, and `CONFIG_MODULE_FORCE_LOAD` is unset; the module loads like the
  already-validated rebuilt `msm_kgsl.ko`, with the usual taint. If dmesg shows
  a signature rejection, stop and report — do not disable verification.
- **Userspace/SELinux assumptions.** The stock OOS `hans` daemon and its
  sepolicy are assumed to permit the genl socket it already uses on stock
  firmware; gate 5 is the direct test.
- **`CONFIG_CFS_BANDWIDTH` off** disables only the optional CPU-control
  reporting; it cannot cause the NPE path (that needs family registration).
- **No device run was performed** (per constraints). The candidate is
  offline-validated only; the runtime checklist is the acceptance test.
- The shared checkout moved HEAD during the review; artefacts and ABI pins are
  recorded by hash so the result is reproducible regardless.

## 11. Constraint compliance

- Offline only: no adb/fastboot/device access, no flashing or partition writes.
- Vendor source tree untouched (`oneplus11_a16/vendor/oplus/kernel/hans` hashes
  recorded in `SHA256SUMS`).
- No other review directory modified.
- Exactly one boot candidate produced; no retry loop.
- No git push.

## 12. Files

```
REPORT.md                     this report
RUNTIME-CHECKLIST.md          single-boot acceptance procedure
validation.json               module validation (19 checks + full CRC table)
pack-validation.json          image packaging validation (19 checks)
SHA256SUMS                    manifest for every deliverable file
build.sh                      exact reproducible build
validate_module.py            module validator
pack_hans.py                  image packer + readback verifier
src/                          patched HANS sources + build output
patches/                      0001 include path/Kbuild, 0002 description
out/oplus_hans.ko             deliverable module
boot-...-hans.img             deliverable boot candidate
logs/                         build logs, modinfo, readelf, hashes, patch re-apply proof
build/                        pristine vendor sources, pack-validation copy
```

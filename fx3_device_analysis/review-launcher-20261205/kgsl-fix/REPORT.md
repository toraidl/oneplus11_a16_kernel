# PEDM00 GPU_COMMAND aggregate-list compatibility candidate

## Short summary

Implemented the reviewed option-A compatibility fix in an isolated E5D9 KGSL
copy, rebuilt `msm_kgsl.ko`, passed the module ABI comparison and all 21 host
red/green vectors, and packed a KernelSU v3.2.2 boot candidate whose only CPIO
payload delta is `lib/modules/5.15/msm_kgsl.ko`. No device access, flashing,
adb/fastboot operation, partition write, source-of-truth tree edit, or kernel
Image rebuild was performed.

- Candidate module: `msm_kgsl.ko`  
  SHA-256 `a688a05500fd431da5f3591917ac2cdc2e6fcbb6166a3d37f716e1afc476bf1b`  
  size 39,901,592 bytes, build ID `daebbdfb3d0d243359d771a0a77c8c40b5171811`
- Candidate boot image: `boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix.img`  
  SHA-256 `31bff422c55f3921ff2448d2560fef0159e3ad678aadc776780f53584d0318e2`  
  size 98,844,672 bytes (cap 100,663,296; +4,096 bytes vs the KSU base)
- Exact boot command, temporary boot only and never flash:

```sh
fastboot boot /home/bruce/kernel_build/fx3_device_analysis/review-launcher-20261205/kgsl-fix/boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix.img
```

## Provenance

- Authoritative plan: `/home/bruce/kernel_build/fx3_device_analysis/review-launcher-20261205/KGSL-ABI-PLAN.md`
- Producing E5D9 recipe recreated from:
  - pristine graphics source `/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/graphics-kernel`
  - E5BT patches 0001-0004 and E5D9 patches 0006-0011, applied only inside this deliverable's `work/baseline-graphics-kernel` / `work/graphics-kernel`
  - new local patch `patches/0012-kgsl-pedm00-gpu-command-aggregate-list.patch`
- Toolchain: `/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e`
- Frozen kernel output copied into this workspace from `/home/bruce/kernel_build/fx3_device_analysis/review-e5av-hwc-first-commit-20261202/work/vendor-out`
- Provider symbols: r47 `qcom-scm.Module.symvers`, `qseecom.Module.symvers`, E5D8-derived `provider-peers.symvers`, and E5BT secure-buffer `Module.symvers`
- Baseline module identity was re-verified before comparison: SHA-256 `d6a9bd8f1d2e596a3a5d16329d7ab47cf63512fd47ca163d983b35b3cb19a1b0`, build ID `4f0b5fb0336d058f2a4481bf1af02d7a09b93990`
- KSU base identity: `boot-stage13-touch-neon4-ksu-v3.2.2.img` SHA-256 `71340eb8bffc56eb0682dd0f94b85294967391ea100938846abd0252972bd33b`, 98,840,576 bytes; embedded Image SHA-256 `6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5`

Only `msm_kgsl.ko` was copied forward as the rebuilt artifact and packed. The
kernel Image, DTB and every other ramdisk member are byte-carried, not rebuilt.

## What changed

`kgsl_ioctl_gpu_command()` now derives kernel-local effective element sizes
after the existing input-type and owner checks. The compile-time switch is
`PEDM00_KGSL_GPU_COMMAND_AGGREGATE_LIST_COMPAT=1`, added in the isolated
`Kbuild` only for this PEDM00 compatibility build.

The admitted compatibility forms are exactly:

- command objects: `numcmds > 1 && cmdsize == numcmds * 32`
- memory objects: `numobjs > 1 && objsize == numobjs * 32`
- syncpoints: `numsyncs > 1 && syncsize == numsyncs * 24`

Multiplication is widened to 64 bits. When a form matches, the existing parser
is called with the native fixed element size (32/32/24). The user-visible
outer `kgsl_gpu_command` record is not rewritten, so copy-out preserves the
advertised aggregate sizes. Count-zero, single-element, marker, native-size,
ordinary extensible-size, near-miss and malformed inputs remain on their
existing paths. `GPU_AUX_COMMAND`, `kgsl_drawobj.c`, `kgsl_ioctl.c` and
`kgsl_compat.c` are unchanged; there is no new UAPI, translation array,
user-pointer rewrite, generic clamp, early return, forced signal or timeout.

Known documented collision, inherited from the reviewed plan: because the
64-byte ioctl does not tag the size convention, a hypothetical future native
extensible element exactly `count * current_element_size` bytes long is
indistinguishable from the stock aggregate form and is admitted in this
PEDM00-scoped build.

## Offline validation result

`validation.json` is the machine-readable aggregate and is `PASS`.

### Module ABI

`module-abi.json` is `PASS`:

- vermagic unchanged: `5.15.197-g8b939bbf6d30-dirty SMP preempt mod_unload modversions aarch64`
- dependencies unchanged: `qcom_iommu_util,qcom-scm,cmd-db,clk-qcom,socinfo,mdt_loader,secure_buffer,mem_buf_dev`
- imported symbol versions: 475 baseline vs 475 candidate, same names and CRCs; no additions, removals or CRC changes
- undefined symbols: 474 vs 474, exact set match
- exports and export CRCs unchanged
- `.gnu.linkonce.this_module` remains 960 bytes
- MODPOST outputs retained in `modpost/`, including `Module.symvers`, `modules.order`, `msm_kgsl.mod`, `msm_kgsl.mod.c` and `msm_kgsl.ko.cmd`
- no compiler warning or error lines in `logs/build-modules.log`

### Host red/green vectors

`host-vectors/results.json` is `PASS`, 21/21. The LP64 host model uses the
actual E5D9 UAPI header for layout/ioctl assertions, real `mmap`/`mprotect`
guard pages, signal-catching byte copies, the E5D9 list strides and the
relevant `copy_struct_from_user()` semantics. It is a host model, not kernel
execution. Valid payload cases stop at parser/copy validation and use a queue
stub; dma-fence, context-event, reclaim and hardware queueing are not
instantiated.

Covered vectors include:

- two populated command, memory-object and syncpoint elements with stock aggregate sizes: baseline returns `-EFAULT` before queueing; candidate accepts, queues once and copies elements as 32/32 and 24/24
- the same lists with native sizes: baseline and candidate both accept
- mixed aggregate/native lengths, zero entries, single entries and marker handling
- exact near-miss sizes 63/65 and an ordinary zero-extended size-40 native form: no unintended admission or behavior change
- count-over-limit rejection and widened-product overflow metadata (`2^32` does not wrap to zero in the admission test)
- invalid list pointers, null list pointers, invalid command/memory flags, invalid syncpoint type and invalid nested payload size
- guard-page end placement for all three aggregate input lists: candidate reads no bytes outside the actual arrays and copies only the actual elements
- fixed-width 32-bit compat path model uses the same unchanged GPU_COMMAND handler; source checks also prove the native/compat tables are byte-identical to E5D9
- copy-out fault independence: after a valid candidate submission is queued once, a read-only outer copy-out page returns `-EFAULT` with the original timestamp unpublished and no duplicate submit

For the aggregate stock shape, the baseline model records raw `-E2BIG` in the
sync parser before the KGSL list loop's existing normalization to `-EFAULT`,
matching the reviewed failure mechanism.

### Image readback

`pack-validation.json` is `PASS`:

- output image 98,844,672 bytes, below the 100,663,296-byte cap
- boot header differences only at ramdisk-size bytes 16-17 (the remaining bytes of that little-endian field are unchanged zeroes)
- kernel Image byte-identical to the verified KSU base
- DTB byte-identical
- bootconfig footer and payload byte-identical
- second and recovery-DTBO sections remain empty
- CPIO member order exact: 157 records before and after
- unrelated CPIO records are byte-identical; metadata is unchanged except the replacement module's file size field
- the only payload difference is `lib/modules/5.15/msm_kgsl.ko`, and its readback exactly equals the rebuilt candidate module
- no fallback to the touch-neon4 base was needed; the verified KernelSU base packed safely

## Runtime checklist for the coordinator/device owner

This package is offline-gated only. On the approved rooted KSU boot, check at
minimum:

1. GPU_COMMAND errno-14 records are gone for multi-element stock submissions in the same launcher/MMS workload.
2. The same context shows a successful producer ioctl, publishes the requested timestamp, and queues/retires that timestamp.
3. Waits on the same context are bounded; investigate any remaining long wait's own producer return and timestamp handling rather than inferring success from absence of logcat errno 14.
4. Normal/native-size submissions and malformed/error paths retain their baseline behavior.
5. Touch input, audio, KernelSU root and the watchdog show no regression.
6. Preserve first-run trace evidence before clearing or reusing any capture state.

## Artifacts

- `patches/0012-kgsl-pedm00-gpu-command-aggregate-list.patch` — exact source diff
- `build-modules.sh` — reproducible isolated rebuild script
- `msm_kgsl.ko` — rebuilt module artifact
- `boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix.img` — candidate boot image
- `validation.json` — aggregate machine validation
- `module-abi.json` — ABI comparison evidence
- `host-vectors/` — host harness, raw output and evaluated results
- `pack-validation.json` — boot image/CPIO readback evidence
- `modpost/` — retained MODPOST products
- `SHA256SUMS` — artifact manifest

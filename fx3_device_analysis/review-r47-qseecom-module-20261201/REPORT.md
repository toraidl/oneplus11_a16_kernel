# r47m: QSEECOM/ION as a module on the vendor SCM module (rank 1 / option C), offline candidate

Status: **offline candidate built and gated; not booted.** This report claims no runtime success. No device, adb, fastboot, flash or device write was used. The r38 tree, the vendor trees, K (`r47-kernel-work/kernel`) and the main repository were not modified, and nothing was committed or pushed.

Candidate: [r47m.img](/home/bruce/kernel_build/fx3_device_analysis/review-r47-qseecom-module-20261201/r47m.img) `a6b6fca8…`.

- Kernel: `Image-r47m` `e1b813fd…`, banner `#8 SMP PREEMPT Tue Dec 1 23:40:48 CST 2026`.
- Initramfs: `initramfs-r47m.cpio.gz` `9a072389…`.
- DTB: original `dtb-v3e-qos.dtb` `f7686af1…`, byte-identical, compatible `qcom,scm`.
- Cmdline: r38/r46 `cmdline.txt` `7c6b20a4…`.

Commands and hashes are in [BUILD.md](/home/bruce/kernel_build/fx3_device_analysis/review-r47-qseecom-module-20261201/BUILD.md). Evidence is in [verification.txt](/home/bruce/kernel_build/fx3_device_analysis/review-r47-qseecom-module-20261201/verification.txt).

## 1. What changed relative to r46

| Component | r46 | r47m |
|---|---|---|
| Kernel source/config | r38 tree, `.config` `2fd02f99` | **identical** source and `.config`; relinked with `KBUILD_BUILD_VERSION=8` for a distinct banner. `CONFIG_QCOM_SCM` not set, no QSEECOM Kconfig, `Module.symvers` identical (`b728e000`) |
| `qcom-scm.ko` | 8eefb6e0 (M) | `55a3cfd9`: M plus `patches/0001` (DT-less bridge parameter, default off) |
| `qseecom.ko` | — | new, `d8f9b6ee`, built from series 0002–0004 ported onto the vendor SCM module |
| `modules.load` | 50 entries | +`qseecom.ko` as entry 51, after `qcom-scm.ko` (18), `secure_buffer.ko` (19) … `dwc3-msm.ko` (50) |
| `modules.dep` / `.alias` | | +`qseecom.ko: qcom-scm.ko`; +2 `of:…qcom,qseecom` aliases |
| `modules.options` | `qcom-scm download_mode=0 diag_skip_dload_query=1 diag_skip_kexec_poweroff_actions=1` | same + `fx3_shmbridge_nodt=1` |
| init / helper / collector / other 49 modules | | byte-identical (69 of 74 cpio records unchanged) |

Patches 0001, 0005, 0006 and 0007 of the r47 series are **not** in the kernel:

- 0001 and 0006 are the built-in SCM transport and bridge.
- 0005 is a fix to the dropped built-in bridge.
- 0007's userspace dispatch markers live in the qseecom transport, not in SCM. They are re-implemented inside `qseecom.ko`.

K still contains Sol's 23:05 built-in approach. It was deliberately left untouched as evidence; the candidate tree is a fresh copy of the r38 baseline (`review-r47-qseecom-module-20261201/kernel`).

## 2. qseecom.ko port (patches/0002 delta, patches/0003 full source)

- **Transport.** `scm_call2_noretry(fnid, &scm_desc)` becomes `qcom_scm_qseecom_call(fnid, &qseecom_scm_desc, false)`, the vendor module's export at M `qcom_scm.c:2887-2920`. That call decodes the owner/svc/cmd fields, uses STD SMC64 via `qcom_scm_call_noretry`, copies `ret[0..2]` from `a1..a3`, and spills arguments beyond 4 into bridge memory when the bridge is enabled.
  - The qseecom-side bounded EBUSY loop (67 × 30 ms, `app_lock` yield) is unchanged.
  - Error codes are re-mapped to vendor 4.19 values: M maps TZ status −1 to `-EIO` and −4 to `-EOPNOTSUPP`, while 4.19 `scm_remap_error` used `-EOPNOTSUPP` and `-EINVAL`. The wrapper restores 4.19's values, so the `REGISTER_LISTENER_SMCINVOKE` → legacy `REGISTER_LISTENER` fallback keeps vendor semantics.
- **Shared memory.** All TZ buffers come from M's default bridge pool through `qtee_shmbridge_allocate_shm`.
  - The built-in `__dma_flush_area` and `__dma_unmap_area` are not exported. They are replaced by M's `qtee_shmbridge_flush_shm_buf` and `qtee_shmbridge_inv_shm_buf` on the same `qtee_shm`. These are a dma-direct clean to PoC before the SMC and an invalidate after it, on the bridge pdev.
  - The 3 reserved CMA regions (`qseecom_region`, `qseecom_ta_region`, `user_contig_region`) are registered as bridges with VMID_HLOS RW, as in the series.
- **ION/CMA heaps.** The code is unchanged except for one check: `cma_get_base`/`cma_get_size` are not exported by this trimmed kernel. The replacement requires `rmem->priv` to be a registered CMA area (`cma_for_each_area`) whose name equals the reserved-memory node name, which `rmem_cma_setup()` guarantees.
- **Probe gating.** The probe returns `-EPROBE_DEFER` unless `qcom_scm_is_available()` is true and a test allocation from the default bridge pool succeeds. Without the pool every TZ buffer allocation would fail, so `/dev/qseecom` is then not published.
- **Logs.** The probe logs `using vendor SCM module, shmbridge enabled=%d`, the QSEE version, whitelist and reentrancy, and an explicit error for each setup step.
- **Unload.** `module_exit` and `.remove` are removed. The dma-buf heaps cannot be unregistered, so the module is permanent and `suppress_bind_attrs` stays set.
- **Load failure behaviour.** `module_init` only registers the platform driver, so a probe failure or deferral does **not** fail `insmod`. This matters because first-stage init treats any insmod failure as fatal.

## 3. Bridge option chosen: (i), rebuilt qcom-scm.ko with `fx3_shmbridge_nodt`

The bridge has a single owner: M's `qtee_shmbridge` code, inside `qcom-scm.ko`. `qseecom.ko` only consumes the bridge.

`patches/0001` (`qtee_shmbridge.c` only) adds a bool parameter, `fx3_shmbridge_nodt` (0444, default 0). With the parameter at its default, the r46 behaviour is unchanged. When it is set, `qtee_shmbridge_driver_init()` does the following after registering the driver:

1. Checks for a `qcom,tee-shared-memory-bridge` DT node. If one exists, it logs that and does nothing more.
2. If `__scm` is not probed, it logs an error and does nothing. This guards the `__scm->dev` dereference in `qcom_scm_enable_shm_bridge()`.
3. Otherwise it registers a node-less `shared_memory_bridge` platform device. That device binds by name through `platform_match` and probes synchronously.
4. It logs `FX3 shmbridge nodt: enabled=%d pool=%d`.

NULL `of_node` paths in M's init (M `qtee_shmbridge.c:107-120,451-481`), reviewed:

- `of_property_read_bool(NULL, …)` returns false, so the code sees no `disable-shmbridge-support` and no `support-hypervisor`.
- `of_property_read_u32(NULL, …)` fails, so the default bridge size of 4 MiB is used.
- `platform_device_alloc` sets 32-bit DMA masks, and the probe raises them to 64-bit. With no `of_node` there is no `of_dma_configure`, so mapping is dma-direct and non-coherent and `paddr` is the physical address. This matches 4.19's `virt_to_phys`.
- The registration is HLOS RW with `ns_vmid_num=1`, identical to vendor 4.19 `qtee_shmbridge_init`.

Two deliberate deviations, both in the nodt path only:

- **The M-only `scm_mem_protection_init_do()` call is skipped** (RTIC `TZ_HLOS_NOTIFY_CORE_KERNEL_BOOTUP`). Vendor 4.19's bridge init does not make this call; 4.19 only makes it under `CONFIG_QCOM_QHEE_ENABLE_MEM_PROTECTION`. Issuing it from a 5.15 module would arm hypervisor kernel protection, and that has never been exercised.
- **A pre-existing M bug is fixed.** On the failure path after the pool was created, `gen_pool_destroy()` left `default_bridge.genpool` dangling. The pointer is now set to NULL, and `qtee_shmbridge_allocate_shm()` returns `-ENODEV` while there is no pool. This path was unreachable in r46 (the bridge never probed) but is reachable with nodt.

The bridge is enabled at `qcom-scm.ko` load time (~0.94 s), before `secure_buffer`/`ufs_qcom`/`crypto-qti-tz`. That is the closest available match to vendor 4.19, which enables it at `early_initcall`, before ICE and UFS.

Exported symbol CRCs are unchanged, so every r46 importer still matches. Only three imports were added, and their CRCs equal the r38 kernel's.

## 4. Offline gate result (verification.txt §1–2)

`tools/offline-gate.py` reads the ramdisk back out of `r47m.img` and checks it against the deliverable vmlinux:

| Gate | Result |
|---|---|
| 1. module `__ksymtab` ∩ vmlinux `__ksymtab`; module ∩ module | **0; 0** |
| 2. module name ∈ `modules.builtin` ∪ built-in `module_param` prefixes (388 params, 127 prefixes) | **0** |
| 3. `.gnu.linkonce.this_module` ≠ 960 or vermagic flags ≠ kernel | **0** (51 modules) |
| 4. `__versions` CRC vs vmlinux/exporting module | 2718 entries, **0 mismatch, 0 unresolved** |
| 5. undefined symbol not exported by vmlinux or the dep closure; load order before deps | **0 / 0 / 0** |
| 6. `modules.options` parameter unknown to its module | **0** |

- **GKI protection.** `MODULE_SIG_PROTECT`: both `gki_module_protected.h` and `gki_module_exported.h` are empty, so being unsigned (as all r46 modules are) carries no restriction.
- **Controls.** r46.img against the r38 vmlinux gives PASS. The r46 initramfs against K's current vmlinux (Sol #12, `CONFIG_QCOM_SCM=y`) gives FAIL on gate 2 (`qcom_scm`).
- **Banners.** The Image banner equals the payload banner (`#8 … 23:40:48 CST 2026`), which differs from r46's `#5 … 16:21:32`.

**Correction to the root-cause mechanism in `review-r47-scm-opus-20261201/REPORT.md` §5.** This kernel has `CONFIG_TRIM_UNUSED_KSYMS=y`, so built-in `qcom_scm`/`qtee_shmbridge` symbols that are not on the GKI ABI list are **not exported**. K's vmlinux has `qcom_scm_is_available` as a `T` symbol with no `__ksymtab_` entry, which is why gate 1 finds 0 collisions there and not 36. The failure still happens, through the second path that report named. The built-in `qcom_scm.download_mode` parameter creates `/sys/module/qcom_scm`, so `mod_sysfs_init()` rejects `qcom-scm.ko` with "module is already loaded" (`-EINVAL`, r38 `kernel/module.c:1874-1876`), and the strict first-stage init still fails at ~0.94 s. Both the rank-1 conclusion and this fix are unaffected; gate 2 is the check that catches it. The 87eb3703 vmlinux is no longer available, so this was confirmed on Sol's #12 build with the same `.config` lines.

## 5. ABI and risks

- **Kernel identity.** The source and config are identical, and `Module.symvers` is byte-identical. The vdso disassembly is identical and the System.map symbol set is identical. The relink changed `.rodata` layout (kheaders grew by 1984 bytes), and with it addresses. This kernel has not been booted. The same applies to every relink, r38→r39 included.
- **Interrupted re-entry.** M re-enters with `a0=1`, the original x1–x5 and the returned x6. Vendor 4.19 feeds back all returned registers. If listener or TA calls report `QSEOS_RESULT_INCOMPLETE` loops or hang, this is the first suspect.
- **The bridge is now on for everything.** M's `__scm_smc_call` uses bridge shm for calls with more than 4 arguments, and TZ may then enforce bridged buffers for ICE/secure-buffer/hyp-assign. This is the native vendor condition, but it is new on 5.15.
  - If the run shows UFS, ICE or `secure_buffer` regressions before 2 s, drop `fx3_shmbridge_nodt=1` from `modules.options`. That restores r46 behaviour exactly, because the parameter defaults to off. `qseecom.ko` then defers and does not publish `/dev/qseecom`.
- **Bridge enable/create failure.** M keeps the pool (`enabled=0 pool=1`) and `qseecom.ko` runs in non-bridge mode, as vendor 4.19 does.
- **Error-code remap.** −9 (vendor `SCM_ENOMEM`) becomes `-EINVAL` under M rather than `-ENOMEM`. No qseecom path branches on `-ENOMEM`.
- **New SMCs in the boot path.** All are bounded and none are atomic:
  - From `qcom-scm.ko`: bridge `ENABLE` `0x42000C1C` and `CREATE` `0x42000C1E` (4 MiB default).
  - From `qseecom.ko` probe: `INFO` feature queries `0x42000603` (feature 10 and the whitelist feature), then 3 × `CREATE` for the CMA regions.
  - An SMC that never returns would hang first-stage init before `dwc3-msm` is up (the qcom-scm case) or just after it (the qseecom case). The reserve5 logger is open from ~1.34 s, so a qseecom-probe hang would leave a tail; a bridge-enable hang at ~0.94 s would not.
- **Compat ioctl.** It still returns `-ENOTTY`, as in the series, so 32-bit clients are unsupported.
- **Module ABI drift.** `qcom-scm.ko` is a rebuild. It is pinned to `55a3cfd9`, and the unchanged-source rebuild proves the build env reproduces 8eefb6e0's code and data sections exactly.

## 6. First runtime checkpoints for the later authorized run

Attribute the run only if the tail banner is `#8 SMP PREEMPT Tue Dec 1 23:40:48 CST 2026`. Then, in order:

1. ~0.94 s:
   - `init: Loading module /lib/modules/5.15/qcom-scm.ko with args "download_mode=0 diag_skip_dload_query=1 diag_skip_kexec_poweroff_actions=1 fx3_shmbridge_nodt=1"`
   - `qcom-scm: __get_convention: qcom_scm: convention: smc arm 64`
   - `shmbridge is enabled`, the `qtee shmbridge registered default bridge with size 4194304 bytes` line, `FX3 shmbridge nodt: default bridge registered, mem protection call skipped`, and `FX3 shmbridge nodt: enabled=1 pool=1`
   - `Loaded kernel module …/qcom-scm.ko`
   - If you see `Failed to enable shmbridge` and `enabled=0 pool=1` instead, the bridge was refused but the boot continues.
2. `secure_buffer.ko` and `ufs_qcom.ko` load as in r46, and `SDF17_SEEN`/`RESV5_OPEN_OK` appear at ~1.34 s.
3. ~1.65 s, after `dwc3-msm.ko`:
   - `Loading module /lib/modules/5.15/qseecom.ko`
   - `qseecom … using vendor SCM module, shmbridge enabled=1`
   - `QSEECOM: qseecom_init_control: QSEE version=0x… whitelist=… reentrancy=2`
   - `Loaded kernel module …/qseecom.ko`
   - Any `QSEE … failed` line names the failing step.
4. `/dev/qseecom` and `/dev/ion` exist. `FX3COL stat /dev/qseecom` succeeds at 6, 13 and 25 s, not `lstat_errno=2`. `qseecomd.rc`'s `wait /dev/qseecom` (~4.7 s) does not time out.
5. `init.svc.vendor.qseecomd=running` at 13 and 25 s, with no restart churn.
6. By 25 s: `QSEECOM: qseecom_scm_call2_locked: first listener registration SCM attempt comm=qseecomd fnid=0x…`. A later `first listener response SCM attempt` line shows a listener dispatch round-trip. The TA lookup/send markers appear only if a client uses them.
7. reserve5 shows ≥5000 records and `collector_done=1`.

If the device resets in under 2 s with a zero tail, the qcom-scm bridge enable is the first suspect. Preserve that capture, then rerun once with `fx3_shmbridge_nodt` removed (one reviewed run per image).

## 7. Deliverables

- `Image-r47m`, `qcom-scm.ko`, `qseecom.ko`, `initramfs-r47m.cpio.gz`, `r47m.img` (binaries, git-ignored, hash-pinned in `SHA256SUMS`).
- `patches/`:
  - `0001-qcom-scm-fx3-shmbridge-nodt.patch`: a diff against M only. The vendor source itself is not included.
  - `0002-qseecom-module-delta-vs-series-0002-0004.patch` and `0003-qseecom-module-full-source.patch`.
  - `0004-initramfs-r47m-module-lists.patch` and `initramfs-spec.json`.
- `initramfs-lists/`, `qcom-scm.Module.symvers`, `qseecom.Module.symvers`, `logs/`.
- `tools/`: `edit-initramfs.py`, `verify-boot.py`, `offline-gate.py`, `secsum.py`, `vdsocmp.py`.
- `gate-*.txt`, `payload-readback.txt`, `verification.txt`, `BUILD.md`, `SHA256SUMS`.
- `kernel/` and `work/` are build trees (git-ignored). `work/` holds the copied M source and Kbuild env; keep it out of the main-repo commit.

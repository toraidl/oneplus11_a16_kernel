# Find X3 Goodix `TA DEAD` fix — QSEECOM modified-command buffer mapping

Date: 2026-12-07
Target: OPPO Find X3 PEDM00 / OP4E5D (project 20061), SM8250 Kona,
Linux `5.15.197-o-g5f6c469e916c-dirty`, SELinux Enforcing
(`fx3sel.permissive=0`), device `7f95dee9`.
Scope: offline analysis, module rebuild and ABI verification only. No ADB, no
fastboot, no insmod, no flashing, no device access was performed here.

---

## 1. Result

`QSEECOM_send_modified_cmd` returns `-EPERM` (`errno = 1`) because the QSEECOM
shim maps **every** modified-command buffer with `dma_buf_vmap()`, and the
Goodix HAL passes the 4 MiB `qcom,secure-cdsp` SPSS carveout as an
`ifd_data[]` entry. That carveout is exported with static permissions for
`VMID_CP_CDSP` only, so `qcom_sg_vmap()` rejects the HLOS vmap with `-EPERM`
(`drivers/dma-buf/heaps/qcom_sg_ops.c:478-480`). The TA itself is healthy and
loaded; only the buffer mapping fails, and the HAL reports it as `TA DEAD`.

The fix keeps the physical-address mapping (which the secure world needs) but
skips the HLOS CPU mapping for modified-command buffers, matching what the
vendor 4.19 driver did with `ion_phys()`. One file changes
(`src/qseecom/qseecom_dev.c`): +27/−7 lines, of which 8 are new logic and 14
are the explanatory comment. No new kernel symbols.

Deliverable: `out/qseecom.ko`, SHA-256
`8e2c5d733d1cdd02b392e2678cfe7bdd4d0b529d40bded39ca9cde3a2c9766ce`,
exact vermagic, `__cfi_check` present, 0 unresolved imports, 0 CRC mismatches,
import set byte-identical to the boot-27 module it replaces.

Two secondary findings are documented in sections 9 and 10: the
`qsee_ion_ioctl: cmd=0xc0044901 -> ENOTTY` line is a legacy `ION_IOC_FREE`
(off the crash path), and the `oplus.optical.goodix.fp` property denial needs a
one-line `system_ext` `property_contexts` change (not a vendor override).

---

## 2. Live failure sequence, mapped to code

Capture: `bringup-20261207/diag-20261207-1407/fingerprint_hal.txt`
(boot-27 enforcing + `vendor-5.15-enforcing.img`).

| # | Live event | Kernel/userspace path |
|---|---|---|
| 1 | `/dev/goodix_fp` opens, `irq = 529`, LDO on, `GF_IOC_RESET` | `goodix_optical_fp.ko` |
| 2 | `qsee_ion_allocate: mask=0x4000 flags=0xa0000000 size=4194304 heap=qcom,secure-cdsp` | HAL `IonMemory::carveoutIonMemalloc(0x400000)` → shim `ION_IOC_ALLOC` → `dma_heap_find("qcom,secure-cdsp")` (`qseecom_mem.c:652-684`) |
| 3 | `Loaded image: APP id = 630` | `QSEOS_APP_START` → `TZ_OS_APP_START_ID` (`qseecom_dev.c:1236-1293`) |
| 4 | `QSEECom_get_handle sb_length = 0x1000` | `QSEECOM_IOCTL_SET_MEM_PARAM_REQ` on the 12.5 MiB `qsecom_ta` buffer |
| 5 | `Error::send modified command ioctl failed wtih ret = -1, errno = 1` | `QSEECOM_IOCTL_SEND_MODFD_CMD_64_REQ` → `qseecom_send_modfd_cmd()` → `qseecom_patch_modfd()` → `qseecom_dmabuf_map(fd, buf, …)` → `dma_buf_vmap()` → `qcom_sg_vmap()` → `-EPERM` |
| 6 | `[CaEntry]: [sendCommand] QSEECom_send_modified_cmd failed, ret=-1` | HAL |
| 7 | `[GF_HAL][HalContext]: [invokeCommand] TA DEAD` | HAL |
| 8 | retry ×5, then `reinit times large thant: 5 … exit!` | HAL |

The HAL side is confirmed by the archived disassembly
(`fp-ion-fix/evidence/HAL_ION_DISASSEMBLY.txt`): `goodix::CaEntry::sendCommand`
@ `0x144354` allocates the 4 MiB SPSS buffer and then calls
`QSEECom_send_modified_cmd`, i.e. the freshly allocated secure carveout is the
`ifd_data[]` entry of the failing ioctl.

Because `qseecom_dmabuf_map()` runs `get → attach → map_attachment →
validate_contiguous → get_flags → begin_cpu_access → vmap` in that order
(`src/qseecom/qseecom_dev.c:481-541`), and the failure is `-EPERM` rather than
`-EINVAL`/`-ENODEV`/`-EOPNOTSUPP`, every earlier step succeeded. `-EPERM` has
exactly one producer in that chain.

---

## 3. Root cause

Three layers combine:

1. **The heap is CDSP-only by design.** `qcom_dma_heap_probe.ko` creates the
   `qcom,secure-cdsp` buffer with

   ```c
   int vmid = VMID_CP_CDSP;
   int perms = msm_secure_get_vmid_perms(VMID_CP_CDSP);
   …
   buffer->vmperm = mem_buf_vmperm_alloc_staticvm(&buffer->sg_table, &vmid, &perms, 1);
   ```

   (`fp-ion-fix/src/qcom_dma_heap_probe/qcom_dma_heap_probe.c:192-193,227-228`).
   The access-control list therefore contains `VMID_CP_CDSP` and nothing else.

2. **`current_vm_perms` is then zero for HLOS.**
   `mem_buf_vmperm_update_state()` sets `current_vm_perms` only for an ACL entry
   whose VMID equals `current_vmid` (`drivers/soc/qcom/mem_buf/mem_buf_dma_buf.c:87-91`),
   and `mem_buf_vmperm_can_vmap()` requires `READ|WRITE` on
   `current_vm_perms` (`mem_buf_dma_buf.c:379-389`,
   documented in `include/linux/mem-buf-exporter.h:111-117`).

3. **The exporter turns that into `-EPERM`.**

   ```c
   static int qcom_sg_vmap(struct dma_buf *dmabuf, struct dma_buf_map *map)
   {
   	…
   	mem_buf_vmperm_pin(buffer->vmperm);
   	if (!mem_buf_vmperm_can_vmap(buffer->vmperm)) {
   		mem_buf_vmperm_unpin(buffer->vmperm);
   		return -EPERM;                       /* line 480 */
   	}
   ```

   (`drivers/dma-buf/heaps/qcom_sg_ops.c:471-481`).

4. **The QSEECOM shim asked for a vmap it never needed.**

   ```c
   ret = dma_buf_begin_cpu_access(out->dmabuf, DMA_BIDIRECTIONAL);
   …
   ret = dma_buf_vmap(out->dmabuf, &out->map);      /* -EPERM here */
   ```

   The modified-command path only needs `buf->phys` and `buf->len` to patch the
   physical address into the command slot (`qseecom_patch_modfd()`), and the
   vendor 4.19 driver likewise used `ion_phys()` and never mapped the buffer
   into the AP.

### Proof against the module that is actually loaded

The live system loads the archived boot-21 provider
`qcom_dma_heaps.ko` (SHA-256 `907681326e55e0d7…`, the module exporting
`qcom_sg_buf_ops` CRC `0x6238fa85`, which `qcom_dma_heap_probe.ko` imports).
Disassembling that binary gives the same code path — see
[`evidence/VENDOR_QCOM_SG_VMAP_EPERM.txt`](evidence/VENDOR_QCOM_SG_VMAP_EPERM.txt):

```
1fe8: bl mem_buf_vmperm_pin
1ff0: bl mem_buf_vmperm_can_vmap
1ff4: tbz w0, #0, 0x2028
…
2028: bl mem_buf_vmperm_unpin
2030: mov w22, #-1                ; -EPERM
```

with `readelf -rW` confirming the call targets
(`R_AARCH64_CALL26 mem_buf_vmperm_can_vmap` at `0x1ff0`). The same binary's
`qcom_sg_dma_buf_begin_cpu_access`/`end_cpu_access` contain no `mov w0, #-1`
at all, so the CPU-access step that runs before `vmap` cannot be the source of
`errno = 1`.

### Why `errno = 1`

`-EPERM` is `1`, and libQSEECom logs the raw `errno` of the failed `ioctl()`.
`-EOPNOTSUPP` (`95`, e.g. the shim's secure-flag rejection),
`-EINVAL` (`22`) and `-ENODEV` (`19`) are all different values and all absent
from the trace. The observed `errno = 1` matches `qcom_sg_vmap()` exactly.

Kernel excerpts are collected verbatim in
[`evidence/KERNEL_EPERM_CHAIN.txt`](evidence/KERNEL_EPERM_CHAIN.txt).

---

## 4. Fix

One file: `src/qseecom/qseecom_dev.c` (the fp-ion-fix shim source, unchanged
elsewhere). Full patch:
[`patches/0001-qseecom-modfd-phys-only.patch`](patches/0001-qseecom-modfd-phys-only.patch).

```diff
 struct qseecom_buf {
 	bool cpu_owned;
+	bool phys_only;
 	struct dma_buf *dmabuf;

-static int qseecom_dmabuf_map(int fd, struct qseecom_buf *out)
+static int qseecom_dmabuf_map(int fd, struct qseecom_buf *out, bool need_vaddr)
 {
 	…
 	ret = qseecom_validate_contiguous(out->sgt, &out->phys, &out->len);
 	if (ret)
 		goto err_unmap;
+	if (!need_vaddr) {
+		out->phys_only = true;
+		return 0;
+	}
 	ret = dma_buf_get_flags(out->dmabuf, &flags);
 	…
```

plus three call-site updates and guards in the cache helpers:

| Call site | Buffer | Mapping |
|---|---|---|
| `qseecom_set_client_mem_param()` | shared buffer (`qsecom_ta`) | `need_vaddr = true` (unchanged) |
| `qseecom_start_app()` | TA image | `need_vaddr = true` (unchanged) |
| `qseecom_register_listener()` | listener buffer | `need_vaddr = true` (unchanged) |
| `qseecom_patch_modfd()` | every `ifd_data[]` fd | `need_vaddr = false` (**new**) |

`qseecom_cache_clean()` / `qseecom_cache_invalidate()` return early for
`phys_only` buffers, so no unbalanced `begin_cpu_access`/`end_cpu_access` is
ever issued for a buffer that was not CPU-mapped.

Why this is the minimal correct change:

* The secure world only consumes physical addresses; `phys`, `len`, the
  contiguity check and the slot patch are untouched. The TA still receives the
  SPSS carveout base address exactly as the vendor driver delivered it.
* The AP-side `vmap` was dead weight on this path: the command and response
  buffers are the caller's shared buffer (copied into a `qtee_shmbridge`
  staging buffer), and the TA status is read from `resp_buf`, not from the
  secure carveout.
* The secure-flag `-EOPNOTSUPP` rejection stays on the CPU-mapped paths only.
  It was never reached for this buffer anyway (`qcom_sg_buf_ops` has no
  `get_flags`, so `dma_buf_get_flags()` returns 0 and the check is a no-op) —
  which is why the failure surfaced as `EPERM` and not `EOPNOTSUPP`.
* `qseecom_send_modfd_resp()` (the listener response path) shares
  `qseecom_patch_modfd()`, so it loses the same latent `-EPERM` failure mode.

Not changed: `qcom_dma_heaps.ko`, `qcom_dma_heap_probe.ko`,
`goodix_optical_fp.ko`, the QSEECOM SCM transport, the app-load/unload paths,
and every error mapping.

---

## 5. Offline build and verification

Reproduction: `./build-modules.sh` in this directory.

* Kernel source: `/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel`
* Pinned output: `/home/bruce/kernel_build/.kernel-sources/e5d9-v8-kernel-out`
* Clang `r450784e`, `ARCH=arm64 LLVM=1 LLVM_IAS=1`, `CONFIG_CFI_CLANG=y`,
  `CONFIG_LTO_CLANG_THIN=y`
* Pinned `vmlinux` SHA-256 prefix `e301aa127094b0c4`
* Release `5.15.197-o-g5f6c469e916c-dirty`

Result (`work/module-abi-verification.txt`, `work/qseecom-build.log`):

| Check | Result |
|---|---|
| Vermagic | `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64` (exact) |
| `__cfi_check` | present, global FUNC |
| Depends | `qcom-scm` (unchanged) |
| Undefined imports | 109, all resolved by kernel built-ins or live provider modules |
| Versioned imports | 110, all CRCs match the pinned `Module.symvers` / provider sets |
| Unresolved symbols / CRC mismatches | 0 |
| Compiler / modpost warnings | none |
| Undefined-symbol set vs boot-27 `qseecom.ko` | identical (no new ABI surface) |
| Shipped-code check | the single `dma_buf_vmap` call is guarded by the `need_vaddr` test; the modfd path branches past it (`evidence/COMPILED_PHYS_ONLY_PATH.txt`) |
| Rebuild determinism | two clean builds produce identical bytes |

```text
8e2c5d733d1cdd02b392e2678cfe7bdd4d0b529d40bded39ca9cde3a2c9766ce  out/qseecom.ko   (890,328 bytes)
d893f228d86ff70316617dde99db3c1a64bf06999afa8c071a2c272e27531bc2  boot-27 qseecom.ko (889,856 bytes)
907681326e55e0d7065830e2f5736a47c827155e456d18c94f827469323c0d4e  qcom_dma_heaps.ko (unchanged provider)
7d3354e3983ca76d707c8acf9b287ae30ef28531a84a8e845af8b461a69e8c25  qcom_dma_heap_probe.ko (unchanged)
```

The patch was also applied to a pristine copy of the base source and compared:
`patches/0001-qseecom-modfd-phys-only.patch` reproduces
`src/qseecom/qseecom_dev.c` byte-for-byte.

---

## 6. Packaging (do not guess the partition)

Per `fx3_device_analysis/MODULE_LAYOUT.md`, `qseecom.ko` is a **first-stage
boot-ramdisk** module, not a vendor module.

* Ramdisk entry: `lib/modules/5.15/qseecom.ko` (present in
  `boot-integrated-28-enforcing.img`, 889,856 bytes today).
* `lib/modules/5.15/modules.load` already lists `qseecom.ko`.
* `lib/modules/5.15/modules.dep` already contains `qseecom.ko: qcom-scm.ko`;
  the rebuilt module exports/imports the same set, so `modules.dep` needs no
  edit (and must not be regenerated carelessly — a mismatch aborts first-stage
  init with `InitFatalReboot: signal 6`).
* The new file is 472 bytes larger; boot-28 has ≈9.98 MB of headroom under the
  100,663,296-byte cap, so a single-entry replacement fits.
* Repack with the same pattern as `boot28/pack-boot28-enforcing.py`: replace
  the one cpio entry, keep kernel/DTB/cmdline/bootconfig footer untouched, and
  assert the new entry digest before writing the image.

Do **not** put this module in `/vendor/lib/modules/5.15/` and do not replace
`qcom_dma_heaps.ko`.

---

## 7. Live test plan for `7f95dee9` (proposed, not executed here)

One reviewed run. Preserve first-run evidence; never overwrite a capture.

### 7.1 Pre-flight (host)

```bash
cd /home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/fp-ta-fix
sha256sum -c SHA256SUMS
modinfo -F vermagic out/qseecom.ko
modinfo -F depends  out/qseecom.ko
modprobe --dump-modversions out/qseecom.ko | wc -l
```

### 7.2 Repack and flash (operator, with approval)

Replace `lib/modules/5.15/qseecom.ko` in the active boot image with
`out/qseecom.ko`, assert `sha256(new_entry) == 8e2c5d73…`, write only the
`boot` partition, and read back the full partition digest. Keep
`vendor-5.15-enforcing.img` (`b0fd5a8b…`) unchanged.

Rollback image: `boot28/boot-integrated-28-enforcing.img`
(`802db247a7b23a16d6d40e386b0aad2a139d076d7ba402e0514ef45619b3857d`) or
`enforcing-fix/boot-integrated-27-enforcing.img` (`5068085c…`).

### 7.3 Capture

```bash
SERIAL=7f95dee9
RUN="fp-ta-fix-$(date -u +%Y%m%dT%H%M%SZ)"; mkdir -p "$RUN"

adb -s $SERIAL shell 'uname -r; grep -E "^(qseecom|qcom_dma_heaps|qcom_dma_heap_probe|secure_buffer|mem_buf_dev|qcom-scm) " /proc/modules; ls -lZ /dev/qseecom /dev/goodix_fp /dev/dma_heap/qcom,secure-cdsp'
adb -s $SERIAL shell su -c dmesg            > "$RUN/dmesg.txt" 2>&1
adb -s $SERIAL logcat -b all -v threadtime -d > "$RUN/logcat.txt"
adb -s $SERIAL shell dumpsys fingerprint     > "$RUN/fingerprint.txt" 2>&1
```

### 7.4 Gates

Pass requires **all** of:

1. `grep -c 'send modified command ioctl failed' "$RUN/logcat.txt"` → `0`.
2. `grep -c 'TA DEAD' "$RUN/logcat.txt"` → `0`.
3. `grep -c 'reinit times large thant' "$RUN/logcat.txt"` → `0`.
4. `grep 'qsee_ion_allocate: mask=0x4000 .*heap=qcom,secure-cdsp' "$RUN/dmesg.txt"`
   present and **without** `err=`.
5. `dumpsys fingerprint` shows the HAL service bound and no `HAL died` /
   `restarting` loop.
6. No display regression:
   `grep -E 'dma_buf_map_attachment failure|msm_gem_prime_import' "$RUN/dmesg.txt"`
   → empty (this is why the provider itself was not rebuilt).
7. No new `avc: denied` line whose `scontext` is
   `u:r:hal_fingerprint_oplus:s0`.

If gate 1 fails with a *different* errno, capture the value: `95` would mean a
secure-flag rejection, `22` a TZ/QSEOS result (invalid app id or argument), and
`19` a missing heap.

Only after the gates pass: open Settings → fingerprint, verify the sensor
reports ready, then enrollment and one unlock. Do not enroll before the gates
pass.

---

## 8. What the fix does not claim

* It does not prove the SPSS/Goodix TA accepts the carveout address, the CDSP
  hyp-assignment state, or that enrollment works. Those are secure-world
  behaviours that only the live run can show.
* It does not prove the HAL's `app_id` bookkeeping. The capture shows
  `App is already loaded QSEE and app id = 1` before a shutdown of app `1`
  while the freshly loaded TA ids are 629/630/631; the shim unloads by its own
  `data->app_id`, so the value is a userspace handle field, and the loop is
  fully explained by the failing send. If a later trace shows an ioctl failing
  with `-EBUSY`/`-ENOENT` from `qseecom_unload_app_locked()`, that separate
  bookkeeping question becomes worth a dedicated review.

---

## 9. `qsee_ion_ioctl: cmd=0xc0044901 -> ENOTTY`

`0xc0044901` = `_IOWR('I', 1, 4 bytes)` = **`ION_IOC_FREE`**
(`struct ion_handle_data { __s32 handle; }`). It is *not* `ION_IOC_ABI_VERSION`
(nr 9) and not `ION_IOC_HEAP_QUERY` (nr 8, `0xc0184908` in this ABI).

The shim implements only `ION_IOC_ALLOC` (`0xc0184900`, 24-byte fd-returning
allocation struct) and `ION_IOC_HEAP_QUERY`, and answers everything else with
`-ENOTTY` (`src/qseecom/qseecom_mem.c:803-817`). Since ALLOC hands back a
dma-buf file descriptor, buffer lifetime is the descriptor; a missing
`ION_IOC_FREE` cannot leak driver state, and the dma-buf is released when the
descriptor is closed.

Both occurrences are at t=441.5 s and t=441.7 s, *before* the first successful
`/dev/goodix_fp` open at t=442.914 s, and the TA-dead retry burst at
t=443.2–443.5 s emits none. It is not on the crash path and is intentionally
left unimplemented. Details:
[`evidence/ION_FREE_IOCTL_DECODE.txt`](evidence/ION_FREE_IOCTL_DECODE.txt).

---

## 10. `oplus.optical.goodix.fp` property denial

```text
Unable to set property 'oplus.optical.goodix.fp' from uid:1000 gid:1000 pid:22306:
SELinux permission check failed (source_context=u:r:hal_fingerprint_oplus:s0,
target_context=u:object_r:exported_system_prop:s0)
```

Cause: `system_ext/etc/selinux/system_ext_property_contexts:1179` labels the
property `exported_system_prop`, but the loaded vendor policy grants
`hal_fingerprint_oplus` exactly one writable property type:

```text
vendor/etc/selinux/vendor_sepolicy.cil:6077,9666
  (allow hal_fingerprint_oplus oppo_fingerprint_prop_30_0 (property_service (set)))
```

No `set` grant on `exported_system_prop` exists for that domain, so the write
can never succeed with the current label.

Fix — change the existing entry (patch
[`patches/0002-system-ext-fp-prop-context.patch`](patches/0002-system-ext-fp-prop-context.patch)):

```diff
-oplus.optical.goodix.fp    u:object_r:exported_system_prop:s0
+oplus.optical.goodix.fp    u:object_r:oppo_fingerprint_prop:s0
```

in `/home/bruce/coloros_port/build/portrom/images/system_ext/etc/selinux/system_ext_property_contexts`,
then rebuild and flash the `system_ext` image. No policy recompile is needed:
`oppo_fingerprint_prop` already exists in the merged policy and is already used
for the neighbouring fingerprint properties in the same file
(`system_ext_property_contexts:1489-1520`).

Why **not** a `vendor_property_contexts` override: init loads
`plat → system_ext → vendor → product → odm` and the trie builder rejects a
second *exact* name with `Duplicate exact match detected for '<name>'`
(`libpropertyinfoserializer/trie_builder.cpp`), so an identical vendor line
does not override anything — it breaks `BuildTrie`. A prefix line cannot win
either, because an exact match always beats a prefix. Details and the init
order reference: [`evidence/PROPERTY_CONTEXT_DENIAL.txt`](evidence/PROPERTY_CONTEXT_DENIAL.txt).

Impact: cosmetic for this bug. The denial appears once per HAL process start
(two in the capture) while the TA loop runs five to six times in 952 ms; the
HAL proceeds. It is still worth fixing because consumers such as
FingerprintService read that "ready" property.

---

## 11. Deliverables

| Path | Contents |
|---|---|
| `out/qseecom.ko` | rebuilt module, `8e2c5d73…` |
| `patches/0001-qseecom-modfd-phys-only.patch` | the kernel fix |
| `patches/0002-system-ext-fp-prop-context.patch` | property label fix (system_ext image) |
| `src/qseecom/` | patched shim source (`qseecom_dev.c`, `qseecom_mem.c`, headers, `Kbuild`, `include/`) |
| `evidence/KERNEL_EPERM_CHAIN.txt` | verbatim kernel source excerpts of the `-EPERM` chain |
| `evidence/VENDOR_QCOM_SG_VMAP_EPERM.txt` | disassembly proof from the loaded boot-21 provider |
| `evidence/ION_FREE_IOCTL_DECODE.txt` | ioctl decode and why it is off-path |
| `evidence/PROPERTY_CONTEXT_DENIAL.txt` | label analysis, init load order, trie rule |
| `evidence/COMPILED_PHYS_ONLY_PATH.txt` | post-LTO disassembly of the shipped module's phys-only branch |
| `build-modules.sh`, `tools/verify_modules.py`, `inputs/qcom-scm.Module.symvers` | exact reproduction |
| `work/` | build logs and ABI verification output |
| `SHA256SUMS` | `sha256sum -c` verified manifest |

Verify the manifest with:

```bash
cd /home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/fp-ta-fix
sha256sum -c SHA256SUMS
```

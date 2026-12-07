# Find X3 Goodix ION / SPSS bring-up update

Date: 2026-12-07  
Target: OPPO Find X3 PEDM00 / OP4E5D, SM8250 Kona, Linux
`5.15.197-o-g5f6c469e916c-dirty`  
Scope: offline source analysis, module build, and ABI verification. No ADB,
phone access, module loading, boot-image packaging, flashing, or live test was
performed during this update.

## Result

Boot-22 evidence separates the two prior failures:

1. The patched `qseecom.ko` now accepts the exact Goodix SPSS/CDSP ION request
   and routes it to `qcom,secure-cdsp`. The follow-up live report says
   `sendHmacKey` no longer fails.
2. The route returns `-ENODEV` because boot-21's `qcom_dma_heap_probe.ko`
   triggers `qcom_dma_heaps.ko` with a DT-less platform device. The provider
   therefore creates its built-in heaps but does not see the legacy ION
   heap-14 `cdsp` child. The new probe module registers that one heap from the
   validated existing reserved region.
3. The replacement `qcom_dma_heaps.ko` built in the earlier attempt is
   discarded. Its Kbuild omitted lazy mapping, making the existing Qualcomm
   SG exporter return `-EINVAL` for delayed-unmap attachments. The new probe
   imports and reuses `qcom_sg_buf_ops` from the exact boot-21 provider, so the
   provider that boot-21 used for display DMA-BUF imports remains unchanged.

The deliverables are `artifacts/qcom_dma_heap_probe.ko` and
`artifacts/qseecom.ko`. There is deliberately no replacement
`qcom_dma_heaps.ko` in the final artifact set.

## Evidence and exact failure path

The Goodix disassembly previously established that
`goodix::IonMemory::carveoutIonMemalloc(unsigned int)` requests a 4 MiB buffer
with `heap_id_mask = 1 << 14` (`0x4000`), flags `0xa0000000` (secure plus
CP_CDSP), and ioctl `ION_IOC_ALLOC` (`0xc0184900`). Details remain in
[`evidence/HAL_ION_DISASSEMBLY.txt`](evidence/HAL_ION_DISASSEMBLY.txt).

The initial `-EOPNOTSUPP` root cause remains the legacy `/dev/ion` shim's
cached-only flags check. `patches/0002-qseecom-ion-spss-cdsp.patch` now permits
only `heap_id_mask == BIT(14)` together with
`ION_FLAG_SECURE | ION_FLAG_CP_CDSP`, then requests
`dma_heap_find("qcom,secure-cdsp")`; see
[`src/qseecom/qseecom_mem.c`](src/qseecom/qseecom_mem.c) lines 607-616 and
652-684. The boot-22 dmesg excerpt confirms QSEE's earlier allocations and
shows the exact CDSP route failing because the heap is absent:
[`boot22 log excerpt`](evidence/BOOT22_LOG_EXCERPT.txt).
The saved log records `qsee_ion_allocate: qcom,secure-cdsp size=4194304
err=-19`; `-19` is `-ENODEV`, not the former unsupported-flags result.

The ION FREE probe still returns `-ENOTTY` (`ioctl c0044901`). It is a
separate unsupported ioctl and does not prevent the subsequent allocation.
Boot-22's saved HAL excerpt contains no HMAC failure; the live-test handoff
also reports that `sendHmacKey` passed.

The old probe source registers a plain `qcom-dma-heap` platform device with
no OF node. The provider's probe creates system heaps and then calls
`parse_heap_dt(pdev)`; its parser finds no children for a DT-less device and
returns an empty heap list. Relevant source is
[`qcom_dma_heap.c`](../../../oneplus11_a16/kernel_platform/msm-kernel/drivers/dma-buf/heaps/qcom_dma_heap.c)
lines 26-43 and
[`qcom_dt_parser.c`](../../../oneplus11_a16/kernel_platform/msm-kernel/drivers/dma-buf/heaps/qcom_dt_parser.c)
lines 136-161.

The legacy DT contract is explicit: heap ID 14 is `SECURE_CARVEOUT`, its
`cdsp` child has token `0x20000000` (`BIT(29)`), and its `memory-region`
phandle names the `no-map` region at `0x94100000` with size `0x04600000`
(70 MiB). See
[`final-raw.dts`](../boot19/work/pack/final-raw.dts)
lines 16531-16538 and 2069-2074. The new probe verifies the heap ID, type,
child, token, phandle, reserved-memory node, compatible string, base, size,
and `no-map` property before it changes ownership; implementation is in
[`qcom_dma_heap_probe.c`](src/qcom_dma_heap_probe/qcom_dma_heap_probe.c)
lines 44-140.

## Why the previous provider rebuild regressed display

The previous replacement provider had SHA-256
`192b57572958e504db791612b5b25b4eaada69fb29433b02dd8a6fa143fa97b8`, and
its module dependency list contained `mem_buf_dev` but not
`msm_dma_iommu_mapping`. Its Kbuild did not define
`CONFIG_QCOM_LAZY_MAPPING`, and the pinned `.config` does not set that option.
Without the option,
[`msm_dma_iommu_mapping.h`](../../../oneplus11_a16/kernel_platform/msm-kernel/include/linux/msm_dma_iommu_mapping.h)
lines 91-128 compiles `msm_dma_map_sgtable()` as a stub returning `-EINVAL`.
The Qualcomm SG exporter calls that function when an attachment has
`DMA_ATTR_DELAYED_UNMAP` at
[`qcom_sg_ops.c`](../../../oneplus11_a16/kernel_platform/msm-kernel/drivers/dma-buf/heaps/qcom_sg_ops.c)
lines 131-139. That matches the boot-22 handoff's
`msm_gem_prime_import` / `dma_buf_map_attachment` failure.

The replacement provider is not shipped or rebuilt. The archived boot-21
provider is retained by hash as the required runtime dependency:

| Boot-21 module | SHA-256 | Size | Relevant dependencies/export |
|---|---|---:|---|
| `qcom_dma_heaps.ko` | `907681326e55e0d7065830e2f5736a47c827155e456d18c94f827469323c0d4e` | 1,989,176 | `mem_buf_dev,secure_buffer,msm_dma_iommu_mapping`; exports `qcom_sg_buf_ops` CRC `0x6238fa85` |
| `qcom_dma_heap_probe.ko` | `9e4df034c838983b34fa3a2a8147505a4ad26fd33897931526d475ce1d7eabcc` | 250,224 | Existing DT-less provider trigger |

`qcom_sg_buf_ops` is exported from the boot-21 provider. Its buffer ABI was
checked against that binary's DWARF: `qcom_sg_buffer` is 168 bytes, with the
`free` callback at offset `0xa0`. `pahole` reports the same size and offsets
for the new module's copied header. The new module depends on the provider,
`mem_buf_dev`, and `secure_buffer`; it does not implement or replace the SG
attachment callbacks. The boot-21 provider's vermagic string is
`5.15.197-g8b939bbf6d30-dirty ...`, different from the pinned running-kernel
string. The live handoff says that exact provider was loaded on boot-21; this
deliverable preserves its tested binary and its `qcom_sg_buf_ops` CRC.

## Fix implementation

`src/qcom_dma_heap_probe/qcom_dma_heap_probe.c` retains the original
`qcom-dma-heap` trigger, then performs these guarded steps:

1. Find the `cdsp_secure_heap` reserved-memory node and verify its `no-map`,
   `removed-dma-pool` compatible, reserved-memory registration, and exact
   `0x94100000` / `0x04600000` extent. Verify the legacy ION heap-14
   `SECURE_CARVEOUT` entry points its `cdsp` child and `BIT(29)` token to the
   same node.
2. Zero the region through write-combine `vmap()` batches, following the
   vendor secure-carveout initialization pattern.
3. Create a gen_pool, then call `hyp_assign_phys()` to assign HLOS ownership
   to `VMID_CP_CDSP` with permissions from
   `msm_secure_get_vmid_perms(VMID_CP_CDSP)`.
4. Register `qcom,secure-cdsp` through `dma_heap_add()`. Each allocation
   builds the same `qcom_sg_buffer` shape used by the existing exporter,
   creates static VM permission metadata for CDSP, and exports the buffer
   through the boot-21 `qcom_sg_buf_ops`.
5. Keep the module pinned after successful registration because this kernel's
   DMA-heap registration API has no matching unregister operation. A small
   platform PM device rejects freeze while buffers are outstanding and
   restores the CDSP ownership on resume, matching the vendor carveout's
   freeze/restore behavior.

The source checks fail closed on a missing or changed DT reservation. If
heap registration fails after HYP assignment, the code attempts to return
ownership to HLOS; if that rollback itself fails, it retains the ownership
state and PM callback by pinning the module and emits a critical log.

The build-only `CONFIG_QCOM_SECURE_BUFFER=1` flag in
[`Kbuild`](src/qcom_dma_heap_probe/Kbuild) is required because the pinned
kernel `.config` omits that option, while the boot-21 ramdisk exports the real
`hyp_assign_phys()` and `msm_secure_get_vmid_perms()` from `secure_buffer.ko`.
Without the flag the header substitutes inline `-EINVAL` stubs and LTO removes
the secure heap-registration path. The build script now checks those symbols
are imported and checks the module dependency list, preventing that false
success.

## Build and ABI verification

Reproduction: `./build-modules.sh` from this directory. It uses:

- Kernel source: `/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel`
- Pinned output: `/home/bruce/kernel_build/.kernel-sources/e5d9-v8-kernel-out`
- Clang: `r450784e`, `ARCH=arm64 LLVM=1 LLVM_IAS=1`
- Release: `5.15.197-o-g5f6c469e916c-dirty`
- Pinned `vmlinux` SHA-256 prefix: `e301aa127094b0c4`
- `CONFIG_CFI_CLANG=y`, `CONFIG_LTO_CLANG_THIN=y`

The build script verifies the `qcom_sg_buf_ops` CRC from ramdisk exports,
checks required undefined imports and provider dependencies, then runs
`tools/verify_modules.py` against pinned kernel and module symvers.

| Module | Vermagic | CFI | Depends | Undefined imports | Versioned imports | Unresolved / CRC failures |
|---|---|---|---|---:|---:|---:|
| `qcom_dma_heap_probe.ko` | exact target | `__cfi_check` present | `qcom_dma_heaps,mem_buf_dev,secure_buffer` | 48 | 49 | 0 |
| `qseecom.ko` | exact target | `__cfi_check` present | `qcom-scm` | 109 | 110 | 0 |

Both builds completed without compiler or modpost warnings. Detailed logs are
in `work/qcom-dma-heap-probe-build.log`, `work/qseecom-build.log`, and
`work/module-abi-verification.txt`. The verified `qseecom.ko` hash is the
same `d893f228d86ff70316617dde99db3c1a64bf06999afa8c071a2c272e27531bc2`
reported in boot-22 validation.

```text
7d3354e3983ca76d707c8acf9b287ae30ef28531a84a8e845af8b461a69e8c25  artifacts/qcom_dma_heap_probe.ko
d893f228d86ff70316617dde99db3c1a64bf06999afa8c071a2c272e27531bc2  artifacts/qseecom.ko
```

## Phase boundary and next live check

This completes the offline Phase 1 module fix. It does not prove HYP
assignment, allocation, secure mapping, or Goodix service initialization on
device. Do not replace the boot-21 `qcom_dma_heaps.ko`; the candidate must
retain it and load the new probe after its dependencies. The boot-22
`sendHmacKey` result is positive per the live handoff, but the HAL still
stopped at missing-heap `-ENODEV`.

For the next single reviewed boot, first confirm the exact PEDM00 serial and
that `qcom_dma_heaps`, `mem_buf_dev`, and `secure_buffer` are the expected
loaded modules. Preserve the first-run logs; do not clear buffers. Commands
below are proposed and were not run here:

```bash
adb devices -l
SERIAL='<confirmed PEDM00 serial>'
RUN="fp-ion-heap-check-$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$RUN"

adb -s "$SERIAL" shell 'uname -r; grep -E "^(qcom_dma_heaps|qcom_dma_heap_probe|mem_buf_dev|secure_buffer|qseecom) " /proc/modules; ls -l /dev/ion /dev/dma_heap/qcom,secure-cdsp /dev/goodix_fp'
adb -s "$SERIAL" logcat -b all -v threadtime -d > "$RUN/logcat.txt"
adb -s "$SERIAL" shell su -c dmesg > "$RUN/dmesg.txt" 2>&1
adb -s "$SERIAL" shell dumpsys fingerprint > "$RUN/fingerprint.txt" 2>&1
rg -n 'registered qcom,secure-cdsp|qsee_ion_allocate: qcom,secure-cdsp|carveoutIonMemalloc|sendHmacKey|QSEE TEE execute command failed|dma_buf_map_attachment failure|msm_gem_prime_import|no device=/dev/goodix_fp' "$RUN" || true
```

Pass this gate only if the CDSP DMA heap is present, the 4 MiB allocation
returns successfully, the HAL opens `/dev/goodix_fp`, and no display
`dma_buf_map_attachment` regression appears. If any gate fails, retain this
capture and stop before enrollment or unlock acceptance.

Phase 2 remains separate: after backend initialization, re-evaluate the
`gf_open()` first-open reference count, `/proc/lcd_type` provider, and display
event bridge described in
[`SUSPEND_AND_FP_HAL_FIX.md`](../suspend-fp-fix/SUSPEND_AND_FP_HAL_FIX.md)
and [`fp/BUILD_REPORT.md`](../fp/BUILD_REPORT.md). This update does not change
`goodix_optical_fp.ko`.

## Deliverable files

- `artifacts/qcom_dma_heap_probe.ko` — new legacy SPSS/CDSP heap registration.
- `artifacts/qseecom.ko` — verified QSEE ION router that boot-22 already
  demonstrated reaches the CDSP heap name.
- `src/qcom_dma_heap_probe/` — probe implementation, Kbuild, and matching
  Qualcomm SG buffer headers.
- `src/qseecom/` — QSEE shim source.
- `patches/0001-qcom-dma-heap-probe-secure-cdsp.patch` — probe delta from the
  boot-21 probe source.
- `patches/0002-qseecom-ion-spss-cdsp.patch` — exact SPSS/CDSP ION route.
- `evidence/` — HAL disassembly, QSEE disassembly, the boot-22 log excerpt,
  and boot-21 provider findings.
- `build-modules.sh`, `tools/verify_modules.py`, and `SHA256SUMS`.

All runtime HYP, DMA-BUF, display, Goodix HAL, fingerprint enrollment, and
optical acceptance checks remain unverified offline.

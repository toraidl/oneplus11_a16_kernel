# E5BT Find X3 KGSL secure allocation

E5BT is an offline-gated boot candidate derived from E5BS `f23cf6d58f64a28344b7d0837e5bb7395a03f3f736df53aa817f97cd59e91d7a`. It replaces `msm_kgsl.ko` and `secure_buffer.ko` in place, keeping the 71-module set and the compiled stage-2 stop. The image is 80,568,320 bytes and its SHA-256 is `828bd2d8011e3cb97cdb1ed148ff8683c29e5833a3a95a7489485c67e2affb0d`. The phone was untouched during this work. [Image](/home/bruce/kernel_build/fx3_device_analysis/review-e5bt-kgsl-securefix-20261203/E5BT-kona-kgsl-securefix.img) · [SHA256SUMS](/home/bruce/kernel_build/fx3_device_analysis/review-e5bt-kgsl-securefix-20261203/SHA256SUMS)

## Fault attribution

The captured E5BS reserve5 tail uses the `FX3E4LG1` logger. Boot magic `0x4658334553274bb8`, valid header CRC, 448 valid current blocks, zero invalid current blocks and zero recorded losses or sequence gaps identify the active capture. PID 1 logged a VMID 10 assignment failure with `rc:-517` during `kgsl_iommu_bind` at 3.12 s. At 13.51 s SurfaceFlinger entered stage 1 and triggered the NULL read at virtual address `0x8`. The function size in the oops is the distance to the next symbol `0x3e0`, which agrees with the original module's symbol addresses. [Parse report](/home/bruce/kernel_build/fx3_device_analysis/review-e5bs-kgsl-stop2-20261203/reserve5-stop2/parsed/reserve5-parse-report.json) · [First VMID failure](/home/bruce/kernel_build/fx3_device_analysis/review-e5bs-kgsl-stop2-20261203/reserve5-stop2/parsed/reserve5-log.txt:2967) · [First-boot crash](/home/bruce/kernel_build/fx3_device_analysis/review-e5bs-kgsl-stop2-20261203/reserve5-stop2/parsed/reserve5-log.txt:10123)

| E5BS offset | Packed instruction | Meaning |
| --- | --- | --- |
| `+0x248` | `bl hyp_assign_table` | Inlined `kgsl_lock_sgt` invokes the real secure-buffer export for HLOS `3` → CP_PIXEL `10`, RW. |
| `+0x24c` | `cmn w0, #11` | Recorded LR. The wrapper retries `-EAGAIN`. |
| `+0x254` | `mov w21, w0` | Recorded `w21=0xfffffdfb` is `-517` (`-EPROBE_DEFER`). |
| `+0x264` | `ldr x8, [x19, #56]` | Load `memdesc->sgt` on the failure path. It is still NULL. The valid local `sgt` is in `x22`. |
| `+0x268` | `ldr w9, [x8, #8]` | Recorded PC. The inlined `kgsl_free_pages_from_sgt` reads `sgt->nents` through the NULL field. |

The `0x210000` allocation in the dump matches the A6xx 2,112 KiB secure preemption record. Stage 1 calls `a6xx_ringbuffer_init`, which invokes `a6xx_preemption_init` and allocates the secure record through `adreno_allocate_global`. The 5.15 allocator holds `sgt` locally and only publishes it to `memdesc` after a successful assignment. Stock 4.19 creates the table in `memdesc->sgt`, passes it to `kgsl_lock_sgt` and on failure frees the table and clears the field before unwinding. Both kernels request HLOS 3 → CP_PIXEL 10. Stock 4.19 submits physical SCM arguments with explicit cache maintenance and has no 5.15 secure-buffer platform-device readiness check. [Packed instruction and DWARF evidence](/home/bruce/kernel_build/fx3_device_analysis/review-e5bt-kgsl-securefix-20261203/logs/fault-correlation.txt) · [Stage 1](/home/bruce/kernel_build/fx3_device_analysis/review-e5bs-kgsl-stop2-20261203/work/graphics-kernel/adreno_a6xx_gmu.c:3315) · [Preemption allocation](/home/bruce/kernel_build/fx3_device_analysis/review-e5bs-kgsl-stop2-20261203/work/graphics-kernel/adreno_a6xx_preempt.c:660) · [Stock allocator](/home/bruce/android_kernel_oneplus_sm8250/drivers/gpu/msm/kgsl_sharedmem.c:1174) · [Stock SCM path](/home/bruce/android_kernel_oneplus_sm8250/drivers/soc/qcom/secure_buffer.c:281)

E5BS loaded `qcom-scm.ko` and `secure_buffer.ko`, but 5.15 only sets `qcom_secure_buffer_dev` when its driver probes a matching platform device. The packed DTB lacks `qcom,secure-buffer`. The real provider returned `-EPROBE_DEFER` before DMA setup or the assignment SMC. The E5e header suppressed mem_buf ownership and VM-permission helpers on the dma-buf import path. That suppression can skip the import permission check and changes the exclusive-owner test. The internal secure-page allocation uses the separate `hyp_assign_table` export, which was already present in E5BS. The E5e-stub hypothesis therefore identifies an import-policy gap, while the faulting pointer and errno establish the allocator/provider defect. [5.15 readiness check](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/soc/qcom/secure_buffer.c:397) · [5.15 provider probe](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/soc/qcom/secure_buffer.c:588) · [E5BS import check](/home/bruce/kernel_build/fx3_device_analysis/review-e5bs-kgsl-stop2-20261203/work/graphics-kernel/kgsl.c:3308)

## Source changes

- `kgsl_alloc_secure_pages` retains the local page array until assignment returns. On ordinary failure it releases the local scatterlist and returns pages through their original allocator, including the pre-assignment SG allocation failures. On `-EADDRNOTAVAIL` it releases only metadata and preserves quarantine because ownership may have changed. It returns the original errno. `memdesc->sgt` is still published only after successful assignment. [KGSL patch](/home/bruce/kernel_build/fx3_device_analysis/review-e5bt-kgsl-securefix-20261203/patches/0004-kgsl-secure-alloc.patch)
- `secure_buffer.ko` is the required provider replacement. On `qcom,kona` with no explicit secure-buffer node, it registers a resource-free platform device with a 64-bit DMA mask after verifying the packed SCM driver is ready. The existing probe performs the DMA mask setup and sets `qcom_secure_buffer_dev`. The module checks the synchronous probe result and reports readiness. The reference Kona node has only a compatible property, and both the packed and captured stock root compatible lists include `qcom,kona`. This preserves the frozen DTB and uses the established DMA mapping, batching and SCM assignment path. An explicit DT node continues to use the normal binding. [Provider patch](/home/bruce/kernel_build/fx3_device_analysis/review-e5bt-kgsl-securefix-20261203/patches/0005-secure-buffer-kona-device.patch) · [Kona reference node](/home/bruce/kernel_build/fx3_device_analysis/ssphy-clock-contract-repair-20261129/source/reference/devicetree/kona.dtsi:2224) · [Captured stock root](/home/bruce/kernel_build/fx3_device_analysis/e5l-tail-capture-20261202T010807Z/stock-fdt.dts:4)
- The KGSL build enables the normal mem_buf helpers and retains the existing LLCC, performance, DCVS and minidump selections. A `preemption_init ret=` marker exposes the allocator's outcome because the existing ringbuffer entry point returns success even if preemption initialization fails. This preserves the existing caller policy and all 11 stage boundaries. [KGSL patch](/home/bruce/kernel_build/fx3_device_analysis/review-e5bt-kgsl-securefix-20261203/patches/0004-kgsl-secure-alloc.patch)

## Offline verification

| Consumer | Import | CRC | Provider |
| --- | --- | --- | --- |
| KGSL | `mem_buf_dma_buf_copy_vmperm` | `0xe9fe0320` | `mem_buf_dev.ko` |
| KGSL | `mem_buf_dma_buf_exclusive_owner` | `0xc4466d04` | `mem_buf_dev.ko` |
| KGSL | `hyp_assign_table` | `0x6218b1cc` | `secure_buffer.ko` |
| Secure buffer | `qcom_scm_assign_mem_regions` | `0x192fe500` | `qcom-scm.ko` |
| Secure buffer | `qcom_scm_is_available` | `0x99094fb2` | `qcom-scm.ko` |

KGSL imports went from 473 to 475 with both added CRCs resolved against the packed `mem_buf_dev.ko`. The secure-buffer module retains the entire original export set and its CRCs, adding five kernel imports and the SCM readiness import. Both modules retain all their previous import CRCs and full vermagic. The full 71-module gate checked 4,918 CRC entries with zero collisions, mismatches, unresolved symbols, missing dependency edges or load-order errors. `modules.dep` already covered `mem_buf_dev.ko`. Load positions are SCM 18 → secure buffer 19 → mem_buf 57 → KGSL 71. The mem_buf dma-buf helpers are available through the module exports. The frozen DTB still omits the mem_buf platform node and this check establishes no runtime lend/share support. [Full ABI and packed readback](/home/bruce/kernel_build/fx3_device_analysis/review-e5bt-kgsl-securefix-20261203/payload-readback.txt) · [71-module gate](/home/bruce/kernel_build/fx3_device_analysis/review-e5bt-kgsl-securefix-20261203/offline-gate.txt)

Independent readback matches the E5BH display Image, E5BJ GPU DTB, complete E5BS cmdline including `firmware_class.path`, `msm_drm.ko`, the other 68 untouched modules, `modules.load`, `modules.dep`, `modules.options` and `fx3-drm-test` byte for byte. No `/data` override is present. The packed ELF defaults are `stop_stage=2`, `wdt_sec=0`. [Verification log](/home/bruce/kernel_build/fx3_device_analysis/review-e5bt-kgsl-securefix-20261203/logs/verify-e5bt.log)

## Reproduce

Run from this review directory. The build uses the frozen E5BS Clang/Kbuild environment copied under `work/`, with the packed SCM symbol versions and the rebuilt secure-buffer provider's symbol versions supplied to modpost. The verifier reads the packed output and reruns the same vmlinux/71-module gate.

```sh
./scripts/build-modules.sh
PYTHONDONTWRITEBYTECODE=1 ./pack.py
PYTHONDONTWRITEBYTECODE=1 ./scripts/verify-e5bt.py
```

[Build script](/home/bruce/kernel_build/fx3_device_analysis/review-e5bt-kgsl-securefix-20261203/scripts/build-modules.sh) · [Build log](/home/bruce/kernel_build/fx3_device_analysis/review-e5bt-kgsl-securefix-20261203/logs/build-modules.log) · [Packer](/home/bruce/kernel_build/fx3_device_analysis/review-e5bt-kgsl-securefix-20261203/pack.py) · [Verifier](/home/bruce/kernel_build/fx3_device_analysis/review-e5bt-kgsl-securefix-20261203/scripts/verify-e5bt.py)

## First authorized boot evidence

The expected sequence is conditional on secure-SMMU setup and successful real firmware assignment. Successful stage-2 bisection deliberately returns `-EIO`.

```text
FX3_SECURE_BUFFER: Kona DMA device ready
FX3_KGSL: first_boot ENTER attempt=1 stop_stage=2 wdt_sec=0
FX3_KGSL: stage 1 ENTER rb_ucode_gmu_init
FX3_KGSL: preemption_init ret=0
FX3_KGSL: stage 1 EXIT rb_ucode_gmu_init ret=0
FX3_KGSL: stage 2 STOP gmu_gdsc_clks (stop_stage=2)
FX3_KGSL: first_boot FAILED ret=-5 last_stage=1 done_stage=1
```

The unchanged helper's early `compiled_stop_stage=9` text is a historical constant. Use the live kernel `first_boot` line or the helper's subsequent read-only sysfs line for the actual default. Require `preemption_init ret=0` as well as stage 1 exit and stage 2 stop. A missing readiness marker, a nonzero preemption result or a stall during earlier secure-SMMU assignment requires preserving the first reserve5 capture and reviewing that boundary. If this gate passes, separate reviewed candidates can step stops 3, 4 and 5. The zap/PAS alignment work remains outside this candidate. [One-shot gate](/home/bruce/kernel_build/fx3_device_analysis/review-e5bt-kgsl-securefix-20261203/ALLOW_RUN) · [Zap analysis](/home/bruce/kernel_build/fx3_device_analysis/review-e5bo-gpu-fix-20261203/GPU-FIX-ANALYSIS.md)

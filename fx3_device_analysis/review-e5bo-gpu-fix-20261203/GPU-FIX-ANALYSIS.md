# E5BO GPU fix analysis — Find X3 SM8250 / Adreno 650

Date: 2026-12-03  
Scope: offline source/evidence analysis only. No phone operation, flash, vendor/odm modification, commit, or push.

## Executive conclusion

A concrete zap-loader defect is now proven: **the 5.15 KGSL zap path loads `a650_zap` into the fixed DT carveout `0x8e21a000`, but that address does not satisfy the zap ELF's required 1 MiB relocation alignment**. The stock, working 4.19 path dynamically allocates a naturally aligned region; the observed successful stock load address `0xe9a00000` is exactly 1 MiB-aligned.

This is the strongest and most specific root-cause candidate for the E5BL/E5BM hard hang. It is still not a completed causal proof, because neither run produced a surviving `FX3_KGSL` stage marker. Therefore:

1. **Do not build a production GPU fix image yet.**
2. First run a deterministic diagnostic image with the stop stage applied at module-load/boot time, proving whether execution reaches zap stage 9.
3. If stage 8 completes and the hang occurs in stage 9/10, implement the stock-compatible aligned dynamic allocation for zap rather than bypassing zap.

The latest coordinator constraint for this research item was read-only analysis, so no image was built in this directory.

---

## 1. Stock 4.19 zap path actually used on the phone

The successful stock `#155` boot log proves that zap is loaded by the legacy PIL subsystem:

```text
subsys-pil-tz soc:qcom,kgsl-hyp: Falling back to syfs fallback for: a650_zap.mdt
subsys-pil-tz soc:qcom,kgsl-hyp: a650_zap: loading from 0x00000000e9a00000 to 0x00000000e9a01000
subsys-pil-tz soc:qcom,kgsl-hyp: a650_zap: Brought out of reset
```

Evidence:

- `/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/boot_dmesg-current.txt`, around lines 5731/5773/5775
- `/home/bruce/kernel_build/fx3_device_analysis/e4f-r19-panic-capture-20261201/run-b-20261201T042544Z/raw/boot_dmesg-post.raw`, lines 5669-5675

The running 4.19 source is `/home/bruce/android_kernel_oneplus_sm8250`.

### 1.1 Adreno selects the legacy subsystem

- `drivers/gpu/msm/adreno-gpulist.h`: A650 uses `.zap_name = "a650_zap"` (without `.mdt`).
- `drivers/gpu/msm/adreno_a6xx.c`: `a6xx_zap_load()` calls `subsystem_get(a6xx_core->zap_name)` and is invoked after CP init and before switching the GPU out of secure mode.

### 1.2 Stock DT registers `kgsl-hyp` as PAS 13

The stock boot DTB decompile (`fx3_device_analysis/boot-dtb-split/dtb.0`, decoded locally to `/tmp/fx3dtbcheck/dtb.0.dts`) contains:

```text
qcom,kgsl-hyp {
    compatible = "qcom,pil-tz-generic";
    qcom,pas-id = <0x0d>;
    qcom,firmware-name = "a650_zap";
};
```

No fixed `memory-region`, clocks, or regulators are present on that node. Thus the legacy `subsys-pil-tz` loader itself owns memory allocation.

### 1.3 Legacy PIL memory allocation and SMC ordering

Important exact stock flow:

- `drivers/soc/qcom/peripheral-loader.c` lines 840-883: `pil_alloc_region()` uses `dma_alloc_attrs()` to allocate the target image memory dynamically.
- Same file lines 886-947: `pil_setup_region()` interprets relocatable ELF program headers and uses their `p_align` to size/align the allocation.
- Same file lines 1285-1478: `pil_boot()` ordering is:
  1. request `.mdt`;
  2. `pil_init_mmap()` / allocate target memory;
  3. `init_image` PAS SMC;
  4. `mem_setup` PAS SMC;
  5. optional hypervisor memory assignment;
  6. load `.bxx` segments;
  7. `auth_and_reset` PAS SMC.
- `drivers/soc/qcom/subsys-pil-tz.c` lines 615-659: `pil_init_image_trusted()` copies the metadata into the allocated target region before the `PAS_INIT_IMAGE` SMC.
- Same file lines 662-684: `pil_mem_setup_trusted()` sends PAS id, target physical address, and size.
- Same file lines 686-724: `pil_auth_and_reset()` performs the PIL bus vote and enables any DT resources before `PAS_AUTH_AND_RESET`; for this DT node there are no extra clocks/regulators, so the bus vote is the notable wrapper side effect.

---

## 2. The zap ELF proves a 1 MiB alignment requirement

Local stock firmware copy:

`/home/bruce/kernel_build/fx3_device_analysis/pedm00-3002/vendor-extracted/vendor/firmware/a650_zap.mdt`

SHA256:

```text
e5d1124120bd56615cb2b34d4cbbcfb7de7e210ac36d14b201e597587a472a6c  a650_zap.mdt
ec9b9d5a67456384809624b14a00d15d36297e5f2e75728504cd872bc95e0947  a650_zap.b00
11f184ec99139e87a7d7fdc868b1821b38738eae5416aa15eb041c747713bc05  a650_zap.b01
a415e5452fa8f597670a6e51010e97bfabca7d20fbce8044caed64d9d5873113  a650_zap.b02
```

Program headers decoded from the actual MDT:

```text
phdr 0: type=NULL, paddr=0x0000, filesz=0x94,   memsz=0x0,    flags=0x07000000
phdr 1: type=NULL, paddr=0x6000, filesz=0x1a38, memsz=0x2000, flags=0x02200000, align=0x1000
phdr 2: type=LOAD, paddr=0x5000, filesz=0x68c,  memsz=0x68c,  flags=0x8000007, align=0x100000
```

`0x8000007` includes bit 27, which is `QCOM_MDT_RELOCATABLE` in both implementations:

- `/home/bruce/android_kernel_oneplus_sm8250/include/linux/soc/qcom/mdt_loader.h` line 9
- `/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/include/linux/soc/qcom/mdt_loader.h` line 12

Therefore the only loadable segment is relocatable, starts at logical `0x5000`, occupies less than 4 KiB, and declares `p_align = 0x100000` (1 MiB).

The successful stock base and the E5 fixed base compare as follows:

```text
0xe9a00000 % 0x100000 = 0x0       # stock dynamic allocation: aligned
0x8e21a000 % 0x100000 = 0x1a000   # E5 fixed carveout: NOT aligned
```

This is the crucial numerical mismatch.

---

## 3. 5.15 zap path and why it is incompatible with this firmware/TEE pair

`vendor/qcom/opensource/graphics-kernel/kgsl_util.c` lines 90-158:

1. requires a `zap-shader` child node;
2. parses its `memory-region`;
3. uses the fixed physical DT address (`res.start`);
4. computes only the payload span with `qcom_mdt_get_size()`;
5. `memremap()`s the fixed region;
6. calls `qcom_mdt_load(..., GPU_PASID=13, ...)`;
7. directly calls `qcom_scm_pas_auth_and_reset(13)`;
8. unmaps the memory immediately afterward.

`kernel_platform/msm-kernel/drivers/soc/qcom/mdt_loader.c` lines 249-428:

- allocates metadata separately through the SCM device;
- invokes `qcom_scm_pas_init_image(13, metadata_phys)`;
- for a relocatable image invokes `qcom_scm_pas_mem_setup(13, mem_phys, max_addr-min_addr)`;
- relocates relative to `min_addr`, so the `0x5000` LOAD segment is copied exactly at `mem_phys`;
- **does not inspect or enforce `p_align` at all**.

`kernel_platform/msm-kernel/drivers/firmware/qcom_scm.c` lines 595-683 performs raw SMC calls without the legacy PIL wrapper.

Thus the 5.15 implementation assumes the DT writer has provided a correctly aligned fixed carveout. The inherited kona DT did not: `pil_gpu_region@8e21a000` is 8 KiB at an address only 4 KiB-aligned. The legacy stock loader never used this node for the zap target, so the bad alignment was harmless on 4.19. The 5.15 direct loader newly exposes it.

### Is simply moving the DT carveout enough?

Not safely. The memory map is densely packed:

```text
pil_camera_region  0x8dc00000..0x8e100000 (5 MiB)
pil_wlan_fw_region 0x8e100000..0x8e200000 (1 MiB)
pil_ipa_fw_region  0x8e200000..0x8e210000 (64 KiB)
pil_ipa_gsi_region 0x8e210000..0x8e21a000 (40 KiB)
pil_gpu_region     0x8e21a000..0x8e21c000 (8 KiB)
pil_npu_region     0x8e300000..0x8e800000 (5 MiB)
```

There is no free, naturally aligned 1 MiB slot adjacent to the existing GPU carveout. Reorganizing IPA/wlan/NPU firmware carveouts is unsafe because those physical addresses may be ABI-visible to other firmware/TEE components. The stock-compatible fix is therefore dynamic allocation, not DT shuffling.

---

## 4. E5BL/E5BM hard-hang interpretation

### E5BL

E5BL reached ADB at about 7.7 s, then ADB disappeared during the SurfaceFlinger/bootanimation first-open window around 16-20 s. That timing means probe-time GPUCC/SMMU/KGSL registration was not immediately fatal. The failure is consistent with `a6xx_first_boot()` entering either:

- the zap/PAS SMC and secure-world path; or
- an unclocked/mis-powered MMIO/NOC transaction earlier in first boot.

No panic/SError/pstore survived, so the exact stage is not proven.

### E5BM run 1

`stop_stage=9` still hard-hung. This does not prove the hang is before stage 9 because the value was applied through `/data/local/tmp/fx3_kgsl_stage` and `/sys/module/msm_kgsl/parameters/fx3_kgsl_stop_stage` by a userspace helper. That mechanism is inherently racy with SurfaceFlinger's first `/dev/kgsl-3d0` open. The 60 s software watchdog also cannot fire if the CPU is stuck in secure EL3 or behind a fabric/NOC lockup.

Consequently E5BM cannot distinguish among:

1. stop stage not applied in time;
2. a hang in stages 1-8;
3. an EL3/SMC or bus wedge in zap stages 9-10.

The zap alignment defect gives a precise mechanism for case 3, but the staged evidence is still mandatory before changing production behavior.

---

## 5. GMU/PDC/RSC/AOP comparison

Both source trees mark A650 as `.pdc_in_aop = true`:

- 4.19 `/home/bruce/android_kernel_oneplus_sm8250/drivers/gpu/msm/adreno-gpulist.h` around lines 1225-1247
- 5.15 `/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/graphics-kernel/adreno-gpulist.h` lines 1308-1336

In both implementations, PDC register programming is skipped when `pdc_in_aop` is true because AOP firmware owns that programming. The GMU firmware itself is therefore not intrinsically dependent on a host-bound QMP AOP mailbox for basic boot.

In 5.15:

- `adreno_a6xx_gmu.c` lines 2579-2594: AOP mailbox init is only needed for ACD messaging.
- Lines 2632-2637: failure to initialize the mailbox is logged but is not fatal.
- Lines 2294-2470: `a6xx_gmu_first_boot()` proceeds with GDSC, clocks, firmware load/start, PDC/RSC ucode, HFI, MMU/OOB, and GPU start independently.

Decision: **keep the GMU AOP mailbox removed for now**. Re-adding it while no `c300000.qcom,qmp-aop` provider exists in this boot will recreate probe deferral or at best another unbound dependency; it will not test the GPU. Loss of ACD is acceptable for first bring-up. It may reduce low-power/thermal optimization later but should not prevent basic rendering.

---

## 6. SMMU/TBU, clocks, regulators, GDSCs, OPP state

The E5BJ DT used by E5BL/E5BM contains the expected stock-shaped GPU resources:

- GPU MMIO and IRQ: `e5bj.dts` lines 25239-25247
- `qcom,chipid = <0x6050002>` for A650: line 25248
- clocks `rbbmtimer_clk`, `mem_clk`, `mem_iface_clk`, `gmu_clk`, `gpu_cc_ahb`: lines 25259-25260
- `vddcx`/`vdd` regulator supplies: lines 25264-25266
- GPU interconnect path: lines 25275-25276
- power-level tables following lines 25347+
- GPU TBU `qcom,iova-width = <0x31>` (49) on `gfx_0_tbu`/`gfx_1_tbu`: lines 11472-11487
- `zap-shader.memory-region = <0x637>` (`pil_gpu_region`): lines 25773-25775

Stock's decompiled DT has no `qcom,iova-width` property on the two GFX TBU nodes, while E5e added 49 deliberately. That is not obviously wrong for the 5.15 qcom SMMU implementation because the Adreno IOVA space needs the larger width, but it remains a downstream-driver compatibility assumption rather than a proven fatal difference. It is lower rank than the zap alignment defect because E5BL survived registration and only died during first-open initialization.

The OPP table is the stock three-level table (`480/381/290 MHz`) in both stock DT and E5BJ (`gpu-opp-table` around stock lines 23257-23275, E5BJ lines 25219-25237). The richer KGSL power-level tables were carried into E5e/E5BJ as GPU-only changes. No missing clock/regulator/GDSC candidate is currently as concrete as the zap-memory violation.

---

## 7. Can the GPU run without zap?

For production: **no, do not skip zap as a fix**.

If zap is absent, the 5.15 driver writes `A6XX_RBBM_SECVID_TRUST_CNTL = 0` directly (`adreno_a6xx.c` lines 1162-1168). On a fused secure-boot SM8250 that register is expected to be protected; the correct transition is the authenticated-zap/CP packet sequence. Even if the direct write is ignored rather than faulting, the GPU may remain in secure mode or violate XPU policy. A no-zap boot is useful only as a tightly controlled diagnostic to prove that stages 1-8 and non-secure CP/ringbuffer initialization are not the wedge.

Consequences of a diagnostic no-zap patch:

- no secure-to-unsecure transition through authenticated zap;
- possible XPU violation, GPU secure-mode rejection, or nonfunctional rendering;
- not acceptable as the production GPU solution.

---

## 8. Minimal production fix direction after stage confirmation

If the deterministic probe proves stages 1-8 complete and the wedge begins in stage 9/10, implement the stock-compatible memory semantics in 5.15:

1. In `kgsl_zap_shader_load()`, stop treating `pil_gpu_region@8e21a000` as suitable merely because it is large enough.
2. Parse the relocatable LOAD segment alignment from the MDT or, minimally for this dedicated kona image, use the known A650 requirement `SZ_1M`.
3. Allocate the zap target dynamically as physically contiguous memory with natural alignment:
   - allocate `ALIGN(mem_size, SZ_1M)` (for this firmware, 1 MiB);
   - use `dma_alloc_coherent()` on `qcom_get_scm_device()` or another device not behind the KGSL SMMU, because the PAS SMC requires physical memory, not a KGSL IOVA;
   - pass the returned DMA/physical address to `qcom_mdt_load()`;
   - keep the allocation alive after `memremap`/copy and after PAS auth, because the zap continues executing from that memory;
   - free it only after successful `qcom_scm_pas_shutdown_retry(GPU_PASID)` in the unload path.
4. Preserve the existing 5.15 PAS ordering already present in `qcom_mdt_load()`: init-image metadata, mem-setup, segment load, then auth/reset. That ordering is compatible with the legacy sequence.
5. Audit whether this OPlus TEE requires the legacy PIL bus vote (`scm_pas_enable_bw()` in stock). Do not port the entire PIL framework; if necessary reproduce only the minimal vote around PAS init/auth. The alignment fix should be tested first because it is the proven ABI violation.
6. Keep the `zap-shader` DT node harmless or remove its misleading fixed memory-region only after the dynamic loader is proven. Do not relocate other PIL carveouts.

This is a small, targeted `kgsl_util.c` change plus lifetime bookkeeping, not a display/DSI change.

---

## 9. Required deterministic next probe

The `/data` file mechanism must not be used again. Apply the stop value before module load/open using one of these mechanisms, in descending order of preference:

1. pass the parameter in the exact ramdisk module-load command, for example:
   `insmod /lib/modules/5.15/msm_kgsl.ko fx3_kgsl_stop_stage=9 fx3_kgsl_wdt_sec=0`
   (exact syntax depends on how the existing first-stage init loads modules);
2. if the Android module loader demonstrably forwards kernel-cmdline module parameters, use:
   `msm_kgsl.fx3_kgsl_stop_stage=9 msm_kgsl.fx3_kgsl_wdt_sec=0`;
3. as a fallback for a single-purpose image, compile the default `fx3_kgsl_stop_stage` value to `9`.

Do not rely on `/data/local/tmp` or on writing sysfs after ADB appears.

### pstore/ramoops

The DT already contains a stock-shaped ramoops node:

```text
ramoops@0xB0000000 {
    compatible = "ramoops";
    reg = <0x0 0xb0000000 0x0 0x400000>;
    record-size = <0x40000>;
    console-size = <0x40000>;
    ftrace-size = <0x40000>;
    pmsg-size = <0x200000>;
    devinfo-size = <0x1000>;
}
```

and the 5.15 kona GKI config has `CONFIG_PSTORE=y`, `CONFIG_PSTORE_CONSOLE=y`, `CONFIG_PSTORE_PMSG=y`, and `CONFIG_PSTORE_RAM=y`. Nevertheless E5BM pstore was empty, so do not assume retention works. The diagnostic boot must check early whether `ramoops` probes and whether `/sys/fs/pstore` exists once ADB is alive. A hard reset in EL3/NOC state may still prevent final writes; live ADB `dmesg -w` remains important.

Recommended additional cmdline items for the diagnostic image:

```text
panic=5 reboot=panic_warm printk.devkmsg=on log_buf_len=16M
```

plus the fixed module-load stop-stage mechanism above. Do not change display/DSI cmdline or modules.

### First one-run bisection

Use `fx3_kgsl_stop_stage=9`.

Interpretation:

- ADB survives and `fx3_kgsl_done_stage=8`: stages 1-8 are good; hang is zap/PAS/secure-mode stages 9-11. Proceed with the dynamic aligned zap fix.
- Phone still hard-hangs: because the stop value is now deterministic, stages 1-8 are implicated. Next bisect `stop_stage=5`, then `2`/`3` depending on result.
- No `FX3_KGSL` marker or parameter evidence at all: inspect the module-load mechanism; do not infer a GPU root cause.

---

## 10. Ranked options

1. **Most likely root cause / best fix candidate:** unaligned fixed zap memory violating the `a650_zap` ELF `p_align=1 MiB` requirement. Fix by stock-like dynamically allocated, naturally aligned physical memory.
2. **Second:** missing legacy PIL side effect around PAS, especially the SCM/PAS bandwidth vote. Add only if the aligned-memory fix reaches the same SMC and still fails or wedges.
3. **Third:** an unclocked/mis-powered MMIO/NOC access in stages 1-8. Deterministic stage bisection is required; current evidence cannot exclude it.
4. **Fourth:** SMMU/TBU/iova mismatch. E5BL's probe survival and first-open timing make this less likely, but it remains relevant for post-zap rendering faults.
5. **Fifth:** GMU/AOP/ACD absence. Unlikely to block basic boot; PDC is intentionally AOP-owned on A650. Do not re-add the mailbox until a real QMP AOP provider exists.

## Bottom line

The exact proven defect is the **1 MiB zap alignment violation caused by using `pil_gpu_region@8e21a000` in the 5.15 direct loader**. The exact hang stage is not yet proven. The next step is one deterministic `stop_stage=9` diagnostic boot with no `/data` race, then the small dynamic-allocation zap patch if stage 8 completes. No production fix image is justified before that single discriminating result.

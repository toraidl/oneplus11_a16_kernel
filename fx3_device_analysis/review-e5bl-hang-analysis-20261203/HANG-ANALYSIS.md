# E5BL-display-gpu2 Run 1 — Source-Level Hang Analysis

- **Artifact under analysis**: `E5BL-display-gpu2.img` (`db60ae110e512c47f6eaf2f337d86528a630490a7463fd0895d3c5e72c6b4b43`), see [RUN-1-FINDING.md](/home/bruce/kernel_build/fx3_device_analysis/review-e5bl-display-gpu2-20261203/RUN-1-FINDING.md)
- **Observed timeline**:
  - `T = 0.0 s`: `fastboot boot E5BL-display-gpu2.img` started.
  - `T ≈ 7.71 s`: ADB connected (`uname -r = 5.15.197-o-g5f6c469e916c-dirty`, `uptime = 7.71 s`). Kernel + early init + first-stage module probe (`gpucc-kona`, `arm-smmu`, `msm_kgsl.ko` probe) had **already completed** cleanly before `7.71 s`.
  - `T ≈ 16–20 s`: ADB disappeared during `surfaceflinger` / `bootanimation` / `RenderEngine` startup (the exact window when `/dev/kgsl-3d0` is opened for the first time and `kgsl_open()` → `adreno_start()` → `a6xx_first_boot()` executes). Neither ADB nor fastboot returned — **hard SoC hang / TZ wedge** requiring physical reset.
- **Scope**: Static source-level analysis only (no edits, builds, ADB/fastboot commands, commits, or pushes).

---

## 1. Exact First-Open Execution Path (`a6xx_first_boot`)

When `surfaceflinger` opens `/dev/kgsl-3d0` for the first time, `msm_kgsl.ko` transitions the GPU out of `KGSL_STATE_INIT` into `a6xx_first_boot()` in [adreno_a6xx_gmu.c:3204-3265](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/graphics-kernel/adreno_a6xx_gmu.c#L3204-L3265):

1. `a6xx_ringbuffer_init()` ([adreno_a6xx_gmu.c:3219](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/graphics-kernel/adreno_a6xx_gmu.c#L3219)) — allocates ringbuffer scratch/command buffers.
2. `a6xx_microcode_read()` ([adreno_a6xx_gmu.c:3223](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/graphics-kernel/adreno_a6xx_gmu.c#L3223)) — `request_firmware("a650_sqe.fw")` (per `adreno_gpu_core_a650` in [adreno-gpulist.h:1308-1367](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/graphics-kernel/adreno-gpulist.h#L1308-L1367)).
3. `a6xx_init()` ([adreno_a6xx_gmu.c:3227](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/graphics-kernel/adreno_a6xx_gmu.c#L3227)).
4. `a6xx_gmu_init()` ([adreno_a6xx_gmu.c:3231](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/graphics-kernel/adreno_a6xx_gmu.c#L3231)) — `a6xx_gmu_parse_fw("a650_gmu.bin")` + GMU IOMMU memory allocation.
5. `a6xx_gmu_first_boot()` ([adreno_a6xx_gmu.c:2294-2391](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/graphics-kernel/adreno_a6xx_gmu.c#L2294-L2391)):
   - `a6xx_gmu_aop_send_acd_state()` (L2303) — no-op when `gmu->mailbox.channel` is `ERR_PTR`/`NULL` (guarded at [adreno_a6xx_gmu.c:2217](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/graphics-kernel/adreno_a6xx_gmu.c#L2217)).
   - `a6xx_gmu_enable_gdsc()` (L2305) — enables CX GDSC (`vddcx-supply = <0x17b>`).
   - `a6xx_gmu_enable_clks()` (L2309) — enables GMU bulk clocks (`cxo`, `gmu_clk`, `ahb_clk`, `axi_clk`, etc.).
   - `a6xx_gmu_load_fw()` (L2313) — `memcpy_toio` ITCM/DTCM segments into GMU MMIO (`0x3d6a000`).
   - `a6xx_gmu_itcm_shadow()` (L2317), `a6xx_gmu_register_config()` (L2321), `a6xx_gmu_version_info()` (L2323), `a6xx_gmu_irq_enable()` (L2325).
   - `icc_set_bw(pwr->icc_path, ...)` (L2329).
   - `a6xx_gmu_device_start()` (L2331) — deasserts `A6XX_GMU_CM3_SYSRESET`, polls `FW_INIT_RESULT` with `GMU_START_TIMEOUT` (bounded).
   - `a6xx_load_pdc_ucode()` (L2350) — on A650 `pdc_in_aop = true` ([adreno-gpulist.h:1330](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/graphics-kernel/adreno-gpulist.h#L1330)), so seq/TCS programming is skipped; only PDC enable register is written.
   - `a6xx_load_rsc_ucode()` (L2354) — programs RSCC registers.
   - `a6xx_gmu_hfi_start()` (L2358) + `a6xx_hfi_start()` (L2362, [adreno_a6xx_hfi.c:737-762](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/graphics-kernel/adreno_a6xx_hfi.c#L737-L762)) — sends HFI version/DCVS/BW/ACD tables (`acd_enabled` is `false` since AOP mbox is absent).
6. `a6xx_gpu_boot()` ([adreno_a6xx_gmu.c:3082-3158](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/graphics-kernel/adreno_a6xx_gmu.c#L3082-L3158)):
   - `kgsl_mmu_start()` (L3092) — attaches GPU SMMU context bank (`gfx3d_user`, `qcom,qsmmu-v500`).
   - `a6xx_gmu_oob_set(device, oob_gpu)` (L3096) — asks GMU to power up GX rail (`vdd-supply = <0x1ae>`) and hold GPU awake.
   - `a6xx_gmu_hfi_start_msg()` (L3100).
   - `a6xx_start()` (L3110), `adreno_coresight_start()` (L3113), `adreno_perfcounter_start()` (L3115), `kgsl_mmu_clear_fsr()` (L3118), `a6xx_enable_gpu_irq()` (L3120).
   - `a6xx_rb_start()` (L3122, [adreno_a6xx.c:1101-1185](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/graphics-kernel/adreno_a6xx.c#L1101-L1185)):
     - Programs `CP_RB_*` and `CP_SQE_INSTR_BASE_*`, writes `A6XX_CP_SQE_CNTL = 1` (L1152).
     - `a6xx_send_cp_init()` (L1154) — submits `CP_ME_INIT` and spins up to 2000 ms for idle.
     - **`adreno_zap_shader_load(adreno_dev, "a650_zap.mdt")`** (L1158) → `kgsl_zap_shader_load()` ([kgsl_util.c:90-158](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/graphics-kernel/kgsl_util.c#L90-L158)):
       - Reads `zap-shader` child node `memory-region` → `pil_gpu_region@8e21a000` (`size = 0x2000` in [e5bj.dts](/home/bruce/kernel_build/fx3_device_analysis/review-e5bj-display-gpu-20261203/work/e5bj.dts)).
       - `request_firmware("a650_zap.mdt")` (L118) → `memremap(0x8e21a000, mem_size, MEMREMAP_WC)` (L137).
       - `qcom_mdt_load(dev, fw, "a650_zap.mdt", GPU_PASID=13, ...)` (L143, [mdt_loader.c:248-451](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/soc/qcom/mdt_loader.c#L248-L451)) → `qcom_scm_pas_init_image(13, ...)` + `qcom_scm_pas_mem_setup(13, 0x8e21a000, mem_size)`.
       - **`qcom_scm_pas_auth_and_reset(13)`** (L150, [qcom_scm.c:595-683](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/soc/qcom/qcom_scm.c#L595-L683)) — **synchronous EL3 SMC with no timeout**.
     - `CP_SET_SECURE_MODE 0` via ringbuffer (L1173–1184), or fallback `kgsl_regwrite(A6XX_RBBM_SECVID_TRUST_CNTL, 0)` (L1167).

---

## 2. Ranked Hypotheses for the Hard Hang

### Rank 1 (Most Likely): `adreno_zap_shader_load()` → `qcom_scm_pas_auth_and_reset(GPU_PASID=13)` (or `qcom_mdt_load` PAS SMC)

- **Mechanism**: Exact repeat of the **E5BE ADSP precedent** ([review-e5be-fastrpc-sysmon-20261203/RUN-1-FINDING.md](/home/bruce/kernel_build/fx3_device_analysis/review-e5be-fastrpc-sysmon-20261203/RUN-1-FINDING.md)), where `qcom_q6v5_pas` invoked `qcom_scm_pas_auth_and_reset()` on the same SM8250 TZ/EL3 firmware and **wedged the entire SoC** with no panic, no reboot, and neither ADB nor fastboot returning until a physical button reset.
- **Why this fits E5BL**:
  1. `qcom_scm_pas_auth_and_reset(13)` ([kgsl_util.c:150](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/graphics-kernel/kgsl_util.c#L150)) is a **synchronous EL3 SMC with no kernel timeout**. If TZ/QTEE hangs waiting on a clock/vote/XPU state (e.g., `qcom_scm_clk_enable()` missing a CE/crypto clock, or a TZ/XPU trap on `pil_gpu_region@8e21a000` or GPU GX/CX rail state), the CPU never returns to EL1 — or TZ triggers a fatal secure-world crash/watchdog stall that prevents Linux from rebooting cleanly.
  2. Unlike every GMU/HFI/CP wait in `msm_kgsl` (all of which have bounded timeouts of 100–2000 ms and return `-ETIMEDOUT` with a `dev_err`), an EL3 SMC hang or TZ XPU panic is one of the very few paths in `a6xx_first_boot()` capable of **killing ADB permanently without a clean kernel error return**.
  3. Timing matches `~12–18 s`: `surfaceflinger` starts after `/vendor` mounts (`~8–10 s`), opens `/dev/kgsl-3d0`, runs `a6xx_gmu_first_boot()` + `a6xx_gpu_boot()` (< 200 ms), and hits `kgsl_zap_shader_load()` immediately inside `a6xx_rb_start()`.
- **Specific sub-checks**:
  - `qcom_scm_pas_init_image(13)` / `qcom_scm_pas_mem_setup(13)` / `qcom_scm_pas_auth_and_reset(13)` SMC return vs wedge.
  - `pil_gpu_region@8e21a000` (`size = 0x2000`): note `mem_size > resource_size(&res)` returns `-E2BIG` cleanly at [kgsl_util.c:130-133](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/graphics-kernel/kgsl_util.c#L130-L133), so size mismatch alone wouldn't hang — the hang is inside the SMC/TZ path after `memremap` + segment copy.

### Rank 2 (High): Unclocked / Mis-powered MMIO SError or NOC Bus Hang during `a6xx_gmu_first_boot()` / `a6xx_gpu_boot()`

- **Mechanism**: An MMIO read/write to a powered-down or clock-gated GPU/GMU/PDC/RSCC register (or an unvoted NOC path) on SM8250 either raises an asynchronous **SError** (kernel panic → if `panic_on_oops` / no `panic=N` reboot or TZ traps it, SoC halts) or **locks the AXI/NOC bus** outright (hard SoC hang with no ADB/fastboot).
- **Candidate sites in `a6xx_gmu_first_boot()` / `a6xx_gpu_boot()`**:
  - `a6xx_gmu_load_fw()` ([adreno_a6xx_gmu.c:2313](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/graphics-kernel/adreno_a6xx_gmu.c#L2313)) — first `memcpy_toio()` into GMU ITCM/DTCM (`0x3d6a000`) right after `a6xx_gmu_enable_gdsc()` + `a6xx_gmu_enable_clks()`. If `vddcx-supply` (`<0x17b>`) or `gpucc` GMU clocks did not actually ungate the GMU domain, this immediately faults/hangs the bus.
  - `a6xx_load_pdc_ucode()` / `a6xx_load_rsc_ucode()` ([adreno_a6xx_gmu.c:2350-2354](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/graphics-kernel/adreno_a6xx_gmu.c#L2350-L2354)) — writes to `pdc_cfg` / `pdc_seq` / RSCC MMIO regions.
  - `a6xx_start()` ([adreno_a6xx_gmu.c:3110](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/graphics-kernel/adreno_a6xx_gmu.c#L3110)) — first register writes to the main GPU core (`0x3d00000`) after `a6xx_gmu_oob_set(oob_gpu)`. If GX rail (`vdd-supply = <0x1ae>`) did not actually turn on, GPU MMIO hangs the bus.
- **Why ranked #2 instead of #1**: A Linux-visible SError usually leaves a kernel panic / backtrace in ramoops (`dmesg-ramoops-*`), whereas E5BE already proved `qcom_scm_pas_auth_and_reset()` causes a silent hard wedge on this exact board/TZ. Pstore at 09:00 will cleanly separate Rank 1 vs Rank 2.

### Rank 3 (Medium): GMU Firmware (`a650_gmu.bin`) / HFI Start Deadlock (with AOP Mbox Removed & Inferred RPMh `qcom,level` Votes)

- **Mechanism**:
  - In `a6xx_gmu_first_boot()`, removing `mboxes` / `mbox-names` from `qcom,gmu@3d6a000` is **handled gracefully by the kernel driver**: `a6xx_gmu_acd_probe()` fails cleanly so `adreno_dev->acd_enabled = false`, and `a6xx_gmu_aop_send_acd_state()` returns immediately at [adreno_a6xx_gmu.c:2217](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/graphics-kernel/adreno_a6xx_gmu.c#L2217) (`if (IS_ERR_OR_NULL(gmu->mailbox.channel)) return;`).
  - Furthermore, both `a6xx_gmu_device_start()` (`GMU_START_TIMEOUT`) and `a6xx_gmu_hfi_start()` / `a6xx_hfi_start()` use bounded polls and log `dev_err("GMU doesn't boot")` / `dev_err("GMU HFI init failed")` on timeout rather than hanging the CPU.
- **Residual risk**: If `a650_gmu.bin` boots and sends an invalid RPMh/TCS vote (from the E5b inferred `qcom,level` OPP/GX/CX vote tables in DT) that wedges RPMh/AOP or drops CX/MX rail while CPUs are running, that could cause a hard SoC hang or PMIC reset without a kernel timeout.

### Rank 4 (Low-Medium): GPU SMMU/TBU (`kgsl-smmu@3da0000`, `qcom,iova-width = <49>`) Attach / `kgsl_mmu_start()`

- **Mechanism**:
  - `kgsl-smmu@3da0000` (`arm-smmu`) probes during early boot — well before `T = 7.71 s` when ADB was live — so SMMU probe itself did **not** hang.
  - [kgsl_iommu.c:2541-2561](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/graphics-kernel/kgsl_iommu.c#L2541-L2561) sets `mmu->subtype = KGSL_IOMMU_SMMU_V500` because `gfx3d_user` points to `qcom,qsmmu-v500`, so the QSMMU-only `0x6800`/`0x64a0` register writes are skipped.
  - The first active SMMU operation at `~12–18 s` is `kgsl_mmu_start()` ([adreno_a6xx_gmu.c:3092](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/graphics-kernel/adreno_a6xx_gmu.c#L3092)) and the first GMU/CP DMA translation. A page-table or `iova-width = <49>` mismatch normally produces an SMMU context fault IRQ (`arm-smmu` / `kgsl` `dev_err` pagefault log) rather than a silent SoC wedge, unless the GPU SMMU clock/GDSC is off when `kgsl_mmu_start()` touches SMMU registers (which collapses into Rank 2).

### Rank 5 (Unlikely): Provider Stubs (`0003-kgsl-e5b-provider-stubs.patch`) or Missing Firmware

- **Provider stubs**: All 5 stubbed provider groups (`llcc`, `qcom_dcvs`, `qcom_scm_assign_mem`/etc., `qcom_glink`, `thermal`/`devfreq` helpers) are trivial inline `return 0` / `return NULL` stubs with no loops or MMIO. None can hard-hang the SoC (a `NULL` dereference would produce an immediate kernel oops/panic in pstore, not a silent hang, and `0003-kgsl-e5b-provider-stubs.patch` was audited for null-checked callers).
- **Missing firmware** (`a650_sqe.fw`, `a650_gmu.bin`, `a650_zap.mdt`): `request_firmware()` fails cleanly with `-ENOENT` and logs `dev_err("Couldn't load the firmware ...")`; it cannot hang the SoC.

---

## 3. Existing `printk` Lines & Pstore Discrimination Matrix

### Critical observation: `a6xx_first_boot()` is silent on the happy path
There are **no `dev_info` / `pr_info` progress prints** inside `a6xx_first_boot()`, `a6xx_gmu_first_boot()`, `a6xx_gpu_boot()`, `a6xx_rb_start()`, or `kgsl_zap_shader_load()` — only `dev_err` on timeout or error return, plus `place_marker("M - DRIVER ADRENO Init")` (boot_marker, not printk).

### Existing `printk` landmarks that surround the hang

| Phase | Source file & line | Exact log string (search pattern) |
|---|---|---|
| Probe (`< 7.7 s`) | `gpucc-kona` / `arm-smmu` / `msm_kgsl` | `kgsl-3d`, `3d00000.qcom,kgsl-3d0`, `3d6a000.qcom,gmu`, `3da0000.qcom,kgsl-smmu` |
| SQE ucode missing | `adreno.c` / `a6xx_microcode_read` | `Couldn't load the firmware a650_sqe.fw` / `request_firmware(a650_sqe.fw)` |
| GMU FW missing/bad | `adreno_a6xx_gmu.c:752+` | `Couldn't load the firmware a650_gmu.bin` / `GMU firmware` |
| GMU GDSC/clks fail | `adreno_a6xx_gmu.c` (`a6xx_gmu_enable_gdsc`/`clks`) | `Failed to enable GMU` / `Unable to enable GMU clocks` |
| GMU boot timeout | `adreno_a6xx_gmu.c` (`a6xx_gmu_device_start`) | `GMU doesn't boot` / `GMU FW init failed` |
| PDC / RSC fail | `adreno_a6xx_gmu.c:247-365` | `PDC` / `Failed to load PDC` |
| HFI start fail | `adreno_a6xx_gmu.c:574` / `adreno_a6xx_hfi.c:737` | `GMU HFI init failed` / `HFI` |
| GMU OOB fail | `adreno_a6xx_gmu.c:3096` | `Failed to set OOB` / `oob_gpu` |
| CP init timeout | `adreno_a6xx.c:1154` | `CP initialization failed` / `spin_idle` |
| Zap DT / FW / MDT fail | [kgsl_util.c:102,109,120,146](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/graphics-kernel/kgsl_util.c#L102) | `zap-shader node not found` / `Couldn't load the firmware a650_zap.mdt` / `Error %d while loading the MDT` |
| Zap switch timeout | [adreno_a6xx.c:1181](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/graphics-kernel/adreno_a6xx.c#L1181) | `Switch to unsecure failed to idle` |
| SMMU fault | `arm-smmu.c` / `kgsl_iommu.c` | `Unhandled context fault` / `gpu page fault` |
| Bus / SError / Oops | `arch/arm64/kernel/traps.c` | `SError Interrupt`, `Internal error: Oops`, `Unable to handle kernel NULL pointer`, `Kernel panic` |

### How `/sys/fs/pstore` at 09:00 discriminates the hypotheses

| What pstore shows | Conclusion | Next action |
|---|---|---|
| **`dmesg-ramoops-*` has `SError Interrupt` or `Oops`/`NULL pointer` with a stack trace** | Pinpoints exact function + offset (Rank 2 MMIO/clock fault, Rank 4 SMMU reg, or Rank 5 stub null deref). | Fix the exact faulting register/clock/null directly; **no staged probe needed**. |
| **`console-ramoops-0` has `kgsl` `dev_err` (`GMU doesn't boot`, `HFI`, `Error -X while loading the MDT`, `Unhandled context fault`)** | Pinpoints exact failing step (Rank 3/4/5) before whatever caused the hang. | Fix the reported failure directly. |
| **`console-ramoops-0` ends cleanly around `T ≈ 10–18 s` (right after `surfaceflinger` / `bootanim` start) with ZERO `kgsl` errors and ZERO kernel panic/SError** | Strongly confirms **silent hard wedge**: either **Rank 1 (`qcom_scm_pas_auth_and_reset(13)` EL3 SMC hang)** or **Rank 2 (unclocked NOC bus lockup)**. | Run the minimal staged-probe build (Section 5) to split `a6xx_gmu_first_boot` vs `a6xx_gpu_boot` vs `kgsl_zap_shader_load`. |
| **`/sys/fs/pstore` is completely empty** | Hard power-cycle / PMIC cold reset cleared RAM before ramoops preserved it (or ramoops region wasn't retained across physical reset). | Run the minimal staged-probe build with a `+60 s` kernel watchdog / `reboot` so ramoops is guaranteed to survive warm reboot. |

---

## 4. Exact 09:00 Pstore Capture & Read Commands

After physically resetting the phone back into stock `#155` (matching the capture pattern in [run-e5bh-8t.sh:62-71](/home/bruce/kernel_build/fx3_device_analysis/review-e5bh-display-diag-dbv-20261203/work/run-e5bh-8t.sh#L62-L71)):

```bash
OUT=/home/bruce/kernel_build/fx3_device_analysis/review-e5bl-display-gpu2-20261203/pstore-run1
mkdir -p "$OUT"

# 1. Verify device is back on stock #155
adb -s 7f95dee9 wait-for-device
adb -s 7f95dee9 shell 'uname -a; ls -la /sys/fs/pstore'

# 2. Archive all pstore files intact (do not overwrite)
adb -s 7f95dee9 shell "su -c 'tar -C /sys/fs/pstore -cf - .'" | tar -C "$OUT" -xf -
ls -la "$OUT"

# 3. Inspect panic/oops/SError and KGSL/GPU/SMMU/SCM lines
grep -nE 'SError|Oops|Kernel panic|BUG:|Unable to handle|watchdog|Call trace|pc :' "$OUT"/* || true
grep -nE 'kgsl|adreno|gmu|3d00000|3d6a000|3da0000|gpucc|zap|pas_|qcom_scm|mdt|smmu|surfaceflinger' "$OUT"/* | tail -n 120 || true

# 4. Inspect the final 100 lines of console-ramoops-0 (exact moment of freeze)
tail -n 100 "$OUT"/console-ramoops-0 2>/dev/null || true
```

---

## 5. Minimal Staged-Probe Plan (Only If Pstore Is Empty or Inconclusive)

Only execute this if the 09:00 pstore capture is empty or shows a silent cutoff with no stack trace.

### A. Single-build `pr_emerg` + `fx3_kgsl_stop_stage` instrumentation in `msm_kgsl.ko`
Add `pr_emerg("FX3_KGSL: stage %d <name>\n")` (emerg level ensures immediate flush into `console-ramoops-0` even under console loglevel filtering) **before and after** each step, plus an optional module parameter `fx3_kgsl_stop_stage` (default `0` = run all; `> 0` returns `-EIO` right before stage `N` so the phone stays alive and ADB remains up):

| Stage | Hook location | Wraps |
|---:|---|---|
| 1 | [adreno_a6xx_gmu.c:3219](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/graphics-kernel/adreno_a6xx_gmu.c#L3219) | `a6xx_ringbuffer_init` + `a6xx_microcode_read` + `a6xx_init` + `a6xx_gmu_init` |
| 2 | [adreno_a6xx_gmu.c:2305](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/graphics-kernel/adreno_a6xx_gmu.c#L2305) | `a6xx_gmu_enable_gdsc` + `a6xx_gmu_enable_clks` |
| 3 | [adreno_a6xx_gmu.c:2313](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/graphics-kernel/adreno_a6xx_gmu.c#L2313) | `a6xx_gmu_load_fw` + `a6xx_gmu_itcm_shadow` + `a6xx_gmu_register_config` |
| 4 | [adreno_a6xx_gmu.c:2331](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/graphics-kernel/adreno_a6xx_gmu.c#L2331) | `a6xx_gmu_device_start` |
| 5 | [adreno_a6xx_gmu.c:2350](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/graphics-kernel/adreno_a6xx_gmu.c#L2350) | `a6xx_load_pdc_ucode` + `a6xx_load_rsc_ucode` |
| 6 | [adreno_a6xx_gmu.c:2358](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/graphics-kernel/adreno_a6xx_gmu.c#L2358) | `a6xx_gmu_hfi_start` + `a6xx_hfi_start` |
| 7 | [adreno_a6xx_gmu.c:3092](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/graphics-kernel/adreno_a6xx_gmu.c#L3092) | `kgsl_mmu_start` + `a6xx_gmu_oob_set(oob_gpu)` + `a6xx_gmu_hfi_start_msg` |
| 8 | [adreno_a6xx_gmu.c:3110](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/graphics-kernel/adreno_a6xx_gmu.c#L3110) | `a6xx_start` + `a6xx_enable_gpu_irq` + `a6xx_rb_start` up to `a6xx_send_cp_init` ([adreno_a6xx.c:1154](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/graphics-kernel/adreno_a6xx.c#L1154)) |
| 9 | [kgsl_util.c:143](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/graphics-kernel/kgsl_util.c#L143) | `qcom_mdt_load(..., GPU_PASID=13, ...)` |
| 10 | [kgsl_util.c:150](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/graphics-kernel/kgsl_util.c#L150) | `qcom_scm_pas_auth_and_reset(GPU_PASID=13)` |
| 11 | [adreno_a6xx.c:1166-1185](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/graphics-kernel/adreno_a6xx.c#L1166-L1185) | `CP_SET_SECURE_MODE 0` + `adreno_spin_idle` |

### B. `+60 s` Boot Watchdog (Returning to Stock `#155`)
- Add `panic=5` to `extra_cmdline` so any Linux panic/SError warm-reboots automatically into stock `#155` (preserving ramoops).
- Add a lightweight one-shot delayed work / kernel timer in `msm_kgsl` (or a small `init` watchdog script) scheduled for **`+60 s`** after boot that invokes `kernel_restart(NULL)` (or `echo b > /proc/sysrq-trigger`) if not disarmed by ADB — **note the caveat**: a software timer will cleanly rescue any userspace/lockup/deadlock hang and preserve ramoops, **except** a true EL3/NOC hard wedge where IRQs and timers stop firing (for that, the hardware MSM watchdog / `qcom_wdt` bark/bite is the only automatic reset, and `msm_kgsl.fx3_kgsl_stop_stage=9` avoids entering the wedge in the first place while confirming stages 1–8 succeed).

### C. Should we keep the GMU AOP mbox for one control?
- **No.** In 5.15, `c300000.qcom,qmp-aop` has **no bound mailbox provider driver** (`CONFIG_MSM_QMP` binds `qcom,qmp-mbox`, not `qmp-aop`). Re-adding `mboxes`/`mbox-names` to `qcom,gmu@3d6a000` only forces `qcom,gmu` back into permanent `-EPROBE_DEFER` (already proven in E5b), which prevents `msm_kgsl` from ever probing `/dev/kgsl-3d0` — it does not test a working AOP mbox path.

### D. Can the zap shader be safely skipped, or must it be fixed in SCM/TEE first?
- **Diagnostic-only skip: YES (with one caveat). Production rendering: NO — must be fixed in SCM/TEE.**
  - On fused production SM8250, `A6XX_RBBM_SECVID_TRUST_CNTL` is TZ/XPU-protected. If `adreno_zap_shader_load()` simply returns `0` with `zap_loaded = false`, [adreno_a6xx.c:1166-1167](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/graphics-kernel/adreno_a6xx.c#L1166-L1167) executes `kgsl_regwrite(device, A6XX_RBBM_SECVID_TRUST_CNTL, 0)`, which either triggers an XPU violation/SError or is silently ignored (leaving the GPU stuck in secure mode so non-secure GLES/SurfaceFlinger fails).
  - Therefore, skipping stages 9–11 (`fx3_kgsl_stop_stage=9`, returning `-EIO` cleanly before `kgsl_zap_shader_load()` and without touching `SECVID_TRUST_CNTL`) is strictly a **binary-search isolation probe** to prove that GMU + HFI + SMMU + GX rail + CP SQE init (stages 1–8) all succeed without hanging.
  - Once Rank 1 (`qcom_scm_pas_*` / `GPU_PASID=13`) is confirmed as the hang site, the real fix is the **shared SCM/PAS root cause** (also blocking E5BE ADSP `qcom_q6v5_pas`), not bypassing zap shader.

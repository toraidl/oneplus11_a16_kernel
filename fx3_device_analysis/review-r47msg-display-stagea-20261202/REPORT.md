# r47m-sg display Stage A offline import gate

**Overall result: blocked.** Four modules built. Both patched clock modules
pass against the shipped r47m-sg provider set. DRM and KGSL still need peer
modules, and two donor peers fail their own version checks. The standalone
7 nm PLL stopped at compilation.

| Output | Bytes | Undefined imports | Baseline result |
|---|---:|---:|---|
| [dispcc-sm8250.ko](dispcc-sm8250.ko) | 466,920 | 23 | All match |
| [gpucc-sm8250.ko](gpucc-sm8250.ko) | 390,080 | 16 | All match |
| [msm_drm.ko](msm_drm.ko) | 39,779,720 | 586 | 11 missing |
| [msm_kgsl.ko](msm_kgsl.ko) | 39,969,944 | 488 | 17 missing |
| mdss-pll.ko | — | — | No ELF produced |

All four built ELF files are little-endian AArch64 relocatables. All match
the SG vermagic `5.15.197-g8b939bbf6d30-dirty SMP preempt mod_unload modversions aarch64`,
carry a 960-byte `__this_module`, have the r38 `module_layout` CRC
`0x0222dd63` and contain `__cfi_check`. The compiler command records
ThinLTO, CFI and cross-DSO instrumentation. The final successful builds
reported zero compiler warnings. The Image, module hashes, ELF metadata,
all individual imports including weak symbols, load-order edges and CRCs
are in [verification.txt](verification.txt). The ELF gate only trusts
actual `__ksymtab_*` entries with matching `__crc_*` values. It inventories
the r38 vmlinux and 52 archived r47m-sg modules. For the direct r38 build
errors and the vendor-header build commands, see [BUILD.md](BUILD.md).

## DRM and KGSL missing imports

Every missing direct import matches its donor peer CRC when those peers
are offered as additional inputs. No direct import currently calls for a
new r38 kernel export. The table lists all 28 failed import occurrences
across the two modules.

| Provider and subsystem | Missing symbols | Consumers | Required change |
|---|---|---|---|
| `llcc-qcom.ko`, last-level cache | `llcc_get_slice_id`, `llcc_slice_activate`, `llcc_slice_deactivate`, `llcc_slice_getd`, `llcc_slice_putd`, `llcc_get_slice_size` | DRM and KGSL, with `llcc_get_slice_size` only in DRM | Add peer. Reconcile stock DT `qcom,llcc-v2` with the vendor driver's `qcom,kona-llcc` entry and resources. |
| `mem_buf_dev.ko`, dma-buf ownership | `mem_buf_dma_buf_copy_vmperm`, `mem_buf_dma_buf_exclusive_owner` | DRM and KGSL | Add peer after shipped `secure_buffer.ko`. Validate the memory and DMA suppliers independently. |
| `qcom_va_minidump.ko`, VA crash dumps | `qcom_va_md_add_region`, `qcom_va_md_register`, `qcom_va_md_enabled` | DRM and KGSL, with `qcom_va_md_enabled` only in KGSL | Rebuild this peer for the r38 export ABI before adding it. |
| `msm_dma_iommu_mapping.ko`, vendor DMA/IOMMU integration | `msm_dma_unmap_all_for_dev` | DRM | Add peer. Verify the DMA mapping and SMMU binding in Stage B. |
| `msm_performance.ko`, GPU/cpufreq scheduling feedback | `msm_perf_events_update` | KGSL | Rebuild this peer for the r38 export ABI. Its donor package needs `qcom-pmu-lib` and `sched-walt`. |
| `qcom-dcvs.ko`, bandwidth/clock voting | `qcom_dcvs_hw_minmax_get`, `qcom_dcvs_register_voter`, `qcom_dcvs_unregister_voter`, `qcom_dcvs_update_votes` | KGSL | Add peer and review its DT dependencies and voting path. |
| `mdt_loader.ko`, Qualcomm firmware loading | `qcom_mdt_get_size`, `qcom_mdt_load` | KGSL | Add peer after the existing `qcom-scm.ko`. Validate A650 ZAP/PAS firmware and bindings separately. |

The 11 added donor ELF files were gated as a closure, including
`qcom_llcc_pmu` and `qcom-cpufreq-hw`. The only remaining import failure
in that closure is `kernel_kobj` in **both** `msm_performance.ko` and
`qcom_va_minidump.ko`. Each binary requests `0x38995cd2`. The target
vmlinux actually exports `0xabd6195b`. The direct DRM and KGSL modules
match the target version where they import the symbol. The smallest next
step is to rebuild those two consumer peers against the pinned r38
symvers and compatible headers, then rerun the closure. The rebuild
needs source/header ABI review. Editing version bytes would leave it
unchecked.

## Clock IDs and load order

[clock-map.tsv](clock-map.tsv) lists the complete old ID → SM8250 binding ID
and whether the new legacy descriptor registers that clock. The driver
passes a separate clock table to the existing `clk-qcom` provider for the
legacy compatible, so the modern compatibles keep their original IDs.
On DISPCC ID 0–27 map identically and old 38–57 map to new 28–47. The full
eDP and sleep mapping is in the TSV. Legacy XO branch ID 60 is unimplemented
and the independent vendor XO source remains registered at ID 64. No observed
FX3 display clock consumer requests 60. GPU consumers observed in the
effective DT use ID 0 (AHB), ID 3 (CX GMU) and ID 9 (CXO, new ID 6). The
modern GPU descriptor leaves AHB implicit, so the legacy descriptor
restores the physical Kona gate at 0x1078 with the stock critical-clock
flag. GPU CX APB and QDSS slots remain unimplemented. DISP resets 0–1,
GPU resets 0–5 and GPU CX/GX GDSC IDs 0–1 retain their binding numbers.

Keep the archived provider order and put both clock modules after
`gdsc-regulator.ko` and `clk-qcom.ko`. The latter matches the Kona dist
binary byte for byte. For device probes, the DT still needs to supply
the vendor parent names. The stock DISPCC node contains only `cfg_ahb_clk`,
so verify/add `bi_tcxo` and `bi_tcxo_ao` and check the DSI output parents.
The stock GPUCC node has no named parents, so verify/add `bi_tcxo` and the
GCC GPU PLL source/divider inputs. These are DT requirements distinct from
clock module import resolution.

Once the peer CRC fixes are verified, order peer providers before their
consumers. The two donor branches into `msm_performance` are
`qcom_llcc_pmu → qcom-pmu-lib` and `qcom-cpufreq-hw → sched-walt`.
The VA minidump peer follows shipped `minidump`. KGSL requests softdeps
`arm_smmu`, `nvmem_qfprom` and `socinfo`. The archived initramfs has
`arm_smmu` and `socinfo`. Check qfprom availability and A650 speed-bin
requirements before any KGSL probe. Review the required `gpu_icc_path`
and the 4.19 msm_bus to ICC transition. DRM needs the PLL and DSI clock
provider path for probe even though the dependency is via clocks in DT
and does not appear as an ELF import.

## PLL stop and first next step

[logs/pll.log](logs/pll.log) records the direct r38 attempt using the 4.19
`pll_drv.c`, `pll_util.c` and `dsi_pll_7nm.c`. The three source files
are byte-identical to the corresponding FX3 release files. Compilation
reports these independent failures:

- [dsi_pll_7nm.c:1938](src/mdss-pll/dsi_pll_7nm.c#L1938) and 15 other
  divider declarations set `.flags` on a `struct clk_regmap_div` that
  has no such field in r38. Preserve the encoded divider semantics
  when porting the ops. Simply removing the field changes rate handling.
- [pll_util.c:337](src/mdss-pll/pll_util.c#L337) uses old
  `unmap_kernel_range`, and line 349 uses `dma_release_declared_memory`.
  Resolve the DFPS reserved-memory ownership and mapping in 5.15 before
  replacing that code. That branch also references `memblock_free`
  and needs module-context review.
- [pll_drv.c:394](src/mdss-pll/pll_drv.c#L394) passes
  `mdss_clock_dt_match` to `MODULE_DEVICE_TABLE`. The driver's actual
  table is `mdss_pll_dt_match`. Fix the alias and narrow the driver to
  the 7 nm DSI register path before re-running modpost. The current copied
  dispatcher still references other PLL generations.

The nearest r38 5.15 equivalent is `drivers/gpu/drm/msm/dsi/phy/dsi_phy_7nm.c`.
Its PLL is integrated into mainline MSM's DSI PHY and does not bind the
stock standalone `qcom,mdss_dsi_pll_7nm_v4_1` nodes. The vendor 5.15 DSI
PLL currently selects only 4 nm and 5 nm. Neither is interchangeable
with the standalone FX3 7 nm provider. The smallest pending change is a
7 nm provider port retaining the stock clock IDs and rate semantics,
followed by the same symbol and CRC gate.

The DRM build preserves the vendor `msm_drm` name and `qcom,sde-kms`
match. Stage B's three property additions, allocator behavior, protected
scanout, supplier probes, panel behavior, and first present remain
unverified. No device action, flash, Image/DT rebuild, commit or push was
performed.

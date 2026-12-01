# r47m-sg display Stage A2 offline import closure

**PASS.** All 28 previously missing direct imports now resolve to actual
ELF exports at the requested CRC. No unresolved, ambiguous or mismatched
import remains in the 13-module Stage A closure.

| Consumer | Previously missing | Resolved | Total undefined | Gate failures |
|---|---:|---:|---:|---:|
| `msm_drm.ko` | 11 | 11 | 586 | 0 |
| `msm_kgsl.ko` | 17 | 17 | 488 | 0 |
| `msm_performance.ko` | 1 CRC mismatch | 1 | 61 | 0 |
| `qcom_va_minidump.ko` | 1 CRC mismatch | 1 | 48 | 0 |

Only the two peer binaries were rebuilt. Their complete import-version
tables differ from their original donor tables only at `kernel_kobj`,
which now requests the r38 vmlinux's `0xabd6195b` instead of `0x38995cd2`.
The exported-symbol names and CRCs are identical to the corresponding donor
tables, including `msm_perf_events_update` and the three `qcom_va_md_*` APIs
used by DRM and KGSL. Both rebuilt modules are little-endian AArch64
relocatables with a 960-byte `__this_module`, `module_layout` CRC
`0x0222dd63`, and Stage A/SG vermagic
`5.15.197-g8b939bbf6d30-dirty SMP preempt mod_unload modversions aarch64`.
Compiler commands confirm ThinLTO and cross-DSO CFI, and the gate verifies
the CFI entry point and imported failure handler.

The original `qcom-pmu-lib.ko` and `sched-walt.ko` satisfy the rebuilt
MSM Performance imports. The archived `minidump.ko` satisfies the VA
minidump imports at `msm_minidump_add_region=0xbc932109` and
`msm_minidump_enabled=0x584e21a2`. The supplemental check finds zero
import failures in shipped `minidump.ko` itself. The Stage A script's
exact SG vermagic comparison flags that shipped module because it carries
the pinned Image's r38 release prefix. It remains part of the 52-module
shipped provider inventory. The original closure gate returns 0 for the
two display consumers and all eleven added peers.

## Offline dependency order

Keep the archived shipped-module order. In particular, shipped `smem`
precedes `minidump`, and `qcom-scm` precedes `secure_buffer`. With the
shipped providers available, one valid order for the eleven added peers
and the two consumers is:

1. `llcc-qcom`, `mem_buf_dev`, `msm_dma_iommu_mapping`, `qcom-dcvs`, `mdt_loader`
2. `qcom_llcc_pmu` → `qcom-pmu-lib`
3. `qcom-cpufreq-hw` → `sched-walt`
4. `msm_performance` after both branches above, and `qcom_va_minidump` after shipped `minidump`
5. `msm_drm` and `msm_kgsl`

KGSL's declared soft dependencies are `arm_smmu`, `nvmem_qfprom` and
`socinfo`. This order describes ELF dependencies. The standalone 7 nm
PLL remains a separate Stage A blocker for DRM probe, and DT suppliers,
firmware, module loading and display behavior remain unverified.

## Evidence

- [verification.txt](verification.txt) contains the original ELF gate output
  and the 28 recovered rows with consumer, symbol, CRC and ELF provider.
- [SHA256SUMS](SHA256SUMS) covers the rebuilt peers, nine archived donor
  peers, shipped minidump and the two consumer modules. The original donor
  hashes for the replaced files are in [verification.txt](verification.txt).
- [BUILD.md](BUILD.md), [build.sh](build.sh) and [verify.sh](verify.sh) record
  the reproduction steps. All build writes were inside this delivery
  directory. No device access, flash, or commit was performed.

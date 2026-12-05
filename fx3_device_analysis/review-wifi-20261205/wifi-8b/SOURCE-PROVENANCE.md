# WiFi-8b CNSS2 source provenance

## Recovered baseline

The original Route B scratch tree at
`wifi-2-routeB/build/wlan-src/platform/cnss2/` is absent from the current
checkout. Its build report says that the CNSS platform tree was copied from the
previously patched staged WLAN tree. That staged tree is recoverable from Git
commit `fab0f1e42911a3463ea1f89ae826465bfa390969`:

- `fx3_device_analysis/review-wifi-20261204/stage1/work/wlan-src/platform/cnss2/pci.c`
  SHA-256 `4617a0c1eff231e823fb33f562a4fe6857f7864a19338f5dd1b695be85b13dc8`
- `fx3_device_analysis/review-wifi-20261204/stage1/work/wlan-src/platform/cnss2/pci_platform.h`
  SHA-256 `7da48c9f5a84724f8d06ee81ab58fcf4124be225fded483e2527a36bf477cd14`

The recovered `pci.c` is identical to the staged source. The reconstructed
platform copy was made from the OnePlus vendor platform source and the staged
platform patch; its pre-handoff `pci_platform.h` matches the Git baseline. The
source patch and both reference source files are preserved under `source/`.
The handoff patch changes only the generic `_cnss_pci_enumerate()` shim in
`pci_platform.h`; `pci.c`, registration, cleanup, and the existing bus-present
rescan statements are unchanged.

This recovers the staged CNSS2 source baseline used by Route B, but not the
complete deleted Route B build directory. Compatibility with the shipped
WiFi-7 CNSS2 is independently demonstrated by the symbol map comparison below.

## Change

When `pci_find_bus(rc_num, 0)` returns a bus, the original lock/rescan/unlock
branch remains intact. When no bus exists, only the QCA6390 device on RC0 calls
the typed `int msm_pcie_enumerate(u32 rc_idx)` export with `0`; before/after
messages record the result, and the error is returned through the existing
CNSS2 path. Other devices and RC indices keep the prior `-EPROBE_DEFER` result.
No `CONFIG_PCI_MSM` adapter or additional vendor API was enabled or imported.

## Build and ABI evidence

- Kernel: `.kernel-sources/e5-src`, release
  `5.15.197-o-g5f6c469e916c-dirty`.
- Kernel `Module.symvers` SHA-256:
  `b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f`.
- Kernel `vmlinux.symvers` SHA-256:
  `88cb4810380895c5a796989f415fb3b92b47ffbbcd042e1326de07ea73d351c3`.
- Host module `00-pci-msm-drv.ko` SHA-256:
  `150cdc647ee68b69528837650f0840d6542cc1f04203ae9662f1ae1285891496`;
  its `msm_pcie_enumerate` export CRC is `0x83a5a53a`.
- Build used the pinned clang r450784e toolchain and `KBUILD_EXTRA_SYMBOLS`
  inputs for the host module and the matching Route B pinctrl, QMI, and MHI
  provider modules. Their hashes match the historical Route B manifest.
- Against WiFi-7 `60-cnss2.ko`, all 322 pre-existing import names and CRCs are
  unchanged, the only added import is `msm_pcie_enumerate` at CRC
  `0x83a5a53a`, and all 66 exported symbol names and CRCs are unchanged.
- The resulting module has the pinned vermagic and `module_layout` CRC
  `0x0222dd63`. All imports resolve with matching CRCs; the module bundle has
  no duplicate export collisions.

These are source, build, and static package checks. They do not establish PCI
enumeration or WLAN behavior on hardware; use `RUNTIME-CHECKLIST.md` for the
reviewed runtime gates.

# Find X3 GENI I²C / touch candidate — luna2

## Crash hypothesis from retained evidence

`recovery/ores1.img` records a `kernel crash Minidump` at 06:55:50; `recovery-latest/ores1.img` retains that record and adds another at 07:03:12. The latter follows the predecessor candidate whose `i2c-qcom-geni.c` directly programmed GCC offsets `0x52008`, `0x18600`, and `0x18604`. That unsafe clock programming is the leading new-crash hypothesis: it may have misprogrammed the QUP root/branch clock or allowed GENI MMIO while clocks were unavailable. The retained boot-reason text does not contain a fault PC or stack, so the precise faulting instruction remains unknown. The older 5.15 `ores5` record at uptime 375 s is not assigned to this crash.

## Revert and minimal source changes

- Restored `drivers/i2c/busses/i2c-qcom-geni.c` from reviewed baseline `i2c-qcom-geni.c.patched` (SHA-256 `aa946fcbbab4d5b03413754ab1c4186831050dde6cec46d4fa56cf372819cf7a`), removing the GCC register writes. The final driver uses the `qcom,wrapper-core` phandle when the I²C device is a sibling of its wrapper.
- The final driver reads `se-clk`, `m-ahb`, and `s-ahb` from the SE node. AHB clocks are acquired and managed through the clock framework; there are no direct GCC register accesses. The reviewed `qcom-geni-se.c.patched` baseline (SHA-256 `586cf472680febcd333dbeb9782adf394cf0e616c0646bdb7aabd93abcc64458`) retains its QUP compatible and optional wrapper AHB-clock changes.
- Made absent ICC paths optional for `-ENODATA` / `-ENOENT`, and skip null paths in bandwidth, tag, enable, and disable helpers.
- Removed `dmas` and `dma-names` from all 20 `qcom,i2c-geni` nodes in the base DTB source. SPI DMA declarations remain. The built-in GENI I²C driver is enabled: `CONFIG_I2C_QCOM_GENI=y`.
- Unified diffs: [source-minimal.patch](source-minimal.patch), [dtb-geni-i2c-dma.patch](dtb-geni-i2c-dma.patch). The config delta is included in `source-minimal.patch`.

## Build and packed image

- Build command: `PATH=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PATH ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- make -j12 Image`
- Build RC: **0**. The two changed objects compiled; the full LTO link and `Image` generation completed. The log contains the tree’s BTF/`resolve_btfids` unresolved-symbol warnings, but no build failure.
- Image SHA-256: `227abd60c3a0d6e12a4e120c9192ccf4759c64c8a9a74a13888aed2029d76216`.
- Packer base: `review-battery-20261204/slice-battery-stage13/boot.img`, SHA-256 `6abbb606912c741b8bb575bacd6b892d2392317abd9eb8d3625c639821be8e92`.
- Candidate: [boot-touch-geni-luna2.img](boot-touch-geni-luna2.img), SHA-256 `6e55b1d66e23b2e77a27619c9dc5f876ecba8963fc9211396a321c45741dd5ed`.

## Structure validation

[structure-validation.json](structure-validation.json) records the full readback. Checks passed:

- Android boot magic: `ANDROID!`.
- Header kernel size at offset 8: **41,875,968**, equal to the built Image.
- Header ramdisk size at offset 16: **54,581,076**, byte-identical to the stage13 base ramdisk.
- Header DTB size at offset 1648: **574,690**, equal to the modified DTB; packed DTB bytes match the DTB input.
- Bootconfig footer: **140 bytes**, byte-identical to base, SHA-256 `87929f6a915f38953e0bccf23099acbce703c95e6d8981e7c6d7d7d2fa02a22c`.
- Packed image size: **97,042,432 bytes**. Kernel, ramdisk, footer, and DTB readbacks all match their intended inputs.
- Decompiled final DTB confirms 20 GENI I²C nodes and no DMA properties on those nodes. DTC emitted only existing `graph_port` warnings.

## Coordinator handoff

This candidate is build- and structure-validated only; it has **not** been boot-tested. Keep the external module `/data/local/tmp/fx3mods/00-i2c-qcom-geni.ko` disabled because the driver is built into this kernel. The exact boot-only command is:

```sh
fastboot boot /home/bruce/kernel_build/fx3_device_analysis/review-touch-geni-20261205/luna2/boot-touch-geni-luna2.img
```

No flash, erase, or boot operation was performed by this build-only worker.

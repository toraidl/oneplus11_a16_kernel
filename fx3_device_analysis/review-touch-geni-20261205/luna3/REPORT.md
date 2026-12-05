# Find X3 GENI I²C / Synaptics touch candidate — luna3

## Crash assessment

XBL records a new `kernel crash Minidump` at 08:57:40, about 48 seconds after the luna2 boot request. There is no luna2 5.15 console record and no fault PC or stack in the retained evidence. The 4.2 MB ores5 record is stock 4.19, while the 375-second 5.15 record predates luna2.

The missing 5.15 GCC provider is a real clock integration gap: vendor Kona data defines QUP1 SE5 at RCG `0x18600/0x18604`, branch status `0x185fc`, and vote register `0x52008`; this tree has `CONFIG_COMMON_CLK_QCOM` disabled. But that gap alone does not establish the luna2 crash cause. In this kernel, an unregistered provider for an existing DT clock phandle returns `-EPROBE_DEFER` (`drivers/clk/clk.c`, `of_clk_get_hw_from_clkspec()`); `clk_get_optional()` converts only `-ENOENT` to NULL (`include/linux/clk.h`). The I²C probe propagates an error from `devm_clk_get_optional()` before its first GENI register read. This weakens the specific theory that luna2 continued with a NULL `se-clk` and hung on GENI MMIO.

An unrelated early kernel or firmware wait, or another clock/MMIO consumer, remains a plausible alternative. The minidump without a luna2 console or fault location cannot distinguish these. Luna3 supplies the missing QUP1 SE5 clock provider and makes clock enable/status failure stop or defer I²C probing; it does not prove that clocks caused the earlier crash.

## Changes

- Added `drivers/clk/qcom/fx3-qup1-se5.c`, a built-in CCF provider for only the SE5 core, M-AHB, and S-AHB outputs. GCC register updates live in clock operations, not the I²C driver.
- The SE5 clock programs the vendor 19.2 MHz `bi_tcxo` table entry: source select 0, HID divider 1, M/N bypass, and `HW_CLK_CTRL_MODE` bit 20. It issues `CMD_UPDATE` and waits for it to clear, enables `CMD_ROOT_EN` and waits for `CMD_ROOT_OFF` to clear, then votes branch bit 27 and checks branch/NOC status. M-AHB and S-AHB use vote bits 20/21 with vendor halt/HWCG behavior. Timeouts and register errors return failure; failed enable leaves GENI MMIO uncalled.
- The output rate of 19.2 MHz is based on the vendor frequency table. The physical `bi_tcxo` rate and register behavior have not been measured on this boot-only candidate.
- Added `CONFIG_QCOM_FX3_GENI_SE5_CLK=y`; retained `CONFIG_I2C_QCOM_GENI=y` and `# CONFIG_COMMON_CLK_QCOM is not set`.
- Added provider phandle `0x705`, backed by GCC syscon phandle `0x16`, and connected only `i2c@a94000` to `se-clk`, `m-ahb`, and `s-ahb`. The wrapper-core phandle and luna2 removal of `dmas`/`dma-names` from all 20 GENI I²C nodes remain. The stock DTBO fragment 66 supplies the enabled `a94000.i2c` node and Synaptics child.
- Build evidence shows the provider initcall at level 4 (`0xffffffc00a586ef4`) before the built-in I²C driver initcall at level 6 (`0xffffffc00a587550`). OF platform devices are populated at `arch_initcall_sync`. If GCC syscon or the clock provider is unavailable, the I²C clock lookup defers; after lookup, AHB and SE5 clock preparation and status checks complete before `geni_se_read_proto()`.

Unified diffs:

- `source-full.patch` and `dtb-full.patch` contain the full change from the reviewed kernel baseline and stock DTB, including the luna2 fixes.
- `source-provider.patch` and `dtb-provider.patch` contain only the luna3 delta over luna2.

## Build and packed image

- Build tree: `/tmp/e5-src`.
- Build command: `PATH=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PATH ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- make -j12 Image`
- Build RC: **0**. The tree emitted its existing BTF duplicate-ID and unresolved-symbol warnings; Image generation completed.
- Image SHA-256: `b670835f5ec1d46521b97f50510445182df42e72754f6fdf513dce59323cf834`.
- Packed image: `/home/bruce/kernel_build/fx3_device_analysis/review-touch-geni-20261205/luna3/boot-touch-geni-luna3.img`
- Packed image SHA-256: `21b7d5f93e6bcb89492c13d53b2d0693a95097ccf58fdaf62823134ca6e8c6e3`.

## Structure validation

`structure-validation.json` records the readback checks. All passed:

- Boot magic: `ANDROID!`.
- Header kernel size at offset 8: **41,875,968**, matches Image.
- Header ramdisk size at offset 16: **54,581,076**, byte-identical to the stage13 ramdisk.
- Header DTB size at offset 1648: **574,927**, matches the packed DTB.
- Bootconfig footer: **140 bytes**, byte-identical to stage13, SHA-256 `87929f6a915f38953e0bccf23099acbce703c95e6d8981e7c6d7d7d2fa02a22c`.
- Packed size: **97,042,432 bytes**. Kernel, ramdisk, footer, and DTB readbacks match their inputs.
- Decompiled DTB contains all 20 GENI I²C nodes without DMA properties; `i2c@a94000` uses provider phandle `0x705` and retains wrapper-core phandle `0x2a7`.
- DTB SHA-256: `208cdd42be37872b6f0a57520f41f4adcb0fca0e232cb8177554e7e19dc6ed08`.

## Coordinator handoff

This is build- and structure-validated only. It has **not** been boot-tested, and no device operations were performed. Keep `/data/local/tmp/fx3mods/00-i2c-qcom-geni.ko` disabled because GENI I²C is built in.

```sh
fastboot boot /home/bruce/kernel_build/fx3_device_analysis/review-touch-geni-20261205/luna3/boot-touch-geni-luna3.img
```

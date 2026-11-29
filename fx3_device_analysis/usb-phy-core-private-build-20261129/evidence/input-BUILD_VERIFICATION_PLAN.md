# Frozen-core build and verification plan (not executed)

This is a plan only. No core Image rebuild, device operation, module load, or ELF hard
patch was performed.

## Build scope

1. Make a new private copy/overlay of the kernel source. Do not edit the shared
   `oneplus11_a16/kernel_platform` tree in place.
2. Apply `../patches/0001-usb-phy-allow-incomplete-charger-cable-sets.patch` only to
   `common/drivers/usb/phy/phy.c` in that private copy/overlay.
3. Rebuild the GKI core with the same toolchain/configuration used for the frozen
   image. The observed prior build used, from `common`:

   ```sh
   make LLVM=1 DEPMOD=depmod \
     DTC=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/build/kernel/build-tools/path/linux-x86/dtc \
     O=<private-out>/gki_kernel/common -j4 gki_defconfig
   # enable the same LTO_CLANG_THIN/THINLTO configuration as the frozen build, then
   make O=<private-out>/gki_kernel/common LLVM=1 DEPMOD=depmod \
     DTC=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/build/kernel/build-tools/path/linux-x86/dtc \
     -j4 Image modules Image.lz4 Image.gz
   ```

   The exact frozen-image production invocation may also include the vendor build
   wrapper's ABI/copy steps; reproduce those steps rather than substituting another
   configuration. Do not use this plan to produce a candidate until the root thread
   approves the public behavior change.

## Offline verification gates

1. Patch/application: patch must apply to pristine `common/drivers/usb/phy/phy.c`
   with zero offsets/fuzz. Current private dry-run: PASS.
2. Compile: `drivers/usb/phy/phy.o` and the full core Image must build with zero new
   warnings treated as errors by the existing build.
3. ABI: compare rebuilt `Module.symvers`/vmlinux export CRCs with the frozen
   kernel-first table SHA-256 `b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f`.
   This patch adds/removes no exported symbol and does not change `struct usb_phy`;
   any CRC drift in existing exports is a hard failure unless independently proven
   to be unrelated compiler noise and accepted by root review.
4. Frozen module pairing: re-run the strict 32-module audit in kernel-first then
   peer-fallback order. Required existing baseline: 32 modules, 1,487 imports,
   zero CRC mismatches, zero untracked imports, module_layout CRC present in all 32.
5. Image/package provenance: record vmlinux build ID, reconstructed Image hash,
   boot-v2 readback, cmdline hash, exact CPIO path diff, stock DTBO pin/merge proof,
   and SHA-256 manifest. The 7216 baseline package elements (cmdline, repaired DT,
   clock contract, secondary-disabled state, 14-IIO association, 173-read baseline)
   must remain unchanged except for the intentionally rebuilt core Image.
6. Behavioral regression matrix before any device use:
   - no `extcon` property: unchanged;
   - `vbus_nb.notifier_call` present: unchanged raw `EXTCON_USB` registration;
   - provider exposing all four charger cables: same four registrations/order and no new log;
   - provider exposing a proper subset: subset registered, missing IDs skipped, probe no longer fails;
   - provider exposing none (this target): no charger notifier registered, one explicit
     informational log, charger type remains conservatively unknown/absent, no fake cable/event;
   - `-ENOMEM` or any non-`-EINVAL` registration error: still fatal.
7. Future read-only runtime gate, if separately authorized: report provider supported
   cables, OF association, notifier result, and actual SSPHY bind only. Do not read ADC,
   force/switch role, enable PHY, touch MMIO, or infer PHY init/UDC from bind.

## Expected target-specific static outcome

For `/soc/ssphy@88e8000 -> extcon <0x70b> -> qcom,usb-pdphy@1700`, the USBPD provider
exposes `EXTCON_USB`, `EXTCON_USB_HOST`, and `EXTCON_DISP_DP` but no
`EXTCON_CHG_USB_{SDP,CDP,DCP,ACA}`. The patched core should skip all four missing
charger cable registrations, log the explicit no-charger-cable diagnostic, continue
`usb_add_phy_dev()`, and allow the SSPHY probe to proceed to its remaining resource/
initialization logic. This is only a predicted static outcome, not a claim of PHY
initialization, link training, role operation, PD completion, or UDC/data function.

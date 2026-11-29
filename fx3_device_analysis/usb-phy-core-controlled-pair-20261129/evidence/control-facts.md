# Controlled-pair control facts (working note)

Exclusive writable root: `/home/bruce/kernel_build/fx3_device_analysis/usb-phy-core-controlled-pair-20261129/`.
Fixed single private source path for both builds: `builds/src-controlled` under that root.

Hard boundaries: no ADB/fastboot/ARTEMIS/device prepare/boot/SMC/MMIO/module load; no subagents; no Git checkout/worktree/branch; no modification/rollback/cleanup of shared source, shared build outputs, PROGRESS, old images/prior deliveries, or other workers' directories. Ordinary file copies, host tests, private core builds, and offline boot packaging are allowed inside the exclusive root.

Required source inputs/hashes:
- exact IKCONFIG SHA256 `2fd02f997518680e6bb585bb2f04d22d438e38e14a8dda4abfac7b2225d01a1a`
- patch 0002 SHA256 `ded84f323e042a582bfc4f3954132aa7a70594d63a81e9be112c4b402ddde02e`
- unpatched `drivers/usb/phy/phy.c` SHA256 `ec12426ededa8aa729deb845eec962faa2502beab195e97f38f5cc985e88dcd7`
- dirty `drivers/of/kexec.c` SHA256 `4a593c79f563de4f0d2e64d0362b5c05485834673ad64beaf98e7277348b01d1`
- dirty `kernel/module.c` SHA256 `f3062cd8f9843c139e0bd6cd64f632a5b1ca693d5cad0736855399037b65cd32`
- dirty `mm/cont_pte_hugepage.c` SHA256 `e8f28a75e4b7674480cb6a0fdd6dfd05db36d3063dc636ed4ef05906a337f0ea`
- untracked `arch/arm64/configs/consolidate_defconfig` SHA256 `4a6ec8c25f0e3937af82c9de02343ec4110fd58ab5e98f72f2c942289926b57f`
- incbin stock FDT SHA256 `82692728441a1a0b0623098960dbb0e0e670b6f588d440feda801b9221651700`, read-only absolute input `/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/out/stock-boot-fdt.dtb`

Frozen reference hashes: Image `0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d`; vmlinux `8d05d7468729dbc47466405bed77e94f088495c974ecfc6a5ef17e21c749dfe0`; kernel-first Module.symvers `b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f`.

Build metadata/toolchain pin: Android clang r450784e 14.0.7 + LLD 14.0.7; `ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- DEPMOD=depmod`; Android DTC 1.6.0; `KBUILD_BUILD_TIMESTAMP='Sat Nov 28 11:19:39 CST 2026'`; `KBUILD_BUILD_USER=bruce`; `KBUILD_BUILD_HOST=bruce-GEM12`; pre-link `.version=3` so generated compile version is `#4`; private `.scmversion` exact `-o-g5f6c469e916c-dirty` yielding UTS `5.15.197-o-g5f6c469e916c-dirty`. Resetting `.version` to 3 before the patched incremental link is an explicit controlled metadata pin, not a hidden output edit.

Required same-path experiment: build unpatched baseline, save artifacts/manifests, apply only reviewed 0002 `drivers/usb/phy/phy.c` patch in the same tree, rebuild incrementally with identical toolchain/config/release/metadata, save patched artifacts/manifests. Do not repeatedly full-rebuild to chase frozen bytes.

Acceptance wording: even if baseline does not reproduce frozen `0ff4`, output may be a root-reviewable new-baseline Arm A/B experiment package only if source/config/toolchain/ABI/single-variable evidence is auditable. Do not call it equivalent or device-ready. Arm A uses new unpatched Image; Arm B same-path patched Image. Only kernel differs; DT/cmdline/CPIO byte-identical to tested 7216 provider-only package. No device execution. Future A must be separately authorized/reviewed before B; no automatic consecutive boots.

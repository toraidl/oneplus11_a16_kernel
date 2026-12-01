# r47 Find X3 QSEE SMC64 build

The kernel work tree is `/home/bruce/kernel_build/fx3_device_analysis/r47-kernel-work/kernel`. Patches 0001–0005 are the previous r47 series. Apply [0006](patches/0006-firmware-qcom-decouple-vendor-qsee-smc64-from-mainline-probe.patch) and [0007](patches/0007-misc-qseecom-record-first-userspace-scm-dispatch.patch) on top. All seven patches applied with zero fuzz to a scratch copy of the affected r38 files and reproduced the 14 files in the build tree byte-for-byte.

## Build and pack

Run from this candidate directory. The DTB script creates a new output and refuses to overwrite a previous artifact.

```sh
export PATH="/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PATH"
export ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu-
make -C ../kernel olddefconfig
make -C ../kernel -j12 Image
python3 patch-dtb.py ../../phase2-ufs-qos-20261130/candidate/dtb-v3e-qos.dtb dtb-r47-scm64.dtb
kernel=../kernel/arch/arm64/boot/Image
ramdisk=../../review-adbd-exit-opus-20261201/r46-offline.045z9V/initramfs-r46.cpio.gz
cmdline=../../review-dwc3-iommu-sol-20261201/r38-build/cmdline.txt
python3 ../../phase2-ufs-e4-20261130/tools/pack_boot.py \
  r47-scm64.img "$kernel" "$ramdisk" dtb-r47-scm64.dtb "$(cat "$cmdline")"
python3 verify-boot.py r47-scm64.img "$kernel" "$ramdisk" dtb-r47-scm64.dtb "$cmdline"
sha256sum -c r47-scm64.img.sha256
```

Clang and LLD 14.0.7 built the Image with ThinLTO and CFI. Both make commands returned 0. The config hash is identical before and after `olddefconfig`. The build emitted no compiler diagnostics. The 5 duplicate BTF ID types and 11 unresolved BTF symbol names match the previous r47 build. See [build.log](build.log), [symbols.txt](symbols.txt) and [verification.txt](verification.txt).

| Artifact | Bytes | SHA-256 |
|---|---:|---|
| Image | 42007040 | `9f47906f7065aa229ecd42f782af043f2d7c9ca4eaf60bfcf36c66a8d3bb3750` |
| vmlinux | 517413352 | `1595d9a9cb9cb011bab9bd8abb48b639a4457dda19e4c8050a817cd10db2ee3d` |
| dtb-r47-scm64.dtb | 574241 | `d4843adb956eb8880aa2e531429fe99f6a1adae2976eaead022d027b2b54ea9b` |
| r47-scm64.img | 54669312 | `d08ea4a119d3b6b26f46a068b2907ce56ce7bbe830b7f0bfc91adca9a5fc093f` |

[Payload readback](payload-readback.txt) contains offsets, sizes and hashes. The previously booted no-match control and this candidate have identical headers and identical bytes after the kernel payload.

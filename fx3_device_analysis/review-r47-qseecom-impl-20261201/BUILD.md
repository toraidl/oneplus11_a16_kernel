# Final r47 offline build and pack

The original milestone build record follows below. The final candidate uses series `0001` through `0005`, the same work tree and Clang/LLD 14.0.7.

```sh
cd /home/bruce/kernel_build
f="$PWD/fx3_device_analysis"
k="$f/r47-kernel-work/kernel"
out="$f/review-r47-qseecom-impl-20261201"
temp=$(mktemp -d)
export PATH="$PWD/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PATH"
export ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu-
make -C "$k" olddefconfig
make -C "$k" -j12 Image
"$k/scripts/dtc/dtc" -I dtb -O dts \
  "$f/phase2-ufs-qos-20261130/candidate/dtb-v3e-qos.dtb" -o "$temp/dtb-v3e-qos.dts"
patch -o "$temp/dtb-r47-scm.dts" "$temp/dtb-v3e-qos.dts" "$out/dtb-r47-scm.dts.diff"
"$k/scripts/dtc/dtc" -I dts -O dtb "$temp/dtb-r47-scm.dts" -o "$out/dtb-r47-scm.dtb"
ramdisk="$f/review-adbd-exit-opus-20261201/r46-offline.045z9V/initramfs-r46.cpio.gz"
cmdline="$f/review-dwc3-iommu-sol-20261201/r38-build/cmdline.txt"
python3 "$f/phase2-ufs-e4-20261130/tools/pack_boot.py" "$out/r47.img" \
  "$k/arch/arm64/boot/Image" "$ramdisk" "$out/dtb-r47-scm.dtb" "$(cat "$cmdline")"
```

`olddefconfig` and final `Image` build both returned 0. The final config is byte-identical to Devin's first-milestone config. `config.diff` remains the full delta from r38. ION is built with the existing `CONFIG_QSEECOM=y` and does not add a config flag.

The final build emitted no compiler warnings or errors. The BTF duplicate-ID and unresolved-symbol warning names match Devin's prior build. DT compile and readback completed successfully with vendor-tree warnings recorded in `dtc-r47.log`.

```text
Image              42007040 bytes  87eb370378de0b73a21ce782b0e6833ae71d563b36e3846004f6c13fc85fb20f
vmlinux           517368464 bytes  a69f4531b190a86d0dd912681abd29578e04460ca16720cfda9bd447513d7580
dtb-r47-scm.dtb      574269 bytes  5c64b8f395a01229ce26733c029782664af1436bd331e93f32293700092b396c
r47.img            54669312 bytes  ca90f22404195fa51e03d5856b7178716a41c7974e23f947c9a2b3696f81a0bb
```

The linked image contains `qsee_ion_ioctl`, `qseecom_probe`, `qseecom_ioctl`, `qseecom_compat_ioctl`, `qseecom_mem_init`, `qcom_scm_qsee_smc_call`, `scm_call2`, `scm_call2_noretry` and the bridge allocation, initialization and registration symbols. The image is Android boot v2 with 4096-byte pages. Header, command line, kernel, ramdisk, DTB, padding and total length were checked by reading the packed file.

---

## Historical build record from Devin's first milestone

# r47 QSEECOM first-milestone build record

## Tree and toolchain

- Work tree: `/home/bruce/kernel_build/fx3_device_analysis/r47-kernel-work/kernel`
- Base tree copied from: `/home/bruce/kernel_build/fx3_device_analysis/review-dwc3-iommu-sol-20261201/r38-build/kernel`
- Toolchain: `/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin` (clang/LLD 14.0.7)
- No writes were made to the r38 tree or vendor trees.

## Exact commands

```sh
cp -a /home/bruce/kernel_build/fx3_device_analysis/review-dwc3-iommu-sol-20261201/r38-build/kernel \
  /home/bruce/kernel_build/fx3_device_analysis/r47-kernel-work/kernel
cd /home/bruce/kernel_build/fx3_device_analysis/r47-kernel-work/kernel
scripts/config --enable QSEECOM --enable QSEE_SHM_BRIDGE \
  --enable DMABUF_HEAPS --enable DMA_CMA --enable CMA \
  --enable DMABUF_HEAPS_SYSTEM --enable DMABUF_HEAPS_CMA \
  --enable DMABUF_HEAPS_DEFERRED_FREE --enable DMABUF_HEAPS_PAGE_POOL
export PATH=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PATH
export ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu-
make -C /home/bruce/kernel_build/fx3_device_analysis/r47-kernel-work/kernel olddefconfig
make -C /home/bruce/kernel_build/fx3_device_analysis/r47-kernel-work/kernel -j12 Image
```

`olddefconfig` rc: **0**. Final `make -j12 Image` rc: **0** (`build.rc`).

## Config delta

The full diff is in `config.diff`. Relevant final values:

```text
CONFIG_COMPAT=y
CONFIG_CMA=y
CONFIG_QCOM_SCM=y
# CONFIG_QCOM_SCM_DOWNLOAD_MODE_DEFAULT is not set
CONFIG_QSEE_SHM_BRIDGE=y
CONFIG_QSEECOM=y
CONFIG_DMABUF_HEAPS=y
CONFIG_DMABUF_HEAPS_SYSTEM=y
CONFIG_DMABUF_HEAPS_CMA=y
CONFIG_GENERIC_ALLOCATOR=y
CONFIG_DMA_CMA=y
```

## Output artifacts

```text
arch/arm64/boot/Image  size 41941504 bytes  sha256 54859e21ab96f0d96bfe1f0ae5611578c24d0abd3ef11cbe1e4f5360a38b5db5
vmlinux                size 517177584 bytes sha256 7c26d98a40af00c86e1bf9ca8408735b8ddbd3f474cf745d8c51f6eba619053f
```

The r38 Image was 41875968 bytes; the r47 Image grew by 65536 bytes.

## Symbol check

`nm vmlinux` contains the expected linked symbols, including:

```text
T qcom_scm_qsee_is_available
T qcom_scm_qsee_smc_call
T scm_call2
T scm_call2_noretry
T qtee_shmbridge_allocate_shm
T qtee_shmbridge_deregister
T qtee_shmbridge_free_shm
T qtee_shmbridge_init_once
T qtee_shmbridge_is_enabled
T qtee_shmbridge_query
T qtee_shmbridge_register
T qseecom_mem_init
T qseecom_mem_region_base
T qseecom_mem_region_size
T qseecom_mem_region_valid
t qseecom_probe
t qseecom_ioctl
t qseecom_open
```

A longer symbol extract is in `verification.txt`.

## Warnings

There are **no compiler warnings or errors** from the added files in the final build (`grep -Ei '(^|: )(warning|error):' build.log` is empty). The final link emits the same pre-existing BTF/resolve_btfids warnings seen in the r38 build log, including duplicate BTF IDs and unresolved references such as `vfs_getattr`, TCP helpers, `dentry_open`, and `__add_to_page_cache_locked`. They do not appear to be introduced by this patch series.

## Patch-series check

Both patch files pass a reverse-apply dry run in the copied tree:

```text
patch -p1 -R --dry-run patches/0001-firmware-qcom-add-qsee-scm-transport-and-shm-bridge.patch  rc=0
patch -p1 -R --dry-run patches/0002-misc-add-legacy-qseecom-transport-and-cma-heaps.patch  rc=0
```

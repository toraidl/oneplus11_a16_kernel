# r47m-sg offline build

Packaging inputs are the original r47m artifacts and the prebuilt SCSI generic module from the vendor kernel build environment already retained with r47m. The latter has `CONFIG_CHR_DEV_SG=m`, Clang ThinLTO and CFI, and compatible loadable-module metadata. Its exact SHA-256 is in `SHA256SUMS`. The resulting image is an offline candidate.

```bash
F=/home/bruce/kernel_build/fx3_device_analysis
B=$F/review-r47-qseecom-module-20261201
D=$F/review-r47m-qseecomd-20261202
DTB=$F/phase2-ufs-qos-20261130/candidate/dtb-v3e-qos.dtb
CMDLINE=$F/review-dwc3-iommu-sol-20261201/r38-build/cmdline.txt
cp "$B/work/scm-kbuild-out/drivers/scsi/sg.ko" "$D/sg.ko"
cp "$B/"{Image-r47m,qseecom.ko,qcom-scm.ko} "$D/"
# initramfs-lists/ contains the exact patched inputs for this step.
python3 "$B/tools/edit-initramfs.py" "$B/initramfs-r47m.cpio.gz" \
  "$D/initramfs-r47m-sg.cpio.gz" "$D/patches/initramfs-spec.json"
python3 "$F/phase2-ufs-e4-20261130/tools/pack_boot.py" "$D/r47m-sg.img" \
  "$D/Image-r47m" "$D/initramfs-r47m-sg.cpio.gz" "$DTB" "$(cat "$CMDLINE")"
python3 "$B/tools/verify-boot.py" "$D/r47m-sg.img" "$D/Image-r47m" \
  "$D/initramfs-r47m-sg.cpio.gz" "$DTB" "$CMDLINE" "$B/r47m.img"
python3 "$B/tools/offline-gate.py" "$B/kernel/vmlinux" \
  "$B/kernel/modules.builtin" "$D/r47m-sg.img"
(cd "$D" && sha256sum -c SHA256SUMS)
```

`patches/0001-initramfs-add-sg.patch` adds `sg.ko` at entry 52 in the existing strict first-stage load list, after `ufs_qcom.ko` at entry 33 and `qseecom.ko` at entry 51. It also supplies the empty module dependency entry and the module's advertised alias. No module source patch or QSEE/SCM recompilation was required.

The original and new image both pass the offline gate. The candidate contains 52 modules and 2,813 checked version entries, including 95 introduced by SG. Export collisions, CRC mismatches, unresolved symbols, out-of-order dependencies and invalid options are all zero. The packed header, banner, Image, DTB, command line and padding passed readback. Reading the packed ramdisk back confirmed each of the three delivered module hashes, one added record and exactly three changed module lists. The other 72 original records are byte-identical.

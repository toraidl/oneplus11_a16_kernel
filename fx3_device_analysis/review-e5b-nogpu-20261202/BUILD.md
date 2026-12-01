# E5b-noGPU build

Offline build plus one reviewed device run. The r38 tree, vendor trees,
E5b and earlier review directories were not modified. The only device
writes are the reserve5 tail (runner) and a temporary
`/data/local/tmp/fx3-ion-probe` on the 5.15 boot; stock was restored.

## Inputs (hash-pinned in `scripts/build-nogpu.sh`)

- `review-r47m-qseecomd-20261202/Image-r47m` `e1b813fd…`
- `review-r47m-qseecomd-20261202/initramfs-r47m-sg.cpio.gz` `dd761e97…`
- `review-r47m-qseecomd-20261202/r47m-sg.img` `39f2523e…` (header reference)
- `phase2-ufs-qos-20261130/candidate/dtb-v3e-qos.dtb` `f7686af1…`
- `review-dwc3-iommu-sol-20261201/r38-build/cmdline.txt` `7c6b20a4…`
- `phase2-ufs-e4-20261130/tools/pack_boot.py` `97aba566…`
- `review-r47-qseecom-module-20261201/tools/edit-initramfs.py` `d2df862d…`
- E5b `fx3-early-adb` `aa79957c…`, `fx3-ion.ko` `1440c738…`,
  `qseecom.ko` `dab05841…`, `fx3-ion-probe` `95f24e22…`

## Build

```sh
cd fx3_device_analysis/review-e5b-nogpu-20261202
bash scripts/build-nogpu.sh
```

The script derives the 53-entry lists from the r47m-sg cpio itself:
`base load[:-2] + fx3-ion.ko, qseecom.ko, sg.ko`. It writes
`initramfs-lists/`, the two specs in `patches/`, and runs
`edit-initramfs.py` twice: first for the module (qseecom.ko metadata),
then for the probe (fx3-early-adb 100755 metadata). The probe is added
because the post-`switch_root` adb shell cannot see the initramfs root;
in the run it was pushed to `/data/local/tmp` instead.

## Verify

```sh
python3 scripts/verify-nogpu.py e5b-nogpu.img <Image> <initramfs> \
  dtb-nogpu.dtb <cmdline> <r47m-sg.img> <r47m-sg initramfs>
python3 ../review-r47-qseecom-module-20261201/tools/offline-gate.py \
  ../review-r47-qseecom-module-20261201/kernel/vmlinux \
  ../review-r47-qseecom-module-20261201/kernel/modules.builtin \
  e5b-nogpu.img
```

Outputs: `logs/payload-readback.txt`, `logs/offline-gate.txt`.

## Device run

Runner: `scripts/run-e5b-nogpu-8t.sh` (adapted from `run-e5a-8t.sh`).
It only `fastboot boot`s the image, writes the reserve5 tail, sets the
X3 permissive for the tail and collects dmesg; `post.sh` restores
SELinux. The run was a single boot; no `fastboot flash`, no partition
write, no slot/vbmeta change. Return to stock was `adb reboot` from the
5.15 shell. The probe was run manually from the 5.15 shell after the
runner returned (see `e4f-e5b-nogpu-run-…/ion-probe.txt`).

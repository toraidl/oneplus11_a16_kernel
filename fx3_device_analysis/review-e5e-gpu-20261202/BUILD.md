# Reproduce E5e-gpu offline

From this directory run:

```bash
./scripts/build-e5e.sh > verification.txt 2>&1
sha256sum -c SHA256SUMS
```

The builder hash-checks E5b and its 56-module initramfs, Image-r47m,
the original DTB, the r38 cmdline, the boot packer and the gate inputs.
It starts from E5b's DT generator with the [GPU delta](patches/0001-gpu-probe-dtb.patch),
packages the image with the original boot packer, and uses E5b's
readback verifier plus the r47 offline module gate. The packed DTB
comparison uses the released E5b image as the control. All generated
outputs go into this delivery directory.

# Kernel source trees — where they are and which one is correct

## Durable paths (outside /tmp)

| Path | What it is | Size |
|---|---|---|
| `/home/bruce/kernel_build/.kernel-sources/e5d9-v8-kernel-out` | Pristine full 5.15 tree that produced the working Image `94c4cc16`. Contains the FX3 board patches (`FX3SEL` 46x in `security/selinux/hooks.c`) and the module bypass. | 4.7 G |
| `/home/bruce/kernel_build/.kernel-sources/e5-src` | Working copy of the above with the GENI patches (compatible `qcom,qupv3-geni-se`, optional AHB clocks). This is the build tree. | 4.7 G |

`/tmp/e5d9-v8-kernel-out` and `/tmp/e5-src` are now **symlinks** to the
paths above, so existing scripts and the running worker keep working. If
`/tmp` is cleared, the symlinks disappear but the real trees survive; just
recreate the links.

`.kernel-sources/` is excluded by `.gitignore` and must never be committed.

## Why they were in /tmp, and why that was wrong

The working kernel was discovered by forensics as an in-tree build under
`/tmp/e5d9-v8-kernel-out` (4.7 G). That location was a leftover of the
original build, not a deliberate choice. `/tmp` is **not** a tmpfs on this
host (it is the same ext4 as `/`), so a reboot does not clear it, but:

- `systemd-tmpfiles` ages and deletes old `/tmp` entries (default 10 days);
- the root filesystem is 98% full (38 G free), so space pressure or a
  cleanup can remove it;
- the tree is the **only** copy of the FX3 board patches; they are not in
  any git repository and cannot be reconstructed from upstream.

Moving them was a same-filesystem rename (`mv`), so it used no extra space.

## Which tree is correct for a build

- **Correct:** `.kernel-sources/e5-src` (or `/tmp/e5-src` via the symlink).
  It boots: Image `d35fedd7` (compatible) and `95c83605` (optional AHB
  clocks) were built and booted from it.
- **Reference only:** `.kernel-sources/e5d9-v8-kernel-out`. It is the
  pristine source that produced the working Image; do not build in place.
- **Wrong:** `oneplus11_a16/kernel_platform/common`. Rebuilds from that
  checkout freeze at ~4.5 s: it lacks the FX3 board patches (`FX3SEL`
  appears 52x in the working Image, 0x in a rebuild from common).

The `kernel.bin` (`94c4cc16`) that a worker extracted from
`slice-battery-stage13/boot.img` is the **old working Image already inside
that boot image**, used only as a structural reference (offsets, DTB,
ramdisk, cmdline size). The final boot image must contain a **freshly
built Image from e5-src** with the GENI/i2c changes; reusing `94c4cc16`
would silently drop them.

## Key hashes (durable copies)

```
Image (pristine tree)              94c4cc162a5891b9a116fdfd...
.config                            byte-identical to the config embedded in Image 94c4cc16
security/selinux/hooks.c           FX3SEL x46
drivers/soc/qcom/qcom-geni-se.c    586cf472680febcd333dbeb9...  (patched)
drivers/i2c/busses/i2c-qcom-geni.c aa946fcbbab4d5b03413754a...  (patched)
```

## Recreate the build tree from the pristine copy

```sh
cp -a /home/bruce/kernel_build/.kernel-sources/e5d9-v8-kernel-out /tmp/e5-src
# then apply the two GENI patches, or copy the two .patched files from
# fx3_device_analysis/review-touch-geni-20261205/
```

Build toolchain and command are recorded in
`review-touch-geni-20261205/STATUS.md` and `PROGRESS.md`.

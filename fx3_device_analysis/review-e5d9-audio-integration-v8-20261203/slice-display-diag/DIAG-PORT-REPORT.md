# E5D9 display telemetry review

## Result

No kernel source patch is needed for the requested `fx3_disp_state` telemetry.
The E5D9 ramdisk already contains `msm_drm.ko` with the read-only `0444`
parameter, the SDE kickoff and PP-done IRQ counters, and the requested display
state fields. The parameter was missed because the raw boot image's ramdisk is
gzip-compressed; the string is visible after extracting `msm_drm.ko`.

The requested check that `strings` find `fx3_disp_state` in the standalone
kernel `Image` is not applicable to this implementation. `msm_drm` is built as
a loadable module (`obj-m += msm_drm.o`), so its parameter string belongs in
`msm_drm.ko`, not the kernel `Image`. I did not add a fake duplicate string to
the kernel. The E5D9 module and a fresh module rebuild both pass the meaningful
string check; the standalone `Image` does not.

## Build and source lineage

- E5D6 `build.sh` and E5D8 `build.sh` run their `build-modules.sh`, compile the
  host `bootconfig` tool, then pack and verify. Their module scripts rebuild
  `msm_kgsl.ko`; they do not build the kernel `Image`.
- The E5D6 report says its `Image` is byte-identical to E5D0. The E5D8 report
  carries it byte-identically from E5D6. E5D0's report says it carries the
  E5BH `Image`, and E5BH says its `Image` is byte-identical to E5BG. Thus D6,
  D8, and D9 inherit the same `Image` (SHA-256
  `94c4cc162a5891b9a116fdfd3e1af230874e5a6faccf829ff9a9ba0c6143ef53`,
  41,875,968 bytes); those scripts do not identify a kernel `Image` build
  command or its original source checkout.
- The exact display module source/build tree is
  `review-e5bh-display-diag-dbv-20261203/work/display-drivers`. Its
  `msm_drm.ko` is byte-identical to the module extracted from the shipped E5D9
  image (SHA-256 `116b63682192c019939c38f3cf9ce619b96a88854cce6e9bdad4a1c2ba27f685`).
  This is stronger provenance than inferring the module source from the
  unchanged standalone kernel `Image`.
- For a bounded Image rebuild, I used a temporary clean copy of the available
  `review-e5aw-dmaheap-20261202/kernel` source and a private output directory
  seeded with E5D8's `.config` and `Module.symvers`. The prepared-output build
  completed, but it did not reproduce the packaged `Image`; do not use it as a
  candidate. Its output and delta are recorded below and in
  `delta-inventory.tsv`.

## Telemetry source evidence

The E5BH display source registers
`module_param_cb(fx3_disp_state, &fx3_disp_state_ops, NULL, 0444)` in
`msm/sde/sde_kms.c`. The callback returns commits, kickoffs, write/read-pointer
IRQ counts, PP-done IRQ count, CRTC activity, plane and framebuffer fields,
backlight wire value, and ESD `0x0a`. The kickoff increment is in
`sde_encoder_phys_cmd.c`'s kickoff path; the PP-done increment is in its
PP-done IRQ handler. The exact E5D9 module contains the callback and matching
format string.

E5D2 adds several separate transition markers (`bind_rc`, `hw_init_rc`,
`cold`, `panel_prep_rc`, `panel_en_rc`, `last_bl_power`, `first_done`, and
`last_commit_stat`). They are not in the field list requested for this small
telemetry input, so they are not being added here.

## Rebuild and ABI evidence

- `msm_drm.ko` rebuilt from the E5BH source using Clang `r450784e`,
  `CONFIG_ARCH_KONA=y`, `CONFIG_WERROR=y`, E5D8's prepared output, and the
  provider symbol tables used by the display build. The module build completed
  without warnings or errors; see `module-build.log`.
- The rebuilt module SHA-256 is
  `2bb6c5d471abd9a010a383f66bc3be532db7406b32a20b3d774f1f73bf8fa0c3`.
  `__versions` is byte-identical (38,336 bytes), its undefined symbol set is
  identical (598 symbols), and `vermagic` and `depends` match E5D9. The
  executable/data section sizes match; `.rodata` grows by `0x460`. The
  196,504-byte total file growth is build/debug/source-path data, not an ABI
  change. Details are in `abi-check.txt`.
- The prepared-output kernel `Image` build completed with Clang `r450784e`,
  using E5D8's `.config` and `Module.symvers` as inputs. Kbuild normalized
  generated configuration symbols; the resulting output `.config` hash is
  `556bd481846946be4e1956d33fba35e70052a359a1548b27e48aacc8359ff5ab`, while
  `Module.symvers` stayed byte-identical at
  `b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f`.
  The rebuilt `Image` is SHA-256
  `c21ebacba5f1f5d65acafe5dbc6db1cf2642ba15dfd0ce1c3fa5b62a58faca25`,
  43,182,592 bytes: 1,306,624 bytes larger than D9, with 38,112,969 differing
  positions in the shared prefix. It contains no `fx3_disp_state`, as
  expected for the modular driver.

## Packaging guidance and residual

The separate combined-image pack step should carry the existing E5D9
`lib/modules/5.15/msm_drm.ko` forward. Verify the extracted module member and
its hash after packing; a `strings` scan of the compressed outer image is not
a sufficient check. If that module is retained, this telemetry feature needs
no additional source delta. The E5D2-only transition markers would require a
separate, explicit scope decision.

This is offline verification only. No phone, flash, commit, or push was used;
live readability of `/sys/module/msm_drm/parameters/fx3_disp_state` and live
counter increments remain unverified here.

## Files

- `patches/NO-PATCH-REQUIRED.md`: why no unified kernel patch is emitted.
- `strings-proof.txt`: module-vs-Image string evidence.
- `delta-inventory.tsv`: packaged and rebuilt object hashes and deltas.
- `module-build.log`, `image-build-prepared.log`, `build.log`: build evidence.

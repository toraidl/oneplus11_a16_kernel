# E5ap offline build: corrected Find X3 cold takeover

**Result: all nine brief gates PASS. No blocker.**

| Artifact | SHA-256 | Size |
|---|---|---|
| `E5ap-cold-takeover.img` | `22435f0a0f2c985139a37d4445a772322aa3cfcfb5d8824604d4962273038aba` | 79,908,864 |
| `work/initramfs-e5ap.cpio.gz` (packed ramdisk) | `8efe92e0088d10e775e24c50feda42efe54f3e4d37d812c74a5b097308076ce7` | 37,447,295 |

Brief: [../review-e5ap-cold-takeover-fix-20261202/BRIEF.md](../review-e5ap-cold-takeover-fix-20261202/BRIEF.md).
Checksums: [SHA256SUMS](SHA256SUMS). Delta manifest: [delta-manifest.tsv](delta-manifest.tsv).
No device was accessed: no adb, fastboot, flashing or mounting. Nothing outside
this directory was modified. Nothing was committed or pushed.

## What changed (exactly four initramfs members vs E5al)

| Member | E5al SHA-256 | E5ap SHA-256 | Content |
|---|---|---|---|
| `lib/modules/5.15/msm_drm.ko` | `cda298ee…` | `45ab9c59a5c2ce5dc72381e0bca0d56107f9d3cb00c90ab38fbe0c16220cde22` | pristine E5t display + `0001` (Neon corrected) + `0003` (reglog), zero fuzz |
| `lib/modules/5.15/dispcc-sm8250.ko` | `85991c6c…` | `dd866fe96ed273c77b425d9a8532295b1a0c1a88ef0b27260a6ec6713b5d8767` | Stage A clocks + `0002` (7 clocks) |
| `fx3-drm-test` | `de4ee992…` | `129ed89e9a887a14c1e32f6f61373f999878d709b521875aa417cf0b72927a6c` | static NDK r28c build of `PATCHES/fx3-drm-test.c` (`464d37db…`) |
| `lib/modules/5.15/modules.options` | `52228acc…` | `d8de2285dd9c883c304846e1251f714bc1f443f94fbd9ac45c8ec1374ef4263f` | E5al content + `options msm_drm fx3_cold_takeover=1\n` |

These stay byte-identical: Image-r47m `e1b813fd…`, DTB `8a3ff3f6…`, cmdline
`7c6b20a4…` (boot header equals E5al outside the size fields), `init`,
`modules.load`, `modules.dep`, `mdss-pll.ko`, `clk-qcom.ko`, and all other
90 newc records. modules.options matches the E5ao packed hash, which is
expected because the input and the append are the same.

## Gate results

| # | Gate | Result | Evidence |
|---|---|---|---|
| 1 | Input hashes: 8 inputs, 5 patch files, 4 pristine-source identities | PASS | [logs/gate1-input-hashes.txt](logs/gate1-input-hashes.txt), [logs/patches.sha256](logs/patches.sha256) |
| 2 | `patch --fuzz=0 -p1`: 0001 and 0003 on the display tree, 0002 on clocks. All exit 0 with no offset or fuzz lines and no new `.rej`/`.orig`. 18 files changed, 344 insertions and 10 deletions. Every staged source file is hashed, and the tree was unchanged after the build. | PASS | [logs/stage.txt](logs/stage.txt), [logs/patch-0001.log](logs/patch-0001.log), [logs/patch-0002.log](logs/patch-0002.log), [logs/patch-0003.log](logs/patch-0003.log), [logs/applied-diffstat.txt](logs/applied-diffstat.txt), [logs/staged-source.sha256](logs/staged-source.sha256), [logs/post-build-source-check.txt](logs/post-build-source-check.txt) |
| 3 | `VENDOR_KBUILD=1` build of both modules. One MODPOST each, with zero warnings, errors or undefined symbols. All 90 objects were rebuilt after 200 stale E5t build products were removed. `of_node_name_eq` resolves to `0x34f46cda vmlinux EXPORT_SYMBOL` and is already in E5al's import set. `this_module` is 960 bytes and `module_layout` CRC is `0x0222dd63` for both modules. msm_drm has 592 undefined symbols and 593 CRCs. dispcc has 23 undefined symbols and 24 CRCs. Imports are unchanged against E5al and the ordered dependency closures were verified. | PASS | [module-abi.txt](module-abi.txt), [logs/build-drm.log](logs/build-drm.log), [logs/build-clocks.log](logs/build-clocks.log), [logs/target-abi.txt](logs/target-abi.txt), [logs/target-crc-imports.tsv](logs/target-crc-imports.tsv) |
| 4 | Helper: static AArch64, `-O2 -Wall -Wextra -Werror`, zero warnings, and a byte-identical rebuild. The source has the private `unshare(CLONE_NEWNS)` debugfs mount, `dri/0/debug/enable`=0 and `panic`=0 with readback, and the `FX3SEL E5AO` prefix (no E5AM/E5AN). | PASS | [logs/build-helper.log](logs/build-helper.log), [logs/build-helper-repro.log](logs/build-helper-repro.log), [logs/helper-gate.txt](logs/helper-gate.txt) |
| 5 | Strict newc check: 94 records on both sides, with the same names and order. Exactly 4 differ. In those 4 only `c_filesize` changed (inode, mode, uid, gid, nlink, mtime, dev and namesize are kept). The other 90 records are raw-byte identical. The E5al image ramdisk equals `initramfs-e5al.cpio.gz`. | PASS | [strict-delta.txt](strict-delta.txt), [member-readback.tsv](member-readback.tsv) |
| 6 | Boot v2 readback: page 4096, kernel, ramdisk and DTB byte-for-byte, zero padding, header equals E5al outside the size fields. `offline-gate.py` GATE1–GATE6 = 0 with `RESULT PASS` (69 modules, 4,773 CRC records). The gate sees `options msm_drm: fx3_cold_takeover=1`. | PASS | [payload-readback.txt](payload-readback.txt), [offline-gate.txt](offline-gate.txt), [logs/baseline-readback.txt](logs/baseline-readback.txt) |
| 7 | DISPCC against the Stage A unpatched `85991c6c…`: see the detail below. | PASS | [dispcc-comparison.txt](dispcc-comparison.txt) |
| 8 | Source audit of the compiled tree, with quoted lines: see the detail below. | PASS | [source-audit.txt](source-audit.txt) |
| 9 | `SHA256SUMS`, four-member delta manifest, text `abi-evidence.txt`. | PASS | [SHA256SUMS](SHA256SUMS), [delta-manifest.tsv](delta-manifest.tsv), [abi-evidence.txt](abi-evidence.txt) |

### Gate 7 detail (DISPCC)

Exactly seven 56-byte `.rodata..compoundliteral.*` sections (the
`clk_init_data` objects) differ. Each one differs only in the `flags` word at
+48, which changes `0x0004 → 0x4004` (`CLK_SET_RATE_PARENT |
CLK_DONT_HOLD_STATE`, where `CLK_DONT_HOLD_STATE` is BIT(14) in
`msm-kernel/include/linux/clk-provider.h:35`). Each literal is mapped through
its relocations to the clock name and its ops, and back to the single `.data`
clock object whose `hw.init` points to it:

- 3 RCG parents: `disp_cc_mdss_byte0_clk_src` (`clk_byte2_ops`),
  `disp_cc_mdss_esc0_clk_src` (`clk_rcg2_ops`), `disp_cc_mdss_pclk0_clk_src`
  (`clk_pixel_ops`).
- 4 branches: `disp_cc_mdss_byte0_clk`, `disp_cc_mdss_byte0_intf_clk`,
  `disp_cc_mdss_esc0_clk`, `disp_cc_mdss_pclk0_clk` (`clk_branch2_ops`).

The following are byte-identical: all executable sections, `.rodata`,
`.data`, `.strtab`, `__versions` (24 CRCs), `.gnu.linkonce.this_module` and
its relocations, and all 112 non-debug relocation sections. `llvm-nm` output
and modinfo are identical apart from `scmversion`.

The remaining differences are provenance only:

- `.debug_info`, `.debug_str` and `.debug_line`, with their relocations
  (the build path changed).
- `.note.gnu.build-id`.
- `.modinfo` (`scmversion` `gfb862cc14bb2-dirty` → `g20d270b0c99c`).
- `.symtab`, where four values changed: the `$d` mapping symbols inside
  `.debug_str`/`.debug_line`, and the size of `__UNIQUE_ID_scmversion314`.
  Names, types, bindings and sections are all identical.

### Gate 8 detail (source audit)

- **INTF autorefresh.** `sde_rm.c:2384` requires
  `intf->ops.setup_autorefresh` (INTF_1) and `:2416` calls it.
  `:2425-2426` makes the PP op optional
  (`if (!pp[i]->ops.setup_autorefresh) continue;`). The E5ao
  `!pp[i] || !pp[i]->ops.setup_autorefresh → -EOPNOTSUPP` gate is gone.
- **PHY gate.** `dsi_display.c:5785-5786` accepts the range
  `DSI_PHY_VERSION_4_0`…`4_3_2`. The enum is sequential (`dsi_phy_hw.h:62-72`),
  so v4.1 is accepted, and there is no `!= DSI_PHY_VERSION_4_0`.
- **TE fallback.** `sde_hw_catalog.c:2370-2380` sets
  `te_irq_offset = 0x6e800` for INTF_1 and `0x6e900` for INTF_2 when the DT
  property is absent. It runs before the existing
  `if (intf->te_irq_offset)` block at `:2382-2390`, which registers
  `SDE_INTR_HWBLK_INTF_TEAR` and sets `SDE_INTF_TE`. `SDE_INTF_TE` installs
  the INTF tearcheck and autorefresh ops (`sde_hw_intf.c:979-985`). `hw_rev`
  is parsed at `:5542`, before `sde_intf_parse_dt` at `:5613`, so
  `IS_KONA_TARGET` is valid.
- **0003.** `sde_dbg.c:2802` sets `sde_dbg_base_reglog = NULL;` before
  `sde_reglog_destroy()` (the `vfree`) at `:2803`. `sde_reglog_log()`
  returns early on a NULL global, which covers the
  `msm_drv.c:506 → 508` uninit order that oopsed in E5ao.

## Build recipe (re-runnable; scripts live here)

1. [stage.sh](stage.sh) verifies the input hashes and copies the pristine
   E5t `display-drivers`, the Stage A clocks sources and the E5t `vendor-out`.
   It removes the stale build products, keeps a `pristine/` copy, applies
   the three patches with `--fuzz=0`, and hashes the trees.
2. `VENDOR_KBUILD=1 bash build-drm.sh drm` and then `… clocks`.
   [build-drm.sh](build-drm.sh) is an unmodified copy of the E5ao script
   (`cmp`-checked). It uses the clang-r450784e `msm-kernel` vendor Kbuild
   with the vendor `.config` and the `Module.symvers` (`b728e000…`, equal to
   the r47 kernel's).
3. [build-helper.sh](build-helper.sh) builds the static helper with NDK r28c
   `aarch64-linux-android35-clang` and the E5af DRM UAPI headers.
4. [pack.sh](pack.sh) runs gates 3–9. It uses `edit-initramfs.py` (replace
   4, add 0), `pack_boot.py`, `verify-boot.py`, [verify-members.py](verify-members.py),
   [verify-target-abi.py](verify-target-abi.py) (an unmodified E5ao copy),
   `offline-gate.py` and [verify-dispcc-flags.py](verify-dispcc-flags.py).
5. [audit-source.py](audit-source.py) runs gate 8.

## Deviations and clarifications

- **Module vermagic release token.** Both rebuilt modules carry
  `5.15.197-g8b939bbf6d30-dirty SMP preempt mod_unload modversions aarch64`.
  The kernel's is `5.15.197-o-g5f6c469e916c-dirty …`. The ABI flag suffix
  matches the kernel exactly, and the full vermagic equals the E5al-packed
  `msm_drm.ko` and `dispcc-sm8250.ko` (and E5t, Stage A, E5an and E5ao).
  This is the vendor Kbuild release string the brief requires
  (`VENDOR_KBUILD=1`), and it is checked independently of the FX3 loader
  bypass. I read the brief's "vermagic `5.15.197-o-g5f6c469e916c-dirty`" as
  the kernel side of that match. I did not rebuild with a different release
  string, because that would diverge from every booted baseline.
- **Expected `phy_ver` marker.** The brief expects `boot_pll_on phy_ver=4`,
  but `phy_ver` prints the `enum dsi_phy_version` index. The DTB declares
  `qcom,dsi-phy-v4.1` (`DSI_PHY_VERSION_4_1` = 3), so the expected marker is
  **`phy_ver=3`**. [TEST-PLAN.md](TEST-PLAN.md) has been corrected.
- **Pre-existing `.orig` file.** The E5t tree already contained
  `msm/dsi/dsi_display.c.orig` from its own history. It is recorded in
  [logs/preexisting-orig-rej.txt](logs/preexisting-orig-rej.txt). The apply
  check fails only on new `.rej`/`.orig` files.
- **Large trees.** `src/` and `pristine/` are local staging trees (about
  140 MB). The new [.gitignore](.gitignore) excludes them, together with
  `*.img`, `*.ko`, `*.cpio.gz`, `work/vendor-out`, `work/tmp` and
  `work/abi-members`, following the E5ao layout. All text evidence is under
  `logs/` and the top level.
- **No fallbacks used.** The build does not use the Ergo/Sol `0001`, the E5an
  4-clock module or the E5ao helper.

## Risks (for the coordinator review)

1. **TE fallback offsets.** `0x6e800`/`0x6e900` come from the stock 4.19
   hardcode. They are only applied when the DT has no
   `qcom,sde-intf-tear-irq-off`, which the 5.15 DTB lacks. If the IRQ offset
   is wrong, `SDE_INTF_TE` is still set, but TE/pp-done IRQs may not fire.
   That would show up as `vblank … ret:-110` or a kickoff timeout after
   `cold_dsi_enable`.
2. **Fallback scope.** The fallback also enables INTF TE ops for INTF_2,
   which has no panel on this device. This only affects catalog features;
   the cold path itself touches INTF_1 alone.
3. **Clock release.** With `CLK_DONT_HOLD_STATE` on the 3 RCG parents,
   `sync_state` no longer holds them. If an earlier consumer gates them
   while the inherited route is live, the splash may blank before
   `boot_ctl_stopped`. This is the intended trade-off for reaching
   `pll_on=0`.
4. **What 0003 covers.** 0003 removes the known reglog use-after-free on
   bind failure. Other stale-state paths in `msm_drm_uninit` have not been
   exercised. If an abort still kills userspace, use reserve5.
5. **Pending hardware evidence.** The `pll_on=0` and full-frame results can
   only be proven by the single hardware run. This build is offline-validated
   only.
6. **Cosmetic placement.** `0001` places the `fx3_cold_takeover`
   `module_param` between `module_param(sdecustom)` and its
   `MODULE_PARM_DESC`. modinfo shows both descriptions correctly.

## Hand-off

[TEST-PLAN.md](TEST-PLAN.md) covers the single bounded temporary
`fastboot boot`: a 34 s capture deadline, 90 s stock recovery, the
force-reset gesture, pass/fail/stop criteria and the expected `FX3SEL E5AO`
markers. I produced no `ALLOW_RUN` file. The coordinator reviews the build,
then authorizes and runs the boot.

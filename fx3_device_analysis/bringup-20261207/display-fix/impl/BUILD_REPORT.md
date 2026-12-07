# Find X3 display fixes: build and offline verification

Date: 2026-12-07  
Target: PEDM00 / OP4E5D, SM8250 Kona, S6E3HC3 ID07  
Scope: offline `msm_drm.ko` build and static/ABI verification. No ADB, device access, image repack, or flash was performed.

## Baseline provenance

The exact `lib/modules/5.15/msm_drm.ko` record was extracted from [boot-19d](../../boot19/boot-integrated-19-bringup.img). The boot image SHA-256 is `35115e58ca8ca2db98196da2702b7738d759c462d0946ad9e4f10dc566e733d6`; the extracted module is 40,025,632 B with SHA-256 `116b63682192c019939c38f3cf9ce619b96a88854cce6e9bdad4a1c2ba27f685`. This matches the known E5BH display/DBV module hash. The exact extracted bytes are retained at `work/msm_drm.boot19-baseline.ko`.

The source baseline was rebuilt before applying this change set from the E5AT cold-post-on display source and the E5BH diagnostics/S6E3HC3 DBV patch. Its SHA-256 is `0c02aba5d9efaa9e79d295e77e914bf8a1d334006614f2a20c3281fa8ef258ec` (39,986,824 B unstripped). The pinned build target produces the required `5.15.197-o-g5f6c469e916c-dirty` vermagic.

There is a material baseline discrepancy: the module extracted from boot-19d reports `5.15.197-g8b939bbf6d30-dirty`, while the pinned kernel output and boot-19d live release report `5.15.197-o-g5f6c469e916c-dirty`. The source rebuild therefore cannot be byte-identical to the extracted module while also targeting the requested release. The extracted module remains preserved as the exact binary baseline; the candidate uses the requested pinned release. The reason the boot-19d module carries the other release string is not established by this offline work.

Inputs retained by the build script:

- E5AT cold-post-on source snapshot: `review-e5at-cold-post-on-20261202/src/display-drivers`.
- E5BH diagnostics and big-endian DBV patch SHA-256: `41578a62a82399d4df5af58dea9e439d295ee219eb9c5a92b6ad5b87b95f723e`.
- Pinned kernel output: `.kernel-sources/e5d9-v8-kernel-out`; `vmlinux` SHA-256 `e301aa127094b0c4226fb79b5f3b4f2b0b53b0bcda638233e6c4f88a5c48bb92`.
- Clang: `r450784e`; `ARCH=arm64 LLVM=1 LLVM_IAS=1`; target config has `CONFIG_CFI_CLANG=y` and `CONFIG_LTO_CLANG_THIN=y`.

## Changes

The unified source delta is [0001-display-default-and-first-frame.patch](patches/0001-display-default-and-first-frame.patch).

- `dsi_panel.c` reads `qcom,mdss-brightness-default-level` in the non-OPLUS path, falls back to the panel maximum when absent, clamps the value to `[1, brightness_max_level]`, and stores it in the common backlight configuration.
- `sde_connector.c` initializes `props.brightness` from the parsed default when valid. `props.max_brightness` remains the panel maximum, 4095 for ID07. The initial ID07 value is therefore 400 (`0x190`).
- S6E3HC3 selects the existing `BL_UPDATE_DELAY_UNTIL_FIRST_FRAME` backlight path. During bridge disable, the existing path requests backlight power-down before clearing `allow_bl_update`. During bridge enable, it waits for command-mode TX completion before enabling backlight updates. Its wait is bounded by the encoder kickoff timeout; a timeout does not block the subsequent backlight enable, so a delayed SurfaceFlinger cannot leave the screen permanently dark.
- The E5BH DBV byte swap remains intact. The DCS helper receives swapped values, yielding wire bytes `01 90` for 400 and `0f ff` for 4095. Static verification checks both mappings.
- Cold enable retains the E5AT order: panel/DSI preparation, PPS, command engine enable, DCS DISPLAY_ON (`0x29`), then bridge post-enable and connector backlight handling. E5AT's saved run recorded reset, PPS, DISPLAY_ON, and the first commit in that order. Source review locations are `dsi_display.c:9463-9557`, `dsi_drm.c:253-305`, and `sde_connector.c:1304-1405` in `work/build-source/display-drivers/msm/`.

The TX-complete helper waits for an outstanding transfer. If no transfer is pending when bridge enable calls it, the helper returns immediately. If a pending transfer stalls, it returns after the configured wait and any finite hardware-fence extension; bridge enable does not gate the following backlight update on the wait result. This avoids a permanent dark screen and delays illumination while a transfer is pending. The source change does not prove that a fresh frame was optically visible before illumination when no transfer is pending. The prior E5AT optical run validates its named candidate only. The current candidate still needs the authorized same-boot device capture to establish the visible handoff timing.

## Build and offline gates

`bash build.sh` starts from a clean source staging directory, rebuilds the preserved source baseline, applies the patch, builds the candidate, strips debug sections with `llvm-strip --strip-debug`, and runs `verify.py`.

Candidate [msm_drm.ko](out/msm_drm.ko):

- Size: 4,217,648 B after stripping; SHA-256 `00ee73648a4118c3f710bf6326bdde10b8104cca653b674b426eb05c12c83e83`.
- Vermagic exactly matches `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`.
- `__cfi_check` is present; no `.debug*` sections remain.
- 585 undefined references, 0 unresolved symbols; 586 `__versions` imports, 0 CRC mismatches against the pinned kernel `Module.symvers` plus both supplied export manifests.
- All 38 exported symbol names match the extracted boot-19d module and the source-rebuilt baseline. The exported symbol/CRC table is unchanged from the source-rebuilt baseline.
- The E5D9 `Module.symvers` and `all-exports.symvers` were supplied to modpost. `all-exports.symvers` already contains every entry from `ramdisk-exports.symvers`; passing both manifests directly duplicates 1,349 entries, so the build uses the superset and the verifier independently checks both files.

Exact ramdisk recompression with only the module record replaced gives:

- Current compressed ramdisk stream: 57,345,364 B.
- Candidate compressed ramdisk stream: 48,229,141 B, a reduction of 9,116,223 B.
- Current boot-19d image: 99,954,688 B.
- Simulated candidate image: 90,836,992 B, a reduction of 9,117,696 B. The configured cap is 100,663,296 B and current headroom is 708,608 B, so the candidate fits with the existing ramdisk metadata and page alignment.

The machine-readable gates are in `work/offline-verify.json`; build logs are `work/baseline-build.log` and `work/final-build.log`.

## Ramdisk-swap handoff

1. Start from the exact boot-19d image and retain an untouched copy. Confirm its hash against `bringup-20261207/boot19/SHA256SUMS`.
2. Extract the boot-v2 ramdisk and its bootconfig footer. Decompress the newc archive and replace only `lib/modules/5.15/msm_drm.ko` with `out/msm_drm.ko`, preserving the existing CPIO record metadata.
3. Rebuild the newc stream, compress with `gzip -9 -n`, preserve the original footer, update the boot header ramdisk size, and page-align the image sections.
4. Verify every other CPIO entry is unchanged, rerun `python3 verify.py` against the resulting baseline inputs, and check the final image remains at or below 100,663,296 B.
5. Keep `modules.load`, `modules.dep`, kernel, DTB, command line, and all other ramdisk modules unchanged. No repack or device operation was done for this handoff.

## Deliverable checksums

See [SHA256SUMS](SHA256SUMS) for the delivered patch, scripts, report, verification JSON, and module.

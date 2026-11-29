# Review required: TLMM GPIO reserved-range diagnostic

## Status

**Offline package only. Do not treat as device-ready. No device command was executed.** This static candidate is held for the main-thread review because the exact built-in gpiolib/gpiolib-of source-to-frozen-Image binding is unavailable: the candidate's frozen v30h Image is SHA256 `0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d`, while the current workspace `dist/Image` is `19ce86bd01e8376da1d1f3f18fec27d2e8701ec4ac8508985242d647efb470f4`. The current checked source implements the expected flow, but that does not establish what was compiled into the frozen Image.

## Exact change

- Base DTB only: add standard `gpio-reserved-ranges = <28 4>, <40 4>;` to `/soc/pinctrl@f000000`.
- Apply the stock `dtbo.img` entry selected by the frozen cmdline's `androidboot.dtbo_idx=0`; UFDT merge and a post-merge property readback confirm the mask remains exactly `[28, 4, 40, 4]`.
- Init only: replace v30h A's module diagnostics (`read 0..22`, force input 23..45) with a full real-read window. All skip/force ranges are empty. Image, cmdline, helper-original PDC, capture reader and all module payloads are pinned to v30h A. Actual CPIO record comparison reports 34 entries and only the `init` payload differs; owners, modes, uid/gid and all other entries are identical.
- No GPIO driver logic, assumed-input behavior, force-input behavior, RTC/ADC/SMB5/UFS/writer modules or USB descendants were added.
- Existing CPIO security-relevant mode/owner fields remain byte-for-byte the v30h A values. The candidate does not alter any Android verified-boot or device capability properties in the cmdline.

## Expected registration semantics if the exact frozen core path matches the checked source

Kona exposes 181 offsets. The valid bitmap should exclude only 28–31 and 40–43, leaving 173 valid offsets. GPIO core should therefore omit `msm_gpio_get_direction()` for those eight invalid offsets; the diagnostic's registration flag surrounds `gpiochip_add_data()` and logs only actual callback reads. Expected direction log set:

`0..27, 32..39, 44..180` (173 callbacks), with no `get_direction_skipped` or `force_input=1` records.

The new module parameters mean:

- `fx3_diag_skip_direction=-1`: no singleton offset is skipped; `-2` would skip all, but is not used.
- `real_direction_first=0`, `real_direction_last=1000000`: every in-range callback uses the hardware read path.
- `skip_range_first=0`, `skip_range_last=-1`: empty interval; no callback is skipped by range.
- `force_input_first=0`, `force_input_last=-1`: empty interval; actual direction is returned unchanged.
- `trace_direction=1`: read-only `FX3TLMM` before/after records remain enabled; the code adds no hardware writes.

Expected zero-return checkpoints, to be verified from a future capture if separately authorized: 24 module loads (including the exact two diagnostic pinctrl ELFs), original PDC bind, gpiochip add, `msm_gpio_init`, TLMM/MSM probe and Kona wrapper probe. These are predictions, not observed results for this image. A capture would only test whether this standard mask restores the current v30h initialization path; it would not establish ownership or UDC/gadget success.

## Effective-DT audit

Base plus stock DTBO was actually merged with `ufdt_apply_overlay`, then decompiled and parsed. Candidate base plus the same overlay was independently merged and reread. The machine-readable evidence is `candidate/arm-a-tlmm-reserved-ranges/dtbo-merge-evidence.json` and the two GPIO consumer audit JSON files.

- TLMM node: `/soc/pinctrl@f000000`, phandle `0x65`, `#gpio-cells=2`, `#interrupt-cells=2`; the Kona module exposes `ngpios=181`.
- Candidate merged property: `[28,4,40,4]`; no overlay override.
- Parser decoded all 130 TLMM GPIO specifiers and 8 TLMM interrupt tuples by provider phandle and cell count. No target-offset match appears in an enabled consumer. Numeric GIC IRQs are not mistaken for TLMM GPIO numbers.
- It followed the enabled devices' `pinctrl-N` phandles into referenced state groups. The 60 target-pin records are all under five disabled QUP nodes: `/soc/i3c-master@980000`, `/soc/i2c@980000`, `/soc/spi@980000`, `/soc/i2c@880000`, `/soc/spi@880000`. No enabled target pinctrl reference and no unresolved target property remains.
- This audit covers the merged static DT; it cannot rule out later runtime overlays or firmware ownership outside Linux DT.

## Exact command intentionally not run

The candidate is not ready to execute until the main review resolves the exact frozen Image/core-source binding and accepts the candidate. The strict runner command is recorded verbatim in `NOT_EXECUTED_DEVICE_COMMAND.txt`.

## Validation already completed offline

- v30h base Image/cmdline/module hashes verified against the frozen manifest.
- Candidate DT compiled, then stock DTBO merged and post-merge property verified.
- Boot-v2 package unpacked; kernel, gzip CPIO and DTB component readback match the packer inputs.
- Actual packed module CRC audit: 24 modules, 1,057 imports, zero mismatch/untracked imports.
- CPIO record audit: only `init` payload changed; all other payloads and all security-relevant mode/owner fields preserved.
- SHA-256 manifest is at the top of this task directory.


## Main-thread follow-up: exact core binding resolved (2026-11-29)

The earlier statement that no matching vmlinux exists is superseded by main-core-binding/MAIN_REVIEW.md. common/vmlinux reproduces the actual packed frozen kernel byte-for-byte with objcopy; its disassembly directly confirms property parsing, bitmap clearing and valid-bit-gated direction calls. The different dist/Image is not the source of this candidate. The implementation identity blocker is closed; runtime173reads/probe/capture remain untested. No device was booted during this follow-up.

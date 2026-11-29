# Main-thread exact core binding review

## Result

The prior missing-vmlinux blocker is resolved. The common-tree vmlinux exists and reproduces the exact frozen candidate kernel using the recorded objcopy flags; dist/Image belongs to another output and is irrelevant to this identity check. This closes a static implementation-identity gap, not a device test.

`image-vmlinux-binding.json` records exact paths, command, lengths and hashes. The candidate boot image kernel component, current common/arch/arm64/boot/Image and newly reconstructed.Image all have SHA2560ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d. Paired vmlinux SHA2568d05d7468729dbc47466405bed77e94f088495c974ecfc6a5ef17e21c749dfe0. vmlinux-notes.txt preserves its BuildID.

## Actual binary behavior

The saved disassembly comes from that exact vmlinux. gpio-core.disasm.txt contains the named functions; gpio-registration-full-range.disasm.txt also includes local AArch64 mapping-symbol blocks that a named-symbol-only dump can omit.

- of_gpio_need_valid_mask at0xffffffc008878a74 reads a4-byte-cell property, tests positive/even length, and returns the combined predicate. Its property pointer0xffffffc009bf317e is directly decoded from ELF PT_LOAD and equals gpio-reserved-ranges (reserved-property-literal.json).
- gpiochip_add_data_with_key at0xffffffc00886fe78 calls that predicate and conditionally allocates/fills the bitmap; at0xffffffc00886febc it calls of_gpiochip_add, then0xffffffc00886fecc calls gpiochip_init_valid_mask.
- of_gpiochip_add reads pairs of u32indices at0xffffffc008879724/973c and calls __bitmap_clear at0xffffffc008879764 on chip valid_mask+0x240.
- In the actual direction loop,0xffffffc00886ffb0 loads valid_mask; if nonnull it reaches0xffffffc00887000c, extracts bit[offset], and branches to the get_direction call path only if the bit is set (tbnz at0xffffffc008870018 to0xffffffc00886ffb8). The callback call is0xffffffc00886ffd0. Invalid offsets take the no-callback branch.
- gpiochip_init_valid_mask at0xffffffc00887051c reads the optional driver callback and returns0 if null. The separately pinned Kona/MSM module and effective-DT audit establishes no static reserved list, no qcom,gpios-reserved and no gpios override, so that callback is not installed for the candidate. No driver-side bitmap refill is introduced.

Together with the existing exact-module/DTBO/consumer audits, this establishes the mechanism required for the proposed standard-mask experiment in the frozen image. It does not establish runtime DT consumption or successful173-read/probe execution.

## Candidate and test boundary

Candidate image SHA256: 1252592f80763139669056d49983f2a8fd28df03b27fcd96743b5baeac76af74

The reviewed change remains DTB standard reserved ranges plus init with all diagnostic skip/force-input ranges disabled. No kernel/module payload replacement or ADC/SMB5/storage addition occurred during this review. Existing ABI1057-import audit, component readback and DTBO/consumer evidence still apply to this exact unchanged image.

Runtime predictions remain173 callbacks over0..27,32..39,44..180; no diagnostic skipped/forced-input callbacks; PDC/SPMI/TLMM/Kona successful checkpoints and valid5.15capture. No-capture would disprove sufficiency of this candidate for the current path, not prove unprotected GPIOs. A success does not prove firmware ownership or USB/UDC.

No device command was executed in this review. The strict command remains in NOT_EXECUTED_DEVICE_COMMAND.txt. Device preflight/STOP/identity/stock restoration gates must be applied at execution time, not inferred from old snapshots.

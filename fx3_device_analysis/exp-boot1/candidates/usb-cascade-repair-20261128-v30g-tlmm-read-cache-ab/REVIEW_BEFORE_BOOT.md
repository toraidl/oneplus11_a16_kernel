# TLMM GPIO selective direction-read diagnostic

Built offline from pinned v21 helper-original-PDC inputs. Both arms perform real reads and return actual direction for offsets 0–22. Arm A skips reads for 23–45 and returns input; arm B performs and logs reads for 23–45 but forces the callback return to input. The gpiolib direction-cache values are therefore identical across the pair, and only MMIO access differs. This is diagnostic only.

Both arms keep kernel Image, DTB, cmdline, original PDC helper, all non-diagnostic modules, capture reader, and diagnostic pinctrl modules fixed. Only init's real_direction_last parameter differs. CRC audits and exact hashes are recorded here. Runtime logs identify real reads, actual values, forced-input returns, and skips.

Run one arm at a time through `exp-boot1/run-safe-ffs-test.sh` with its unique run tag and 300-second timeout. Require strict stock identity, boot completion, and safe recovery before another arm. A 4.19 FFS capture proves transport and captured 5.15 probe progress only; it does not establish 5.15 UDC/gadget success.

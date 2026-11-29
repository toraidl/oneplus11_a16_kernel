# TLMM GPIO selective direction-read diagnostic

Built offline from pinned v21 helper-original-PDC inputs. All arms read offsets 0–22 and return their actual directions. Arm A skips 23–45; B1 reads 23–34; B2 skips 23–34 and reads 35–45. Every read in 23–45 is forced to return input, so all arms initialize the same direction cache. This isolates read-window halves and is diagnostic only.

All arms keep kernel Image, DTB, cmdline, original PDC helper, all non-diagnostic modules, capture reader, and diagnostic pinctrl modules fixed. Only init parameters differ. CRC audits and exact hashes are recorded here. Runtime logs identify real reads, actual values, forced-input returns, explicit skips, and skipped offsets.

Run one arm at a time through `exp-boot1/run-safe-ffs-test.sh` with its unique run tag and 300-second timeout. Require strict stock identity, boot completion, and safe recovery before another arm. A 4.19 FFS capture proves transport and captured 5.15 probe progress only; it does not establish 5.15 UDC/gadget success.

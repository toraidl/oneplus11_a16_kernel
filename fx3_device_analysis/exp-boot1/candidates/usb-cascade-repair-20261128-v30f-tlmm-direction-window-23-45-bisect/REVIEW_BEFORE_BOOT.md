# TLMM GPIO selective direction-read diagnostic

Built offline from pinned v21 helper-original-PDC inputs. The two arms selectively perform real TLMM MMIO direction reads during gpiochip registration: offsets 23–34 or 35–45. Every offset outside the selected window returns assumed input, matching the proven skip-all control. This localizes a per-line MMIO fault if one window fails and the other succeeds; it does not prove a permanent fix.

Both arms keep kernel Image, DTB, cmdline, original PDC helper, all non-diagnostic modules, and the capture reader fixed. Only init's read-window module parameters differ between arms. Diagnostic module CRC audits and exact hashes are recorded in this directory. Runtime logs identify every real read and skipped offset. GPIO hog writes remain unchanged.

Run one arm at a time through `exp-boot1/run-safe-ffs-test.sh` with its unique run tag and 300-second timeout. Require strict stock identity, boot completion, and safe recovery before another arm. A 4.19 FFS capture proves transport and captured 5.15 probe progress only; it does not establish 5.15 UDC/gadget success.

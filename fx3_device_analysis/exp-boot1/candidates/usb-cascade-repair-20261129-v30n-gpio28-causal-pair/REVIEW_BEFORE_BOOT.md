# GPIO28 isolated-read causal pair

Both candidates reuse the exact v30h diagnostic modules and common CPIO. Kernel Image, DTB, cmdline, helper-original PDC, reader and all other modules are fixed. The A/B CPIOs differ only in `init`.

Arm A performs actual reads at 0..22 and GPIO28 only; 23..27 and all offsets >=29 are skipped. Arm B reads 0..34 except GPIO28. Both force every offset >=23 to return input, preserving the cache values.

Use the strict runner one arm at a time. Collect raw reserve5 and `/proc/boot_dmesg` before and after. A no-capture result is a read-path correlation, not a fault-PC or secure-ownership finding.

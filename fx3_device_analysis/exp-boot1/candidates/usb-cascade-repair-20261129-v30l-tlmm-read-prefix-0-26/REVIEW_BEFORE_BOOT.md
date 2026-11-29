# TLMM actual-read prefix 0..26

Exact v30h diagnostic modules/common CPIO payloads and frozen Image/DTB/cmdline/helper PDC are reused. The successful 0..22 control is unchanged except init parameters: this arm performs actual reads through offset 26, while returned/cached directions remain input for 23..180. This is diagnostic only; it does not identify a GPIO or justify a permanent assumed-input mask. Use the strict 300 s recovery runner and save reserve5/proc snapshots.

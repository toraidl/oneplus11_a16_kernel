# TLMM single-read probes

These arms reuse the exact v30h diagnostic modules and common CPIO. The v30h A arm is the successful control: actual directions for offsets 0..22, input cached for 23..180. GPIO23 adds only one forced-input read at 23; GPIO35 skips 23..34 and adds only one forced-input read at 35. Each candidate changes only init parameters relative to A.

Use the strict stock-recovery runner one arm at a time. Preserve STOP and raw evidence. A no-capture result supports a read-path correlation for that one offset but does not identify the faulting instruction or prove secure ownership. Do not turn forced-input behavior into a production fix.

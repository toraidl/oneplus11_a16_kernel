# No source patch required

The E5D9 ramdisk's extracted `lib/modules/5.15/msm_drm.ko` has SHA-256
`116b63682192c019939c38f3cf9ce619b96a88854cce6e9bdad4a1c2ba27f685`, exactly
matching the E5BH-built module whose source defines `fx3_disp_state` with mode
`0444`, the kickoff counter, the PP-done IRQ counter, and the requested display
state fields. Adding the accessor again would duplicate an existing module
parameter.

The raw boot image's `strings` result is not a ramdisk member scan: the module
is gzip-compressed inside the ramdisk. The exact module extracted from E5D9
contains the string. See `../strings-proof.txt` and `../DIAG-PORT-REPORT.md`.

No `.patch` file is emitted because no source delta is needed for the requested
telemetry. E5D2's later transition-only markers are not part of the requested
field list. The separate rebuild attempt contains the string but fails the
E5D9 vermagic/dependency ABI comparison; keep the exact E5D9 module and do not
substitute that rebuild. See `../abi-check.txt`.

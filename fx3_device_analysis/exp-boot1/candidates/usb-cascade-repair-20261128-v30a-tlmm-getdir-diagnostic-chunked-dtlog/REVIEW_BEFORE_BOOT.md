# TLMM GPIO direction-scan diagnostic candidates

These images were built offline from the pinned v21 helper-PDC baseline. No device command was run and no test command is supplied. Main-thread review is required before a boot.

The `full-scan` arm keeps every valid-line direction MMIO read and emits before/after markers per GPIO. `skip-gpio-180` suppresses only the registration-time direction read at offset 180 and returns assumed input; `skip-all` suppresses registration-time direction reads for all offsets while preserving the callback after registration. These suppression modes are diagnostic perturbations, not fixes.

All arms preserve the v21 helper-original PDC, kernel Image, DTB, cmdline, remaining CPIO payloads, and module order. The probe logs `ngpios`, `qcom,gpios-reserved`, `gpio-reserved-ranges`, `gpio-ranges`, `gpios`, `interrupts`, and `wakeup-parent` from the actual matched device node as raw hex chunks of at most 32 bytes per record. This stays below the kernel `/dev/kmsg` single-record limit. `pinctrl-msm` logs probe boundaries, GPIO mask setup, each direction read before and after, gpiochip registration return, pin-range registration, direct-connect setup, and notifier registration.

Review matrix (all arms require main-thread approval; review each result before the next arm):

1. `full-scan`: first reproduce v21 with helper-original PDC and matched Kona driver while recording runtime DT and every valid direction read. A valid reader capture with `gpiochip_add_return`, `probe_return`, and `kexec_file_load_rc=0` establishes that the instrumented probe completed to the reader; it does not establish USB UDC/gadget success. If offset 180 was valid and read, retain its pre/post ctl value and continue only after review. No capture alone is not a root-cause result.

2. `skip-gpio-180`: compare only after a reviewable full-scan outcome. It changes only the init module parameter; the callback assumes input for offset 180 only during gpiochip registration. A capture here after a no-capture full scan would implicate that read or the cached direction effect, but would not yet prove which. If both outcomes match, the single offset is not isolated.

3. `skip-all`: use only if the prior arms do not distinguish the scan. It suppresses all registration-time direction MMIO reads while leaving the callback active after registration. If this arm completes where full scan does not, the scan path or its initialization effect is implicated; if it does not, continue from the last emitted stage into manual pin-range/direct-connect/syscore/PM stages. Do not infer a fault PC from missing capture.

Every arm keeps the same one-shot 4.19 FFS reader and strict stock identity/recovery preflight. A valid FFS capture is transport/harness evidence only; it does not establish 5.15 UDC/gadget success. No device test command is included.

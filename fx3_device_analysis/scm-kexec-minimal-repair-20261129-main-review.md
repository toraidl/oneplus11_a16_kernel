# Main review: SCM diagnostic module v1

2026-11-29. Host-only code/artifact review. No SCM device activation or boot is authorized.

Decision: accept the private-build/link evidence; hold the module for lifecycle revision before packaging.

All 33 delivered SHA entries matched. Independently read the actual `qcom-scm-diag.ko` modversion section and undefined-symbol list: 86 modversion imports match frozen kernel-first symvers, zero unknown imports, zero CRC mismatches, and no undefined symbol lacking modversion coverage. Module SHA is `5f3013f0ede0788be6cede0d44e52fd7a808f5c32e07b67b9b6fed9496b517d3`. This is link evidence, not proof of runtime safety.

The explicit skip-query parameter, download-mode conflict rejection and parameter-gated kexec notifier are reasonable diagnostic interfaces. Defaults retain the query/shutdown action policy. The string `kexec reboot` is deliberately only a controlled diagnostic discriminator, since RESTART2 can supply the same string.

Revision required:

1. New failure cleanup is incomplete for the IRQ-capable branch. After devm_request_threaded_irq succeeds, reset-controller/notifier setup can still fail. err_clear_drvdata destroys the IDR before managed IRQ cleanup, and queued scm_irq_work is not canceled. Managed IRQ release does not cancel independent scheduled work. The added remove path has the same missing stop/drain sequence. This creates a conditional work/IDR/instance lifetime hazard; no such failure has been observed on the phone, and the module has not been loaded.
2. Define the ordering for stopping IRQ producers, synchronizing/freeing the IRQ, draining work, unregistering callbacks, clearing readiness/driver data and destroying the IDR. Check all reachable failure stages. If broad platform lifecycle repair is unnecessary for the controlled generic experiment, reduce scope explicitly rather than claiming every platform is repaired.
3. Recheck the delayed-global-readiness window against the reset-controller and restart-handler callbacks already published in that window. Keep qtee teardown ahead of SCM provider withdrawal, but document the full unregister/error sequence.

Documentation correction, independently verified from the descriptor and encoder:

- The dload *availability query* uses INFO / INFO_IS_CALL_AVAIL as its service/command. ARM64 NORMAL a0 is `0x42000601` (ARM32 `0x02000601`). Its queried target, BOOT / SET_DLOAD_MODE, is encoded as `desc.args[0]=0x02000110`, passed in a2, not a0.
- `0x42000110` names a direct ARM64 NORMAL SET_DLOAD_MODE invocation, not the availability query. The supplied patch does not hard-code these numbers, so this is an evidence-description error rather than a demonstrated binary call-encoding change.

A separate Devin revision is authorized only for private v2 source/build/audit, with ordinary reboot/shutdown policy preserved and no new recovery mechanism. No boot image, wrapper, SysRq policy or device command is authorized. The unchanged EL3/WAITQ liveness uncertainties remain explicit.

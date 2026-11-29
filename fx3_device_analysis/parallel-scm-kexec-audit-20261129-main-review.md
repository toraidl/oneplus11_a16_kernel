# Main review: SCM activation and kexec boundary

2026-11-29. Static review only; no phone access or new boot.

The generic-SCM-node-only experiment is held. Main-thread source checks confirm that vendor qcom_scm_probe performs its dload availability query before platform_set_drvdata and waitq initialization, and explicitly comments that this query hangs on some targets. The WAITQ path accesses that device data. This is a conditional risk, not an observed failure on this phone. Vendor module configuration controls its compiled is_dload_enabled branch; the frozen core configuration alone must not be substituted for that module configuration.

The source also confirms qcom_scm_shutdown unconditionally destroys the waitq IDR and invokes disable_sdi plus halt_spmi_pmic_arbiter. Successful binding would add these operations to the normal non-jump kexec device_shutdown path. Their compatibility with the subsequent 4.19 reader is unverified. No claim is made that they have already broken recovery.

The original report's shorthand service/function numbers must not be confused with the final ARM_SMCCC_CALL_VAL encoding (FAST and calling-convention bits are added by the SMC implementation). The new implementation task must verify that distinction. An independent generic node or load rc0 is not sufficient readiness evidence.

A separate Devin task is authorized only for a private, default-preserving SCM design/patch and, if feasible, strict private module build. It must separate optional diagnostic suppression of unused dload query from kexec-specific final-shutdown suppression, retain truthful errors, and analyze readiness/cleanup without prematurely publishing __scm. No fake addresses, added core exports, device command, boot image or new SysRq emergency-restart policy is authorized.

The GLM USB teardown task failed and left only two partial evidence files. They are not an accepted teardown report. A separate Devin audit is completing the ordinary configfs/glue/runtime-PM stop path and its remaining observation gaps. SCM shutdown compatibility remains an independent requirement.

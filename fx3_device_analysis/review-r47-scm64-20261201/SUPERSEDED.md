# SUPERSEDED

This candidate keeps `CONFIG_QCOM_SCM=y`. Opus 5.5's review
(`../review-r47-scm-opus-20261201/REPORT.md`) shows that this makes the
kernel export 36 symbols that the initramfs `qcom-scm.ko` already exports;
the module load fails at ~0.94 s and first-stage init fatal-reboots before
UFS/logger. The `qcom,scx` DTB also prevents `qcom-scm.ko` from binding.
Do not boot this image. The fix is the module-based QSEECOM in
`review-r47-qseecom-module-20261201/`.

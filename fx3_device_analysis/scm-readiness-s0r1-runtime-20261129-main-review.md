# Main review — SCM readiness S0r1 runtime (2026-11-29)

Single authorized run via `reviewed_run.py scm-readiness-s0r1 --boot`. Runner rc is 0. All runtime SHA256SUMS entries are OK. STOP is absent.

## Checked directly by root in the raw capture

Raw capture `ffs-capture.bin` has SHA256 `b483c8597d5ad3c18985808abc5b1a744979e0da1a262d46ac0aed4a71b78a93`. It contains:

- `SCM-DT-GATE result=PASS`; module rc=0; `SCM-MODULE-PARAMS result=PASS download_mode=<absent:perm0> diag_skip_dload_query=Y diag_skip_kexec_poweroff_actions=Y`; `SCM-POSTLOAD-GATE result=PASS` with unique `firmware:qcom_scm` bound. No `SCM-EXPERIMENT` skip line.
- `qcom-scm: __get_convention: ... convention: smc arm 64`. This is the only convention-probe evidence, a kernel log line rather than an init read.
- `qcom_scm firmware:qcom_scm: diagnostic: skipping SDI and SPMI halt for kexec shutdown`. This was captured, although capture of it was not promised.
- `kexec_file_load_rc=0`. The reader capture is valid at 4 MiB with validator rc 0.
- Baseline gates match 7216: TLMM 173 reads, PDC, SPMI 10/10, HSPHY/SMB5/USBPD/PDPHY bound, 14 IIO, and 7 PDPHY IRQ rows. SSPHY was skipped by design.

Post-boot state is stock 4.19.325-perf+ #155 with boot_completed=1. The reserve5 changed slots [3,4] hold post bootcounts 1515/1516, both stock 4.19, and are same-boot bound.

## Interpretation (bounded)

- Accepted: the exact-generic `qcom,scm` provider (v2 diagnostic module) probes and binds on this kernel and DT. The SCM-dependent peer chain loads on top of it with the 7216 baseline unchanged, and kexec shutdown reaches the reader with the one-shot SDI/SPMI-halt skip active.
- Not established: general SMC/PMIC health; WAITQ/EL3 behaviour (no v1.1 IRQ); behaviour without the skip parameters; any SCM consumer call path such as the HS PHY writes, secure_buffer, or IOMMU; download-mode semantics.
- The skip log proves the skip branch executed. It therefore does not show whether the unskipped SDI/SPMI halt would hang the kexec handoff. That remains the untested hazard the skip was designed around.

No further boot is authorized by this review.

# Main review — Stage-A R1 runtime (2026-11-29)

Single authorized run of `reviewed_run.py iommu-cma-stagea-r1 --boot`. Runner rc is 0. Stock #155 returned with boot_completed=1, and STOP is absent.

## Checked directly by root

Raw capture `a3e3ea78…` contains:

- `IOMMU-CMA-STAGEA-PREGATE ... result=PASS`;
- `IOMMU-CMA-PROBE driver_registered=1 dma_dev_driver_symlink=BOUND`;
- `qcom_dma_iommu soc:dma_dev: assigned reserved memory node linux,cma`;
- `kexec_file_load_rc=0` and `Bye!`.

Executor-reported lines accepted: both module loads returned rc 0. The boundary check shows `arm_smmu` absent, the apps SMMU unbound, msm-dwc3 not registered and UDC absent. Baseline gates are unchanged. No oops, WARN, SError or SMMU fault appears in the 5.15 capture.

## Accepted

All Stage-A acceptance criteria are met: the rebuilt frozen-ABI `qcom_iommu_util` provider loads, and `qcom_dma_iommu` binds `soc:dma_dev` with linux,cma.

Not established: translated DMA, SMMU readiness, and UDC/DWC3 readiness.

## apid31 update

The reader boot (bootcount 1521, changed slot 1) again shows `spurious spmi irq received for apid=31` with the pmic_arb WARN.

| run | SSPHY state | WARN |
|---|---|---|
| Arm B | SSPHY bound | yes |
| Stage-A R1 | SSPHY load removed | yes |
| Arm A | — | no |
| SCM r1 | — | no |

The race is therefore independent of SSPHY. It is an intermittent pm8150b DCDC latch race across kexec, roughly 2 occurrences in the last 4 runs. It is nonfatal. It remains an open hygiene item: a candidate fix is clearing or masking SMB5 DCDC irq4/5 latches before kexec, which must be reviewed before any PMIC-handoff claim.

No further boot is authorized.

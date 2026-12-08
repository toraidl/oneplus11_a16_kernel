# PEDM00 charging port design, Phase 0–3

- [Golden baseline and SMB5 provenance](GOLDEN_BASELINE.md)
- [Three-way SMB5 comparison](SMB5_3WAY_DIFF.md)
- [Find X3 Charging V1 dependency graph](DEPENDENCY_GRAPH.md)
- [5.15 API compatibility](KERNEL_API_COMPAT.md)
- [Provider contract and exact-version lifecycle audit](PROVIDER_CONTRACT.md)
- [Boot-28 GENI and effective device tree gate](BOOT28_GENI_GATE.md)
- [Port decision and implementation order](PORT_DECISION.md)
- [Safety audit](SAFETY_AUDIT.md)
- [Charging and independent USB validation](TEST_MATRIX.md)
- [Command output and input hashes](evidence/phase0-3.json) · [Stock #155 embedded config](evidence/stock-155.config) · [Evidence collector](evidence/capture.py)

**SOURCE_VERIFIED** describes local source and artifact readback. **DEVICE_VERIFIED** describes a specific archived hardware observation. **INFERRED** marks designs and hypotheses. **UNVERIFIED** flags missing evidence. KEEP, PORT, ADAPT and DROP describe the proposed route dispositions.

**SOURCE_VERIFIED** — The 4.19 source reference is the newest local branch of the maintained /home/bruce/android_kernel_oneplus_sm8250 checkout by commit date, feat/oplus-kernel-log-v2 at 8e94f0df0ba0f1f08748d3c5d4a02fcdf2475cf4. Evidence keys git_latest_419_refs and git_419_charging_clean. The selection follows the ColorOS 16/17 requirement. The #155 image is the historical hardware baseline.

| Prefix | Source anchor |
| --- | --- |
| A | /home/bruce/android_kernel_oneplus_sm8250/drivers/power/supply/qcom, retained 4.19 Qualcomm files |
| V1 | /home/bruce/android_kernel_oneplus_sm8250/drivers/power/oplus |
| B | V1/charger_ic/oplus_battery_msm8250.c |
| C | /home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel. C/qcom means its drivers/power/supply/qcom |
| T | /home/bruce/kernel_build/.kernel-sources/e5-src. OUT means sibling e5d9-v8-kernel-out |
| E | /home/bruce/kernel_build/fx3_device_analysis |
| Path1 | E/review-charging-20261205/impl/smb5-path1/src |

**SOURCE_VERIFIED** — This milestone used host-side local reads. Replay from the task worktree with `python3 docs/charging/evidence/capture.py --workspace /home/bruce/kernel_build --output <separate-output-directory>`. The collector records command arguments, outputs and exit status, and inspects archived boot contents.

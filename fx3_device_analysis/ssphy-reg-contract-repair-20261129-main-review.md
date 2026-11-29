# Main review: SS PHY register-contract candidate

2026-11-29. Review is host-only. The main thread did not access the phone.

Candidate SHA256: `7216c140777dc936578ae273212bfad5446f17611a01990081eeaf2134084db9`.

Decision: approve one separate execution agent to run exactly the pinned command below, subject to its existing live identity, snapshot, battery, STOP and no-prior-execution checks. No controller or PHY-init experiment is authorized by this decision.

```sh
python3 /home/bruce/kernel_build/fx3_device_analysis/ssphy-reg-contract-repair-20261129/builder/reviewed_run.py ssphy-reg-repair --boot
```

Independent main-thread checks:

- All 109 delivered checksum entries matched. The 46 host C fixtures were recompiled and rerun with their report write suppressed; all passed, preserving the delivered files.
- An independent Python boot-v2/newc/FDT parser, without importing candidate helpers, read the actual image. Kernel and cmdline match tested 3ff6. The actual ramdisk matches the delivered CPIO. Both CPIOs have identical entry sets, all 32 module payloads and modules.dep are identical; only init changes, and its payload matches the delivered init ELF.
- Independent base/effective FDT comparisons show only two changed properties at `/soc/ssphy@88e8000`: reg-offset and init-seq. No node/phandle changes; the effective secondary remains disabled. The table is exactly 13 entries. The 144 init pairs are precisely the old sequence minus its terminal all-ones pair; offsets are aligned and within 0x3000.
- Reviewed enum consumers in the unchanged driver: old DP-PHY-PD and COM-SWI positions have no corresponding 5.15 slots; optional TYPEC_STATUS is zero-filled and guarded; slot 6's 0xffff is only consumed in USB3_OR_DP, whereas the target selects USB3_AND_DP. This supports the reference-compatible table rather than truncating the old positional array.
- Reviewed the new live contract gate, its placement before module load, unchanged clock gate, and pinned single-arm wrapper. Its pre/post snapshot flow and failure guards remain in force. Delivered ABI evidence records 32 modules/1487 imports with zero mismatch/untracked; unchanged modules also preserve the previously reviewed module set.

Runtime acceptance: valid 5.15 capture; original provider/TLMM/PDPHY gates; both SSPHY DT gates; unique primary device association and actual binding or first probe error; secondary disabled; stock #155 boot complete and pre/post reserve5 attribution. Module load rc0 alone is insufficient. Any anomaly preserves STOP and ends execution without retry or changes.

This does not establish PHY init, AUX clock programming success, link training, EUD/SCM readiness, SMMU readiness, DWC3, PD negotiation or UDC/data functionality. The next result may expose another probe resource incompatibility. The 4.19 FFS reader remains a capture transport only.

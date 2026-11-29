# Offline reproduction commands

Run from `/home/bruce/kernel_build`. These commands write only inside
`fx3_device_analysis/ssphy-reg-contract-repair-20261129/`.

```sh
# 1. Generate register semantic evidence from pinned DT/source references.
python3 fx3_device_analysis/ssphy-reg-contract-repair-20261129/builder/regcontract_evidence.py

# 2. Compile/merge/validate the repaired DT against the pinned stock DTBO.
python3 fx3_device_analysis/ssphy-reg-contract-repair-20261129/builder/dtbuild.py

# 3. Compile and run host-only C fixtures (46 cases; no device and no UI).
python3 fx3_device_analysis/ssphy-reg-contract-repair-20261129/builder/selfcheck.py

# 4. Build the complete boot-v2 candidate and package audits.
python3 fx3_device_analysis/ssphy-reg-contract-repair-20261129/builder/build_candidate.py

# 5. Compare base/effective DT semantics against the tested 3ff6 baseline.
python3 fx3_device_analysis/ssphy-reg-contract-repair-20261129/builder/compare_3ff6.py

# 6. Audit that the 3ff6 clock gate survived verbatim in generated init.
python3 fx3_device_analysis/ssphy-reg-contract-repair-20261129/builder/audit_init_preservation.py

# 7. Generate the artifact manifest and checksums.
python3 fx3_device_analysis/ssphy-reg-contract-repair-20261129/builder/generate_manifest.py
(cd fx3_device_analysis/ssphy-reg-contract-repair-20261129 && find . -type f ! -name SHA256SUMS.txt -printf '%P\0' | sort -z | xargs -0 sha256sum > SHA256SUMS.txt)

# 8. Run final offline consistency verification.
python3 fx3_device_analysis/ssphy-reg-contract-repair-20261129/builder/final_verify.py

# 9. Only validate future-wrapper CLI shape; this performs no device operation.
python3 fx3_device_analysis/ssphy-reg-contract-repair-20261129/builder/reviewed_run.py --help
```

The future device command is intentionally not listed here as a reproduction
step; it is isolated in `DEVICE_COMMANDS.txt` and was not executed.

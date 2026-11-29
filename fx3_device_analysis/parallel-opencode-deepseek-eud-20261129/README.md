# parallel-opencode-deepseek-eud-20261129

Independent offline audit (OpenCode Go / DeepSeek V4.1 Flash) of the minimal
next step to enable EUD on the already-tested HS PHY baseline, without
releasing DWC3 and without creating a resource conflict.

- Read first: [`report.md`](report.md)
- Machine-readable: `report/EUD_DEPENDENCY_TABLE.tsv`,
  `report/EUD_RESOURCE_MAP.tsv`, `report/EUD_MODULE_CLOSURE.tsv`,
  `report/eud-analysis.json`
- Draft DT prerequisite (not applied): `patches/firmware-qcom-scm.dtsi`
- Read-only evidence/scripts: `evidence/`

Headline: the effective DT has no `qcom,scm` node, so `qcom-scm.ko` is loaded
but unbound and `__scm == NULL`; loading `eud.ko` now would NULL-deref in
`check_eud_mode_mgr2()` from `finit_module` (PID 1) and panic, not return a
probe error. The HS PHY 4-byte mapping of `0x88e2000` does **not** conflict
with the EUD driver because EUD only uses that address through SCM and never
claims the region.

No device operation, no build, no load, no shared-file change.

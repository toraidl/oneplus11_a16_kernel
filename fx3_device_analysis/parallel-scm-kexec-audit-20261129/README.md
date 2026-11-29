# parallel-scm-kexec-audit-20261129

Offline, read-only audit of the vendor `qcom_scm.ko` probe and shutdown on the
frozen 5.15.197 Image, specifically for the next SCM-only experiment.

No device access, no build, no load, no shared-source/DT/PROGRESS changes.

Start here:

- `report.md` — concise findings, call paths, minimal S0 design, unknowns.
- `call-paths.json` — machine-readable probe/shutdown/kexec/restart/panic paths.
- `evidence/` — line-numbered source/config/log excerpts.
- `design/` — S0 init pseudocode and the minimal DT node draft (not applied).
- `SHA256SUMS.inputs.txt` — verified input hashes reused from existing audits.
- `hash_new_artifacts.sh` — compute hashes of the new files (not run here; no shell).

Headline:

1. The generic `/firmware/qcom_scm` node is enough to bind, but probe runs a
   pre-`__scm` BOOT/SET_DLOAD_MODE availability query because
   `CONFIG_POWER_RESET_MSM=m` and no `qcom,dload-mode` exists.
2. If the SCM node binds, the current kexec path definitively calls
   `qcom_scm_shutdown()`, which unconditionally calls `disable_sdi()` and
   `halt_spmi_pmic_arbiter()`.
3. The kexec'd reader uses the embedded stock FDT and does not inherit the node.
4. Panic and kexec paths differ: panic skips `device_shutdown` (and thus the
   halt), but may call OEM_POWER_REBOOT via the restart handler. The accepted
   init writes `panic_on_oops=0` at :511 after loading qcom-scm at :509; the
   probe is still covered by panic_on_oops=1, while the pdc clone-child oops
   remains isolated.
5. A pure probe hang is not covered by `panic_on_oops`; use SysRq `b` in the
   watchdog design, not `reboot()`.
6. The next single experiment should be S0 SCM-readiness-only (29 modules, no
   EUD), gated on bind + capture + reader FFS + stock restore. If the
   unmodified dload query/halt risk is not acceptable, S0b (rebuilt qcom-scm
   with `skip_dload_query=1 skip_spmi_halt=1`) is a design-only fallback.

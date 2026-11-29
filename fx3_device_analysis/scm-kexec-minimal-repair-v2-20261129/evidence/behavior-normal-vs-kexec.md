# v2 parameter and normal/kexec behavior comparison

| mode | probe dload query | reboot notifier | shutdown behavior | supported node |
|---|---|---|---|---|
| both diagnostic params default false | vendor query preserved when `is_dload_enabled()` and no DT dload address | diagnostic reboot notifier not registered | vendor SDI disable + SPMI PMIC arbiter halt preserved | all vendor-supported nodes; no diagnostic restriction imposed |
| `diag_skip_dload_query=1` | skips only the pre-probe BOOT/SET_DLOAD_MODE availability query; no fake success/address | unchanged unless second param also true | unchanged unless second param also true | exact single-compatible generic `qcom,scm` only; otherwise probe `-EINVAL` |
| `diag_skip_kexec_poweroff_actions=1` | unchanged unless first param also true | registered; only `SYS_RESTART` with exact string `kexec reboot` arms one-shot state | armed one-shot skips SDI+SPMI once; ordinary restart/halt/poweroff clears state and keeps vendor actions | exact single-compatible generic `qcom,scm` only; otherwise probe `-EINVAL` |
| `diag_skip_dload_query=1` plus `download_mode=1` | rejected in module init/probe with `-EINVAL` | not applicable | not applicable | rejected because semantics cannot be proven |

The string match is diagnostic only.  It is not an unforgeable kexec identity:
`LINUX_REBOOT_CMD_RESTART2` can carry the same string.  The patch does not use
unexported `kexec_in_progress`, fake symbol addresses, or new strong undefined
symbols.  Normal reboot/halt/poweroff policy is not globally disabled.

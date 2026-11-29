# S0 kexec/shutdown static-chain note

`evidence/kexec-shutdown-path.txt` is the existing frozen-image static chain. For this S0 candidate the operative chain remains:

`reboot(LINUX_REBOOT_CMD_KEXEC)` -> `kernel_kexec()` -> `kernel_restart_prepare("kexec reboot")` -> reboot notifier sees exact string `"kexec reboot"` -> `device_shutdown()` -> platform `qcom_scm_shutdown()`.

The replacement v2 module sets its one-shot skip state only for that exact restart string when `diag_skip_kexec_poweroff_actions=1`; ordinary restart/halt/poweroff clears the state. This is static source-order evidence only. It does not prove runtime firmware behavior and does not promise that the post-dump shutdown skip message appears in the capture.

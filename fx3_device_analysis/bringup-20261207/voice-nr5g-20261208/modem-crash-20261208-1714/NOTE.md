# Modem restart / boot-failure incident, 2026-12-08 17:09-17:14

Evidence pulled before reboot reuse:

- `slot.bin` sha256 `b090511239d0921f13a878f74075dfd3b46f8001fd20692d78a2493f75e3c9dc`
- `meta.txt` sha256 `e8a9ef1f64339dbfa11485928b5be62475a5d588a5a9939420cc8f77094a54f4`
- `meta.txt`: `bootcount=2170 previous_slot=1 captured=20261208-171445`
- reconstructed local timeline: `timeline.txt` in this directory (large text evidence).

Key timeline facts:

```text
1936.321 msm_subsys subsys0: esoc0: power-up vote dropped by Binder:954_2
1936.855 msm_subsys subsys0: esoc0: power-up vote from Binder:954_3
1936.857 remoteproc remoteproc3: Booting fw image sdx55m/sbl1.mbn
1936.977 msm_pcie_handle_linkdown: PCIe link is down for RC2
1937.023 ext-mdm soc:qcom,mdm0: errfatal irq when in pwroff
2037.206 mdm-4x esoc0: boot fail action PANIC requested; suppressed (allow_panic=0)
2037.206 mdm-4x esoc0: booting failed
2037.206 remoteproc remoteproc3: can't start rproc esoc0: -5
2037.211 msm_subsys subsys0: esoc0: rproc_boot failed: -5
2085.423 init: Received sys.powerctl='reboot,shell' from pid: 28018 (/system/bin/reboot)
```

Interpretation: this is a separate modem subsystem-restart boot failure. Cold boot can start SDX55,
but after an in-service subsystem restart the modem failed to boot again within the driver timeout,
leaving all cellular service/rmnet interfaces absent. It postdates the 17:04 SIP-timeout calls and
must not be used as direct evidence for their cause. The later reboot was an explicit shell reboot,
not a kernel panic.

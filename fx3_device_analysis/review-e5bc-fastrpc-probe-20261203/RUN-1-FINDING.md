# E5BC run 1: sysmon subdev is the silent PAS deferral

Image `c9ab7b89856d4b6ecf328943d64e5e691102c721aac5f9785a25ebab9c959958`.
Temporary `fastboot boot`; live probe trace read from
`/dev/fx3-e5bc-diag.txt` and the read-only `fx3_probe_trace` parameters.

## Trace

```
qcom_q6v5_pas: begin;match_data=0;scm_available=0;firmware_name=0;
rproc_alloc=0;dtb_firmware=0;wakeup=0;memory_region=0;dma_setup=0;
clk_xo=0;clocks=0;reg_names_count=2;vdd_cx=0;vdd_cx-uV-uA=0;
vdd_mx=0;vdd_mx-uV-uA=0;regulators=0;bus_scaling_setup=0;
active_power_domains=0;proxy_power_domains=0;signal_aop=0;
q6v5_init=0;glink_setup_called=0;smd_setup_called=0;sysmon_setup=-517

qcom_q6v5: irq_wdog_lookup=460;irq_wdog_request=0;
irq_fatal_lookup=461;irq_fatal_request=0;irq_ready_lookup=462;
irq_ready_request=0;irq_handover_lookup=463;irq_handover_request=0;
irq_stop_lookup=464;irq_stop_request=0;smem_stop=0;
ready_for_subdevices=0
```

`devices_deferred` names the lpass reason as
`qcom_q6v5_pas: FX3E5BC pas sysmon_setup`.

## Root cause

Everything before `qcom_add_sysmon_subdev()` succeeds: SCM available, XO
clock, both regulators, all five IRQs, SMEM stop state.  The sysmon
subdev returns `-517` (`-EPROBE_DEFER`): its QMI service needs the
ADSP/GLINK transport, while the ADSP start needs the PAS probe to
complete.  The vendor `qcom_q6v5_pas.c` treats that defer as fatal, so
`rproc_add()` is never reached and `/sys/class/remoteproc` stays absent.

## Fix (A3)

Make the sysmon subdev optional for the first ADSP start:
`-EPROBE_DEFER` -> `dev_warn`, `adsp->sysmon = NULL`, continue; other
errors remain fatal.  Verify `qcom_q6v5_request_stop()` is NULL-safe for
the sysmon argument (or guard it).  Keep the auth/READY error paths and
the A2 probe trace.  Rebuild `qcom_q6v5_pas.ko`, replace it in the E5BC
ramdisk, keep kernel `94c4cc16`, DTB `0d5c718a`, cmdline and helper.

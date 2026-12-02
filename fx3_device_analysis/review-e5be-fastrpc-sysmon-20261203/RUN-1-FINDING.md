# E5BE run 1: sysmon optional -> lpass bound, rproc registered, ADSP start hang

Image `3b076fb15660b2ff72a4c4a60793b2ea2427ed37a2f3f0c47150e37c95866191`.
The E5BC sysmon `-517` handling is now non-fatal.

## Result

- T+7.9 s: `17300000.qcom,lpass driver=../../../../bus/platform/drivers/qcom_q6v5_pas`.
- `/sys/class/remoteproc/remoteproc0  17300000.qcom,lpass  adsp.mdt  offline`:
  the remoteproc is registered and offline, waiting for the helper start.
- The helper writes `start`; the Find X3 adbd goes offline/away at T+~28 s
  (`snap-35` terminated); the runner ends with `result.code=6`; stock #155
  did not return until the user force-reset.
- The E5BD run later cleared the reserve5 tail, so this boot's ADSP-start
  logger was lost (current reserve5 parse: 20 lines, no q6v5 records).

## Next

A4 must have the helper write the `fx3_probe_trace`, rproc state and ADSP
start step returns to `/dev/fx3-…-diag.txt` at T+10/18/24, and the runner
must capture that file before T+28.  Instrument `qcom_q6v5_prepare`,
firmware/mdt load, `qcom_scm_pas_auth_and_reset` and
`qcom_q6v5_wait_for_start`; keep auth/READY non-panic and bound the SCM
wait.

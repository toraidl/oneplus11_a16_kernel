# E5BF run 1: ADSP started successfully

Image `7bb4305180053da7e2444dc64d9717a0901eb8cee667032d7160ca690fdb0886`.
A4 replaced only `qcom_q6v5_pas.ko` and the helper.

## Timeline (helper diag)

```
t_ms=3040   boot_id=9948b2ab… euid=0
t_ms=6152   fw_path_write rc=0
t_ms=6152   fw_path_readback rc=0 path=/vendor/firmware_mnt/image
t_ms=10066  checkpoint=10  state=offline start_result=not_sent
t_ms=18037  checkpoint=18  state=offline start_result=not_sent
t_ms=24062  checkpoint=24  state=offline start_result=not_sent
t_ms=25567  checkpoint=before_start state=offline start_result=not_sent
t_ms=25568  start_write_enter name=17300000.qcom,lpass
t_ms=25715  start_write_rc=0 errno=0
t_ms=25715  state_after_write_rc=0 state=running
t_ms=25768  start_trace start_begin=0;prepare_enter=0;prepare_rc=0;
            bus_vote_rc=0;xo_enable_rc=0;regulator_enable_rc=0;
            scm_bw_done=0;request_firmware_rc=0;mdt_load_rc=0;
            pas_auth_reset_rc=0;ready_wait_rc=0;
            metadata_cleanup_done=0;start_exit=0
```

The E5BE hang was the helper writing `start` before the firmware mount was
ready.  E5BF sets and reads back `firmware_class.path`, waits for the MDT
and then writes `start` once at +25.5 s; the ADSP remoteproc transitions to
`running` with every start step returning 0.

## Next

Audio/SoundTrigger with the ADSP running: `/dev/snd`, `/proc/asound`,
APR/q6core/q6afe/q6asm/q6adm, `kona-asoc-snd`, Listen/LSM, `adsprpcd`,
`getProperties_2_3`.  Stock 4.19 is the known-good audio baseline.

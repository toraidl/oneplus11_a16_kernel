# E5BH run 1: ADSP up, GLINK transport never started

Image `df36e773de2149499accc23571605f1441825fbe384981efd4f6e27daea3b0a1`.
Single reviewed boot at 2026-12-02T22:09:49Z on `7f95dee9`; candidate boot id
`1de1100c-4bce-4b38-877a-e6fdea084e71`, kernel
`5.15.197-o-g5f6c469e916c-dirty`. Stock #155 returned at
`0f7050b2-4879-4d29-ab9e-1f388c6f39a6`; recovery window passed.

## What worked

- The A4 helper wrote the firmware path (`fw_path_write rc=0`) and started
  `17300000.qcom,lpass` once at `t_ms=25728`.
- `start_write_rc=0 errno=0`, `state_after_write_rc=0 state=running`; every
  `start_trace` step returned 0 including `request_firmware_rc=0`,
  `mdt_load_rc=0`, `pas_auth_reset_rc=0`, `ready_wait_rc=0`, `start_exit=0`.
- `qcom_apr`, `q6core`, `q6dsp_common`, `q6afe`, `q6adm`, `q6asm`, `pdr_interface`
  and `frpc_adsprpc` are loaded; `adsprpcd` and `adsprpcd_audiopd` are running.

## What failed

The transport never came up, so no audio service was reachable:

```
/sys/class/remoteproc/remoteproc0 17300000.qcom,lpass running
/sys/bus/platform/devices/soc:qcom,glink driver=.../msm_glink
(no /sys/bus/rpmsg/devices entries)
/sys/bus/aprbus/devices: No such file or directory
/dev/snd: timer only
/proc/asound/cards: --- no soundcards ---
```

No `FX3E5BH APR`, `q6core_get_state` or `LSM` marker survived in the captured
dmesg. That capture begins at `[62.08]` because the permissive `flags_health_ch`
AVC audit flood wrapped the ring before the 65 s snapshot; the ADSP start at
25.7 s is outside it. The runner also aborted early on Android toybox grep:
`bad regex '...\bAPR\b...': trailing backslash`, so `result.code` was not
written, although the recovery reboot to stock #155 succeeded.

## Root cause: GLINK SMEM edge is registered but not started

The kona stock DTB uses the legacy `soc:qcom,glink` platform node with an
`adsp` child (`label="lpass"`, `transport="smem"`, IPCC mboxes/interrupts and
the IPCRTR / `apr_audio_svc` / `fastrpcglink-apps-dsp` / `glink_ssr` channel
children). The `qcom,lpass@17300000` node has no `glink-edge` child, so
`qcom_add_glink_subdev()` in `drivers/remoteproc/qcom_common.c` returns early.
`glink_probe` in `drivers/soc/qcom/glink_probe.c` is then the only registration
path, and it registers the SMEM edge on `QCOM_SSR_AFTER_POWERUP`.

`glink_probe_smem_reg()` calls only `qcom_glink_smem_register()`. That creates
the edge, mailbox channel and kthread (`qcom_glink_native_probe`), but it does
not request the IPC IRQ, send the GLINK version or create the chrdev. Those
happen in `qcom_glink_smem_start()` / `qcom_glink_native_start()`, which
`glink_probe` never calls. `qcom_glink_spss_register()` calls native_start
internally; the SMEM register does not.

The E5BH-built module confirms it:

```
$ nm -u work/vendor-out/drivers/soc/qcom/glink_probe.ko | grep glink
                 U glink_native_pm_ops
                 U qcom_glink_smem_register
                 U qcom_glink_smem_unregister
                 U qcom_glink_spss_register
                 U qcom_glink_spss_unregister
```

`qcom_glink_smem_start` is absent. With no IRQ, the remote channel-open
replies are never consumed; the ADSP can be running while the AP sees zero
rpmsg devices, hence no APR bind, no q6core reply, no LSM version and no card.

## Next

E5BI: call `qcom_glink_smem_start()` after a successful SMEM register in
`glink_probe_smem_reg()`, unregister on failure, add `FX3E5BI` markers for the
SSR event, register/start rc and `qcom_glink_rx_open` name/rcid, keep the
kernel/DTB/ADSP helper and all other modules identical to E5BH, and preserve
early boot logs with `audit=0 log_buf_len=8M`. Expected proof is a non-empty
`/sys/bus/rpmsg/devices`, `apr_audio_svc` rx_open, then a real
`q6core_get_state` and LSM version reply. Delegated to Codex GPT-6.2 Sol
(reasoningEffort=high); task link recorded with the delivery.

## Preserved evidence

- `device-run/dmesg.txt` (ring after the audit flood), `logcat-audio.txt`
- `device-run/transport.txt`, `alsa.txt`, `services.txt`, `lshal-audio.txt`
- `device-run/diag-58.txt`, `diag-first-live.txt`, `adsp-start.txt`
- `device-run/run.log` (recovery start + reboot_ack=1)
- 8T run dir: `/data/local/tmp/fx3-e5bh/run-20261202T220929Z-29397`

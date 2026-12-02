# E5BI run 1: GLINK transport and APR channel up; Q6 reply timed out

Recovery confirmed: a force reset returned stock #155 with boot id
`87956fa0-e67d-4c50-bb0f-05afd3e89b82`, `sys.boot_completed=1`. No
partition was written.

Image `914491849e78c664ee9af71ab221ac35e0bc5c4471d4293be9405a5bc9106e87`.
Single reviewed boot on `7f95dee9`; candidate boot id
`bf238086-0610-4530-8f50-fbb094ed4e68`. Harness result 6 because stock
#155 did not return inside the recovery window; the phone stopped
answering ADB after about 84 s and needs a force reset. No partition was
written, so a reset returns to stock.

## GLINK start fix worked

```
25.548  FX3E5BI SSR label=lpass code=0          (BEFORE_POWERUP)
25.696  FX3E5BI SSR label=lpass code=1          (AFTER_POWERUP)
25.697  FX3E5BI SMEM register label=lpass rc=0
25.697  FX3E5BI native_start edge=lpass irq=470 irq_request_rc=0
25.697  FX3E5BI native_start edge=lpass version_send_rc=0
25.697  FX3E5BI native_start edge=lpass chrdev_rc=0
25.697  FX3E5BI SMEM start label=lpass rc=0
25.697  rx_open pcie_drv rcid=1
25.697  rx_open mhi_sat rcid=2
25.697  rx_open IPCRTR rcid=3
25.706  rx_open fastrpcglink-apps-dsp rcid=4; tx_open rc=0
25.707  rx_open LOOPBACK_CTL_LPASS rcid=5
25.707  rx_open apr_audio_svc rcid=6; tx_open rc=0
```

The ADSP announced all its channels within 10 ms of the start; the host
IRQ is 470 and every start step returned 0. This closes the E5BH finding:
the legacy SMEM edge was registered without `qcom_glink_smem_start()`, and
E5BI's start call fixed the missing transport.

## APR bound, Q6 did not answer

```
25.708  qcom,apr soc:adsp.apr_audio_svc.-1.-1: Adding APR dev: aprsvc:apr-service:4:3
25.710  ... aprsvc:apr-service:4:4
26.220  ... aprsvc:apr-service:4:7
26.732  ... aprsvc:apr-service:4:8
27.500  qcom,apr ...: FX3E5BH APR channel=apr_audio_svc domain=4 pdr=none
28.675  qcom-q6core aprsvc:apr-service:4:3: FX3E5BH q6core_get_state rc=-110 state=0
29.188  qcom-q6core aprsvc:apr-service:4:3: FX3E5BH LSM service version rc=-110 api=0x0 branch=0x0
```

`-110` is `-ETIMEDOUT`: the request reached the APR service but no CORE
reply arrived before the driver timeout. The query ran only 2.0 s after
the ADSP start (25.70 -> 28.68) and was attempted once. The ADSP audio
service may still have been initializing; no later retry exists in this
image.

## Phone state and secondary noise

The phone was still alive at 84.4 s (`servicemanager` VINTF reads and the
FX3SEL heartbeat at `n=164`). ADB then disappeared; the runner could not
reboot it and stock #155 did not return. The last 20 s show a userspace
FastRPC loop:

```
adsprpc: fastrpc_buf_alloc: invalid allocation size 0x20c
```

repeated dozens of times per second from PID 507, likely `adsprpcd` /
`adsprpcd_audiopd` or the vendor audio HAL retrying an unavailable
allocation. This is secondary to the Q6 timeout but explains the busy
system and possibly the ADB/USB failure. A force reset is required.

The early dmesg also shows the vendor audio module load failing:
`/vendor/bin/modprobe -a ... audio_q6_pdr ... audio_machine_kona ...`
exited with status 1 at 5.07 s. Those OEM audio modules are not part of
the 5.15 image; the APR/Q6 path is the replacement under test.

## Next

1. Recover stock #155 with a force reset (power button ~15 s), then
   confirm `uname -v` `#155`, `sys.boot_completed=1` and a new boot id.
2. Build a retry candidate (E5BJ) from E5BI: keep the GLINK start fix;
   retry the q6core state/LSM version query at about +35, +55 and +80 s
   (or expose a debugfs trigger), and capture `/sys/bus/aprbus/devices`,
   `/sys/bus/rpmsg/devices`, `/proc/asound` and `adsprpcd_audiopd` state
   at each attempt. The 28 s single-shot query is the current suspect;
   a later reply would prove the ADSP audio service simply needs time.
3. If Q6 still times out at +80 s, inspect APR TX intents/tokens and the
   ADSP audio-PD state; the channel itself is now proven.
4. Address the FastRPC `0x20c` allocation loop only after Q6, since it may
   be a consequence of the missing sound card / audio-PD handshake.

## Preserved evidence

`device-run/` (256 files) from 8T
`/data/local/tmp/fx3-e5bi/run-20261202T223402Z-13620`:
- `audio-92/dmesg.txt` (2.1 MB, `audit=0 log_buf_len=8M` retained boot
  and GLINK/APR markers)
- `audio-92/dmesg-glink.txt`, `audio-65/dmesg.txt`
- `diag-58.txt`, `dmesg-follow.txt` (partial; the follow stream died at
  the ADB drop, not at the kernel event)
- `result.code` = 6 and `run.log`

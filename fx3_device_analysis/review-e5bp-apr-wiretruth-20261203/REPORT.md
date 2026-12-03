# E5BP Find X3 APR wire-truth + FastRPC audio-PD diagnostic

E5BP is a diagnostic-only successor to E5BN image
`c9310cc759d13a26b3cbc3a2713b81e3e3943599746f5b0530150de3ca772a7e`.
It is prepared for one reviewed temporary boot on PEDM00 / OP4E5D,
USB serial `7f95dee9`. No phone, vendor/odm, display/GPU or prior-review
file was modified while building it. The FastRPC population correction is
kept in this image rather than split: it is narrow, explicitly marked,
controlled by a module parameter, and matches the published stock 4.19
probe flow in the exact failure path that currently prevents context-bank
population.

## What changed from E5BN

Only three ramdisk module payloads differ:

1. `qcom_apr.ko`: APR wire-truth logging.
   - `apr_send_pkt()` now emits `FX3E5BP apr_tx` with opcode, token,
     source/destination domain, service and port, packet size, and the raw
     `rpmsg_trysend()` return.
   - `apr_callback()` emits `FX3E5BP apr_rx` for every RPMSG receive,
     including byte length, endpoint address and the first up-to-16 bytes.
   - `apr_do_rx_callback()` emits `FX3E5BP apr_rx_invalid` for version,
     header-size, packet-size, message-type and domain/service validation
     failures. Successful validation ends in `FX3E5BP apr_rx_dispatch` with
     parsed source/destination triples, opcode, token, payload size, target
     service and callback/dispatch result; no-service is logged explicitly.
   - No export, import or CRC was added or removed.

2. `q6core.ko`: CORE response visibility and stock-token policy.
   - `q6core_callback()` emits `FX3E5BP q6core_rx` before token/request
     filtering. The line carries opcode, received token, expected token,
     active request and payload size, so a token-0 reply discarded by the
     old nonzero-token policy would still be visible.
   - New module parameter `fx3_token_zero` defaults to **true**. With the
     default, CORE diagnostic packets use the stock OEM simple-command
     contract: `src_port=0`, `dest_port=0`, `token=0`. Setting
     `q6core.fx3_token_zero=0` restores the E5BN incrementing nonzero-token
     policy without rebuilding. The probe logs
     `FX3E5BP q6core_probe token_zero=...`.
   - The E5BK/E5BN bounded retry schedule is unchanged: immediate then
     probe-relative +10/+20/+30/+45/+55/+80 s, with the +89 s last-start
     bound. Existing `FX3E5BK q6core_retry` and `FX3E5BK LSM_retry`
     correlation markers remain.
   - The only ABI addition is the `param_ops_bool` import required for the
     parameter.

3. `frpc-adsprpc.ko`: stock-like population and audio-PD lifecycle logging.
   - New module parameter `fx3_servloc_nonfatal` defaults to **true**.
     In that diagnostic mode a `fastrpc_setup_service_locator()` failure is
     logged as `FX3E5BP servloc_nonfatal ... action=continue_populate` and
     no longer prevents `of_platform_populate()`. This mirrors the stock
     4.19 behavior relevant to this failure. Setting
     `frpc_adsprpc.fx3_servloc_nonfatal=0` restores the E5BN fatal path.
   - `of_platform_populate()` and parent completion are logged as
     `FX3E5BP cb_populate` and `FX3E5BP parent_probe` with the ADSP session
     count.
   - Each context bank emits `FX3E5BP cb_probe` with label, cid, context
     bank, PD type, shared-CB state/count, DMA pool and session indexes;
     successful installation emits `FX3E5BP cb_probe_done`.
   - FastRPC process lifecycle markers are:
     - `FX3E5BP dev_open` — process, pid/tgid and secure/unsecure minor.
     - `FX3E5BP session_alloc` — cid, session index, context bank, PD type,
       shared-CB and session count.
     - `FX3E5BP init_enter` / `FX3E5BP init_done` — INIT flags, attrs,
       signature length, file length, memory length, PD fields and final rc.
     - `FX3E5BP attach_done` — guestOS/static attach invoke rc.
     - `FX3E5BP static_init_done` — static process name (`audiopd` when
       reached), file/memory lengths, allocated/mapped size, PD fields and
       invoke rc. `invoke_rc=-ENOSYS` means the invoke was not reached.
     - `FX3E5BP dynamic_init_done` — dynamic INIT allocation size and invoke
       rc for comparison.
   - The only ABI addition is the same `param_ops_bool` import.

The kernel Image, DTB, boot command fields, GLINK modules, q6v5 modules,
all other 93 modules, and the ADSP helper containing the +130 s watchdog
are byte-identical to E5BN. The helper SHA-256 remains
`133c8e5436033612bcf390b2e0cd1f302534d2352d11ab7b8c56fa28427a929a`.

## Runner capture changes

`work/run-e5bp-8t.sh` keeps the E5BN safety structure: stock identity and
slot verification, one attempt per image hash, fastboot temporary boot,
first-live candidate identification, normal ADB/fastboot recovery, and the
in-image +130 s watchdog fallback. It adds/extends diagnostics only:

- marker filters now include `FX3E5BP` as well as the prior FX3E5B* tags;
- the helper log is still read at dense host-time points including
  +10/+18/+24 s;
- daemon samples are scheduled at device uptime +10/+20/+30/+45 s and now
  include bounded full-dmesg captures plus `dmesg-apr-fastrpc.txt` extracts.
  If first live ADB is already past +10/+20, those samples run immediately
  and still read the persistent kernel ring, preserving earlier APR/Q6
  markers whenever ADB is available at all;
- existing first-live/+38/+65/+92/+116 s audio snapshots, transport/rpmsg/
  aprbus/interrupt captures, daemon logcat/process state and continuous
  `dmesg -w` capture are retained;
- +126 s capture cap, 60 s normal stock window and +130 s watchdog grace
  remain unchanged.

## Offline verification

Run in this review directory:

```sh
./build.sh
python3 pack.py
./verify.sh
```

`./build.sh` was rerun after packaging; it completed successfully and
reproduced the same three module hashes. `./verify.sh` passed. The readback
verifies 121 ordered CPIO records and metadata. Exactly these payload
members differ from E5BN:

```text
lib/modules/5.15/frpc-adsprpc.ko
lib/modules/5.15/q6core.ko
lib/modules/5.15/qcom_apr.ko
```

The other 93 modules, kernel Image, DTB, boot-v2 header apart from the
ramdisk-size field, both command fields and the ADSP helper/watchdog match
E5BN byte-for-byte. The full 96-module offline gate passes: **6,175**
`__versions` entries, zero CRC mismatches, zero unresolved symbols, zero
dependency/load-order errors and zero unknown module options. Export
collision gates also pass.

ABI deltas:

- `frpc-adsprpc.ko`: 168 -> 169 import CRC entries; new import
  `param_ops_bool` CRC `0x08070288`; exports unchanged.
- `q6core.ko`: 22 -> 23 import CRC entries; new import `param_ops_bool`
  CRC `0x08070288`; exports unchanged.
- `qcom_apr.ko`: 53 -> 53 import CRC entries; no import/export/CRC delta.

## Artifact hashes

| Artifact | SHA-256 |
|---|---|
| `E5BP-kona-apr-wiretruth.img`, 83,972,096 bytes | `79144d37456659ab85c3ab5f742c40224eb70002b7f7256b6829970f4e19fca7` |
| E5BN input image | `c9310cc759d13a26b3cbc3a2713b81e3e3943599746f5b0530150de3ca772a7e` |
| Kernel Image | `94c4cc162a5891b9a116fdfd3e1af230874e5a6faccf829ff9a9ba0c6143ef53` |
| DTB | `8292b299af0fc5a8460f2b665080213cda40636b8bbab1199785518cef41b3d0` |
| Ramdisk | `21f1e44b6c13caa15ffd6042f94fc6588060d266f627a98b3bd9799640e2d5d5` |
| `frpc-adsprpc.ko` | `1e7d521414e054f85ae8bb16d484891fbee6f9478188a98a3302cb877ac39374` |
| `q6core.ko` | `78ffcc3f314012623d0239b52f049151683633fff01243d07e62269b7ec2ea01` |
| `qcom_apr.ko` | `3bd480a8200c1cb7df3f90f30762c6972adc7242fa12a56a662770558c17e4a8` |
| ADSP helper with +130 s watchdog | `133c8e5436033612bcf390b2e0cd1f302534d2352d11ab7b8c56fa28427a929a` |
| `work/run-e5bp-8t.sh` | `68852102b826d9a0b24709da95a3d996ffdcf9caeb296741c827ca22abffeb11` |

The image hash is repeated in `SHA256SUMS` and `ALLOW_RUN`.

## First-run decision tree

| Evidence | Meaning / next action |
|---|---|
| No `apr_tx` lines | q6core did not probe or the APR service was not registered. Inspect APR device creation, GLINK/rpmsg state and module load order before suspecting DSP firmware. |
| `apr_tx ... send_rc<0` | Local RPMSG transmit failure. Correlate GLINK channel state; do not treat Q6 `-110` as a remote timeout. |
| `apr_tx ... op=0x1290c token=0 src=...:0 dest=...:0 send_rc=0` but no `apr_rx` | Host accepted and transmitted the stock-contract GET_STATE, but no APR packet entered the local RX callback. Investigate GLINK/rpmsg direction, remoteproc/ADSP state and firmware service availability. |
| `apr_rx` followed by `apr_rx_invalid` | RX exists but APR validation discards it. Use the logged reason/header bytes to fix contract/version/size. |
| `apr_rx` then `apr_rx_dispatch ... reason=no_service` | RX exists but the destination APR service is absent/unregistered. Check APR service registration and PD lookup timing. |
| `apr_rx_dispatch ... rc=0` plus `q6core_rx token=0 expected=0` | Token-0 reply reaches q6core. If `q6core_retry rc=0`, the original issue was the nonzero-token filtering policy. |
| `q6core_rx` with token mismatch | The firmware answers but not with the stock token contract. The pre-filter log now proves this instead of looking like silence. |
| `servloc_nonfatal` followed by `cb_populate rc=0`, `cb_probe`/`cb_probe_done` for cb10/11/12, and `parent_probe rc=0 adsp_sessions>0` | The FastRPC context-bank blocker is fixed for ADSP. Evaluate daemon INIT next. |
| `servloc_nonfatal` but still `adsp_sessions=0` or no cb10/11/12 | Context-bank population has a second blocker: inspect the per-node `cb_probe` line, IOMMU probe state and deferred devices. |
| `dev_open`/`session_alloc` for `adsprpcd`, then `attach_done invoke_rc=0` | Base ADSP FastRPC daemon attach works. |
| `init_enter ... filelen` for the audiopd daemon followed by `static_init_done proc=audiopd ... invoke_rc=0 rc=0` | Clean audio-PD INIT. Correlate with `msm/adsp/audio_pd`, APR service state and Q6 retries. |
| `static_init_done proc=audiopd invoke_rc=-ENOSYS` | INIT failed before the FastRPC invoke; use preceding allocation/mmap/permission errors. |
| `static_init_done proc=audiopd invoke_rc<0` | The audio-PD invoke reached the transport and failed; compare GLINK/FastRPC response and allocation lines. |
| Audio-PD INIT clean but Q6 remains `-110` with no APR RX | Audio-PD population alone is insufficient; the APR/rpmsg delivery path or firmware service table remains the blocker. |
| Q6 state/LSM rc 0 | A real CORE round trip occurred. Compare timestamps against FastRPC population and audio-PD INIT to determine dependency ordering. |

## One reviewed run

1. In this directory run `./verify.sh`; review the current STOP disposition,
   completed stock #155 state and the known recovery path for USB serial
   `7f95dee9`.
2. Stage `E5BP-kona-apr-wiretruth.img`, `ALLOW_RUN` and
   `work/run-e5bp-8t.sh` in `/data/local/tmp/fx3-e5bp/` on the rooted
   OnePlus 8T OTG host. Invoke once in its root shell:

   ```sh
   /system/bin/sh /data/local/tmp/fx3-e5bp/run-e5bp-8t.sh
   ```

3. Preserve the complete `run-*/` directory, especially `daemon-10`,
   `daemon-20`, `daemon-30`, `daemon-45`, their `dmesg-apr-fastrpc.txt`
   files, `diag-*`, `audio-*`, `dmesg-follow.txt`, identity/boot-ID files,
   `result.code`, recovery logs and post-stock identity. Do not overwrite a
   first capture. The normal stock recovery window is 60 s; if the explicit
   reboot is unacknowledged the runner waits for the armed +130 s watchdog.

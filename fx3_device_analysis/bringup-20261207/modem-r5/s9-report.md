# S9 — Pure Read-Only Forensic Audit of MPSS RFS, MCFG, AP QMI Services, `qrtr_ns`, `oemnvbkdaemon`, and `ks`

**Date:** 2026-12-07 19:25–19:28 CST  
**Device:** Find X3 `PEDM00` (`192.168.144.247:5555`), strictly read-only on live AMSS session (zero writes, zero restarts, zero module changes).

## Point-by-Point Findings

### 1. MPSS Logs & `tftp_server` RFS Root (`s9a`, `s9d`)
- **`tftp_server` (`pid 1017`, `vendor_rfs`):** Running with 12 QRTR sockets (`service=4096`, instances `1..12`).
- **RFS root mapping (`/vendor/rfs/mdm/mpss`):**
  - `readwrite -> /mnt/vendor/persist/rfs/mdm/mpss`
  - `shared -> /mnt/vendor/persist/rfs/shared`
  - `hlos -> /mnt/vendor/persist/hlos_rfs/shared`
  - `ramdumps -> /data/vendor/tombstones/rfs/modem` (empty — **no modem crash/ramdump**)
  - `olog -> /data/vendor/olog` (no new files; last touched 2026-11-10)
  - `readonly/firmware -> /vendor/firmware_mnt`
- **Recent files in `/mnt/vendor/persist/rfs/mdm/mpss`:** ONLY `server_check.txt` (`5 bytes`, content `hello`, mtime `2026-12-07 19:22`, written right when AMSS came up). All other 33 files are `mcfg_sw*` (oldest 1970, newest 2025-02-21). **Zero MPSS crash/abort/error logs in RFS.**

### 2. MCFG / PDC Selection (`s9a`, `s9e`, `s9g`)
- `ro.vendor.ril.mbn_copy_completed=1`, `/data/vendor/modem_config/mcfg_sw/` and `/vendor/firmware_mnt/image/modem_pr/mcfg/configs/mcfg_sw/` are both intact (`mbn_sw.txt`, `oem_sw.txt`, `generic/`).
- `persist.vendor.radio.hw_mbn_update` / `sw_mbn_update` are empty; `ro.oplus.pipeline.carrier=ALLNET`, `persist.radio.multisim.config=dsds`.
- **Verdict:** MCFG files are intact, and AP-side PDC/MBN selection (`qcril_qmi_pdc`) runs **after** `qcrild` binds `QMI_DMS(2)`. So MCFG selection is **not** what prevents `DMS(2)` from appearing.

### 3. Node 1 (AP) QMI Service Comparison vs Stock 4.19 (`s9c`, `s9g`)
- **Stock 4.19 baseline availability:** We have [dmesg-stock-150s.txt](/home/bruce/kernel_build/fx3_device_analysis/stock-noise-baseline-20261203/dmesg-stock-150s.txt), **no stock `qrtr-lookup` capture** exists in the workspace (explicitly noted: 无 stock `qrtr-lookup` 基线).
- **Live Node 1 (AP) services (`s9g-mcfg-and-qrtr-all.txt`):**
  - `64` (`pd-mapper` / SERVREG_LOC), `4096` inst 1..12 (`tftp_server`), `53` inst 16 (`pm-service`), `40` (`IMS RTP`), `1070` (`cnss`), `231`/`232`/`770` (`dpmQmiMgr`/`ssgqmigd`/`qmipriod`).
  - All core AP daemons are alive (`tftp_server`, `pd-mapper`, `pm-service`, `time_daemon`, `qseecomd`, `dpmQmiMgr`, `qmipriod`, `imsqmidaemon`, `cnss-daemon`, `ssgqmigd`).
- **One notable difference in stock 4.19 `dmesg-stock-150s.txt:5575-5647`:**
  - Stock has kernel driver `oem_qmi` (`oem_qmi_new_server` at `31.179s`, `uim_qmi_new_server` at `31.223s`) and `cnss` sends `coex antenna switch_to_mdm` (`30.684s`, fails `-22` harmlessly) before `IMS` (`node 3 port 67`) arrives at `31.234s`. `oem_qmi` is a QMI *client* (not server), so its absence on 5.15 does not explain why MPSS never registers `DMS(2)`.

### 4. `qrtr_ns` Log — MPSS Lookups (`s9a`, `s9d`)
- Because `qrtr_ns` IPC log is a small ring buffer (~20–30 s) and `qcrild` polls `SVC[0x2:0x0]` ~6×/sec, the boot-window (`t=120..130s`) entries had already wrapped out by `t=292s`.
- The only non-`0x2:0x0` lookup visible in the current window was `cmd:0xa SVC[0x190:0x0]` (decimal `400`, which IS registered on Node 9 Port 12, SLPI/ADSP).
- **No live Node 3 `NEW_LOOKUP` / `NEW_SERVER` traffic is occurring now** — MPSS is idle/stalled.

### 5. `oemnvbkdaemon` & `liboemnvbk_img_helper.so` (`s9b`, `s9d`, `s9e`, `s9f`)
- **Binary location:** `/odm/bin/oemnvbkdaemon` (16 KB) + `/vendor/lib64/liboemnvbk_img_helper.so` (94 KB), invoked by `mdm_helper`.
- **Two distinct roles proved by strings & `/proc/oplusVersion`:**
  1. **Pre-SAHARA NV image preparation (`mdm_helper` -> `liboemnvbk_img_helper.so:oemnvbk_prepare_oemvnbktmp`):** Reads `/proc/oplusVersion/{prjName=20061, RFType=3, pcbVersion=40, engVersion=0}` (all present on 5.15!) and `/dev/block/bootdevice/by-name/{oplusdycnvbk, oplusstanvbk}` to build Sahara Image ID `20` at `/dev/block/bootdevice/by-name/mdm1oemnvbktmp`.
     - **Partition name mismatch found:** Device has `oppodycnvbk` (`sdf2`) and `oppostanvbk` (`sdf3`), NOT `oplusdycnvbk`/`oplusstanvbk` or `mdm_oem_dycnvbk`.
     - **HOWEVER**, read-only `dd` of `mdm1oemnvbktmp` (`sdf12`, `s9f`) proves it **already contains a valid Sahara Image ID 20 header** (`0x00000014`, ver `3`, hdr `0x1d8`, addr `0x80400200`, size `0x001ffe00` ≈ 2 MB) preserved on disk from stock 4.19!
  2. **Post-boot sync daemon (`/odm/bin/oemnvbkdaemon`):** Uses `inotify_add_watch` on `mdm1oemnvbktmp` / `mdm_oem_dycnvbk` to sync modem NV writes (`IN_CLOSE_WRITE`) back to `oplusdycnvbk`. It does **not** inject NV at boot; it exits immediately because `mdm_oem_dycnvbk` is missing.
- **Verdict:** `oemnvbkdaemon` being a zombie is **NOT** sufficient to block MPSS from publishing `DMS(2)` (and `mdm1oemnvbktmp` already holds valid Image 20 on disk).

### 6. `ks` (`/vendor/bin/ks`) (`s9b`, `s9f`)
- **Same binary, two distinct stages:**
  1. **Boot SAHARA transfer:** `mdm_helper` invokes `ks` during SBL to upload firmware images (including `20:/dev/block/bootdevice/by-name/mdm1oemnvbktmp`). This stage **completed** (`remoteproc3=running`, `subsys0=ONLINE`, Node 2/3 entered AMSS).
  2. **Runtime EFS Sync:** `mdm_helper` then spawns `ks -m -p /dev/mhi_0306_02.01.00_pipe_10 -w /dev/block/bootdevice/by-name/ -t -1 -l -g mdm1` (`-m` = EFS sync, `-p pipe_10` = `mhi1_EFS`, `-g mdm1` = prefix matching `mdm1m9kefs1/2/3/c` & `mdm1oemnvbktmp`, `-t -1` = infinite wait).
- Live inspection (`pid 12298`): `ks` holds `/dev/mhi_0306_02.01.00_pipe_10` (fd 5) and `/dev/esoc-0` (fd 3), cleanly sleeping in `do_select` — normal healthy runtime state.

## Proposed Minimal Next Action (Awaiting Approval — No Writes Executed)

Because every AP-side hypothesis (`QMI_IPA`, `RMNET_CTL`, `IP_HW0`/`rmnet_mhi0`, `tftp_server`, `MCFG`, `oemnvbkdaemon`, `ks`) has now been checked or eliminated without explaining why MPSS stops after `34 COEX` (port 22), the **only direct way to see what MPSS is waiting on** without guessing is to capture **MPSS's own boot-time QRTR lookups** OR **MPSS's own DIAG F3 log stream**:

- **Option A (Zero-reboot, read-only on `/dev/mhi_0306_02.01.00_pipe_4`):** Query **QMI Service 66 (`SERVREG`, Node 3 Port 2)** or **QMI Service 36 (`PDC`, Node 3 Port 16)** read-only (`GET_DOMAIN_LIST` / `LIST_CONFIGS`) to check MPSS's internal subsystem/PD state (`modem/root_pd` vs `modem/wlan_pd` / `audio_pd`) — **zero risk, no reboot, fully reversible**.
- **Option B (Requires 1 planned reboot or `qcrild` stop during S3):** Temporarily `stop vendor.qcrild && stop vendor.qcrild2` for 15 seconds while bringing up `remoteproc3`, then dump `/sys/kernel/debug/ipc_logging/qrtr_ns/log` immediately at `t+5s` before it wraps, so we see **every** `NEW_LOOKUP` / `NEW_SERVER` sent by Node 2 & Node 3 during MPSS boot.
  - **Expected result:** Reveals exact QMI service ID (if any) that Node 3 MPSS looks up and never receives from Node 1.
  - **Rollback:** `start vendor.qcrild && start vendor.qcrild2` (or reboot).

## Evidence Files

`s9a-rfs-mcfg-qrtr.txt`, `s9b-oemnvbk-ks-inspect.txt`, `s9c-stock-comparison.txt`, `s9d-deep-rfs-oemnvbk-qrtr.txt`, `s9e-oemnvbk-mcfg-logcat.txt`, `s9f-oplusversion-nvbk-check.txt`, `s9g-mcfg-and-qrtr-all.txt`, `s9-report.md`.

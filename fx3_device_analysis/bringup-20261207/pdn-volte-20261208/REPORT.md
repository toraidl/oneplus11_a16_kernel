# Find X3 PDN / VoLTE investigation — interim evidence report (2026-12-08)

**Scope.** Root-causing `SETUP_DATA_CALL` failure `OEM_DCFAILCAUSE_4(0x1004)` on PEDM00, SDX55M over PCIe/MHI, kernel 5.15.197.

## Evidence collected

Raw captures are in `capture0/` and the top-level `manual-*`, `post-*`, `rebind-try.txt`, `postmortem-mhi-vanish.txt` files.

Key facts:

1. Modem and QMI service plane are healthy: QRTR node 3 publishes `WDS(1)`, `DMS(2)`, `NAS(3)`, `VOICE(9)`, `UIM(11)`, `IMSA(33)`, `IMSS(18)`.
2. `netmgrd`, `ipacm`, `imsqmidaemon`, `imsdatadaemon`, `ims_rtp_daemon`, `qcrild` and `qcrild -c 2` are running.
3. Verbose QCRIL radio log proves that **the modem accepts the WDS data-call start**:
   - `dsiStartDataCall hndl=...`
   - `dsi net evt = 18`
   - `QCRIL_EVT_DATA_EVENT_CALLBACK {cid=0 WDS_CONNECTED}` (twice)
4. Despite that, qcril remains in `CallSM_0 ConnectingState`. After the 155 s setup timer it logs:
   - `Processing TimerExpired in ConnectingState ... type=SetupDataCall`
   - `setupDataCallResponse ... cid=-1{4100,...}`
   Therefore `OEM_DCFAILCAUSE_4(0x1004)` is **not a decoded QMI_WDS reject**. It is qcril's timeout/failure mapping while waiting for the host data-port/netmgr bring-up after the modem already reported WDS connected.
5. The kernel had only stopgap modules:
   - `fx3_mhi_net.ko`: raw upstream `IP_HW0` netdev (`rmnet_mhi0`)
   - `fx3_rmnet_ctl.ko`: minimal binder that consumes/discards `RMNET_CTL` messages and exposes no rmnet control client stack
   - no rmnet MAP/rtnl driver (`CONFIG_RMNET` unset; `ls /dev/rmnet*` none)
6. That matches the timeout: DSI/netmgr cannot create/configure the QMAP logical endpoint and never reports the physical link/data port ready to qcril, so qcril never populates `ifname/address/DNS` and times out.
7. A safe-looking experiment, `ip link set rmnet_mhi0 up`, did **not** fix the call. WDS still connected and qcril still timed out. It is also **dangerous** on the current stopgap raw netdev: shortly after the experiment the modem-side MHI data devices disappeared and `remoteproc3` became `offline` (see `postmortem-mhi-vanish.txt`). Do not repeat this experiment; raw IPv6/RS traffic must not be injected into `IP_HW0` before the proper rmnet/QMAP stack exists.

## Working root-cause statement

`OEM_DCFAILCAUSE_4` is caused by a missing host-side Qualcomm rmnet data-path stack, not by APN credentials and not by modem QMI service absence. The minimal missing piece demonstrated so far is the rmnet MAP rtnl driver; the stock Qualcomm flow may additionally require the real `rmnet_ctl` endpoint/client implementation rather than the current discard-only stopgap.

## Work performed here

- Built upstream 5.15 `drivers/net/ethernet/qualcomm/rmnet` as an external module:
  - `rmnet-build/rmnet.ko`
  - sha256 `c61a261bf81eda4baa7ed238f2a464605f25edff735fe4fe331cc27856752ca1`
  - vermagic exactly `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`
- Live `insmod` returned 0. This module alone is not yet a complete fix and must not be treated as validation.
- No vendor image was repacked or flashed in this session.

## Required next implementation step (do not skip)

Rebuild the real Qualcomm datarmnet pair from `oneplus11_a16/vendor/qcom/opensource/datarmnet/core` for this kernel, at minimum:

1. `rmnet_core.ko` (rtnl/QMAP/vnd implementation), and
2. `rmnet_ctl.ko` including `rmnet_ctl_client.c` + `rmnet_ctl_mhi.c` so `RMNET_CTL` is delivered into the rmnet control client rather than discarded.

Then load them before qcrild starts in the vendor boot sequence, replacing `fx3_rmnet_ctl.ko`; keep `fx3_mhi_net.ko` only if its raw `IP_HW0` netdev is the intended physical device for rmnet VNDs. Validate first without touching qcrild: after boot, check that netmgr creates a logical rmnet interface when a data call is attempted and that qcril leaves `ConnectingState` immediately after `WDS_CONNECTED` with an interface name/IPv4 address.

## Rollback

The live upstream `rmnet.ko` can be removed with `rmmod rmnet` only if no rmnet VND was created; otherwise reboot with `su -c 'echo b > /proc/sysrq-trigger'` (preferred because of the known LP1 display deadlock). No persistent vendor change was made here.

## Unresolved / warnings

- Voice remains CS `OUT_OF_SERVICE` because VoLTE/IMS depends on the IMS PDN; no separate voice root cause is proven yet.
- IMS service exists in QRTR, but `QMI_IMS_SETTINGS_GET_POL_MGR_CONFIG_REQ_V01` fails because the IMS data/communication path is unavailable; treat it as downstream of PDN until disproven.
- The modem became offline after the unsafe manual raw-`rmnet_mhi0` experiment. Recovery requires the established safe reboot path and revalidation. Preserve `postmortem-mhi-vanish.txt` as evidence.

## Refinement after binary/protocol analysis (same day, post-reboot)

The baseline returned after the safe sysrq reboot: `remoteproc3=running`, `mhi1_IP_HW0` bound to `mhi_net`, `mhi1_RMNET_CTL` bound to `fx3_rmnet_ctl`, and `rmnet_mhi0` existed again in DOWN state (`postreboot-baseline.txt`). This confirms the earlier offline state was transient/recoverable, not permanent modem damage.

Offline analysis of the actual ColorOS vendor binaries (`vendor-libs/`) refined the missing interface:

- `netmgrd` directly depends on `librmnetctl.so` and imports `rmnet_new_vnd*`, `rmnet_set_link_egress_data_format`, `rmnet_set_logical_ep_config`, `rtrmnet_ctl_*`.
- `libdsi_netctrl.so` maps logical links to names such as `rmnet_data0`...`rmnet_data16` and explicitly contains `rmnet_mhi0`.
- `libnetmgr.so` contains legacy rmnet ioctl paths (`RMNET_IOCTL_GET_EPID`, `GET_EP_PAIR`, `SET_SLEEP_STATE`, `SET_QOS_VERSION`) as well as the message `enabling new rmnet driver`.
- The stock/vendor physical MHI netdev is therefore not the bare upstream `mhi_net` alone: Qualcomm's `kernel_platform/msm-kernel/drivers/bus/mhi/devices/mhi_netdev.c` implements `ndo_siocdevprivate` and rmnet ioctls for `rmnet_mhi*`, while still passing QMAP frames up as `ETH_P_MAP`.
- Our current `fx3_mhi_net.ko` is upstream `mhi_net.c`: it correctly tags non-IP frames as `ETH_P_MAP`, but implements no rmnet ioctl control surface. Independently, `CONFIG_RMNET` is unset, so no rtnl `rmnet` link type/QMAP demux exists.

Thus the precise host-side gap is a **pair**:

1. rmnet MAP/rtnl control plane (`rmnet` driver or Qualcomm datarmnet equivalent) so `librmnetctl`/netmgr can create `rmnet_dataX` VNDs; and
2. Qualcomm-compatible physical `rmnet_mhi0` ioctl behavior (port/adapt `mhi_netdev.c` or add its ioctl surface to the current `fx3_mhi_net`).

A live test loading the upstream `rmnet.ko` was attempted after baseline recovery without manually bringing `rmnet_mhi0` up. The device rebooted very shortly afterward. The PHOENIX capture was preserved in `crash-rmnet-insmod/slot.bin` and `timeline.txt`, but the ring contains substantial stale/old boot content and did not yield a clean rmnet panic trace before analysis time. Treat upstream `rmnet.ko` as **not validated and possibly unsafe** on this kernel until the reboot is root-caused; do not load it again casually.

Recommended next implementation order:

1. First patch/rebuild `fx3_mhi_net.ko` with the Qualcomm rmnet ioctl operations from `mhi_netdev.c` (especially extended driver name/sleep state and permissive legacy ioctls). This is small and does not alter packet framing.
2. Build a minimal rmnet MAP module from the Qualcomm datarmnet core if upstream `rmnet` reboot evidence remains unresolved; otherwise instrument upstream rmnet init and reproduce under capture before exposing it to netmgr.
3. Only after both pieces exist, let `netmgrd` trigger the call naturally. Do **not** manually `ip link set rmnet_mhi0 up`; success criterion is creation of `rmnet_dataX` by netmgr and a QCRIL `setupDataCallResponse` containing `ifname`/address before the 155 s timer.

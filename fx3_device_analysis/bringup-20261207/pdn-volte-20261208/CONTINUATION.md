# CONTINUATION — read first if resuming this task

Task is NOT complete. Do not claim completion. Goal remains: make mobile data PDN and VoLTE work on OPPO Find X3 PEDM00 serial 7f95dee9.

## Established root cause (do not re-litigate)
`OEM_DCFAILCAUSE_4(0x1004)` is qcril's 155 s setup timer timeout, not a modem WDS reject. Verbose radio log showed `dsiStartDataCall`, then `dsi net evt = 18` and `{cid=0 WDS_CONNECTED}` twice, but qcril stayed `CallSM_0 ConnectingState` until `TimerExpired` and emitted `{4100,...}`. Modem accepts the call; host data-port/netmgr completion is missing.

Missing host stack is two-part:
1. no rmnet MAP/rtnl driver (`CONFIG_RMNET` unset), so netmgr/librmnetctl cannot create `rmnet_dataX` VNDs;
2. current `fx3_mhi_net.ko` is bare upstream `drivers/net/mhi_net.c`, not Qualcomm `mhi_netdev.c`; it lacks rmnet private ioctl surface (`ndo_siocdevprivate`) used by netmgr.
`fx3_rmnet_ctl.ko` is only a discard/logging MHI binder, not real rmnet control. Vendor binary evidence in `vendor-libs/`: netmgrd depends on `librmnetctl.so`; libdsi knows `rmnet_mhi0` and `rmnet_data0..16`; netmgr strings contain `RMNET_IOCTL_*` and `enabling new rmnet driver`.

Key source references:
- current simple driver: `fx3_device_analysis/bringup-20261207/modem-r5/work/mhi-net/mhi_net.c`
- Qualcomm physical MHI rmnet driver reference: `oneplus11_a16/kernel_platform/msm-kernel/drivers/bus/mhi/devices/mhi_netdev.c` (implements `ndo_siocdevprivate`, rmnet ioctls, `rmnet_mhi` naming, ETH_P_MAP detection)
- upstream rmnet MAP driver copied/built in `pdn-volte-20261208/rmnet-build/`; upstream source `.kernel-sources/e5-src/drivers/net/ethernet/qualcomm/rmnet/`
- Qualcomm newer datarmnet: `oneplus11_a16/vendor/qcom/opensource/datarmnet/core/`

## Device state / hazards
- Device rebooted after upstream `rmnet.ko` live insmod test. It later reappeared and is booting. Need inspect whether panic is in crash capture; existing extraction `crash-rmnet-insmod/timeline.txt` is contaminated by stale boots and did not establish cause. Treat upstream rmnet.ko as unsafe/unvalidated.
- NEVER manually `ip link set rmnet_mhi0 up` with the raw stopgap driver. It previously led to modem offline/MHI disappearance (probably invalid raw host traffic on IP_HW0). This is documented in REPORT.
- Never `adb reboot`; use `su -c 'echo b > /proc/sysrq-trigger'`. Do not stop qcrild or toggle svc data.
- `/data/vendor` is 700. PHOENIX snapshots are `/data/local/tmp/fx3_crash/*/slot.bin`; copy before analysis.
- Build external modules with:
  `PATH=$PWD/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PATH make -C .kernel-sources/e5-src ARCH=arm64 M=$PWD/<dir> CC=clang LD=ld.lld OBJCOPY=llvm-objcopy OBJDUMP=llvm-objdump STRIP=llvm-strip modules`
  This was needed for upstream rmnet build.

## Recommended implementation path
1. First create `fx3_mhi_netdev.ko` by adapting current simple `mhi_net.c` minimally: add `ndo_siocdevprivate` ioctl handling modeled on Qualcomm `mhi_netdev.c`; include `linux/msm_rmnet.h` copied from msm-kernel uapi if missing. Do not adopt the whole complex Qualcomm buffer/NAPI implementation unless necessary. Keep upstream proven MHI transfer logic and ETH_P_MAP tagging. Return RAWIP mode, success for OPEN/CLOSE, implement extended GET_DRIVER_NAME (`rmnet_mhi`) and SET_SLEEP_STATE semantics conservatively (may no-op LPM initially). Default unknown ioctls success as Qualcomm does.
2. Then test this ioctl-enhanced physical driver WITHOUT rmnet.ko first. It should not change behavior by itself. Verify no crash and rmnet_mhi0 remains down; qcril still timeout is expected.
3. Root-cause why upstream rmnet.ko rebooted. Read latest clean PHOENIX panic if any. If not reproducible safely, add instrumentation or use Qualcomm datarmnet core minimal subset. Do not reload upstream rmnet.ko casually.
4. Once both physical ioctl driver + rmnet MAP are present, let netmgrd naturally create `rmnet_dataX` during data retries. Success signs: `ip -details link` shows rmnet_data*, qcril setup response has ifname/address, `ip addr` gets IPv4, ping works. Then IMS/VoLTE.
5. Vendor persistence only after live proof. Vendor tree `/home/bruce/vendor-build-20261208/vroot2`; pack command `cd /home/bruce/coloros_port && bash mk_erofs.sh vendor /home/bruce/vendor-build-20261208/vroot2`; flashing requires fastbootd/manual because adb reboot fastboot risks LP1 black screen. Do not flash without explicit care/approval.

## Current files
- Interim report: `fx3_device_analysis/bringup-20261207/pdn-volte-20261208/REPORT.md` (updated with refinement)
- This continuation: same dir `CONTINUATION.md`
- Captures/libs/crash evidence in same dir.
Nothing committed yet for this new pdn-volte directory. Repo has many unrelated pre-existing deletions; commit only this directory plus eventual PROGRESS entry, never unrelated files.

## BREAKTHROUGH 2026-12-08 14:29 CST — preserve this
Boot-time module swap test succeeded. Host script `boot-time-module-test.sh` waited for adbd early, then before modem start:
- `rmmod fx3_mhi_net` rc=0
- `insmod /data/local/tmp/fx3_mhi_net_ioctl.ko` rc=0 (locally built ioctl-capable replacement, sha256 81dc25d60e382166160f362f923bb2df70791299db6aeb1d258cd4fa7ca21381)
- `insmod /data/local/tmp/fx3_rmnet_upstream.ko` rc=0 (sha256 c61a261bf81eda4baa7ed238f2a464605f25edff735fe4fe331cc27856752ca1)
Then normal qcrild/modem startup happened. Evidence: `postswap-state1.txt`, `data-success-verify.txt`.
Results:
- qcril lock=0, baseband Q_V1_P14, SIM LOADED, CHN-CT, NR_SA voice+data IN_SERVICE.
- `rmnet_mhi0` UP; netmgr created `rmnet_data0..5` and reverse interfaces.
- SETUP_DATA_CALL succeeded: `rmnet_data2` IPv4 10.31.35.93/30, gateway 10.31.35.94, DNS 218.6.200.139/61.139.2.69, IPv6 also present. No 4100 timeout.
- Telephony state CONNECTED CTNET, APN type includes default/supl/hipri/ia/xcap.
- ping gateway itself failed (normal for /30 modem gateway), but internet ICMP succeeded: `ping 218.6.200.139` 2/2, `ping 223.5.5.5` 2/2.
- IMS registered: repeated `Phone-0: isImsRegistered =true`, `getImsRegistrationTechnology =3`, IMS radio `.state = REGISTERED`, `mVolteEnabled=true`, `voLteFeatureOn=true`, `voNrAvailable=true`, CS WWAN HOME with VOICE,SMS,VIDEO.
This means original root cause is confirmed and fixed in live state: missing host rmnet control/data-plane stack. The modified APN protocol did not prevent dual-stack; it may not be relevant.
Current live state is NONPERSISTENT: a normal reboot reloads old vendor fx3_mhi_net and no rmnet. Next task: persist `fx3_mhi_net.ko` replacement and `rmnet.ko` into vendor module layout, build vendor image. Do not flash casually because adb reboot fastboot triggers known LP1 blackscreen; likely needs user/manual fastbootd. Before persistence inspect `fx3_device_analysis/MODULE_LAYOUT.md` and vendor modules metadata.
Coordinator asked about lending device for s2idle capture. Answer: **do not allow yet**. This live nonpersistent modem/IMS state is exactly the proof payload and s2idle risks MHI/power state plus known blackscreen/USB deadlock. Say "等我完事" until at least report+vendor image are done and ideally until persistence/flashing is resolved.

## Vendor persistence prepared 14:32
Staged into `/home/bruce/vendor-build-20261208/vroot2/vendor/lib/modules/5.15/`:
- replaced `fx3_mhi_net.ko` with ioctl-capable build sha256 81dc25d60e382166160f362f923bb2df70791299db6aeb1d258cd4fa7ca21381
- added `rmnet.ko` sha256 c61a261bf81eda4baa7ed238f2a464605f25edff735fe4fe331cc27856752ca1
- appended `rmnet.ko:` to `modules.dep`
- changed `vendor/etc/init/hw/init.fx3-5.15.rc` fx3_modem_mhi line to load `... fx3_rmnet_ctl fx3_mhi_net rmnet`
Packed `/home/bruce/vendor-build-20261208/vroot2/vendor.img`, size 388218880, sha256 `e627c9377aad22ce74dc38f5d32d0f9e2bf855c72deebe8d1d2de5aac1ebac1a`; log `vendor-pack.log`. NOT flashed. Need validate image metadata/contexts per coloros rules, then flash carefully (fastbootd/manual due LP1 hazard). REPORT/PROGRESS/commit still pending. Device currently still live in successful nonpersistent state.

# Combined vendor pack (vroot2 + WiFi WLAN_CTRL_NAME + QMAP rmnet_ctl) — 2026-12-09

Offline pack only; no device touched during build/pack. Flash requires
separate user approval (see steps at bottom).

## Image

| | |
|---|---|
| merged image | `vendor-merged-wifi.img` (this directory, not in git) |
| size | 410,320,896 B (vroot2 baseline: 388,218,880 B; +22,102,016 B) |
| sha256 | `4a8170f0098ba148daa7a5f415af25aa88f45d1d38fd111bb9d29f983d62ff39` |
| EROFS UUID | `9e0dc425-e252-45b6-9c53-4738a2b439b0` (new; -T epoch 1648635685 preserved) |
| base | `/home/bruce/vendor-build-20261208/vroot2/vendor.img` sha256 `f5112a3bb5c5e017655032877d34e7c90596ac26f4d4909e78eeb7674101ef9d`, staged from its extracted tree `vroot2/vendor/` with `vroot2/config/{vendor_fs_config,vendor_file_contexts}` |

Pack command (options identical to vroot2's `config/vendor_fs_options` except UUID):

```
mkfs.erofs -zlz4hc,1 -T 1648635685 -U 9e0dc425-e252-45b6-9c53-4738a2b439b0 \
  --mount-point=/vendor \
  --fs-config-file=/home/bruce/vendor-build-20261208/vroot2/config/vendor_fs_config \
  --file-contexts=/home/bruce/vendor-build-20261208/vroot2/config/vendor_file_contexts \
  vendor-merged-wifi.img vendor-stage/
```

(staging via `cp -al` hardlink copy of vroot2/vendor, then rm+cp the two
replaced modules; second pack reproduced identical size/hash.)

## Replacements (only two files differ from vroot2)

| file | new sha256 | size | notes |
|---|---|---|---|
| `lib/modules/5.15/qca_cld3_wlan.ko` | `a9e57efc36a17f115fa1df85d1e24f6ab680a8cd6307823957099ecfdee11d72` | 19,488,880 | rebuilt with `WLAN_CTRL_NAME=wlan` (see BUILD_REPORT.md); vermagic identical; `qcwlanstate` present (0 in shipped) |
| `lib/modules/5.15/fx3_rmnet_ctl.ko` | `7f3b19231ec458afd36b13e279476b57452b64dd383cb80761bc2cbb99d2d5dc` | 386,984 | modem thread's QMAP ACK module; source `baseband-rmnetctl-ember-20261209/work/fx3_rmnet_ctl/fx3_rmnet_ctl.ko`; vermagic correct, depends mhi |

Deliberately unchanged (per modem thread spec): `init.fx3-5.15.rc`,
`fx3-modem-bringup.sh`, `init.class_main.sh`, `modules.dep/alias/softdep/options`,
all other modules. Note: new wlan module depends additionally on
`oplus_project` (`get_eng_version` import, see BUILD_REPORT.md attempt 2);
`modules.dep` left unchanged because vroot2 `modules.load` loads
`oplus_project.ko` at line 3 vs `qca_cld3_wlan.ko` at line 24, so the symbol
is already resident at wlan insmod time. Verify on device after flash
(`lsmod` order / no "Unknown symbol get_eng_version" in dmesg).

## Self-check (per modem thread checklist)

- Staged tree file hashes: qca `a9e57efc…` ✓, rmnet_ctl `7f3b1923…` ✓
  (old stub `b2c35591…` gone — staged file is the new source).
- `etc/init/hw/init.fx3-5.15.rc` sha256 `0d4e1096…` identical staged vs
  vroot2 ✓; line 76 = `on property:vendor.radio.fx3_modem_stage=waiting_amss` ✓.
- `bin/fx3-modem-bringup.sh` sha256 `e606c2cb…` identical ✓.
- `bin/init.class_main.sh` sha256 `a7a4f4ce…` identical ✓.
- rmnet/camera/MHI modules present in staged tree: `camera.ko`, `rmnet.ko`,
  `fx3_mhi_net.ko`, `mhi_pci_generic.ko`, `mhi_dev_uci.ko`, `qrtr_mhi.ko` ✓.
- Image entries via `extract.erofs -P`: both .ko files present
  `0644 u:object_r:vendor_file:s0`; rc `vendor_configs_file`; scripts with
  correct modes/labels ✓.
- Limitation: `extract.erofs` 1.7 cannot fetch lz4hc-compressed files from
  this image — **and equally cannot from the known-good vroot2 vendor.img**
  (same ENOENT fetch exception, verified). Tool limitation, not an image
  defect; post-flash on-device hash of the two .ko files is the final proof.

## Flash + rollback (requires explicit user approval first)

Flash (fastbootd resizes vendor in super; +22 MB):
```
adb -s 7f95dee9 reboot fastboot        # wait until `fastboot devices` shows 7f95dee9
fastboot -s 7f95dee9 flash vendor vendor-merged-wifi.img
fastboot -s 7f95dee9 reboot
```
Rollback:
```
adb -s 7f95dee9 reboot fastboot
fastboot -s 7f95dee9 flash vendor /home/bruce/vendor-build-20261208/vroot2/vendor.img   # f5112a3b…
fastboot -s 7f95dee9 reboot
```
Risks: normal reboot/shutdown paths intermittently black-hang on this port
(UI poweroff also hangs) — if stuck, bootloader force-restart as before; do
not retry flash in a loop. If modem still fails after merged flash: roll
back to vroot2 first, then test QMAP increment alone (isolation per modem
thread). If WiFi still has no wlan0 after flash: the remaining suspect is
CNSS2 FW powerup never completing (registration succeeded but no
FW_READY/QMI); capture early-boot dmesg within ~30 s of next boot.
Post-flash verify (read-only): `/dev/wlan` is a real chrdev (not the
`/dev/null` symlink), `wlan0` present, HAL logs no driver-param ENOENT,
`fx3_rmnet_ctl.ko` hash `7f3b1923…`, MHI1_RMNET_CTL bound, default route.

## Flash result (2026-12-09 11:11–11:14 CST, user-approved)

- `adb reboot fastboot` → fastbootd at +20 s; `flash vendor` OK
  (Resizing + sparse 1/2, 2/2 OKAY); `fastboot reboot` → boot_completed
  at +65 s, no hang on this cycle.
- On-device hashes verified: qca_cld3_wlan.ko `a9e57efc…`,
  fx3_rmnet_ctl.ko `7f3b1923…` ✓. Both modules loaded; oplus_project
  resident (new dep satisfied).
- `/dev/wlan` is a real chrdev `crw-rw---- wifi wifi 491,0` — the
  WLAN_CTRL_NAME fix works at device-node level. ✓
- BUT at uptime 2 min: still no `wlan0`, `vendor.wlan.firmware.version`
  empty, Wi-Fi DisabledState, CNSS debugfs state
  `0x6d06010` (DRIVER_LOADING|COEX|IMS|DMS|PCI_PROBE_DONE|
  DRIVER_REGISTER|FS_READY|DRIVER_REGISTERED) — QMI_WLFW_CONNECTED /
  FW_MEM_READY / FW_READY bits still clear, Host/Dev SOL -22.
  Driver registration completes and powerup returns 0, yet FW never
  becomes ready (same pattern as boot2205, pre-fix). The remaining
  suspect is the CNSS2 FW download/MHI-start/QMI handshake failing
  silently (early-boot dmesg rolled out of the ring by ~90 s; capture
  within ~20–30 s of next coordinated boot).
- Device handed to modem thread for post-flash read-only verification
  (ESOC/MHI/route) at 11:14 CST.

## wifi2 logo-hang analysis + restored-shipped flash (2026-12-09 11:46-12:18 CST)

wifi2 (solidified patched ini, rebuilt qca a9e57efc) was flashed via
fastbootd at 11:46 and deterministically wedged at the boot logo on two
attempts. All 8 opporeserve5 slots were captured from recovery
(bootcount 2219). Slot1/slot2 newest segments are the two wifi2 boots:
qca insmod completes (8.6s), WLFW connects, MHI powers on, FW target
ready, service_ready (FW build 101604f8, slot2 @8.993s) — then logging
stops entirely at 9.01-9.06s (no bootanim/surfaceflinger; last
heartbeat D1=kworker qdf_wait_for_event_completion [qca_cld3_wlan]).
Slot5 (wifi1 rollback, stock ini 202fbf62 + same rebuilt module) wedged
identically (FW build @8.807s, stop @8.942s): ini keys
(gEnableLpassSupport=0, gSuspendMode=1) are EXONERATED — the only
material delta vs working boots is the rebuilt module.

Contrast (PROGRESS.md Dec 6 (13th-17th) + Dec 7 (2nd)): WiFi was
natively verified working (wlan0 UP, AP join, DHCP, WiFi adb) with
shipped module b6adc329 in all eras (wifi-4/wifi-8/vendor-5 readbacks
hash-identical), stock ini (already carrying gInterfaceChangeWait=0,
gRuntimePM=0), DT qcom,same-dt-multi-dev, fs_ready gating, and
/dev/wlan -> /dev/null shim + wlan.driver.status=ok. The 09:08 boot
(pre-KSU-bind, ini readable) likewise reached FW-ready @9.299s with
b6adc329. The real /dev/wlan chrdev is not required; the rebuilt
a9e57efc (OnePlus 11 / PHB110 2026-10 tree, scm g0c49c4c vs shipped
gf9ca90b) was unnecessary and is deferred. A Find X3 Pro tree
candidate was only copied host-side for offline evaluation (build
hits 5.15 API mismatches); nothing from it was flashed.

Restored image: vendor-restored-shipped.img, 408813568 B,
sha256 52dca9f87a1a70b3244ecfd46cde8cc5e83c98d30d0993cf9fc777d2b13e69e6
= vroot2 stage + shipped qca b6adc329 + rmnet 7f3b1923 + stock ini
202fbf62 (vendor_firmware_file). User-approved flash from recovery via
fastbootd at 12:17 CST; boot_completed at +65s. On-device verified:
hashes b6adc329/7f3b1923/202fbf62, CNSS state includes
QMI_WLFW_CONNECTED|FW_MEM_READY|FW_READY|DRIVER_PROBED, wlan0
UP/LOWER_UP, /dev/wlan -> /dev/null, wlan.driver.status=ok,
cmd wifi: enabled, connected "NewMedia", DHCP 192.168.2.169,
648 Mbps, COMPLETED. Device handed to modem thread for read-only
ESOC/MHI/route/QMAP acceptance. Rollback: vroot2 f5112a3b (ultimate)
or this restored image once modem-accepted.

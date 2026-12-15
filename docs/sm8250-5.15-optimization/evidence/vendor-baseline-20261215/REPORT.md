# SM8250 5.15 Vendor Baseline (Stage 1–6 + native `fx3_mhi_pci`) — Pack & Flash Report

- **Date**: 2026-12-15 (CST)
- **Status**: **PACKED + FLASHED; post-flash live verification PENDING**
  (devices were physically taken offline/home immediately after reboot at ~18:05 CST;
  full readback / native-vendor / cpuidle-gate gate run must be completed when they return)
- **Packer**: `sm8250_515_opt/stage6_pack_baseline.py`
- **Merged rc files**: `sm8250_515_opt/stage6_vendor_baseline/init.{sm8250,fx3}-5.15.rc`

## 1. Deliverable Images (host, flash-complete)

| Device | Image | Size (B) | SHA-256 (full) | Base (Stage 1–4 cumulative) |
|---|---|---:|---|---|
| OnePlus 8T (`kebab`) | `out/sm8250-515opt-baseline-20261215/vendor-kebab-5.15-noksu-opt-baseline-20261215.img` | 904,585,216 | `fbeb323734f276b0dd055e9b9bb391a42782fc2abd6bf3038cfb7c55cfd6e935` | `0cb9dd32ce34b1a805db03415d1c26b7de9ca22b844f88148d32dde3dcfa5dac` |
| OPPO Find X3 (`fx3`) | `out/sm8250-515opt-baseline-20261215/vendor-fx3-5.15-noksu-opt-baseline-20261215.img` | 408,342,528 | `a557580a6ff5b58203886dd582c49310fb42f0241da4c94207583c46bdc6dbc2` | `5a35d1d98d3055f7ad275beca5a9f905d7340999ee22743f1cfcd2b5438c5cf9` |

- Pack/gate JSON: `out/sm8250-515opt-baseline-20261215/pack-vendor-baseline.json`
- Pack log: `sm8250_515_opt/stage6_vendor_baseline/pack_baseline.log`

### Offline gates PASS (`VERIFIED`)

- Full boot+vendor ABI gate (`boot` = stage4 no-blacklist candidate ramdisk):
  - kebab: `boot_modules=138`, `vendor_modules=51`, `missing=0`, `crc_mismatch=0`
  - fx3: `boot_modules=137`, `vendor_modules=47`, `missing=0`, `crc_mismatch=0`
- `fsck.erofs` PASS both images.
- Extract-verify Gate G0 PASS: 0 SELinux `file_contexts` regressions, 0 `fs_config` regressions
  except the two intentional bringup-script mode updates (`0644 -> 0755`, owner `0:2000`);
  all stage 1–4 required hashes re-verified (netmgr `7cfe301c`, `mhi_pci_generic.ko` r7 `231ea316`,
  `fx3_mhi_net.ko` `ed0fd46a`, `rq_stats.ko` `0a3c9d48`, `mhi_dev_satellite.ko` `91ba9fcf`,
  stage3 post_boot/performance, stage1 rc files).
- Context counts:
  - kebab: `same_process_hal_file=302`, `vendor_qti_init_shell_exec=15`, `vendor_firmware_file=61`,
    `vendor_modinstall-sh_exec=1`, `vendor_file=1992` (+1 from new `fx3_mhi_pci.ko`)
  - fx3: `same_process_hal_file=147`, `vendor_qti_init_shell_exec=15`, `vendor_firmware_file=61`,
    `vendor_file=1958` (+1)

## 2. What Is Baked In

1. **Stage 1–4 cumulative content retained** from `out/sm8250-515opt-stage1234-20261215/`:
   stage1 `init.qcom.rc` / `feature_enabler_client.rc`, stage2 `rq_stats.ko` + input loader,
   stage3 `init.kernel.post_boot-kona.sh` + `init.sm8250-performance.rc`,
   stage4 r7 `mhi_pci_generic.ko` + cleaned `fx3_mhi_net.ko` + `mhi_dev_satellite.ko` + netmgr gate.
2. **Stage 5A unified modem bring-up** (from `sm8250_515_opt/stage5_modem_bringup/`):
   - `bin/init.class_main.sh` = `ce7fa5ae...` (label `vendor_qti_init_shell_exec`, `0:2000`, `0755`)
   - `bin/sm8250-modem-bringup.sh` / `bin/fx3-modem-bringup.sh` = `19a2b008...`
     (label `vendor_file`, `0:2000`, `0755`; fs_config updated `0644 -> 0755`)
   - rc unified state triggers (`waiting_boot_completed` / `qcril_starting` / `radio_ready`)
   - fx3 `boot_completed` adds `start vendor.fx3_modem_bringup`.
3. **Stage 6 shutdown-time cpuidle gate** in both rc files:
   - `on property:sys.shutdown.requested=*` and `on shutdown`
   - `exec u:r:vendor_qti_init_shell:s0 -- /vendor/bin/sh -c "... cpu0..cpu7 state1/disable ..."`
   - only `state1` (`silver-c4`/`gold-c4`) disabled at shutdown; no plain `write`.
   - final rc SHA-256:
     - kebab `init.sm8250-5.15.rc` = `5aeae30ed77abbd9b4f05211168aa462af7c8141dcbfb397611a1dc18277b15d`
     - fx3 `init.fx3-5.15.rc` = `c8e35a274e1a9cdebfe4fc75aec6601813a41afea9e6a906bb86a9086dc74cf0`
4. **Native vendor `fx3_mhi_pci.ko` r7** (`4dc37423...`, label `vendor_file`, `0:0 0644`):
   - current boot cmdline still carries `module_blacklist=mhi_pci_generic` (boot image unchanged);
     the previous KSU module `fx3_mhi_pci_r7` loaded the renamed r7 module `fx3_mhi_pci`.
   - vendor now bakes the same r7 binary as `/vendor/lib/modules/5.15/fx3_mhi_pci.ko`,
     appends `modules.dep` + `modules.options`, and both rc modem-MHI services load
     `fx3_mhi_pci` instead of the blacklisted `mhi_pci_generic`.
   - **Boot partition was NOT flashed** (`out/sm8250-boot-unified-20261214/...mhir7` unchanged).

## 3. Device Actions Performed (`VERIFIED` from host/ADB/fastboot logs)

- Pre-flash state captured on both devices (`kebab_preflash.txt`, `fx3_preflash.txt`):
  old vendor = `vendor-*-noksu-20261214` + KSU overlays `sm8250_515_stage1`, `sm8250_515_stage5a`,
  `fx3_mhi_pci_r7` (+ 8T `sm8250_515_stage6_shutdown_cpuidle`).
- Removed KSU overlays on both devices (`remove_ksu_overlays.txt`):
  module dirs + preinit dirs deleted, `ksud initrc refresh` run, `ksud module preinit status`
  reports no stage modules. (On 8T, three stale empty-config preinit dirs remain on `/metadata`
  because their files are currently bind-mounted; they contain no `preinit.conf`, so the runner
  skips them, and KSU post-boot cleanup should remove them after reboot. Verify on return.)
- Pre-shutdown cpuidle runtime disable used as one-shot safety for `reboot fastboot`
  (`preflash_state1_disable.txt`): `runcon u:r:vendor_qti_init_shell:s0` wrote `state1/disable=1`
  on all 8 CPUs on both devices, `write_rc=0`, 8/8 readback `1`, `avc_delta=0`.
- Entered fastbootd via `adb reboot fastboot` (`enter_fastbootd_8t.txt`, `enter_fastbootd_fx3.txt`):
  `is-userspace: yes`; 8T `current-slot: a`.
- Flashed vendor:
  - 8T: `fastboot -s 50a390b0 flash vendor_a <kebab img>` -> `OKAY`, `flash_rc=0`, sparse 4/4,
    partition resized to `0x35EAE000` (`904,585,216` B) (`flash_8t_vendor.txt`).
  - FX3: `fastboot -s 7f95dee9 flash vendor <fx3 img>` -> `OKAY`, `flash_rc=0`, sparse 2/2,
    partition resized to `0x1856D000` (`408,342,528` B) (`flash_fx3_vendor.txt`).
- Rebooted from fastbootd (`reboot_after_flash_8t.txt`, `reboot_after_flash_fx3.txt`):
  - 8T reached ADB `sys.boot_completed=1` at `18:04:58` (`8t_boot_wait.txt`).
  - FX3 rebooted OKAY; host did not observe ADB before devices were taken offline; user confirmed
    visually that both phones rebooted successfully.
- **Limit**: the phones were taken home at ~18:05 CST, so no post-flash `/vendor` readback,
  native module/state-machine props, or native cpuidle-gate reboot tests were captured in this
  session. These remain **PENDING**, not PASS.

### 3.1 Partial Post-Flash Live Check (FX3, 2026-12-15 19:20 CST, `VERIFIED`)

FX3 (`192.168.144.247:5555`, after the user's forced reboot following the baseband stall):
`getenforce=Enforcing`, no `/metadata/vold/ksu` or `/adb/modules` mounts, `/proc/modules` shows native
`fx3_mhi_pci`, `fx3_mhi_net`, `fx3_rmnet_ctl`, `rmnet`, `mhi_dev_satellite`, `mhi_dev_uci`, `qcom_esoc`,
`rq_stats`; `remoteproc3=esoc0:running`; `MHI=32`; `wlan0` and `rmnet_mhi0`/`rmnet_data2` present;
`ping 223.5.5.5` 2/2 replies; `uptime 58 min`; runtime `cpuidle_disabled=0/16` and
`silver-c4` `state1/disable=0`.

Device SHA-256 readback matches the packed image expectations:

- `init.fx3-5.15.rc` `c8e35a274e1a9cdebfe4fc75aec6601813a41afea9e6a906bb86a9086dc74cf0`
- `init.class_main.sh` `ce7fa5aeddd2b680cfc495c02314ccb044bddb04f924935afd05b80446323cfb`
- `fx3-modem-bringup.sh` `19a2b0087350288af6c495f7f3d01d64c8d067edee4e70e1cf08c93d20791605`
- `fx3_mhi_pci.ko` `4dc37423f94077755bdee2a704aeaeca140b063ccdba5d3dd29cf5c7f09bd272`
- `mhi_pci_generic.ko` `231ea3161a2d9b5ccb502dcdec75a4f354e14747c36ee357cb27ab6947d86de4`
- `fx3_mhi_net.ko` `ed0fd46a145065289e8ed74f29529387e2b51d7c22da3e899881db53c463f54d`
- `rq_stats.ko` `0a3c9d483ad819e12b149397273fb08bfbf370c8d9fc6c5755a57f9c06a3f3cd`
- `mhi_dev_satellite.ko` `91ba9fcfe185f1b4baed6390e9ac19d9fc0e9ecdeae711f5ad67a6a8919fa062`

State props: `vendor.radio.sm8250_modem_state=radio_ready`,
`vendor.radio.sm8250_modem_stage=amss_ready`, `vendor.radio.sm8250_modem_ready=1`,
`vendor.radio.sm8250_modem_summary=ok mhi=27 net=1 lock=0 t=0/0/17/27/29`,
`vendor.radio.qcril_pre_init_lock_held=0`, `gsm.version.baseband=Q_V1_P14,Q_V1_P14`,
`gsm.sim.state=LOADED,ABSENT`, `gsm.network.type=NR_SA,Unknown`.

During the failed boot before this forced reboot, the user reported a mobile-data/call regression;
the saved KSU bugreport was analyzed and shows a pre-existing SDX55M/QMI silent stall
(`qmi_client_send_msg_sync -3`, `DisconnectingState`, blocked `RIL_REQUEST_RADIO_POWER`), not a
Stage 1–6 binary hash mismatch or AVC regression. See
[baseband-regression-20261215/REPORT.md](../baseband-regression-20261215/REPORT.md).
The shutdown gate itself executed on that failed boot's shutdown (`init.fx3-5.15.rc:112`,
`SVC_EXEC ... vendor_qti_init_shell:s0`, `exited with status 0`), confirmed from
`slots/20261215-182208.slot.bin`.

**Still pending**: full post-flash gate protocol (3x `adb reboot` + 1x framework reboot on native
vendor), `fx3-health-check.sh`, and all 8T live checks (8T went offline before logs could be pulled;
earlier 8T state was `qcril_lock_timeout`/`qcril_pre_init_lock_held=1`, matching the Stage 5A
30s lock timeout path).

## 4. Pending On-Return Verification (must run before final sign-off)

1. Confirm native `/vendor` mount (no `/metadata/vold/ksu/preinit` or `/adb/modules` mounts) and
   clean stale `/metadata/vold/ksu/preinit/sm8250_515_stage*` dirs on 8T if still present.
2. Read back device SHA-256 of:
   - rc (`5aeae30e...` / `c8e35a27...`), `init.class_main.sh` (`ce7fa5ae...`),
     `sm8250-/fx3-modem-bringup.sh` (`19a2b008...`), `fx3_mhi_pci.ko` (`4dc37423...`),
     `mhi_pci_generic.ko` (`231ea316...`), `fx3_mhi_net.ko` (`ed0fd46a...`),
     `rq_stats.ko` (`0a3c9d48...`), `mhi_dev_satellite.ko` (`91ba9fcf...`),
     `netmgr_config.xml` (`7cfe301c...`), stage1/3 files.
3. Verify `/proc/modules` shows native `fx3_mhi_pci`, `rq_stats`, `mhi_dev_satellite`,
   `fx3_mhi_net`; `remoteproc3=running`/`esoc0=running`, `MHI=32`, baseband `Q_V1_P14`,
   state-machine props `radio_ready/amss_ready/ready=1`, `rmnet_mhi0` UP, `wlan0` UP,
   `Enforcing`, camera/sensors/display smoke check; run `fx3-health-check.sh` on FX3.
4. Native shutdown gate gate on both devices with cpuidle enabled (`cpuidle_disabled=0/16`,
   `psci_idle`, state1 name/disable=0): 3x `adb reboot` + 1x `svc power reboot userrequested`,
   confirm new boot_id/`boot_completed=1`, `processing action (shutdown)` /
   `processing action (sys.shutdown.requested=*)`, `SVC_EXEC ... vendor_qti_init_shell:s0` /
   `exited with status 0`, no AVC/panic/hung.
5. Then update this report/IMAGE_MANIFEST/PROJECT_STATE to final live-verified PASS.

## 5. Rollback

- Previous on-device vendor images remain available on host:
  - 8T: `out/sm8250-s2idle-baseline-20261213/vendor-kebab-5.15-noksu-20261214.img`
    (`8e8c49bee980fba1...`)
  - FX3: `out/sm8250-s2idle-baseline-20261213/vendor-fx3-5.15-noksu-20261214.img`
    (`89cfc34dfa4ee3b40f7528a98ef1d58a4f94b5034486c2679119cbba0c490296`)
- Flash back via fastbootd (`vendor_a` / `vendor`). Boot partition untouched.
- KSU overlay source trees still exist in `sm8250_515_opt/` if temporary re-deploy is needed;
  the previous stage1/5a/6 modules were removed from both phones.

## 6. Evidence Files

- `docs/sm8250-5.15-optimization/evidence/vendor-baseline-20261215/`:
  `kebab_preflash.txt`, `fx3_preflash.txt`, `host_artifacts.sha256`,
  `remove_ksu_overlays.txt`, `preflash_state1_disable.txt`,
  `enter_fastbootd_8t.txt`, `enter_fastbootd_fx3.txt`,
  `flash_8t_vendor.txt`, `flash_fx3_vendor.txt`,
  `reboot_after_flash_8t.txt`, `reboot_after_flash_fx3.txt`,
  `8t_boot_wait.txt`, `fx3_boot_wait.txt`, `fx3_prefastboot_check.txt`.
- `out/sm8250-515opt-baseline-20261215/pack-vendor-baseline.json`
- `out/sm8250-515opt-baseline-20261215/SHA256SUMS`

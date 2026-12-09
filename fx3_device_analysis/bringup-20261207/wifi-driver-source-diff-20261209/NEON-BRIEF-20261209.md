# Brief: Find X3 (PEDM00) modem errfatal after WiFi-off / stage1 rmnet_ctl — thorough fix + regression prevention

## 0. Role
You are a senior Linux kernel / Qualcomm modem (SDX55M MHI/QMAP/rmnet) bring-up engineer
responsible for root-causing boot/runtime wedges on this 5.15.197 port and designing
fixes that do not regress previously verified functionality. You own the analysis; the
coordinator owns commits and any flashing decision.

## 1. Target
- Repo: /home/bruce/kernel_build (branch master). Device: OPPO Find X3 PEDM00, serial
  7f95dee9, SM8250 + SDX55M modem, QCA6390 WiFi. Only this one device exists.
- Key history file: fx3_device_analysis/PROGRESS.md — read the WiFi sections
  (2026-12-06 entries 13th-17th, ~line 14157+, WiFi native verified; 2026-12-07 (2nd)
  Enforcing vendor-5.15 cold-boot verified wlan0 UP; modem good-config refs ~14975/15106).
- Evidence already captured (read these first):
  - fx3_device_analysis/bringup-20261207/wifi-driver-source-diff-20261209/MODEM-ERRFATAL-1220-1234.txt
  - .../FREEZE-1220-WIFI-OFF.txt, .../RESTORED-VERIFY-1218.txt, .../READY-PATH-DIFF.md
  - fx3_device_analysis/bringup-20261207/wifi-rootfix-build-20261209/PACK_REPORT.md (wifi2 logo-hang + restored-shipped sections)
  - fx3_device_analysis/bringup-20261207/live-audit-20261209/WIFI_INCIDENT_20261209.md
  - Slot dumps: /tmp/opencode/wifi-earlycap2/slot-*.bin, rec2/slot-*.bin (opporeserve5 PHOENIX2.0 slots)
  - Modem thread commits: c121406e2, 831e959ea, e170fd9cc, eaa5a6dbe (git log/show)
- Current device state at briefing time (~12:40 CST 2026-12-09): Android booted (uptime
  >9 min, boot_completed=1) on vendor-restored-shipped image 52dca9f8 (factory qca
  b6adc329 + fx3_rmnet_ctl stage1 7f3b1923 + stock ini), WiFi ON and connected. BUT modem
  is DEAD in this boot (errfatal at uptime ~450s of previous boot; SIM UNKNOWN, MHI devices
  dropped 28->5, no rmnet interfaces, no self-recovery after 3+ min). Cold boot is required
  to recover modem. A stub-rmnet single-variable test image is already packed offline:
  vendor-stub-test.img sha256 6cf8044f504b14d18677c4f494f393fdf1b22e18cd53a7235cf5eb82cff58d51
  (vroot2 + factory qca b6adc329 + STUB fx3_rmnet_ctl b2c35591 + stock ini 202fbf62).

## 2. Phenomenon to root-cause and fix thoroughly
Timeline (CST 2026-12-09):
- 11:33 boot (merged wifi1, stage1 rmnet_ctl 7f3b1923): ESOC OK, QMAP ACK 74/74,
  default route via rmnet_data2, ping OK. One earlier ctnet teardown took ~128s
  (deactivateDataCall -> response), residual CONNECTING seen in some boots.
- 12:17 boot (restored-shipped vendor: factory qca + stage1 rmnet_ctl): WiFi connected
  (NewMedia, DHCP), modem ESOC/QMAP healthy at 12:18-12:19 (IMS PDN on rmnet_data1,
  QMAP rx_dfc_ind=10/tx_ack=10). ~12:20 user turned WiFi OFF in UI; adb died ~12:20:35,
  USB gone by 12:26. Slot analysis: mdm_errfatal interrupt at uptime 297.29s (12:22:08),
  logging stops after — modem errfatal is primary, WiFi-off was likely just the trigger
  that promoted cellular data (ctnet) to default.
- Next boot (~12:22): 12:32 ctnet setupDataCall cause=ERROR_UNSPECIFIED(0xffff) cid=-1;
  12:34 PENDING_TEAR_DOWN_ALL; ss_ramdump SSR loops; esoc0 power-up vote dropped by
  pm-service at 449.9s; mhi-pci-generic reset failed -25; MHI channels 28->5; rmnet gone;
  SIM UNKNOWN. No self-recovery.
- Module delta vs Dec-8 known-good vroot2 (PROGRESS:14975/15106): rmnet.ko c61a261b and
  fx3_mhi_net 81dc25d6 identical; ONLY fx3_rmnet_ctl changed: discard stub b2c35591
  (288712 B) -> stage1 ACK 7f3b1923 (386984 B). Stage1 ACKs DFC_IND (in-band IND /
  END_MARKER ACK + ctl fallback + counters tx_inband_ack/tx_ctl_fallback/rx_ind_tx_down,
  built offline .ko 90dba3df... = "stage1b", NOT yet deployed). Hypothesis to test:
  incomplete ACK/flow-control (no END_MARKER grant handling) -> FW watchdog -> errfatal
  under ctnet setup/teardown traffic. Alternative hypotheses (FW/modem-side flakiness,
  ESOC/pm-service power voting, MHI reset path) must be ranked with falsification tests.

## 3. Questions you must answer
1. Is stage1 rmnet_ctl ACK behaviour the errfatal trigger? Mechanism-level: what exactly
   does the modem/FW expect for DFC_IND, END_MARKER, grant/flow-control, and teardown
   (deactivateDataCall response path, ~128s stall)? Read fx3_rmnet_ctl source
   (fx3_device_analysis/bringup-20261207/baseband-rmnetctl-ember-20261209/work/fx3_rmnet_ctl/fx3_rmnet_ctl.c)
   and compare stub vs stage1 vs stage1b (90dba3df, offline-built, ABI-verified by modem
   thread — find its source/evidence in repo).
2. Thorough fix options ranked: (a) stay on stub (accept slow ~128s teardown? risks?);
   (b) deploy stage1b (what remains unimplemented?); (c) implement proper END_MARKER /
   grant flow control in fx3_rmnet_ctl (scope the code change); (d) userspace-side
   (qcrild/per_mgr) workaround. Include what could still regress with each.
3. Regression-prevention plan: exact validation matrix (cold-boot cycles, WiFi on/off
   cycles, ctnet setup/teardown timing bounds, errfatal absence window, MHI channel
   count, SIM state, QMAP counters) with pass/fail criteria and evidence commands.
   Include the stub single-variable test already packed (6cf8044f) in the sequence.
4. Assess (secondary): HDD WiFi stop path robustness (Dec-6 history: idle-PSOC shutdown
   via gInterfaceChangeWait, runtime-PM suspend) — could a future WiFi-off wedge via
   qdf_wait_for_event_completion still occur on factory module after modem fix?

## 4. Device operation (authorized by user for THIS task)
- The user explicitly authorizes you to operate the device to capture logs. You MAY run:
  adb shell read-only diagnostics, dmesg/logcat pulls, opporeserve5 slot grabs
  (in Android: /dev/block/by-name/oplusreserve5 — note spelling; header at bs=4096
  skip=1024 bootcount, slots at skip=1025+slot*512, 512 blocks each; slot=bootcount%8;
  in TWRP recovery the same partition is /dev/block/by-name/oplusreserve5 -> sdf17),
  /sys/kernel/debug/cnss/stats, fx3 crash snapshots in /data/local/tmp/fx3_crash/,
  ip/getprop/service state reads.
- You MUST grab/preserve slot evidence BEFORE any reboot (first-run evidence; never
  overwrite an existing capture — use fresh filenames with timestamps).
- Reboots: normal adb reboot paths intermittently hang on this port; if a reboot you
  initiate wedges the device, stop and report — do not loop retries. The user can
  force-restart via bootloader; a coordinator/user may need to do the physical step.
- FORBIDDEN without coordinator+user approval presented with hash/rollback: flashing
  any partition (vendor/boot), bootloader unlock/relock, vbmeta/verity/slot changes,
  userdata wipe, stopping qcrild/per_mgr while modem is running, `svc data` toggles
  (the WiFi-off cellular promotion is a known trigger — do not reproduce errfatal on
  purpose without a capture plan in place first), CNSS debugfs dev_boot powerup/download
  (wedged device once), rmmod/insmod of qca_cld3_wlan or fx3_rmnet_ctl live (previously
  wedged / proven ineffective — module changes go through vendor repack only).
- One device only (7f95dee9). No unbounded retries (max 2 attempts per device action,
  then report).

## 5. Evidence standard
Every claim needs a command + output snippet or a file:line reference. Distinguish
proven facts from hypotheses. If you run device commands, record exact commands and
timestamps (CST) in your report appendix.

## 6. Deliverable
Write fx3_device_analysis/bringup-20261207/wifi-driver-source-diff-20261209/NEON-ERRFATAL-ANALYSIS-20261209.md containing:
problem restatement, evidence timeline, hypothesis ranking with falsification tests,
fix options with code-level scope, recommended sequence (including where the already
packed stub image 6cf8044f fits), regression test matrix with pass/fail criteria,
risks/blockers, and exact next device steps for the coordinator. Do NOT commit, push,
or flash. Text evidence only in your report (no binaries).

## 7. Forbidden (standing)
No push/merge/flash/bootloader changes, no secrets in report, no editing unrelated
files, no touching other threads' evidence files (read-only for MODEM-ERRFATAL-* etc.).

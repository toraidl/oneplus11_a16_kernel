# Single integrated-image runtime gate

This checklist is for the coordinator’s one reviewed temporary boot of
`boot-integrated-pedm00-5.15.img`. It is not permission to flash, write a
partition, reboot automatically, change a slot/vbmeta state, start/stop a
service, or replace a module. Capture exact device serial, model/SoC, slot,
build, boot ID, uptime and image SHA in every evidence set. Keep the first
capture and STOP marker; do not clear STOP before root-cause review.

## Before the single boot

- Recheck current authorization and STOP state. Confirm this exact image SHA
  from `SHA256SUMS` and confirm the measured size remains below 100,663,296 B.
- Confirm a tested route back to stock #155. Audit the inherited reserve5 raw
  writer and verify the stage-4 replacement disables it; retain host/tmpfs
  boot capture.
- Read-only access reached the target directly at `192.168.144.247:5555`:
  PEDM00/OP4E5D, board kona, build `C.3601857-f47121-f4775e`, boot ID
  `c294170a-53d0-404d-98ca-8e9d06e50799`. Reconfirm this identity and boot ID
  before the coordinator’s reviewed boot.
- Preserve the data-side `/data/local/tmp/fx3log/capture.sh` heartbeat launch
  line `( sh /data/local/tmp/fx3mon/fx3-heartbeat.sh >/dev/null 2>&1 & ) &`.
  The integrated image does not replace `capture.sh`, remove `fx3mon`, or
  truncate `heartbeat.log`. Read-only inspection confirmed the three files and
  the launch line at `capture.sh:134`. The heartbeat script is not embedded to
  avoid a duplicate launcher. Confirm `heartbeat.log` continues at its 10 s
  cadence. Do not overwrite or
  remove the script, directory, or log. Stop long sleep testing if heartbeat
  evidence is absent.

## Per-feature PASS gates

### Charging and battery telemetry — first priority

Capture early kmsg from before first-stage module loading through at least
150 s. Resolve the `*-0055` client by its OF path, never by bus number.

- PASS evidence: `registering i2c driver`, `i2c_add_driver rc=0`, a
  `scan dev=*-0055 name=bq27541-battery` line with OF and I2C matches, probe
  start, `gcc qup2 se2` running, and `device_attach rc=1` or a later scan
  showing `driver=fx3-bq28z610-bms`.
- Require the gauge identity and BMS registration, real IIO/BMS/SMB5
  capacity, voltage, current and temperature, and Android SOC. Values must
  not be synthetic 80. Confirm ordinary USB charging state and current
  direction under the same approved conditions as stock.
- Require no recurring SMB5 capacity/current `-517`, no ~122 s battery
  protection shutdown, and KSU `su` still working.
- If the gauge is registered but remains unbound after the module’s bounded
  scan/attach passes, preserve pre-trigger state and follow the exact
  conditional bind gate in
  `/home/bruce/kernel_build/fx3_device_analysis/review-blockers-20261206/SOL-PLAN/REPORT.md`
  only if its preconditions
  hold. No unbind, forced module reload, fake SOC, gauge programming, or
  charging-policy change.

### Speaker audio

- Require both amp driver links, expected firmware path/name, TERT RX with
  both codec DAIs, and request/callback/init evidence for both amp instances
  plus master controls.
- Capture baseline and playback mixer/DAPM state. Run the reviewed 1 kHz
  playback and speaker-routed ringtone preview. PASS requires an observer to
  confirm audible output; command rc 0 alone fails.
- Stop at the earliest missing stage and use the plan’s matching diagnostic
  branch. Do not add an unreviewed Q6 or machine-module change during this run.

### Vibration

- Confirm the `a8c000` deferral is gone; resolve the 0x5a client by OF path;
  confirm its driver, both userspace endpoints and `device_id=833`.
- Run the reviewed 250 ms vibrator action once. PASS requires a felt
  ~200–300 ms vibration and the expected HAL route; logs alone do not pass.

### Physical power and volume keys; screen wake

- Start one read-only `getevent -lt` capture covering both gpio-keys and
  qpnp_pon event nodes while the screen is awake. Keep active audio stream and
  display/policy state recorded. Physically press and release power, volume
  up and volume down once each; do not inject key events.
- PASS requires a valid down/up pair for each physical press. For volume,
  also require the expected UI or stream-index change. For power, require the
  physical key to cause the expected sleep/wake transition.
- The archived heartbeat for boot `06568873-cab4-4a2f-bbb9-2c9637c8505a`
  records screen sleep at uptime 716.70 s, no later WAKE transition, no uptime
  gap and `susp_ok=0 susp_fail=0`. This classifies that incident as a screen
  sleep without a framework wake transition; it does **not** prove a physical
  key event was absent. Capture the physical event before assigning cause.
  Do not call it a kernel suspend hang.
- If any key has no event edge, preserve the same-boot capture and inspect
  that key’s exact GPIO/PMIC node, pinctrl, polarity and IRQ counter. If
  correct events reach evdev, inspect selected keylayout, InputReader,
  display focus and audio policy. Do not change key DT/ramdisk without this
  localization. The image carries zero key-specific source/DT/ramdisk changes.

### HANS, heartbeat and sleep classification

- Require loaded `oplus_hans`, successful `hans_core_init`, the
  `hans_handler: --> LOOP_BACK` handshake and a running daemon.
- Keep the heartbeat running from first stage through at least 10 minutes.
  Require continuous boot ID/uptime and stable daemon, system_server and
  zygote PIDs; compare abnormalboot state before and after. A stale old value
  is not a new fault.
- Exercise screen sleep and physical wake only after baseline key captures.
  Record suspend-entry/exit counters separately. Awake recovery can pass the
  screen-wake check while kernel suspend/resume remains untested.
- The previous heartbeat reported `hans=restarting`; this image’s HANS change
  is offline validated only. Do not claim HANS runtime success from this
  build.

### KSU, touch, display, camera and GPU regression checks

- Confirm root access, touch, display/UI, KGSL and camera service remain
  available. The camera feature is omitted; the image deliberately leaves
  the camera provider running.
- Confirm ordinary UI/playback and input checks do not add a watchdog reboot,
  framework restart loop or loss of observability.

### WiFi

- WiFi is explicitly omitted from this image, so there is no WiFi host probe
  expected in this run. Do not load the ten WiFi module names from
  `/data/local/tmp/fx3mods`; the integrated persistent loader skips them.
  WiFi provider modules, embedded WiFi objects and WiFi DT properties were
  all excluded because no compatible provider manifest passed overlap,
  ABI and size gates. The reviewed WiFi-8 candidate itself has an ABI-passing
  host/module set and a DT delta, but its provider set conflicts with the
  retained audio and its retained-audio size projection exceeds the cap. If a
  later reviewed image reintroduces that candidate, expect the host probe
  check only; keep PCI enumeration explicitly OPEN because unchanged CNSS2
  does not call `msm_pcie_enumerate`. Do not call full WiFi functional PASS.

## Stop and recovery rules

- Stop further stimulus on boot failure, unsafe battery readings, unexpected
  reboot, runaway loop, missing heartbeat, or loss of observability. Preserve
  complete early logs and the last-good/first-bad timestamp.
- A feature-specific failure with a stable phone may allow only the other
  bounded checks already listed. Do not retry the image or boot it again
  automatically.
- Coordinator controls recovery to the reviewed stock #155 path. No
  partition/slot/vbmeta changes. Keep the STOP marker until the cause and
  exact next action are reviewed.

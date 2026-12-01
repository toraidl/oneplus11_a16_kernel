# Find X3 5.15 display bring-up after E5l

**Planning only · 2026-12-02 · Asia/Shanghai (UTC+08:00).** The commands below are for the future run owner. Start after the physical power-cycle and reconnection. E5m is built and untested. E5e remains on hold. The active 8T gate is `STOP_ALL_TESTS` with reason `e5l-primary-only-hang`, and `ALLOW_RUN` was removed.

## Phase gates

| Phase | Candidate or action | Evidence required for advancement |
|---|---|---|
| 0 | Recover stock #155 and read the E5l tail | Correct USB identity, stock boot complete, raw tail and hash preserved before any clear, pstore and USB provenance recorded, signed-off choice of the next experiment |
| 1 | One temporary E5m boot, if selected | Authenticated same-boot 5.15 capture, real MDP-owned DRM card with zero connectors or a classified live bind failure, stock recovery and post-tail disposition |
| 2 | Isolate the display path one boundary per image | Entry, exit and result of the one added operation, all earlier gates intact, expected downstream blocks still inhibited, stock return and post-tail review |
| 3 | GPU headless, then display/GPU convergence | E5e GPU and TEE checkpoints, a display + ION control with TEE intact, and controlled first SF/composer activation after both paths pass |

## Phase 0 — Preserve E5l before preparing a new run

Start workstation USB tracing before connection if possible. The operator power-cycles the X3 physically once and returns to the installed system. Record the action and host clock in UTC and local time. For Linux use a second terminal with `udevadm monitor --kernel --property --subsystem-match=usb > "$RUN/usb-recovery-events.txt"` after creating the run directory. Record `lsusb` snapshots. On 8T capture root host `dmesg` and `lsusb` before changing the OTG setup if still available. Preserve the archived 8T `post-run-usb.txt`, runner log, pre-hash, fastboot output and STOP unchanged. The existing 8T kernel log shows `18d1:d00d` at 354.342423 s and removal at 363.072647 s on its uptime clock, an interval of 8.730 s. Align by serial, event sequence and source clock. Runner fields and retrospective notes use different wall-clock labels, so retain their original clocks.

Use the normal workstation ADB server for read-only stock capture if already authorized. Keep X3 on one physical test host. Use an operator-owned evidence directory outside Git, mode 0700. Examples below use Bash on the workstation. On 8T use its verified root host binaries and capture to a new local run directory, then copy the run over the separate management link.

```bash
umask 077
ROOT=/home/bruce/kernel_build/fx3_device_analysis
ARCH="$ROOT/e4f-e5l-run-20261201T233023Z"
RUN=$(mktemp -d "/var/tmp/fx3-e5l-recovery-$(date -u +%Y%m%dT%H%M%SZ).XXXXXX")
SERIAL=7f95dee9
ADB=(adb -P 5037)
X3=( "${ADB[@]}" -s "$SERIAL" )
date --iso-8601=seconds > "$RUN/host-clock.txt"
date -u --iso-8601=seconds >> "$RUN/host-clock.txt"
"${ADB[@]}" devices -l > "$RUN/recovery-adb-devices.txt"
lsusb > "$RUN/recovery-lsusb.txt"
sha256sum "$ARCH/post-run-usb.txt" "$ARCH/8t/run/run.log" \
  "$ARCH/8t/run/fastboot-boot.txt" "$ARCH/8t/run/pre.sha256" \
  "$ARCH/STOP_ALL_TESTS.e5l" > "$RUN/e5l-archive.sha256"
# Optional when the independently verified management serial HOST8T is present.
if [[ -n "${HOST8T:-}" ]]; then
  timeout 10s "${ADB[@]}" -s "$HOST8T" shell "su -c 'cat /proc/uptime; lsusb; dmesg'" \
    > "$RUN/8t-host-usb-recovery.txt" 2>&1
fi
```

Inspect the device list before any shell. Require authorized USB serial `7f95dee9`. Abort on ambiguous USB ownership, fastboot/EDL/recovery instead of stock, or an unexplained identity mismatch. An unrelated TCP transport or the 8T management endpoint is never the X3 target. Check the outputs below against PEDM00 / OP4E5D / kona (SM8250), `4.19.325-perf+` and `uname -v` containing `#155`, `boot_completed=1`, and the archived build (`C.3601857-f47121-f4775e`). Record slot, verified boot state and a fresh stock boot ID. E5l preflight recorded green. A missing historical slot or boot ID is an evidence gap. Require stock `su` uid 0.

```bash
timeout 10s "${X3[@]}" shell '
  uname -r; uname -v
  for key in ro.product.model ro.product.device ro.board.platform ro.build.fingerprint \
    ro.build.version.incremental ro.boot.slot_suffix ro.boot.verifiedbootstate \
    ro.boot.bootreason sys.boot.reason sys.boot_completed; do
    printf "%s=" "$key"; getprop "$key"
  done
  cat /proc/sys/kernel/random/boot_id
  su -c "id; getenforce"
' > "$RUN/stock-identity.txt" 2>&1
```

**Read the raw tail first.** Resolve the stock by-name block symlink with `su`, verify it refers to a block device and require exactly 67,108,864 bytes. The historical backing node is `/dev/block/sdf17`. An unexpected mapping requires review. A failed resolution blocks progress. Save binary data via `exec-out`, with acquisition errors and byte count checked before parsing. This tail-only read is the default. If the approved E5m preflight later needs a full original, gather it separately before clearing and verify its tail against this snapshot.

```bash
BLK=$(timeout 8s "${X3[@]}" shell \
  "su -c 'readlink -f /dev/block/by-name/oplusreserve5'" | tr -d '\r')
if [[ "$BLK" == /dev/block/sdf17 ]] &&
   timeout 8s "${X3[@]}" shell "su -c 'test -b $BLK'" &&
   [[ "$(timeout 8s "${X3[@]}" shell "su -c 'blockdev --getsize64 $BLK'" | tr -d '\r')" == 67108864 ]]; then
  if timeout 30s "${X3[@]}" exec-out \
       "su -c 'dd if=$BLK bs=4096 skip=15872 count=512 2>/dev/null'" \
       > "$RUN/e5l-tail-raw.bin" 2> "$RUN/e5l-tail-read.stderr" &&
     [[ "$(wc -c < "$RUN/e5l-tail-raw.bin")" == 2097152 ]]; then
    sha256sum "$RUN/e5l-tail-raw.bin" > "$RUN/e5l-tail.sha256"
  else
    printf '%s\n' 'NO-GO: tail read failed or size disagreed' >&2
  fi
else
  printf '%s\n' 'NO-GO: reserve5 identity or geometry failed' >&2
fi
```

If stock SELinux denies the root read, retain the failure and current mode. Phase 0 is read-only. Leave STOP active until the run owner supplies an authorized capture route. The existing E5m procedure documents a temporary permissive capture path if separately permitted. Record and immediately restore the previous mode in that case. No reserve5 clear or fresh candidate boot is allowed while the E5l evidence capture is blocked.

In the same recovered stock boot, save raw pstore and filenames and record return codes. A bounded capture that returns no files is recorded as empty. A failed command is recorded as unavailable. Preserve boot reason and the stock /proc/boot_dmesg sidecar as separate evidence.

```bash
timeout 10s "${X3[@]}" shell "su -c 'ls -la /sys/fs/pstore'" \
  > "$RUN/pstore-list.txt" 2>&1
timeout 15s "${X3[@]}" exec-out "su -c 'tar -C /sys/fs/pstore -cf - .'" \
  > "$RUN/pstore.tar" 2> "$RUN/pstore-read.stderr"
printf '%s\n' "$?" > "$RUN/pstore-read.rc"
tar -tf "$RUN/pstore.tar" > "$RUN/pstore-archive-list.txt" 2>&1
timeout 15s "${X3[@]}" exec-out "su -c 'cat /proc/boot_dmesg'" \
  > "$RUN/stock-boot_dmesg.txt" 2> "$RUN/stock-boot_dmesg.stderr"
printf '%s\n' "$?" > "$RUN/stock-boot_dmesg.rc"
timeout 5s "${X3[@]}" shell cat /proc/sys/kernel/random/boot_id > "$RUN/stock-boot-id-after.txt"
sha256sum "$RUN/pstore.tar" "$RUN/pstore-list.txt" "$RUN/stock-boot_dmesg.txt" \
  > "$RUN/stock-aux.sha256"
```

Compare the two stock boot IDs. Keep pstore contents and raw dumps private. Attribute a pstore fault only after kernel/build and sequence correlation. Hard-reset retention and stock 4.19 readability of experimental 5.15 pstore remain unverified on this attempt. Empty pstore has no diagnostic weight for ruling out a panic.

### Parse and decide

The last 2 MiB at `0x03e00000..0x03ffffff` carry the experimental `FX3E4LG1` format. The stock eight-slot log area starts at `0x401000`. The E5l on-device tail is the pending evidence. The local `8t/run/oplusreserve5-pre.img` is 64 MiB, SHA-256 `0db9a02ed81d4c80b2cffb4d47a875e25e7701ffca0a76eb8ef2e933d4c7f61e`, with an all-zero final 2 MiB verified offline.

```bash
# Run only after the exact-size acquisition and hash succeeded.
dd if="$RUN/e5l-tail-raw.bin" of="$RUN/e5l-marker-page.bin" bs=4096 skip=511 count=1
python3 "$ROOT/phase2-ufs-e4f-reserve5-20261130/tools/parse_reserve5_log.py" \
  "$RUN/e5l-tail-raw.bin" -o "$RUN/e5l-tail-parse" \
  > "$RUN/e5l-tail-parse.stdout.json" 2> "$RUN/e5l-tail-parse.stderr"
printf '%s\n' "$?" > "$RUN/e5l-tail-parse.rc"
sha256sum "$RUN/e5l-marker-page.bin" >> "$RUN/e5l-tail.sha256"
if [[ -s "$RUN/e5l-tail-parse/reserve5-records.jsonl" ]]; then
  rg -ni 'msm_drm|component_bind|sde_kms|dsi[_ -]|DSI PLL|panel|smmu|vbif|reg_dma|sde_rsc|icc_set_bw|rpmh|drm_dev_register|FX3ADB|FX3COL|FX3E4L|breadcrumb|watchdog|panic|oops' \
    "$RUN/e5l-tail-parse/reserve5-records.jsonl" > "$RUN/e5l-stage-hits.jsonl"
fi
```

Keep `reserve5-parse-report.json`, `reserve5-records.jsonl` and `reserve5-log.txt`. Record header/commit/CRC validity, matching `boot_magic`, valid block count, wrap or gaps, lost count, final committed record sequence and timestamp, and `total_seq - last_seq` when defined. For `FX3MKR01` page 511, check the magic, little-endian sequence and length at byte offsets 8 and 12, length at most 4080, and payload at offset 16. The marker is a separate persisted line and can be newer than the ring. Read its content as such. With a torn header or partial ring, retain raw data and annotate any independently verified blocks as salvage with explicit provenance. Use the cleared pre-state, E5l run manifest, single boot since that clear, 5.15 release and helper/USB timeline to bind the record to E5l. A 5.15 release or an unqualified keyword is insufficient on its own.

Write `phase0-decision.md` with the last successful and first failed or unmatched stage, timestamp and record sequence, adjacent events, evidence paths/hashes and confidence. Include late helper `FX3ADB`/collector activity, authenticated/unauthorized/offline boundaries, and whether there was identifiable progress after the suspected failure. A persisted prefix gives a lower bound on execution. A missing exit marker can also result from buffering or interrupted storage writes.

```text
Stock #155 recovered and the E5l tail acquired and hashed?
  No  -> Keep STOP. Recover or resolve capture, then review again.
  Yes -> Parse with pstore and USB correlation.
    Trusted evidence points to a shared MDP/ICC/RSC/SMMU/IRQ operation
      -> Hold plain E5m. Review a breadcrumb-only variant on the MDP-only
         baseline around that boundary, or a one-cause repair if the fault
         is already conclusive. Same E5m hardware gates.
    Trusted evidence brackets primary DSI/splash/panel activity
      -> E5m is the counterfactual. Propose exact E5m as the sole next boot
         if the bracket still leaves shared MDP activity in contention.
         If a direct fault and its exact call are already established,
         prioritize a narrowly gated breadcrumb or isolation image only
         when it answers a remaining question without repeating E5l's path.
    Trusted evidence shows ADB/helper failure with continuing kernel progress
      -> Resolve transport or key ownership first. Hold display attribution.
    Tail empty, torn, ambiguous or ends before the relevant boundary
      -> Preserve it as acquired and document the coverage gap. E5m is the
         default proposed isolation for a reviewed one-shot exception.
         Prefer an instrumented MDP-only variant if the verified capture
         path can persist before/after markers where plain E5m would be silent.
    Stock identity, evidence permissions or root STOP decision unresolved
      -> Keep STOP. No boot.
```

For a breadcrumb variant, start with a minimal pair around the earliest unresolved call and log operation, return code, monotonic time and an attempt-local sequence. Candidate boundaries are `msm_drm_component_init` and `component_bind_all`, `sde_kms_hw_init`, first runtime resume and `sde_power_resource_enable` (including clocks/ICC), catalog revision/first MDP MMIO, `_sde_kms_mmu_init`/translation enable, RSC state update, IRQ install, and `drm_dev_register`. On a DSI-specific path use `dsi_display_bind` and the relevant resource, splash, PHY, PLL or panel call. Verify the existing log drain/persistence starts early enough. Early calls before reserve5/UFS attach may leave no disk evidence. Keep instrumentation on the established collector path. A raw write from a driver, IRQ or power callback adds a new dependency and requires a separate design review.

### The next three actions at 09:00

1. Start USB recording. After the operator power-cycles the X3, verify stock #155, exact USB serial, boot completion and `su`, with STOP untouched.
2. Read and hash the E5l tail immediately, then harvest pstore and correlate the archived and new host event logs. Record the last attributable stage and the evidence gaps.
3. Record the root gate decision. Select exact E5m, a targeted offline candidate, or a transport investigation. Arm one boot only if the selected image, evidence path and STOP disposition are reviewed and authorized. Leave E5e queued.

## Phase 1 — One reviewed E5m boot

**Package.** `review-e5m-mdp-only-20261202/E5m-mdp-only.img`, 78,974,976 bytes, SHA-256 `70a082bb9c93c169e858131421e5c4b884e5eaa856e24e47f1e62dd129f23823`. Packed `msm_drm.ko` is `d6b39f4e2187745132dbc7f2e00ea4ad06c5eaf02dbba21d438bfe10ad7486bb`. Package readback reports one changed entry in the 93-member ramdisk, the 69-module E5c closure and the E5d DTB. Both DSI display probes exit before parse. DSI ctrl/PHY driver registration, both DSI connector matches and writeback are gated. The standalone `mdss-pll` provider can still register. Verify lack of DSI consumer/link/rate activity separately from provider presence. RSC, SDE runtime power, MDP MMIO, display SMMU and IRQs can still execute. E5m is a kernel isolation experiment with SF still present in stock userspace and its outcomes scored separately.

### Host and key

- **Workstation preferred after reconnection.** Reuse the staged 8T pair at `/tmp/fx3-8t-host-key/.android/`. Verify ownership and restrictive permissions and compare the Android RSA public blob fingerprint from both files. The expected SHA-256 is `d0b8bb1d8adb59b143fc3c358a5f7ff863f0ae66d70677c41d097b68e4c1c383`. Disable shell tracing and record only hashes. Use the alternate ADB server proposed by the E5m test plan, limited to this test and only when USB handoff from the default server has been resolved. Use `-P 5039` for the entire candidate run. Authorize its key on stock in preflight if required and permitted. A port alone gives no isolation from USB interface claims. Resolve conflicts before arming. Do not kill an unrelated server or switch hosts mid-run.
- **8T OTG alternative.** Verify the separate management transport and sole X3 OTG connection. Use the existing root binaries at `/data/adb/modules/adb-ndk/system/bin/{adb,fastboot}` with libraries in the module's `system/lib64` and `system/lib`. The 8T host account uses `/data/local/tmp/fx3host/.android/`; its gate/image base is `/data/local/tmp/fx3-r47m-sg`. Keep the module disabled. Stage/check only the exact authorized image and manifest during the eventual run. Poll bounded `fastboot devices`, with `getvar` omitted due to the historical wedged client. Use the reviewed single-command boot flow. The archived E5l runner contains a retry path, a permissive fallback and a weaker identity check.
- **On 5.15**, the early helper uses the embedded public key in its private ADB namespace at `/data/misc/adb/adb_keys` and owns its bounded FunctionFS/UDC session. The host holds the matching private key. Stock's ADB authorization and `su` apply to stock recovery/capture. A working stock connection alone leaves candidate ADB authentication untested. Key re-embedding requires a separately hashed image and payload/key review. Keep all private key bytes out of run logs, evidence, images and briefs. Clean up the isolated server and the already-staged temporary copy in accordance with handling policy after the run.

```bash
# Workstation, after phase-0 capture. Require both hashes to match the value above.
KEYHOME=/tmp/fx3-8t-host-key
set -o pipefail
adb pubkey "$KEYHOME/.android/adbkey" | awk '{print $1}' | base64 -d | sha256sum
awk '{print $1}' "$KEYHOME/.android/adbkey.pub" | base64 -d | sha256sum
# Check port ownership and USB handoff before starting this server.
ANDROID_USER_HOME="$KEYHOME/.android" ADB_VENDOR_KEYS="$KEYHOME/.android/adbkey" adb -P 5039 start-server
ADB=(adb -P 5039)
X3=( "${ADB[@]}" -s "$SERIAL" )
FB=(fastboot)
timeout 8s "${ADB[@]}" devices -l
timeout 8s "${X3[@]}" shell su -c id
```

### Prepare, arm and consume the one attempt

1. Use a fresh UTC-named evidence directory (`RUN` below now refers to the **new E5m run**, with a link back to Phase 0). Record host and tool versions. Start USB logging before reboot and retain all transitions. Verify stock again as in Phase 0 and pin serial, fingerprint, slot, verified boot state, boot ID, ADB key hash and package. Verify image size and manifest from its owning directory.

   ```bash
   IMGDIR="$ROOT/review-e5m-mdp-only-20261202"
   IMG="$IMGDIR/E5m-mdp-only.img"
   SHA=70a082bb9c93c169e858131421e5c4b884e5eaa856e24e47f1e62dd129f23823
   printf '%s  %s\n' "$SHA" "$IMG" | sha256sum -c -
   stat -c '%s' "$IMG"
   (cd "$IMGDIR" && sha256sum -c SHA256SUMS)
   ```

2. Copy/hash the active STOP byte-for-byte, including the remote 8T marker if moving to workstation. Keep the 8T route disarmed when running from workstation. Take exclusive ownership of the selected gate and record `review-decision.md` with evidence hashes, authorization and the exact candidate. The standing rule requires a recorded cause before clearing STOP. If it remains unresolved, preserve STOP unless the project owner expressly authorizes this named isolation despite the unknown cause. A plugged-in phone or a built candidate is insufficient. Only the run owner archives the active marker and arms a single run. Use the established 8T gate base or a dedicated workstation gate base. See the [E5m test plan](../review-e5m-mdp-only-20261202/TEST-PLAN.md) and [standing device authorization](../DEVICE_AUTHORIZATION.md).

3. While still on stock, resolve the by-name path/size again, read/hash the full original required by the E5m checklist and extract its tail to compare against Phase 0. Keep the full captures in private storage. A mismatch needs attribution before proceeding. Only after approval of the separate `[62,64)` MiB initialization, clear that interval once and read back the exact-size full pre-image. Confirm the tail is zero. Preserve hashes and inspect any changes outside the tail against the stock writer timeline. On a failure, preserve both captures, set STOP and cancel the boot. Restore any separately authorized temporary stock SELinux mode before leaving stock.

   ```bash
   # Set PHASE0_RUN to the sealed evidence directory. Use the newly validated BLK.
   if timeout 50s "${X3[@]}" exec-out "su -c 'cat $BLK'" > "$RUN/oplusreserve5-original.img" &&
      [[ "$(wc -c < "$RUN/oplusreserve5-original.img")" == 67108864 ]] &&
      sha256sum "$RUN/oplusreserve5-original.img" > "$RUN/original.sha256" &&
      tail -c 2097152 "$RUN/oplusreserve5-original.img" | cmp - "$PHASE0_RUN/e5l-tail-raw.bin"; then
     printf '%s\n' 'Original read verified and Phase 0 tail matched'
   else
     printf '%s\n' 'STOP: original read or tail comparison failed' >&2
   fi
   ```

   Only after the above passes and the run owner has rechecked stock boot ID, geometry and write authorization, issue these commands. On any failure set STOP. Retain the first result of a partial write.

   ```bash
   if timeout 15s "${X3[@]}" shell "su -c 'dd if=/dev/zero of=$BLK bs=1048576 seek=62 count=2 conv=notrunc'" &&
      timeout 50s "${X3[@]}" exec-out "su -c 'cat $BLK'" > "$RUN/oplusreserve5-pre.img" &&
      python3 -c 'import sys; b=open(sys.argv[1],"rb").read(); assert len(b)==67108864 and not any(b[-2097152:])' \
        "$RUN/oplusreserve5-pre.img"; then
     sha256sum "$RUN/oplusreserve5-pre.img" > "$RUN/pre.sha256"
   else
     printf '%s\n' 'STOP: tail initialization or readback failed' >&2
   fi
   ```

4. Bind `ALLOW_RUN` to run ID and image SHA. Reboot via the verified stock USB transport once. Require exactly the same fastboot USB serial and no transfer contention. Consume the token immediately before the single boot command. These are sequential operator commands with checkpoints. No reattempt after a timeout, partial result, or ambiguous delivery.

   ```bash
   RUN_ID=${RUN##*/}
   # GATE must be the reviewed, exclusive host gate directory.
   # An existing STOP or ALLOW_RUN aborts arming.
   if [[ -d "$GATE" && ! -e "$GATE/STOP_ALL_TESTS" ]] &&
      (set -o noclobber; printf '%s %s\n' "$RUN_ID" "$SHA" > "$GATE/ALLOW_RUN"); then
     timeout 10s "${X3[@]}" reboot bootloader
   else
     printf '%s\n' 'STOP: arming failed' >&2
   fi
   # Wait for the handoff with bounded probes and record the final device list.
   timeout 5s "${FB[@]}" devices > "$RUN/fastboot-devices.txt"
   ```

   After the bootloader handoff, confirm the USB event and verify the final list. Then consume the token and issue the one boot command.

   ```bash
   CONSUMED="$GATE/ALLOW_RUN.consumed.$RUN_ID"
   if [[ "$SERIAL" == 7f95dee9 && ! -e "$GATE/STOP_ALL_TESTS" && ! -e "$CONSUMED" ]] &&
      [[ "$(awk 'NF {print $1}' "$RUN/fastboot-devices.txt")" == "$SERIAL" ]] &&
      [[ "$(cat "$GATE/ALLOW_RUN")" == "$RUN_ID $SHA" ]] &&
      mv -T "$GATE/ALLOW_RUN" "$CONSUMED"; then
     timeout 45s "${FB[@]}" -s "$SERIAL" boot "$IMG" > "$RUN/fastboot-boot.txt" 2>&1
     printf '%s\n' "$?" > "$RUN/fastboot-boot.rc"
     cp "$CONSUMED" "$RUN/ALLOW_RUN.consumed"
   else
     printf '%s\n' 'STOP: token consumption failed' >&2
   fi
   ```

   On 8T use a fresh path and an equivalent checked move within its gate filesystem. A pre-boot failure revokes the active token and ends the run. A fastboot command failure or timeout consumes the candidate attempt. Record `STOP_ALL_TESTS` with reason, image SHA, time, serial and last evidence. Maintain a single authoritative active STOP if changing hosts.

### Live capture, limit, and classification

Begin USB/ADB observation during the boot handoff. Use a monotonic deadline of at most 120 s after a successful fastboot command returns, with bounded probes and a roughly one-second poll interval. Count the wall time of probes. Record authorized, unauthorized, offline, absent and returning-stock events by exact serial. A legitimate interface transition is expected. Candidate USB that disappears and remains absent is a STOP condition. If authentication never succeeds, end by the deadline. Capture at the first authenticated 5.15 shell, then again after `FX3COL collector_done` or the last reliable same-boot sample within the observation window. Existing early ADB has its own window, about 85 s from successful UDC bind. Use helper timestamps to distinguish its normal end from an early loss, and capture before it exits.

```bash
timeout 5s "${ADB[@]}" devices -l
timeout 5s "${X3[@]}" shell 'id; uname -a; cat /proc/sys/kernel/random/boot_id; cat /proc/uptime' \
  > "$RUN/live-first-identity.txt" 2>&1
# Require 5.15 and a new boot ID before classifying or taking a candidate snapshot.
timeout 12s "${X3[@]}" exec-out dmesg > "$RUN/live-first-dmesg.txt"
timeout 8s "${X3[@]}" shell '
  cat /proc/sys/kernel/random/boot_id; cat /proc/cmdline; cat /proc/modules
  getprop sys.boot_completed; getprop sys.usb.config; getprop sys.usb.ffs.ready
  ls -la /dev/dri /sys/class/drm
  readlink -f /sys/class/drm/card0/device/driver
  cat /sys/kernel/debug/devices_deferred
' > "$RUN/live-drm-state.txt" 2>&1
```

Repeat with fresh `live-final-*` files and require consistent boot ID. Enumerate `/sys/class/drm/card[0-9]*-*` entries and check the registered card's device/driver and MDP association. Count connectors including any nonzero card number where another DRM device owns card0. Preserve unavailable paths separately. The early private ADB namespace can limit Android userspace evidence. Use the stock-side collector or an equivalent reviewed observation for Android process and service checkpoints.

| Observation | Disposition |
|---|---|
| Stable authenticated 5.15, owned MDP DRM card (normally `/dev/dri/card0`), zero connectors, downstream gates verified, clean stock return | E5m passes MDP-only. Record both inventories and module/driver evidence. Advance to Phase 2 after post-tail review. |
| Stable authenticated 5.15, no owned card, explicit first failing bind/KMS error and clean unwind | E5m returns a useful clean error. STOP progression at MDP. Diagnose the earliest errno/supplier and localize or repair only that boundary. The outer bind status can mask a KMS error. An empty `/dev/dri` alone is unclassified. |
| Candidate USB vanishes early and stays absent, candidate stalls/reboots, or capture shows panic/watchdog/fatal SMMU/ICC/IRQ failure | Set STOP, preserve first-run evidence, recover stock physically if unreachable, and harvest tail/pstore. Reject the candidate for progression. An isolated USB drop still leaves the SoC outcome unknown. If shared hardware is implicated, the next possible image is a reviewed breadcrumb variant with DSI still gated. |
| Persistent candidate USB with unauthorized/offline/no ADB, or identity could not be captured by deadline | Set STOP and score the candidate inconclusive for display. Verify host key, ownership, FunctionFS/UDC and helper milestones in the tail. Treat any future diagnostic image or run as a new reviewed attempt. |
| Live card has a connector, DSI consumer/PHY/PLL activity escaped its gate, mixed boot IDs, evidence loss, or no clean stock return | Set STOP and reject acceptance. Investigate the gating or capture discrepancy before any new boot. |

Finish live capture on the verified 5.15 boot, then request a single normal reboot to installed stock if still reachable. On a hung device use the physical recovery path. Verify `#155`, boot completion, unchanged stock identity/slot/verified state, and fresh boot ID before read-only post capture. Re-resolve reserve5, read/hash the full post-image per E5m checklist, extract the final 2 MiB with `dd bs=4096 skip=15872 count=512`, extract page 511, decode with the Phase 0 parser, and harvest pstore using fresh filenames. Compare the zero-tail pre-state and bind post records to this candidate. Explicitly record missing post evidence and the recovery blocker. No subsequent candidate can consume that evidence window.

## Phase 2 — Add display operations one at a time

For each row, compare effective DT after stock DTBO merge, packed source/module and runtime gates against the last accepted image. Keep the paired payload, helper/key, TEE closure, secondary display gate and experimental settings fixed unless the row names the change. Give each candidate its own SHA, before/after markers, evidence roster and recovery review, then one boot. At first failure, missing checkpoint, unauthorized power action, unstable ADB or stock recovery issue, preserve raw evidence, set STOP and stop progression. Keep AOD, HBM/FOD, idle transitions that require new hardware behavior, ESD work, mode switches and alternate panel/topologies gated unless separately reviewed.

The E5c source's `dsi_display_dev_probe` needs resources, and `dsi_display_bind` calls ctrl/PHY init, clock manager setup, MIPI host registration and `dsi_panel_drv_init` (pinctrl, GPIO requests and backlight registration). A true full bind with ctrl/PHY absent is unavailable as the source stands. Use a clearly identified software-only census/component probe or gate on the existing real bind prerequisites. Terminate the diagnostic branch safely before uninitialized handles become visible to KMS clients. A stub's return code cannot pass a real bind. Keep splash and automatic atomic activation blocked before any client can open the device.

| Gate | One new exposure | Exact evidence for the next gate |
|---|---|---|
| 2.0 MDP only | Accepted E5m or repaired MDP-only successor | Runtime resume, powered MDP catalog/version and blocks, MMU attach/translation where intended, IRQ setup and DRM registration return success, or equivalent explicit markers. Owned card, zero connectors and stock return. Resolve any first-stage or power-unwind discrepancy here. |
| 2.1 Primary DSI software boundary | Select the primary `dvt_id07` path and allow a bounded component/probe stage before hardware work. Keep secondary rejected before panel parse, and prevent splash, panel power, GPIO direction changes and client commits. | Source-gated logs identify the panel node, primary display, selected ctrl/PHY indices and phase, with expected terminal result. MDP/DRM observation remains known. Report this as registration/census only until the dependencies in 2.2 permit full bind. |
| 2.2a DSI ctrl and PHY supplier registration | Restore only ctrl/PHY supplier probe registration for the reviewed primary topology. Split ctrl and PHY registration if they can probe independently. Skip active enable and panel operations. | Driver symlinks and exact probe return for selected ctrl/PHY, no unresolved supplier, and explicit logs show hardware and panel gates reached in their blocked state. Review actual probe-time side effects first. Provider registration alone is insufficient for the next active stage. |
| 2.2b Real primary component bind | Add actual resource init, clock callback/manager and MIPI host registration. Audit/remove premature GPIO direction, panel/backlight activity and clock enable from this diagnostic arm. The gate can terminate before normal panel driver init if the bind depends on those side effects. | `component_bind_all` and actual `dsi_display_bind` boundary markers, provider links and host registration rc; card persists, with only the expected primary connector if exposed and no enabled CRTC. No `cont_splash`, atomic panel prepare, GPIO toggles or DSI TX. |
| 2.2c Active ctrl/PHY | With reviewed supplier and panel electrical prerequisites, exercise the core clock vote and then PHY reset/enable and controller init as separately reviewable boundaries. Keep link clocks, host transfer and panel sequence gated. | Clock, PHY and ctrl call/return pairs and documented stable status/IRQ, with bounded orderly unwind. Capture expected rate and ownership if relevant. If safe without panel prerequisites cannot be established, stop at resource bind and reorder to satisfy the proven dependency. |
| 2.3 PLL and first rate | One reviewed first link-clock rate and enable/disable cycle based on selected stock mode/clock tree. Keep DSI transactions and splash adoption off. Separate parent/rate failure from PLL enable in diagnostic markers. | Intended PLL index and parent, requested and read-back rate, successful set/enable and lock or documented status, bounded disable, no SMMU/ICC or kernel fault. A registered clock or an unresolved lock wait cannot pass. |
| 2.4 Panel supply and reset | Verify one owner for the panel. Gate supply/pinctrl enable and reset separately when safe. Review stock expected rails, reset polarity and ordering against the selected DT mode before touching them. Keep link traffic gated. | Successful vote/pinctrl transitions, one GPIO owner, exact reset assert/deassert sequence and timing, stable ADB and clean reverse order on exit. An unexplained line request, voltage surprise or extra owner blocks progress. |
| 2.5 Panel commands, TE, splash | First cold-start command path with bounded transfer, then TE/vblank validation, each its own gate. Test inherited splash on a separate arm only when the actual splash allocation, SMMU mapping and bootloader ownership are verified. If the panel needs commands before TE, use the documented initialization ordering. | First documented command set and transfer completion, panel state and expected period/interrupt counts for TE/vblank, no timeouts or underruns. For splash also capture inherited CTL/interface state, mapping extent and ownership handoff completion. Record first-light with a controlled frame and actual visual evidence before calling it first-light. |
| 2.6 Real SF/composer | Release stock real-display activation only after Phase 3 has a TEE-preserving allocator/GPU merge and Phase 2 has a controlled scanout baseline. | Composer and SF stable across samples, correct HAL registration, primary connected with valid mode, successful allocation/import and present fences, monotonic TE/vblank across frames, matching physical image. Record Android boot completion separately. |

Use the table for diagnostic isolation and follow verified electrical prerequisites during execution. In the current cold-start source `dsi_panel_pre_prepare` precedes core clocks/PHY/link. Confirm panel power, pin state and hardware ownership. If isolation is unsafe, postpone that gate, use breadcrumbs around the actual sequence and only proceed when the prior dependencies are satisfied.

**Topology check.** The effective E5d primary display lists both supplier phandles, while the selected `dvt_id07` panel node specifies ctrl/PHY index 0 and command-mode DSC. Reconcile boot-selection, number of active links, mode and TE source with runtime DT and stock behavior before first traffic. A genuine second-link requirement needs a separate single-panel, single-reset-owner design and gate. E5k's second panel object with the same reset GPIO stays rejected.

## Phase 3 — GPU, ION and TEE convergence

E5b-noGPU proved the early null-display property, ION heap 25 and TEE service checkpoints on its own payload. Full E5b loaded GPU providers but was deferred at TBU/SMMU and suppliers, with no `/dev/kgsl-3d0`. E5e changes only the E5b GPU DT cohort: `qcom,iova-width=<49>` on both graphics TBUs, removal of unused KGSL `l3_vote` and its clock specifier, and removal of the optional GMU AOP mailbox. AOP-based adaptive clock distribution is unavailable in this image. E5e's 56-module E5b ramdisk is different from the 69-module E5c/E5d display ramdisk. E5c already carries display-side GPU peers and a KGSL module, with different effective GPU DT and the old QSEE-owned ION lacking heap 25. Module-count arithmetic can hide provider duplicates or ABI mismatches.

| Gate | Candidate or cohort | Pass condition and next decision |
|---|---|---|
| 3.1 Headless GPU control | Exact E5e `486068624a56618c41720abbcedd189d26d03c6aecf7a257e860f157dcab8936`, after Phase 1 and its shared-fabric risk are dispositioned and the project owner releases the GPU hold. Use a separate reviewed run window/evidence directory. | Early null-display set before composer; firmware path set; both GPU TBUs register, GPU SMMU and user/secure IOMMU children bind, GPU/GMU leave deferred list, KGSL node appears. First GPU activation must show firmware loads (SQE/GMU/zap as applicable), GMU boot/HFI completion, and actual bounded render completion with TEE still passing. Node alone yields probe-only. Any GPU or TEE failure stops convergence. |
| 3.2 Display + ION/TEE control | Last accepted display isolation baseline and the split ION/QSEE memory-provider cohort only. Keep GPU behavior and real-display activation at the accepted baseline setting. | One ION owner, heaps 27/26/25/19, reviewed heap-25 allocate/mmap smoke evidence and old QSEE region path intact. Display checkpoint repeats, SCM and TEE gate pass. |
| 3.3 Add GPU to the accepted display/ION control | Activate the accepted headless GPU provider + effective-DT cohort with the real panel still gated. If a helper firmware-path change is needed, qualify it as its own bootstrap change before GPU activation. | Restore both previous checkpoints plus first GPU open/HFI/zap/render, same-boot TEE checkpoints before and after, and sMMU/provider health for both display and GPU. |
| 3.4 Real SF/composer | One change to the display activation policy on the accepted combined image. The headless helper's null-display setter must be gated before the first composer start, while the firmware path and key/USB behavior stay equivalent. Phase 2.5 must also pass. | Phase 2.6 physical display and software results plus repeated post-render TEE and allocator evidence. Report `sys.boot_completed` and independent subsystem loops separately. |

### How to combine safely

1. Start from the accepted packed display payload and effective DT. Three-way compare E5b/E5e to E5c/E5d and the accepted display successor. Identify by-path/hash the exact `msm_kgsl.ko` used by E5e and its `gpucc-sm8250.ko`, `mdt_loader.ko`, clock/ICC/SMMU suppliers, GMU and GPU child nodes. Merge only the GPU cohort validated by E5e. Preserve the accepted MDP clock indices, display SMMU SID/VMID and RSC/ICC bindings. Check clock and IOMMU specifiers, named supplies, dependency cycles, shared clocks and all merges with the actual stock DTBO. Keep the root BPF, UFS and TEE inputs hash-pinned.
2. Replace the old QSEE-owned mem/ION implementation with the E5b pair together. `fx3-ion.ko` single-owns `/dev/ion` and exports `qseecom_mem_init`, `qseecom_mem_region_valid`, `qseecom_mem_region_base` and `qseecom_mem_region_size`. The split `qseecom.ko` imports those four and preserves shmbridge/chrdev behavior. Load `qcom-scm` before QSEE consumers, `fx3-ion` before split `qseecom`, and preserve the accepted relative `sg` and UFS load order, options and SCM/QSEE DT properties. Check exact bytes for `qcom-scm.ko` and `sg.ko` against the chosen baseline. Verify a unique owner/export and the expected dependency for every replaced module.
3. Rebuild module metadata from the final cohort and audit strict ABI for the entire load list: export uniqueness, correct provider and CRC for every import, dependency closure, load order, options, vermagic, `this_module`, helper/key and reproducible packed readback. Review only one new behavioral cohort per image. E5b helper provides both early null-display and a firmware search path. Qualify them independently when moving to real-display behavior. Keep earlier run artifacts and manifests.

### Same-boot ION and TEE acceptance

Collect startup logs plus the `FX3COL` samples near 6/13/25 s when present, and do a later same-boot sample after first GPU activation and after first real present when applicable. Record boot ID, timestamps and process IDs. Verify SCM probe and QSEE version/shmbridge, detect the first `qseecom`, PAS, SMMU or keymaster failure, and ensure `qseecomd`, QSEE HAL, keymaster 4.1, `keystore2` and `vold` are running and stable at 13 and 25 s and after first workload. Check `/dev/qseecom`, `/dev/sg0`, `/dev/ion`, service-manager registration with `service check android.system.keystore2.IKeystoreService/default`, HIDL instances via `lshal` and `vold`/late-fs/FBE progress. A VINTF manifest lookup or a process by itself gives only partial evidence. Report interface enumeration, live IPC and any separately authorized functional keystore check by their observed results. Keep private data and key material out of capture.

For ION record heap query, expected IDs and heap-25 first real allocation without new allocation errors. A future approved control can use the existing `fx3-ion-probe` from a reviewed RAM-only execution path to check 4 KiB uncached/cached and 2 MiB uncached allocations and `mmap_zero_rw=ok` with `FX3ION result=PASS`. Treat live client allocations and the dedicated smoke as different coverage if the probe is unavailable. Do not use an on-device userdata push or write to secure heaps in this plan. On any regression, freeze combined activation and compare the first diverging log/import/DT entry to E5b-noGPU and the last accepted display baseline. Keep secure-display heap 10 and ADSP heap 22 out of acceptance claims. ADSP/audio/sensor failures can independently prevent boot completion.

## Safety, uncertainties and evidence references

- **Verified offline:** exact E5m image hash, sole ramdisk module change in its readback, gated DSI and writeback, archived zero-tail E5l pre-image, and the E4f parser's format and validation logic. Verified runtime from prior runs: E5d supplier and platform binds with a blocked master, E5f–E5j parse progression and return to stock, E5k/E5l no authenticated 5.15 shell and observed device USB loss. E5l establishes that sharing the reset line across two panel objects was unnecessary for the E5l failure signature. The E5k report's proposed reset contention and E5l's first master/display operation remain hypotheses pending tail/pstore localization.
- **Unknown:** E5l's actual last instruction, whether its disk drain persisted far enough, E5m first runtime resume/MMU/IRQ behavior, underlying transport contribution, panel reset/topology if a second link is required, and joint SMMU/ICC/RPMh behavior with GPU active. Resolve these with attributable sequence evidence, the one-change gates, and stock-to-candidate comparison. For E5e also track the omitted AOP ACD and legacy L3 clock and the inferred RPMh levels; successful limited GPU operation gives no performance/thermal acceptance.
- **Run limits:** only `fastboot boot` of an exact reviewed SHA and one command issuance per candidate. No flash, slot changes, vbmeta/verity changes, bootloader state changes or userdata wipe. Diagnostic raw writes are limited to the separately reviewed reserve5 tail initialization and its established collector path. A temporary boot avoids flashing and still runs Android init, whose mounts and services can have write side effects. If zero device writes is required for an execution window, the boot is gated off. Employ only the tested path to stock #155. A transfer ambiguity, hard failure, unauthorized change, or recovery/evidence gate failure ends the run. A clean bind failure and a transport-only failure block advancement with separate dispositions. Rejected images E5k/E5l stay rejected. Preserve first-run evidence and STOP until cause/disposition and the exact next action have project-owner review.
- **Display sources and runs:** [PROGRESS.md](../PROGRESS.md), [E5d report](../review-r47msg-display-stagec1-20261202/REPORT.md), [E5f–E5k chain](../review-r47msg-display-stagec-20261202/E5F_E5K_CHAIN.md), [E5k finding](../e4f-e5k-run-20261201T193408Z/FINDING.md), [E5l finding](../e4f-e5l-run-20261201T233023Z/FINDING.md), [E5l USB log](../e4f-e5l-run-20261201T233023Z/post-run-usb.txt), [E5l package readback](../review-r47msg-display-stagec8-20261202/payload-readback.txt), [E5m report](../review-e5m-mdp-only-20261202/REPORT.md), [E5m DSI/writeback gate patch](../review-e5m-mdp-only-20261202/patches/0003-e5m-mdp-only.patch), [E5c DSI source](../review-r47msg-display-stagec-20261202/src/display-drivers/msm/dsi/dsi_display.c), [effective E5d DT](../review-r47msg-display-stagec1-20261202/dt/effective-e5d.dts).
- **Collector and GPU sources:** [E4f tail parser](../phase2-ufs-e4f-reserve5-20261130/tools/parse_reserve5_log.py), [r46 marker writer](../review-adbd-exit-opus-20261201/r46/init-r46.c), [E5b-noGPU runtime](../e4f-e5b-nogpu-run-20261201T180512Z/FINDING.md), [full E5b runtime](../e4f-e5b-run-20261201T181455Z/FINDING.md), [E5b package and split](../review-e5b-20261202/REPORT.md), [E5b load order](../review-e5b-20261202/initramfs-lists/modules.load), [E5e report](../review-e5e-gpu-20261202/REPORT.md).

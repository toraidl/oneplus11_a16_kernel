# Boot-46 seamless S6E3HC3 60/120 Hz candidate

## Scope and implementation

This offline candidate targets only the Find X3 S6E3HC3 command-mode panel at FHD+ (1080x2412), switching between 60 and 120 Hz. Successful transitions retain the DMS/SEAMLESS/DFPS path and leave panel power and backlight commands alone. The panel command set, TE1 handling, and boot-45 `0012` resolution-switch guard are unchanged. The build does not apply `0013-s6e3hc3-60-120-full-modeset.patch`.

`0014-s6e3hc3-seamless-switch.patch` makes these changes:

- `msm/dsi/dsi_display.c`, `dsi_display_set_mode()` (around lines 8547-8570): marks only the FHD+ 60↔120 DMS adjacency. It preserves the private state when the same target mode is set again, so duplicate fixup/set-mode passes do not arm another wait.
- `msm/dsi/dsi_display.c`, `dsi_display_pre_switch()` (around lines 8656-8684): waits for `MSM_ENC_TX_COMPLETE`, then calls `dsi_ctrl_wait_for_cmd_mode_mdp_idle()` for the controller(s). It records both return values in one INFO line with the direction and rates. Any failed check returns `-EUCLEAN` before `dsi_display_ctrl_update()` and before the panel switch commands; successful checks are recorded once.
- `msm/dsi/dsi_display.c`, `dsi_display_enable()` (around lines 9533 and 9626): suppresses a duplicate invocation after the one panel switch sequence has been submitted.
- `msm/dsi/dsi_drm.c`, `dsi_bridge_pre_enable()` (around lines 252-275): on the distinct precheck failure, clears the DMS/seamless/DFPS flags for recovery only, then runs display disable, unprepare, prepare, and the normal full enable. This intentionally permits a blank during recovery after a failed safety check.

The guard is intended to prevent the boot-41 failure sequence by draining the prior frame and confirming the command-mode DSI host is idle before the DSI controller update and panel switch commands begin. This is a mechanism-level rationale, not proof that the race is eliminated on hardware. The unchanged resolution guard remains in `0012`.

The searchable module marker is `FX3 S6E3HC3 seamless switch`; its INFO format includes `TX_COMPLETE rc=%d DSI_IDLE rc=%d` and the `120->60` or `60->120` pair.

## Build and offline validation

Build command:

```sh
./build-module.sh .
```

Pack and validate command:

```sh
python3 pack-boot46.py --candidate-dir .
```

The first compile stopped on `dsi_display_pre_switch()`'s now-unused `i` variable (`-Werror,-Wunused-variable`); the diagnostic is preserved in `build-first-attempt-failure.txt`. I removed the variable and rebuilt once. The second build completed. No device commands or device access were used.

`validation.json` reports `pass: true`: name, vermagic, dependencies, exports and export CRCs match boot-41; imports and import CRCs match; unresolved symbols and CRC mismatches are zero; CFI is present; debug sections are stripped; required seamless/fallback markers are present; the full-modeset marker is absent; and the only changed ramdisk entry is `lib/modules/5.15/msm_drm.ko`.

| Artifact | SHA-256 |
|---|---|
| `boot-integrated-46-seamless.img` | `1a3f09ad181657da3ba4f7804b992299337df571a1932b7a70d5f6eb3a6a90da` |
| `msm_drm.ko` | `a58b5da0c46b1f658c63b0e097ffe434c12e4240a1aa7c38412a671fe7a83b1e` |
| Base boot-41 image | `9811758fe33fec9169d21341397bf87bb4656f07c95f648727457ad566e8ea6d` |
| Image size / page count | 91,033,600 bytes / 22,225 × 4096-byte pages |
| Remaining boot partition capacity | 9,629,696 bytes |

## Device acceptance for coordinator

This has **not** been flashed or exercised on a device. Use the authorized PEDM00/OP4E5D serial and the project's reviewed restore path. Before flashing, verify the image with `sha256sum -c SHA256SUMS` from this directory and verify device identity. Do not start the run if the device identity/build is unexpected.

From the host, set `SERIAL` to the verified serial and enter bootloader fastboot using the coordinator's approved procedure:

```sh
SERIAL='<verified PEDM00 serial>'
fastboot -s "$SERIAL" flash boot boot-integrated-46-seamless.img
fastboot -s "$SERIAL" reboot
adb -s "$SERIAL" wait-for-device
adb -s "$SERIAL" shell getprop ro.product.model
adb -s "$SERIAL" shell uname -r
adb -s "$SERIAL" shell dumpsys SurfaceFlinger | grep -F activeMode
```

After boot, verify model `PEDM00` and kernel `5.15.197-o-g5f6c469e916c-dirty`. Keep resolution fixed at 1080x2412. Record current refresh settings, then start a kernel log capture without clearing existing logs:

```sh
adb -s "$SERIAL" shell su -c 'settings get system peak_refresh_rate; settings get system min_refresh_rate'
adb -s "$SERIAL" shell su -c dmesg > boot46-dmesg-before.txt
```

For controlled transitions, first pin the panel at 120 Hz and confirm `activeMode`. Begin actively swiping in Gallery, then run eight 60→120 round trips (16 transitions total), allowing the mode update to settle after each request:

```sh
adb -s "$SERIAL" shell su -c 'settings put system peak_refresh_rate 120; settings put system min_refresh_rate 120'
adb -s "$SERIAL" shell dumpsys SurfaceFlinger | grep -F activeMode
for cycle in $(seq 1 8); do
  for hz in 60 120; do
    adb -s "$SERIAL" shell su -c "settings put system peak_refresh_rate $hz; settings put system min_refresh_rate $hz"
    sleep 2
    adb -s "$SERIAL" shell dumpsys SurfaceFlinger | grep -F activeMode
  done
done
```

Also reproduce the rapid Gallery Live Photo start/stop workload that caused six switches in about 20 seconds on boot-45. Observe the panel continuously while swiping. Afterward collect the kernel log without clearing it:

```sh
adb -s "$SERIAL" shell su -c dmesg > boot46-dmesg-after.txt
grep -nE 'FX3 S6E3HC3 seamless switch|Command transfer failed|0xf08000|PANEL_DEAD|FIFO underflow|backlight changed: .* -> 0' boot46-dmesg-after.txt
adb -s "$SERIAL" shell dumpsys SurfaceFlinger | grep -F activeMode
```

Acceptance requires all 16 controlled transitions and the Gallery workload to reach the requested `activeMode` at each endpoint, with no visible blank/black interval, garble, or freeze; no new DSI DMA timeout, FIFO underflow (`0xf08000`), or `PANEL_DEAD`; and no backlight-to-zero transition on the successful seamless path. Each successful switch should emit one marker INFO line with both check results. If either precheck fails, confirm that the fail log is followed by the explicit full disable/enable fallback and clean target-mode initialization; stop after the first unexpected failure and preserve both captures. This first hardware acceptance is also where to determine whether the initial 120→60 transition is still problematic.

Restore the previous refresh settings saved above after testing. If recovery is needed, verify the known-good boot-45 image from its sibling directory, then restore it through fastboot:

```sh
(cd ../boot45-res-guard-refresh && sha256sum -c SHA256SUMS)
fastboot -s "$SERIAL" flash boot ../boot45-res-guard-refresh/boot-integrated-45-res-guard-refresh.img
fastboot -s "$SERIAL" reboot
```

## Residual risks and incomplete requirements

- Seamless behavior, no-black-screen behavior, FIFO/DMA stability, and the Live Photo workload are unverified until the coordinator runs the device acceptance above. The first 120→60 transition may still fail.
- The checks execute while the DSI `display_lock` is held. A timed-out `TX_COMPLETE` wait can extend lock hold time; a failed check then deliberately pays the full panel disable/enable cost. The boot-41 incident held the lock for 11.22 seconds, and boot-44 recovery measured roughly 406-487 ms of black. This candidate has no live timing measurement yet.
- The fallback implementation is compile- and pack-validated only. Its panel/controller power sequencing must be confirmed on the device before considering the candidate accepted.
- The candidate includes the preserved `0012` FHD+/QHD+ 8 ms guard, but resolution-switch behavior and SDE buffer sizing were not tested here and remain outside this candidate's acceptance scope.

No requested software/build/packaging deliverable remains incomplete. Hardware acceptance remains pending; do not treat this artifact as a proven seamless fix until that run passes.

# E5ai risks and mitigations

| Risk | Likelihood | Mitigation |
|---|---|---|
| **Hang recurrence through the SDE fatal dump/panic** (REPORT rank 1) | Was about 50% per command-mode commit timeout in E5ag. Low with the guard. | The helper refuses to commit unless evtlog `enable=0` and `panic=0` read back as 0, or the HW-recovery event is registered. Only verified evtlog-off allows B2. The helper holds the DRM fd until 45 s, so no Android/SF commit can interleave. |
| Hang from a cause other than rank 1 (bus stall, unknown) | Unknown, lower | The host keeps a 90 s total budget, every call is time-bounded, and a manual force reset follows. FX3SEL markers persist immediately to reserve5, so the last completed step survives a hang. The conservative `fx3-drm-test-nob2` build removes the idle-exit commit if the reviewer wants zero dead-clock commits. |
| Debugfs write/mount side effects | Low | Only two `u32` debug knobs (logging/panic) change, and they do not affect the display data path. The private mount is detached immediately; the dir is removed. Writes are logged with readback. This is a deliberate departure from the E5ag "no debugfs write" rule, so approval is needed. |
| Recovery-event fallback changes kickoff behavior (`sde_crtc_reset_hw` returns `-EAGAIN`) | Only if debugfs fails | B2 is skipped on this path, and markers record which guard was active. |
| Panel/link damage | Very low | No voltage, PHY timing or DT change. The panel was clocked with wrong or dead link clocks before and still renders in fastboot. A at the native splash mode reduces the mismatch. The B2 dead-clock state equals what R1 sat in for 90 s. |
| Persistent panel corruption (top band) | Possible, cosmetic | Take a baseline photo before the run. If the band persists after the run, do a full power-off (long-press) and check again. Record it; do not iterate on it. |
| Larger dumb buffers (WQHD = about 18.5 MB × 2) fail to allocate | Low | Failure gives `buffer_fail` and no commit. This is safe. |
| ADB loss (no 5.15 ADB) | Medium (unchanged early-ADB path) | Rely on reserve5 markers. The force-reset path and the 90 s budget apply. |
| Stock recovery fails | Low | Same path as every prior run: no flash, temporary `fastboot boot` only. If it lands in fastboot, `fastboot reboot`. Escalate to the user before any slot/vbmeta action. |
| Wrong device selected (the 8T is attached too) | Medium (it happened in E5ag) | Bind the serial and check model/device before `reboot bootloader`. Keep the fastboot serial equal to the ADB serial. |
| Misattributing the outcome | Medium | The helper changes three things at once: guard, mode and B1/B2 split. Mode and clock effects are separated by per-step markers. The guard affects only the error path. |

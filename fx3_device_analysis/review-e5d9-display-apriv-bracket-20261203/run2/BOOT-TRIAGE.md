# M2 boot-completed triage (log-only, from run2/logcat-all.txt 5.9 MB)

## Blocker 1 (gating): system_server SWT via soundtrigger — 1 kill observed
`E Watchdog: **SWT happen **Blocked in handler on main thread (main)
for 69s` → `*** WATCHDOG KILLING SYSTEM PROCESS`. No
`sys.boot_completed=1`; keystore stuck `await_boot_completed`.
Root cause per Neon: no soundcard on display-only image →
getProperties_2_3 -ENODEV → 4 ms retry loop on main thread.
Fix = audio combined image (slices 1-3 running).

## Non-gating crash loops (noise + separate tracks)
- **Camera HAL** (`camera.provider@2.4-service_64`): ~15 SIGABRT +
  respawn (PIDs 8365→9968). Not a core service; init restarts it;
  does not block boot_completed. Likely same 5.15-vs-vendor-HAL
  family (CAMSS). Separate track, lower priority than audio.
- **subsys_daemon**: ~5 SIGABRT, early PIDs (1967…). Abort reason
  not in logcat text (needs .pb tombstone / daemon stderr).
  Plausibly ADSP/PD-related (same family as audio root cause);
  re-evaluate after audio stack lands — may stabilize or need its
  own slice.
- **init second_stage**: 1 SIGABRT at boot (PID 403, uptime 0s);
  system survived; note only.

## Conclusion
Only Blocker 1 gates boot_completed. Camera + subsys loops are
secondary; neither stops init from reaching a completed boot once
the SWT loop clears. Re-triage after the first combined-audio boot.

# Sleep-death classified by on-device heartbeat (2026-12-06)

Boot under test: 5.15 audio candidate, boot_id 06568873-cab4-4a2f-bbb9-2c9637c8505a.
Heartbeat v3 ran from uptime 20.15 s to 1035.97 s (90 lines, 10 s cadence),
then the user rebooted; current stock boot bootreason=reboot.

## What the heartbeat recorded

- At wall 2026-12-05T21:02:13Z (uptime 716.70 s) backlight changed 498 -> 0.
  From then to the last line (uptime 1035.97 s) it stayed 0 for 319 s.
- `susp_ok=0 susp_fail=0` on every line: the kernel never entered suspend.
- No gap between `wall` and `up`; the heartbeat process/system never stalled.
- `hans=restarting` on every line; `cap=80`, `usb=1`, `touch=2` throughout.
- Logcat shows `WindowManager: Sent Transition (#20) ... type = SLEEP` at
  12-06 05:02:06.048 (the screen sleep), and **no WAKE transition** afterward
  in the captured window.

## Conclusion

This is **not** a kernel suspend hang and **not** a kernel crash/panic:
the kernel stayed up, no suspend success/fail, no boot_id change until the
manual reboot. The screen slept normally, then the physical power key did not
produce a framework WAKE transition. The display wake path itself works (an
adb `input keyevent KEYCODE_WAKEUP` woke the device on an earlier boot), so
the leading cause is the **physical key input path** (PON/gpio-keys event
delivery), the same path implicated by the non-working volume keys.

Next: one physical `getevent` capture while pressing power/volume, then fix
the PON/gpio-keys event path if confirmed. Do not classify this as suspend.

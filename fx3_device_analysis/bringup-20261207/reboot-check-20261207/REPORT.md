# "Device died" check after boot-38 (2026-12-07 ~21:33) — it was a deliberate reboot

Reserve5 dump: `/dev/block/sdf17`, 64 MiB, sha256
`fbdae9a3e48984c34715309aa168aaabac4f6132149f27e5b9099dce65985ea4`
(not tracked; this file records the decoded lines).

## Finding

The boot that was running when the phone "died" (slot 0, ts 1332–2083) ends with
a **normal userspace reboot**, not a hang:

```
2077.086  init: Received sys.powerctl='reboot,shell' from pid: 26476 (/system/bin/reboot)
2077.092  init: Entering shutdown mode ... Reboot start, reason: reboot,shell
2077.107  oplus_reboot: create /mnt/vendor/oplusreserve/normal_reboot success!
2078.1    [SHUTDOWN_SPEED]:end close critical services / start umount action
2079.5    UnmountAllApexes end
2079.5    Shutdown service: ... surfaceflinger ... adbd
2079.570  sysrq: Terminate All Tasks        (init's own final step)
```

- `sys.powerctl=reboot,shell` is what `/system/bin/reboot` writes; it is a
  deliberate reboot request from a root shell, not a watchdog/panic.
- No `Kernel panic`, `watchdog`, `hung_task`, `BUG:`, `Oops` anywhere in the
  slot; the shutdown is complete and orderly (`normal_reboot` marker written).
- Current boot confirms boot-38 is intact (`boot` sha `b64e0cb0…`), 120 Hz.

## Likely trigger

At 21:36 the delegated Devin-Neon analysis task created
`/data/local/tmp/fx3/repro_dmesg.txt`, `repro_logcat.txt`, `evtlog_60.txt`,
`evtlog_120.txt`, and its own `display-60hz-garble/logs/` tree. The reboot at
21:33 is consistent with that agent rebooting the phone as part of its own test
procedure (no new boot image was written; sha is still boot-38).

## Conclusion

Not a sleep/hardware hang. The phone was rebooted on purpose; nothing to fix on
the suspend path from this event.

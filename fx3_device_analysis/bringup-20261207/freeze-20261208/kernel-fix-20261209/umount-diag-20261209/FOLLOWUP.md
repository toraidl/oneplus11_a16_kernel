# F1+D1 diagnostic reboot follow-up — 2026-12-09 09:46–09:49 CST

One reviewed reboot run, user-approved. No vendor flash, no s2idle-guard
change, no sensor KSU change. Evidence: `timeline-094735.txt`
(opporeserve5 slot for the boot that ended with this reboot;
meta `bootcount=2203 previous_slot=2 captured=20261209-094735` in
`slot-094735.meta.txt`; slot.bin kept off-git on host).

## F1: verified effective, and `/data` is still busy without it

- New launcher copies the loop to `/dev/fx3-guard-loop.sh` (tmpfs) and runs
  it from there; expansions fixed (`getprop sys.powerctl`,
  `init.svc.vold`, `trap 'exit 0' TERM HUP`). Live check before reboot:
  pid 13429 fd10 -> `/dev/fx3-guard-loop.sh`, no `/data` fd.
- During this shutdown the loop exited on the sys.powerctl check: it does
  **not** appear in init's "Remaining userspace processes" list at
  1626.095s (only init subcontexts + zombies ueventd/servicemanagers/
  sscrpcd/vendor.light-qti remain).
- Yet `/data/user/0` still fails its single umount (1626.116s) and `/data`
  fails 17 retries to the 1627.687s last-resort forced attempt. So the
  guard loop was a real `/data` holder but **not** the persistent one;
  the post-sysrq holder remains kernel-side or a dying task, per the
  Opus analysis. F1 stays (removes a confirmed holder, zero downside);
  backups: device `/data/local/tmp/fx3-guard-loop.sh.bak-20261209-f1` and
  `fx3-guard.sh.bak-20261209-f1` (moved OUT of service.d after capture —
  see lesson below), host copies `*.orig` in this directory.

## D1: failed to dump (design flaw found)

- Diag runner pid 13433 logged only `FX3_UMNT_DIAG: start` (1590.579s).
  At 1624.881s init's untracked-process SIGKILL sweep killed it (state Z,
  with its sleep child) — **42 ms before** vold ended (1624.923s).
  The `trap '' TERM` is irrelevant: init's shutdown SIGKILL/cgroup sweep
  reaches untracked KSU daemons regardless, before vold stop.
- Lesson for a revised D1: trigger immediately on `sys.powerctl` (not on
  vold stop), and dump only the fast subset (single
  `grep -l dm-13 /proc/[0-9]*/mountinfo` + those pids' `/data` fds)
  inside the ~1.5 s window before the SIGKILL sweep. Or go straight to
  D2 (oplus_kmsg_wb reboot notifier + initcall_debug) for the
  post-umount stall, which D1 cannot survive to observe anyway.

## Hang reproduced on this reboot

- 1621.523s `reboot,shell`; clean-shutdown deadline ~1627.5s; last-resort
  1627.663s (`sysrq: Kill All Tasks`), forced umount still EBUSY
  1627.687s, `sync() after umount` / `end umount action` 1627.688s is the
  last **active** slot line. User reported black screen, keys
  unresponsive, and force-restarted during the hang.
- Next kernel t=0 ≈ 09:47:23 CST (uptime 81s at 09:48:44); gap from
  end-umount ≈ 57 s (shorter than the previous ~105 s; user force-restart
  confounds exact hung-task/panic timing). Still inferred, not proven.
- Note: timeline lines after 1627.688s (mhi_sat probe spam, DSI FIFO
  underflow at 1912–2060s) are **stale bytes from the previous occupant
  of this slot**, not part of this boot — do not cite them.

## Cleanup and device release

- Removed one-shot D1: launcher + run scripts deleted from device
  (repo copies retained here), diag runner killed.
- Removed duplicate old-path guard loop: the `.bak` file left in
  `service.d/` was being executed at boot (KSU runs every file there),
  launching the loop from `/data` again (pid 1843). Backup moved to
  `/data/local/tmp/`, old loop terminated. **Lesson: never leave
  backups inside `service.d/`.**
- Final state (~09:49 CST): single guard loop pid 2632 from
  `/dev/fx3-guard-loop.sh` (fd10 -> /dev), hung_task_panic=1 /
  timeout=60 armed, `fx3_s2idle_guard` wake_lock untouched and holding,
  no diag processes. Device is **free for other threads' read-only
  adb work** from this point; no further reboot/flash planned here.
- Rollback F1: restore the two `.bak-20261209-f1` files (loop to
  `/data/local/tmp/fx3-guard-loop.sh`, launcher to
  `/data/adb/service.d/fx3-guard.sh`) and reboot; /dev copy is tmpfs.

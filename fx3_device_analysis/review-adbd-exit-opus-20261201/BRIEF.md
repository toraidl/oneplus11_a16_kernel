# BRIEF — adbd exit(1) root cause (offline)

OFFLINE ANALYSIS ONLY. Device is disconnected. Do not flash, do not push/merge, do not spawn subagents.
Work in /home/bruce/kernel_build. Write only inside this directory:
`fx3_device_analysis/review-adbd-exit-opus-20261201/` (REPORT.md + patch).

## Mission

On a OnePlus Find X3 (PEDM00, SM8250) running a custom Linux 5.15 kernel with the stock
Android 12 (ColorOS 12) userspace, our early-ADB helper now passes all of its own stages,
builds the USB gadget, mounts FunctionFS, forks the stock adbd, and then **adbd itself exits
with status 1** (clean exit, `wait_status=0x100`) about 93 ms after `execve`. The host never
sees an ADB transport. Nail the root cause offline and produce the minimal fix plus a
single-run diagnostic plan for tonight on a second PEDM00 over USB.

## Proven r44 evidence

Image `97483eae3a9a977decff4dc9463e79a4e3c065f664e33a960a445ab61c68e3af`.
Read `evidence/r44-fx3adb.txt` and `evidence/r44-reserve5-log.txt`.

Helper timeline (reserve5):
- `probe_fsopen/fsconfig/fsmount` OK (detached procfs via new mount API).
- `switch_root errno=0 old_dev=2 pid1_dev=65024 inode=59 type=erofs` at 1.845 s.
- `pid1_fchdir/pid1_chroot/pid1_chdir` OK; `/system/bin/init` and `/bin/init` OK.
- `android_path` all five paths become 0; `bootstrap_ns self=4026531841 pid1=4026531841`.
- `diagnostic_namespace` unshare/private; `private_path` all 0; `property_init`; `android_ready` 3.153 s.
- gates `ro.adb.secure=1`, `ro.secure=1`, `ro.debuggable=0` pass.
- `/data` tmpfs, `/data/misc/adb/adb_keys` 0644, FFS `/dev/usb-ffs/adb` + `ep0`, gadget attributes OK.
- `adbd_fork` 3.157 s; `daemon_auth_socket /dev/socket/adbd (private FD)`; `adbd_exec_begin` 3.164 s.
- `adbd_exit errno=10 detail=wait_status=0x100` at 3.257 s => adbd exit code 1 after ~93 ms.
- No UDC bind: the helper waits for `sys.usb.ffs.ready=1` and ep1/ep2, which only adbd creates.

The helper source used is `evidence/early-adb-r44.c`. Its `run_daemon()` is adbd's environment:
setpgid, PR_SET_PDEATHSIG, `unshare(CLONE_NEWNS|CLONE_NEWNET)`, tmpfs on `/dev/socket`,
bind a **SOCK_SEQPACKET** AF_UNIX socket at `/dev/socket/adbd`, `listen(4)`, umount
`/dev/socket`, pass fd via `ANDROID_SOCKET_adbd`, write `u:r:adbd:s0` to
`/proc/self/attr/exec`, then
`execve("/apex/com.android.adbd/bin/adbd", {adbd, "--device_banner=device", NULL}, env)`.
The parent mounted FunctionFS at `/dev/usb-ffs/adb` with
`uid=2000,gid=1000,rmode=0770,fmode=0660`; the configfs function is `ffs.fx3adb`; ep0 exists.
`/data` is a private tmpfs (0755, 1m) with `/data/misc/adb/adb_keys` (root:root 0644, the
host's pre-authorized public key). The process is chrooted to PID1's EROFS system-image root
in the **bootstrap** mount namespace (not default), with `/apex`, `/linkerconfig`, `/dev`,
`/proc`, `/sys` verified.

Properties: `ro.adb.secure=1`, `ro.secure=1`, `ro.debuggable=0`; bootloader unlocked
(`ro.boot.verifiedbootstate=orange`, so auth_required=true). Stock adbd has never run on this
5.15 system; keystore2/vold are broken, so no framework auth dialog exists. The key is
pre-provisioned in `/data/misc/adb/adb_keys`.

## AOSP 12 adbd source

Copied in `aosp-adb/`: `main.cpp` (daemon), `auth.cpp`, `usb.cpp`, `watchdog.cpp`, `adb.cpp`,
`transport.cpp`, `services.cpp`, `adb_utils.cpp`, `socket_spec.cpp`, `adb_trace.cpp`,
`libminijail.c` (branch android12-release).

Checked facts:
- `daemon/main.cpp main()` parses `--root_seclabel`, `--device_banner`, `--version`,
  `--logpostfsdata`; the **only `return 1`** in `main()` is the getopt default.
  `--device_banner=device` is a `required_argument` long option and is valid.
- `adbd_main()`: init_transport_registration, adbd_cloexec_auth_socket, properties,
  drop_privileges (minijail: ro.secure=1/ro.debuggable=0 => setgid/setuid AID_SHELL 2000,
  supplementary gids include AID_ADB 1000, caps SETUID|SETGID), watchdog::Initialize,
  adbd_auth_init (detached thread), `access(USB_FFS_ADB_EP0=/dev/usb-ffs/adb/ep0)`, then
  setup_adb only if no USB or explicit port props, `LOG("adbd started")`, init_jdwp,
  fdevent_loop.
- `minijail_enter()` is void and abort()s on failure (SIGABRT), so a minijail failure is not
  exit 1.
- `adb_utils.cpp error_exit()` calls `exit(EXIT_FAILURE)`; no callers were found in the
  fetched daemon files yet. `local_init()` was not in the fetched files either; check
  `adb_listeners.cpp` / `services.cpp` / the real module tree.
- `usb_init()` only starts `usb_ffs_open_thread`, which retries `open_functionfs` every
  second; USB failures are not fatal.
- `adbd_cloexec_auth_socket`/`adbd_auth_init` only log on
  `android_get_control_socket` failure; not obviously fatal.
- libcutils `android_get_control_socket` semantics and bionic linker/libbase/liblog
  exit(1) paths were not verified.

## Questions to settle

1. Enumerate every plausible path from adbd main/adbd_main to a **clean exit status 1** in
   this exact environment: getopt, libbase InitLogging/PLOG, liblog, libcutils
   android_get_control_socket, bionic linker (verify whether it uses `_exit(127)`), minijail
   (abort), the detached auth thread, usb_init, setup_adb/local_init, and any `error_exit`
   reachable from the daemon path. Rank by likelihood.
2. Evaluate **SOCK_SEQPACKET vs SOCK_STREAM**: stock adbd service socket is normally a
   stream socket; the helper passes a seqpacket socket. Does adbd/libcutils reject or
   mishandle it in a way that exits 1? Does adbd ever call `error_exit` on a socket-spec or
   listen failure? Would adbd fall back to TCP 5555 if `access(/dev/usb-ffs/adb/ep0)` fails
   after setuid to 2000, and would local_init/setup_mdns then exit 1 inside the helper's
   unshared network namespace?
3. Check FunctionFS mount semantics in `f_fs.c` (5.15): default root mode is
   `S_IFDIR|0500`; the helper passes `rmode=0770/fmode=0660` with uid=2000/gid=1000.
   Confirm the FFS root directory and ep0 are traversable/openable by adbd after it drops
   to uid 2000, and whether `access(USB_FFS_ADB_EP0, F_OK)` could fail.
4. Check the pre-provisioned key path: adbd runs as shell (2000) after drop_privileges;
   `/data` is tmpfs 0755 root:root, `/data/misc`, `/data/misc/adb` 0755 root:root,
   `adb_keys` 0644 root:root. Does adbd's auth code require different ownership/mode/
   SELinux label, or try to open the file read-write? Could that produce exit 1 (vs a
   logged auth failure)?
5. If the source alone cannot distinguish, design the smallest r45 patch to capture adbd's
   stderr/stdout into kmsg (fd 17), plus a preflight `adbd --version` fork with status
   logging, plus any concrete safe fixes that can be included in the same image. The next
   run is tonight on another PEDM00 over USB, one reviewed run; it must answer as much as
   possible in one boot and must not risk the boot.

## Deliverable

Write `REPORT.md` with:
- Root cause or a decision tree with exact source references; state what remains uncertain.
- A unified-diff patch against `evidence/early-adb-r44.c` (build uses
  `review-early-adb-sol-20261201/build-offline.sh` with the host public key and pinned r39
  kernel/DTB/cmdline; keep gadget/auth/UDC gates).
- Expected FX3ADB event sequence for a successful r45 and the exact events/errnos that
  distinguish each hypothesis.
- One-run plan for tonight on a second PEDM00 (serial may differ from `7f95dee9`): host and
  reserve5 captures, and how to prove authenticated ADB (`adb devices -l` = device,
  `adb shell id`, `uname -r` = 5.15) during the window.
- Risks and rollback. No pre-switch_root attached mounts; do not weaken auth; no unbounded
  retries.
Self-contained and buildable without further questions.

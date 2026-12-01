# Find X3 early ADB readiness review

**Recommendation.** Retain the wrapper and shared bootstrap namespace through Android readiness. Create a detached procfs before the wrapper ack, pin PID 1's EROFS root through that descriptor after the root switch, chroot the helper, and wait for all five readiness paths there. Clone and privatize the mount namespace only after readiness. This change needs one separately authorized diagnostic boot. r43 was built and remains untested.

## What the boots establish

| Run | Root switch | Second stage | APEX init.rc parsed | Linker config generated | Helper |
|---|---:|---:|---:|---:|---|
| [r39](/home/bruce/kernel_build/fx3_device_analysis/e4f-r39-run-20261201T090941Z/tail-parse/reserve5-log.txt) | — | — | 3.358 s | 3.469 s | Baseline without early ADB |
| [r40](/home/bruce/kernel_build/fx3_device_analysis/e4f-r40-run-20261201T092721Z/tail-parse/reserve5-log.txt) | 1.843 s | 2.065 s | 3.384 s | 3.494 s | Private proc mounted at `/sys`. Init-path timeout at 20.056 s |
| [r41](/home/bruce/kernel_build/fx3_device_analysis/e4f-r41-run-20261201T093344Z/tail-parse/reserve5-log.txt) | 1.786 s | 2.000 s | 3.158 s | 3.268 s | Same private proc. Both init spellings failed to satisfy the gate. Timeout at 20.107 s |
| [r42](/home/bruce/kernel_build/fx3_device_analysis/e4f-r42-run-20261201T093814Z/tail-parse/reserve5-log.txt) | 1.777 s | 1.986 s | 3.208 s | 3.332 s | Global proc strategy announced at 0.792 s. Init gate timed out at 20.112 s |

The root-switch timestamp marks entry to Android's `SwitchRoot`. Second-stage startup confirms it completed. r42 specifically records EROFS dm-0 mounted at the old `/system` immediately before the switch. None of these helper runs reached `android_ready`, created its gadget, or demonstrated a transport. Heartbeat durations of 101.6, 120.8, 43.8, and 38.1 s respectively establish the available observation window. They do not establish why it varied.

### r42. The helper lost its absolute proc path

The wrapper clones with `SIGCHLD` alone. Child and parent share the mount namespace and hold separate `fs_struct` root and cwd values. Android moves `/proc` and the other first-stage mounts to the system mount, moves that mount over the old root, and calls `chroot(".")`. The child's previous root remains a reference to the old **mount plus dentry**. No `pivot_root` occurs. [Wrapper insertion](/home/bruce/kernel_build/fx3_device_analysis/review-early-adb-sol-20261201/wrapper-addition.c), [Android SwitchRoot](/home/bruce/kernel_build/fx3_device_analysis/review-e4f-log-matrix-20261130/aosp-src/system-core/init/switch_root.cpp:72), [Linux chroot](/home/bruce/kernel_build/fx3_device_analysis/review-dwc3-iommu-sol-20261201/r38-build/kernel/fs/open.c:533).

On 5.15.197, `path_init()` starts an absolute lookup with `nd_jump_root()`. It copies the caller's root path and starts walking components. It does not traverse an overmount on that starting path. `walk_component()` and `step_into()` run mount traversal on the **resolved child**. The moved proc mount is no longer a child of the caller's old root mount. Before ramdisk cleanup, lookup may still find an empty old `/proc` directory, with `1` missing. Cleanup may remove the directory itself. The r42 marker reports the chosen strategy and performs no successful proc lookup. Its timeout errno cannot distinguish these two points of failure. Changing only the suffix of `/proc/1/root/…`, as r43 does, leaves this failure in place. [Linux pathname start](/home/bruce/kernel_build/fx3_device_analysis/review-dwc3-iommu-sol-20261201/r38-build/kernel/fs/namei.c:2332), [root jump](/home/bruce/kernel_build/fx3_device_analysis/review-dwc3-iommu-sol-20261201/r38-build/kernel/fs/namei.c:953), [mount traversal](/home/bruce/kernel_build/fx3_device_analysis/review-dwc3-iommu-sol-20261201/r38-build/kernel/fs/namei.c:1326), [ramdisk cleanup](/home/bruce/kernel_build/fx3_device_analysis/review-e4f-log-matrix-20261130/aosp-src/system-core/init/first_stage_init.cpp:365).

### r40/r41. The private proc failure is unresolved

A successful private proc mount should survive the separate Android namespace's switch. A mount namespace clone alone keeps the active PID namespace, and procfs uses the caller's active PID namespace. `proc_root_link()` takes PID 1's actual `struct path`, with its vfsmount. `proc_pid_get_link()` checks `ptrace_may_access(PTRACE_MODE_READ_FSCREDS)` then calls `nd_jump_link()`. That function has no same-mount-namespace check for a normal lookup. Scoped and no-magic-link lookups are explicitly restricted. A normal access lookup can walk the target mount. A relative symlink continues from the containing directory. An **absolute** symlink in the suffix restarts from the helper's previous root and can yield ENOENT even after a successful proc magic jump. Checking executability or existence of an init spelling from that view was unnecessary. The second-stage exec supplies evidence for `/system/bin/init` in PID 1's view. Stock su's SELinux-denied stat at `/bin/init` does not establish its usability from this helper. [Proc context](/home/bruce/kernel_build/fx3_device_analysis/review-dwc3-iommu-sol-20261201/r38-build/kernel/fs/proc/root.c:247), [PID root](/home/bruce/kernel_build/fx3_device_analysis/review-dwc3-iommu-sol-20261201/r38-build/kernel/fs/proc/base.c:210), [proc magic link](/home/bruce/kernel_build/fx3_device_analysis/review-dwc3-iommu-sol-20261201/r38-build/kernel/fs/proc/base.c:1803), [namei magic jump](/home/bruce/kernel_build/fx3_device_analysis/review-dwc3-iommu-sol-20261201/r38-build/kernel/fs/namei.c:989), [absolute symlink](/home/bruce/kernel_build/fx3_device_analysis/review-dwc3-iommu-sol-20261201/r38-build/kernel/fs/namei.c:1791).

r40 reports one composite lookup and r41 one combined marker and errno. Neither separates access to the proc mount, PID directory, root magic link, or individual suffixes. An ordinary ptrace denial at the magic link is **EACCES**. A proc mount with `hidepid=2` can instead hide the PID with **ENOENT**. The stock proc mount uses hidepid, but a fresh proc instance defaults to zero and r41's private proc was reported mounted without options. r42's kmsg AVC for the helper explicitly says permissive. That AVC neither proves nor disproves a capability/ptrace denial. The r41 fallback is not explained by mount-namespace separation, and the log has insufficient errno granularity to assign a narrower root cause.

The next capture should resolve `1`, readlink and open `1/root` separately, report the pinned filesystem identity, and compare the original composite init paths with direct chroot-relative paths. If `1` succeeds and root readlink/open return EACCES, inspect the ptrace FSCREDS, effective capabilities and AVC. If both root operations succeed and only the composite init path fails, inspect component-level symlinks and compare the direct lookup. If the PID directory is absent on the default proc instance, check PID namespace selection and process lifetime. A successful detached-proc run will not retroactively prove which of these applied to r41. [Proc PID visibility](/home/bruce/kernel_build/fx3_device_analysis/review-dwc3-iommu-sol-20261201/r38-build/kernel/fs/proc/base.c:748).

## Mount choice and readiness

- Old rootfs is backed by ramfs or tmpfs and the overmount does not make it read-only. Given the pinned old root and ordinary path lookup, a new child directory can be created there if permissions allow. A pathname mkdir plus mount would still mutate the initial namespace, need safe ordering against ramdisk cleanup, and need explicit removal if mounted. An absolute `/proc` disappearance may occur between moving child mounts and changing PID 1's root. Early absence also means first stage has not mounted proc yet. A readlink string of `/` can describe either root, and mountinfo's root field alone is ambiguous. A settle timer cannot certify cleanup. [Rootfs implementation](/home/bruce/kernel_build/fx3_device_analysis/review-dwc3-iommu-sol-20261201/r38-build/kernel/init/do_mounts.c:652), [FreeRamdisk traversal](/home/bruce/kernel_build/fx3_device_analysis/review-e4f-log-matrix-20261130/aosp-src/system-core/init/first_stage_init.cpp:60).
- A named old-root mount would have to wait until after the cleanup call, which precedes exec of system init for SELinux setup. A mount made after completion would stay under the old root with no path in PID 1's system view and no retroactive `SwitchRoot` action. The expected recursive shared-mount operation starts at the new Android root, so it would not include this sibling old-root mount. This ordering and topology are unnecessary dependencies. Use `fsopen("proc")`, `fsconfig(FSCONFIG_CMD_CREATE)`, and `fsmount()` once, with no `move_mount()`. The resulting O_PATH fd holds an anonymous mount namespace and cannot appear in Android's mount listing or its cleanup traversal. The fallback if any syscall fails is to ack the wrapper and exit the helper. [Linux fsmount](/home/bruce/kernel_build/fx3_device_analysis/review-dwc3-iommu-sol-20261201/r38-build/kernel/fs/namespace.c:3633), [arm64 syscall declarations](/home/bruce/kernel_build/fx3_device_analysis/review-dwc3-iommu-sol-20261201/r38-build/kernel/include/uapi/asm-generic/unistd.h:837).
- The readiness signal is a pinned PID 1 root whose filesystem is EROFS and whose device differs from the helper's original root. This is specific to the pinned PEDM00 normal boot, where dm-0 is EROFS. It fires only after PID 1 changes its fs root, including if both root readlinks print `/`. There is no delay after detection. Closing the detached proc fd drops the temporary mount. Chroot to the pinned fd and wait **inside** that tree so all absolute links use the Android root.
- Remain in the original namespace during the readiness wait. AOSP's default-namespace detour is conditional on updatable APEX and non-recovery boot, then init returns to bootstrap. Both `/apex` and `/linkerconfig` use private propagation in that split. The existing logs show bootstrap APEX and linker progress, and r42 shows the property setup acting at about 2.04 s. Exact file and UDC accessibility still require five direct checks. At readiness, compare PID 1 and self namespace IDs via the detached proc instance. A mismatch waits within the same budget, then fails closed. The shared-namespace route needs no `setns`. After `unshare(CLONE_NEWNS)`, `copy_mnt_ns()` remaps root/cwd to copied vfsmounts. Recursively privatize before any downstream mounts and recheck all five paths in the copy. [AOSP mount namespace setup](https://raw.githubusercontent.com/aosp-mirror/platform_system_core/android12-release/init/mount_namespace.cpp), [Linux mount namespace copy](/home/bruce/kernel_build/fx3_device_analysis/review-dwc3-iommu-sol-20261201/r38-build/kernel/fs/namespace.c:3449).

## Exact patch against the current helper

The wrapper still receives its normal ack even when the detached mount setup fails. The fd is close-on-exec and explicitly closed before unshare. Per-path readiness events are emitted only when the result changes, with a full snapshot on timeout and after unshare.

```diff
--- a/early-adb.c
+++ b/early-adb.c
@@ -2,6 +2,8 @@
 #include <dirent.h>
 #include <errno.h>
 #include <fcntl.h>
+#include <linux/magic.h>
+#include <linux/mount.h>
 #include <sched.h>
 #include <signal.h>
 #include <stdarg.h>
@@ -14,6 +16,8 @@
 #include <sys/prctl.h>
 #include <sys/socket.h>
 #include <sys/stat.h>
+#include <sys/statfs.h>
+#include <sys/syscall.h>
 #include <sys/system_properties.h>
 #include <sys/un.h>
 #include <sys/wait.h>
@@ -168,52 +172,195 @@
     }
 }
 
+static int detached_proc(void)
+{
+    int fs = syscall(SYS_fsopen, "proc", FSOPEN_CLOEXEC);
+    note("probe_fsopen", fs < 0 ? errno : 0, "proc");
+    if (fs < 0)
+        return -1;
+
+    int rc = syscall(SYS_fsconfig, fs, FSCONFIG_CMD_CREATE, NULL, NULL, 0);
+    note("probe_fsconfig", rc < 0 ? errno : 0, "create proc");
+    int proc = -1;
+    if (rc == 0) {
+        proc = syscall(SYS_fsmount, fs, FSMOUNT_CLOEXEC,
+                       MOUNT_ATTR_NOSUID | MOUNT_ATTR_NODEV | MOUNT_ATTR_NOEXEC);
+        note("probe_fsmount", proc < 0 ? errno : 0, "detached proc");
+    }
+    close(fs);
+    return proc;
+}
+
+static void log_root_link(int dir, const char *path, const char *view)
+{
+    char value[256], detail[320];
+    ssize_t size = readlinkat(dir, path, value, sizeof(value) - 1);
+    int error = size < 0 ? errno : 0;
+    value[size < 0 ? 0 : size] = 0;
+    snprintf(detail, sizeof(detail), "%s %s -> %s", view, path, value);
+    note("root_link", error, detail);
+}
+
+static void log_init_paths(int dir, const char *first, const char *second)
+{
+    int rc = faccessat(dir, first, R_OK, 0);
+    note("init_path", rc < 0 ? errno : 0, first);
+    rc = faccessat(dir, second, R_OK, 0);
+    note("init_path", rc < 0 ? errno : 0, second);
+}
+
+static int probe_pid1_root(int proc, dev_t old_dev, int *root)
+{
+    int fd = openat(proc, "1/root", O_PATH | O_DIRECTORY | O_CLOEXEC);
+    if (fd < 0)
+        return errno;
+    struct stat st;
+    struct statfs fs;
+    int error = 0;
+    if (fstat(fd, &st) < 0 || fstatfs(fd, &fs) < 0)
+        error = errno;
+    else if (st.st_dev == old_dev ||
+             (unsigned long)fs.f_type != EROFS_SUPER_MAGIC_V1)
+        error = EAGAIN;
+    if (error) {
+        close(fd);
+        return error;
+    }
+    char detail[128];
+    snprintf(detail, sizeof(detail), "old_dev=%llu pid1_dev=%llu inode=%llu type=erofs",
+             (unsigned long long)old_dev, (unsigned long long)st.st_dev,
+             (unsigned long long)st.st_ino);
+    note("switch_root", 0, detail);
+    *root = fd;
+    return 0;
+}
+
+static int check_bootstrap_namespace(int proc)
+{
+    struct stat self, init;
+    if (fstatat(proc, "self/ns/mnt", &self, 0) < 0) {
+        int error = errno;
+        note("bootstrap_ns_lookup", error, "self/ns/mnt");
+        return error;
+    }
+    if (fstatat(proc, "1/ns/mnt", &init, 0) < 0) {
+        int error = errno;
+        note("bootstrap_ns_lookup", error, "1/ns/mnt");
+        return error;
+    }
+    int error = self.st_dev != init.st_dev || self.st_ino != init.st_ino ? EXDEV : 0;
+    char detail[96];
+    snprintf(detail, sizeof(detail), "self=%llu pid1=%llu",
+             (unsigned long long)self.st_ino, (unsigned long long)init.st_ino);
+    note("bootstrap_ns", error, detail);
+    return error;
+}
+
+static const struct {
+    const char *path;
+    int mode;
+} readiness[] = {
+    {ADBD, X_OK},
+    {"/apex/com.android.runtime/bin/linker64", X_OK},
+    {"/linkerconfig/ld.config.txt", R_OK},
+    {UDC_STATE, R_OK},
+    {"/dev/__properties__/property_info", R_OK},
+};
+
+static bool check_readiness(int *previous, const char *event)
+{
+    bool ready = true;
+    for (size_t i = 0; i < sizeof(readiness) / sizeof(readiness[0]); ++i) {
+        int rc = access(readiness[i].path, readiness[i].mode);
+        int error = rc < 0 ? errno : 0;
+        if (!previous || previous[i] != error)
+            note(event, error, readiness[i].path);
+        if (previous)
+            previous[i] = error;
+        if (error)
+            ready = false;
+    }
+    return ready;
+}
+
 static void wait_for_android(void)
 {
     signal(SIGPIPE, SIG_IGN);
+    int proc = detached_proc();
     ssize_t ack = TEMP_FAILURE_RETRY(write(18, "P", 1));
     if (ack != 1)
         stop("probe_ack", ack < 0 ? errno : EIO, "wrapper pipe");
     close(18);
+    if (proc < 0)
+        stop("proc_probe_unavailable", EIO, "see probe syscall errno");
+
     long deadline = seconds() + 20;
-    int root = -1;
-    note("probe_global_proc", 0, "/proc");
+    struct stat old;
+    checked(stat("/", &old), "old_root", "/");
+    log_root_link(proc, "self/root", "detached");
+    log_root_link(proc, "1/root", "detached");
+    int root = -1, prev_global = -1, prev_root = -1;
     for (;;) {
-        const char *conditions[] = {
-            "/proc/1/root" ADBD,
-            "/proc/1/root/apex/com.android.runtime/bin/linker64",
-            "/proc/1/root/linkerconfig/ld.config.txt",
-            "/proc/1/root" UDC_STATE,
-            "/proc/1/root/dev/__properties__/property_info",
-        };
-        size_t idx;
-        for (idx = 0; idx < sizeof(conditions) / sizeof(conditions[0]); ++idx)
-            if (access(conditions[idx], R_OK))
+        int rc = access("/proc/1", F_OK);
+        int global_error = rc < 0 ? errno : 0;
+        if (global_error != prev_global) {
+            note("global_proc_pid", global_error, "/proc/1");
+            log_root_link(AT_FDCWD, "/proc/self/root", "global");
+            log_root_link(AT_FDCWD, "/proc/1/root", "global");
+            prev_global = global_error;
+        }
+        int error = probe_pid1_root(proc, old.st_dev, &root);
+        if (error != prev_root) {
+            note("pid1_root_probe", error, "open/stat/fs-type via detached proc");
+            rc = faccessat(proc, "1", F_OK, 0);
+            note("detached_proc_pid", rc < 0 ? errno : 0, "1");
+            log_root_link(proc, "1/root", "detached");
+            prev_root = error;
+        }
+        if (!error)
+            break;
+        if (seconds() >= deadline)
+            stop("switch_root_timeout", error, "PID1 EROFS root required");
+        poll_delay();
+    }
+
+    log_root_link(proc, "self/root", "detached before chroot");
+    log_init_paths(proc, "1/root/system/bin/init", "1/root/bin/init");
+    checked(fchdir(root), "pid1_fchdir", "pinned EROFS root");
+    checked(chroot("."), "pid1_chroot", "pinned EROFS root");
+    checked(chdir("/"), "pid1_chdir", "/");
+    close(root);
+    log_root_link(AT_FDCWD, "/proc/self/root", "global after chroot");
+    log_root_link(AT_FDCWD, "/proc/1/root", "global after chroot");
+    log_init_paths(AT_FDCWD, "/system/bin/init", "/bin/init");
+
+    int previous[sizeof(readiness) / sizeof(readiness[0])];
+    for (size_t i = 0; i < sizeof(previous) / sizeof(previous[0]); ++i)
+        previous[i] = -1;
+    int ns_error = 0;
+    for (;;) {
+        if (check_readiness(previous, "android_path")) {
+            ns_error = check_bootstrap_namespace(proc);
+            if (!ns_error)
                 break;
-        if (idx == sizeof(conditions) / sizeof(conditions[0])) {
-            root = open("/proc/1/root", O_PATH | O_DIRECTORY | O_CLOEXEC);
-            if (root < 0)
-                stop("pid1_root", errno, "/proc/1/root");
-            break;
-        }
-        if (seconds() >= deadline)
-            stop("android_wait_timeout", errno, conditions[idx]);
+        }
+        if (seconds() >= deadline) {
+            check_readiness(NULL, "android_path_final");
+            check_bootstrap_namespace(proc);
+            stop("android_wait_timeout", ns_error ? ns_error : ETIMEDOUT,
+                 "see final paths and bootstrap namespace");
+        }
         poll_delay();
     }
-    int ns = open("/proc/1/ns/mnt", O_RDONLY | O_CLOEXEC);
-    checked(ns, "pid1_mountns", "/proc/1/ns/mnt");
-    checked(setns(ns, CLONE_NEWNS), "pid1_setns", "mount");
-    close(ns);
-    checked(fchdir(root), "pid1_root", "fchdir");
-    checked(chroot("."), "pid1_root", "chroot");
-    close(root);
-    checked(chdir("/"), "pid1_root", "chdir");
+    close(proc);
+    note("probe_proc_closed", 0, "detached proc");
+
     checked(unshare(CLONE_NEWNS), "diagnostic_namespace", "unshare");
     checked(mount(NULL, "/", NULL, MS_REC | MS_PRIVATE, NULL),
             "diagnostic_namespace", "private");
+    if (!check_readiness(NULL, "private_path"))
+        stop("namespace_visibility", EIO, "see private_path");
     checked(__system_properties_init(), "property_init", "/dev/__properties__");
-    if (access(ADBD, X_OK) || access(UDC_STATE, R_OK))
-        stop("namespace_visibility", errno, ADBD " or " UDC_STATE);
     note("android_ready", 0, "PID1 root, APEX, linkerconfig and UDC");
 }
 
```

## Reserve5 acceptance and failure interpretation

| Order | Expected FX3ADB events | What a deviation establishes |
|---|---|---|
| 1 | `start → probe_fsopen → probe_fsconfig → probe_fsmount`, all zero, and wrapper `EARLY_ADB_PROBE_ACK` succeeds | `ENOSYS` identifies a missing syscall. `EPERM/EACCES` identifies an authorization failure at that syscall. `EINVAL/EOPNOTSUPP` points to the mount configuration/API or vendor divergence. `proc_probe_unavailable` terminates before the gadget. No mkdir, attached mount, or helper unshare occurs here. |
| 2 | Initial detached `root_link` and `detached_proc_pid`. A brief `pid1_root_probe errno=11` is normal while PID 1 uses the old root. `global_proc_pid` may show 0 then 2, or the short 0 interval may be missed. | `switch_root_timeout errno=11` means no sampled PID 1 root matched the expected filesystem/device transition. `errno=2` at the detached PID directory points to proc visibility/task lookup. `errno=13` with a visible PID and matching `root_link errno=13` isolates root link authorization. `errno=2` after a visible PID calls for comparing the link result with task/root lifetime. |
| 3 | `switch_root errno=0`, `pid1_root_probe errno=0`, before/after root links and init-path diagnostics, `pid1_fchdir → pid1_chroot → pid1_chdir` all zero | A failure identifies the exact entry syscall. `EPERM/EACCES` points to capabilities or path/LSM permission. An apparent `/` before and after is normal. Use the device transition and direct paths. `init_path` is evidence and never gates continuation. |
| 4 | `android_path` records five paths, with errors becoming zero. `bootstrap_ns errno=0` with equal inode IDs, then `probe_proc_closed` | `android_wait_timeout` carries the final five independent results. ENOENT for APEX or linker files points to missing paths or broken links in the bootstrap view. EACCES for a binary can also mean a noexec mount. UDC ENOENT isolates controller availability from APEX activation. Property-info ENOENT isolates property area availability. For namespace mismatch, `bootstrap_ns errno=18` reports both inode IDs. |
| 5 | `diagnostic_namespace` unshare/private, all five `private_path` results zero, `property_init → android_ready` | Unshare/private failure halts before additional mounts. `namespace_visibility` with a failing `private_path` isolates loss at namespace copy or a concurrent mount change. Property initialization can still fail even when property_info exists. |
| 6 | Existing auth/security gates pass, then private key and gadget setup, `adbd_fork`, `daemon_auth_socket`, `adbd_exec_begin`, `ffs_ready → ffs_link → udc_bound`, UDC state changes | Existing `usb_owner` can terminate and must be honored. `adbd_exec_begin` is emitted before exec. A later `adbd_exec` errno or `adbd_exit` identifies exec/runtime failure. `ffs_ready_timeout` distinguishes endpoints from the property. `udc_bound` validates binding only. |

The proposed run has one 20-second root/readiness budget from ack, with 100 ms sampling and second-granularity timing inherited from the helper. If ready, it follows the existing 8-second FFS wait and up-to-85-second ownership window. The short r41/r42 lifetimes mean the advertised window may end with a reboot before the helper's timer expires. With separate authorization, capture host USB and ADB state during the existing window for the exact serial and approved public key. Require `adb devices -l` to report `device` and `adb -s SERIAL shell id` to show the shell UID. `unauthorized` is transport without authentication. Reserve5 can diagnose helper startup and custody, but does not prove host authentication on its own.

Before approving that single boot, pin the candidate image/helper and verify the unchanged kernel, wrapper insertion, boot args, and actual approved public key fingerprint. Preserve the first reserve5 capture and host observations plus stock #155 identity pre/post under the established recovery procedure. On any unexpected exit, reboot, timeout, or owner conflict, retain the STOP marker and the first evidence, then diagnose before any new approval. This report does not clear STOP or authorize a boot. A helper-only rollback is removal of the helper/wrapper insertion in a future reviewed image or staying on the known stock #155 path. Do not add attached mounts before `SwitchRoot`, change stock USB ownership rules, weaken auth, alter boot slots, or repeat a failed run automatically.

## Offline verification

The exact patch was applied to an isolated text copy and compiled and statically linked with the same NDK r28c AArch64 API 35 Clang and flags as the helper builder, using a synthetic compile-only string for the public-key header. ELF readback confirmed AArch64 and absence of PT_INTERP and a dynamic section. The Linux source/configuration and prior reserve5 traces support the design. Detached proc permissions on this image, the exact simultaneous readiness paths, gadget execution and authentication remain device validation items. No boot image was built and no device operations were performed.

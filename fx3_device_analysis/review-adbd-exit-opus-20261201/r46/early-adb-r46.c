#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/magic.h>
#include <linux/mount.h>
#include <sched.h>
#include <signal.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/prctl.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/statfs.h>
#include <sys/syscall.h>
#include <sys/system_properties.h>
#include <sys/un.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#include "host-key.h"

extern int __system_properties_init(void);
#define UDC "a600000.dwc3"
#define UDC_STATE "/sys/class/udc/" UDC "/state"
#define UDC_FUNCTION "/sys/class/udc/" UDC "/function"
#define APEX "/apex/com.android.adbd"
#define ADBD APEX "/bin/adbd"
#define FFS "/dev/usb-ffs"
#define CFG FFS "/config"
#define GADGETS CFG "/usb_gadget"
#define G GADGETS "/fx3_adb"
#define C G "/configs/b.1"
#define F G "/functions/ffs.fx3adb"

static int kmsg = 17;
static pid_t daemon_pid = -1;
static int daemon_out = -1;
static unsigned relayed;
static bool bound, linked, own_gadget;

static void note(const char *event, int error, const char *detail)
{
    dprintf(kmsg, "<5>FX3ADB ev=%s errno=%d detail=%s\n", event, error, detail);
}

static void relay_line(const char *event, char *line, size_t *used)
{
    line[*used] = 0;
    *used = 0;
    if (relayed < 64) {
        ++relayed;
        note(event, 0, line);
    }
}

static void relay(int fd, const char *event)
{
    unsigned char buf[256];
    char line[160];
    size_t used = 0;
    ssize_t n;
    if (fd < 0)
        return;
    while ((n = read(fd, buf, sizeof(buf))) > 0) {
        for (ssize_t i = 0; i < n; ++i) {
            if (buf[i] != '\n')
                line[used++] = buf[i] >= 0x20 && buf[i] < 0x7f ? (char)buf[i] : '?';
            if (used && (buf[i] == '\n' || used == sizeof(line) - 1))
                relay_line(event, line, &used);
        }
    }
    if (used)
        relay_line(event, line, &used);
}

static void describe_status(char *detail, size_t size, int status)
{
    snprintf(detail, size, "wait_status=0x%x exited=%d code=%d signal=%d", status,
             WIFEXITED(status), WIFEXITED(status) ? WEXITSTATUS(status) : -1,
             WIFSIGNALED(status) ? WTERMSIG(status) : 0);
}

static int put(const char *path, const char *buf, size_t len, int flags)
{
    int fd = open(path, O_WRONLY | O_CLOEXEC | flags, 0644);
    if (fd < 0)
        return -1;
    ssize_t n = TEMP_FAILURE_RETRY(write(fd, buf, len));
    int saved = n < 0 ? errno : EIO;
    int rc = close(fd);
    if (n != (ssize_t)len) {
        errno = saved;
        return -1;
    }
    return rc;
}

static void cleanup(void)
{
    if (bound) {
        note("unbind_begin", 0, G "/UDC");
        int rc = put(G "/UDC", "\n", 1, 0);
        note("unbind", rc ? errno : 0, G "/UDC");
    }
    if (daemon_pid > 0) {
        if (kill(-daemon_pid, SIGKILL) < 0)
            kill(daemon_pid, SIGKILL);
        TEMP_FAILURE_RETRY(waitpid(daemon_pid, NULL, 0));
    }
    if (linked && unlink(C "/f1") < 0)
        note("cleanup_unlink", errno, C "/f1");
    if (own_gadget) {
        static const char *const dirs[] = {C "/strings/0x409", C, F,
                                          G "/strings/0x409", G};
        for (size_t i = 0; i < sizeof(dirs) / sizeof(dirs[0]); ++i)
            if (rmdir(dirs[i]) < 0 && errno != ENOENT)
                note("cleanup_rmdir", errno, dirs[i]);
    }
}

static void stop(const char *event, int error, const char *detail)
{
    note(event, error, detail);
    exit(error ? 1 : 0);
}

static void checked(int rc, const char *event, const char *detail)
{
    if (rc < 0)
        stop(event, errno, detail);
    note(event, 0, detail);
}

static long seconds(void)
{
    struct timespec now;
    if (clock_gettime(CLOCK_MONOTONIC, &now))
        stop("clock", errno, "monotonic");
    return now.tv_sec;
}

static void poll_delay(void)
{
    struct timespec delay = {0, 100000000};
    nanosleep(&delay, NULL);
}

static int read_text(const char *path, char *value, size_t size)
{
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    if (fd < 0)
        return -1;
    ssize_t n = TEMP_FAILURE_RETRY(read(fd, value, size - 1));
    int saved = errno;
    close(fd);
    if (n < 0) {
        errno = saved;
        return -1;
    }
    while (n && value[n - 1] == '\n')
        --n;
    value[n] = 0;
    return 0;
}

static void property(const char *name, char value[PROP_VALUE_MAX])
{
    value[0] = 0;
    __system_property_get(name, value);
}

static bool usb_taken(void)
{
    char prop[PROP_VALUE_MAX];
    property("sys.usb.configfs", prop);
    if (*prop && strcmp(prop, "0"))
        return true;
    property("init.svc.adbd", prop);
    return (*prop && strcmp(prop, "stopped")) ||
           !access(GADGETS "/g1", F_OK) || !access(GADGETS "/g2", F_OK);
}

static void require_prop(const char *name, const char *allowed)
{
    char prop[PROP_VALUE_MAX];
    property(name, prop);
    if (strcmp(prop, allowed) != 0)
        stop("property_gate", EPERM, name);
    note("property_gate", 0, name);
}

static void network_gate(void)
{
    char prop[PROP_VALUE_MAX];
    property("service.adb.listen_addrs", prop);
    if (*prop)
        stop("network_gate", EPERM, "service.adb.listen_addrs");
    const char *names[] = {"service.adb.tcp.port", "persist.adb.tcp.port",
                           "persist.adb.tls_server.enable"};
    for (size_t i = 0; i < sizeof(names) / sizeof(names[0]); ++i) {
        property(names[i], prop);
        if (*prop && strcmp(prop, "0") && strcmp(prop, "-1"))
            stop("network_gate", EPERM, names[i]);
    }
}

static int detached_proc(void)
{
    int fs = syscall(SYS_fsopen, "proc", FSOPEN_CLOEXEC);
    note("probe_fsopen", fs < 0 ? errno : 0, "proc");
    if (fs < 0)
        return -1;

    int rc = syscall(SYS_fsconfig, fs, FSCONFIG_CMD_CREATE, NULL, NULL, 0);
    note("probe_fsconfig", rc < 0 ? errno : 0, "create proc");
    int proc = -1;
    if (rc == 0) {
        proc = syscall(SYS_fsmount, fs, FSMOUNT_CLOEXEC,
                       MOUNT_ATTR_NOSUID | MOUNT_ATTR_NODEV | MOUNT_ATTR_NOEXEC);
        note("probe_fsmount", proc < 0 ? errno : 0, "detached proc");
    }
    close(fs);
    return proc;
}

static void log_root_link(int dir, const char *path, const char *view)
{
    char value[256], detail[320];
    ssize_t size = readlinkat(dir, path, value, sizeof(value) - 1);
    int error = size < 0 ? errno : 0;
    value[size < 0 ? 0 : size] = 0;
    snprintf(detail, sizeof(detail), "%s %s -> %s", view, path, value);
    note("root_link", error, detail);
}

static void log_init_paths(int dir, const char *first, const char *second)
{
    int rc = faccessat(dir, first, R_OK, 0);
    note("init_path", rc < 0 ? errno : 0, first);
    rc = faccessat(dir, second, R_OK, 0);
    note("init_path", rc < 0 ? errno : 0, second);
}

static int probe_pid1_root(int proc, dev_t old_dev, int *root)
{
    int fd = openat(proc, "1/root", O_PATH | O_DIRECTORY | O_CLOEXEC);
    if (fd < 0)
        return errno;
    struct stat st;
    struct statfs fs;
    int error = 0;
    if (fstat(fd, &st) < 0 || fstatfs(fd, &fs) < 0)
        error = errno;
    else if (st.st_dev == old_dev ||
             (unsigned long)fs.f_type != EROFS_SUPER_MAGIC_V1)
        error = EAGAIN;
    if (error) {
        close(fd);
        return error;
    }
    char detail[128];
    snprintf(detail, sizeof(detail), "old_dev=%llu pid1_dev=%llu inode=%llu type=erofs",
             (unsigned long long)old_dev, (unsigned long long)st.st_dev,
             (unsigned long long)st.st_ino);
    note("switch_root", 0, detail);
    *root = fd;
    return 0;
}

static int check_bootstrap_namespace(int proc)
{
    struct stat self, init;
    if (fstatat(proc, "self/ns/mnt", &self, 0) < 0) {
        int error = errno;
        note("bootstrap_ns_lookup", error, "self/ns/mnt");
        return error;
    }
    if (fstatat(proc, "1/ns/mnt", &init, 0) < 0) {
        int error = errno;
        note("bootstrap_ns_lookup", error, "1/ns/mnt");
        return error;
    }
    int error = self.st_dev != init.st_dev || self.st_ino != init.st_ino ? EXDEV : 0;
    char detail[96];
    snprintf(detail, sizeof(detail), "self=%llu pid1=%llu",
             (unsigned long long)self.st_ino, (unsigned long long)init.st_ino);
    note("bootstrap_ns", error, detail);
    return error;
}

static const struct {
    const char *path;
    int mode;
} readiness[] = {
    {ADBD, X_OK},
    {"/apex/com.android.runtime/bin/linker64", X_OK},
    {"/linkerconfig/ld.config.txt", R_OK},
    /* Written by perform_apex_config after apexd-bootstrap; the last file linkerconfig writes. */
    {"/linkerconfig/com.android.adbd/ld.config.txt", R_OK},
    {"/linkerconfig/apex.libraries.config.txt", R_OK},
    {UDC_STATE, R_OK},
    {"/dev/__properties__/property_info", R_OK},
};

static bool check_readiness(int *previous, const char *event)
{
    bool ready = true;
    for (size_t i = 0; i < sizeof(readiness) / sizeof(readiness[0]); ++i) {
        int rc = access(readiness[i].path, readiness[i].mode);
        int error = rc < 0 ? errno : 0;
        if (!previous || previous[i] != error)
            note(event, error, readiness[i].path);
        if (previous)
            previous[i] = error;
        if (error)
            ready = false;
    }
    return ready;
}

#include "collector-r46.h"

static void wait_for_android(void)
{
    signal(SIGPIPE, SIG_IGN);
    int proc = detached_proc();
    ssize_t ack = TEMP_FAILURE_RETRY(write(18, "P", 1));
    if (ack != 1)
        stop("probe_ack", ack < 0 ? errno : EIO, "wrapper pipe");
    close(18);
    if (proc < 0)
        stop("proc_probe_unavailable", EIO, "see probe syscall errno");

    long deadline = seconds() + 20;
    struct stat old;
    checked(stat("/", &old), "old_root", "/");
    log_root_link(proc, "self/root", "detached");
    log_root_link(proc, "1/root", "detached");
    int root = -1, prev_global = -1, prev_root = -1;
    for (;;) {
        int rc = access("/proc/1", F_OK);
        int global_error = rc < 0 ? errno : 0;
        if (global_error != prev_global) {
            note("global_proc_pid", global_error, "/proc/1");
            log_root_link(AT_FDCWD, "/proc/self/root", "global");
            log_root_link(AT_FDCWD, "/proc/1/root", "global");
            prev_global = global_error;
        }
        int error = probe_pid1_root(proc, old.st_dev, &root);
        if (error != prev_root) {
            note("pid1_root_probe", error, "open/stat/fs-type via detached proc");
            rc = faccessat(proc, "1", F_OK, 0);
            note("detached_proc_pid", rc < 0 ? errno : 0, "1");
            log_root_link(proc, "1/root", "detached");
            prev_root = error;
        }
        if (!error)
            break;
        if (seconds() >= deadline)
            stop("switch_root_timeout", error, "PID1 EROFS root required");
        poll_delay();
    }

    log_root_link(proc, "self/root", "detached before chroot");
    log_init_paths(proc, "1/root/system/bin/init", "1/root/bin/init");
    checked(fchdir(root), "pid1_fchdir", "pinned EROFS root");
    checked(chroot("."), "pid1_chroot", "pinned EROFS root");
    checked(chdir("/"), "pid1_chdir", "/");
    close(root);
    log_root_link(AT_FDCWD, "/proc/self/root", "global after chroot");
    log_root_link(AT_FDCWD, "/proc/1/root", "global after chroot");
    log_init_paths(AT_FDCWD, "/system/bin/init", "/bin/init");

    int previous[sizeof(readiness) / sizeof(readiness[0])];
    for (size_t i = 0; i < sizeof(previous) / sizeof(previous[0]); ++i)
        previous[i] = -1;
    int ns_error = 0;
    for (;;) {
        if (check_readiness(previous, "android_path")) {
            ns_error = check_bootstrap_namespace(proc);
            if (!ns_error)
                break;
        }
        if (seconds() >= deadline) {
            check_readiness(NULL, "android_path_final");
            check_bootstrap_namespace(proc);
            stop("android_wait_timeout", ns_error ? ns_error : ETIMEDOUT,
                 "see final paths and bootstrap namespace");
        }
        poll_delay();
    }
    close(proc);
    note("probe_proc_closed", 0, "detached proc");

    /* r46: fork the read-only collector while still in PID 1's live
     * mount/pid/net namespaces; the parent's unshare below must not
     * affect it. */
    collector_start();

    checked(unshare(CLONE_NEWNS), "diagnostic_namespace", "unshare");
    checked(mount(NULL, "/", NULL, MS_REC | MS_PRIVATE, NULL),
            "diagnostic_namespace", "private");
    if (!check_readiness(NULL, "private_path"))
        stop("namespace_visibility", EIO, "see private_path");
    checked(__system_properties_init(), "property_init", "/dev/__properties__");
    note("android_ready", 0, "PID1 root, APEX, generated adbd linkerconfig and UDC");
}

static void preflight(void)
{
    int out[2];
    checked(pipe2(out, O_CLOEXEC | O_NONBLOCK), "preflight_pipe", ADBD " --version");
    pid_t pid = fork();
    if (pid < 0)
        stop("preflight_fork", errno, ADBD);
    if (pid == 0) {
        char *const argv[] = {ADBD, "--version", NULL};
        char *const env[] = {"PATH=/system/bin:/system/xbin", "ANDROID_ROOT=/system",
                             "ANDROID_DATA=/data", NULL};
        const char *stage = "preflight_stdio";
        if (setpgid(0, 0) == 0 && dup2(out[1], 1) == 1 && dup2(out[1], 2) == 2) {
            stage = "preflight_setexeccon";
            if (!put("/proc/self/attr/exec", "u:r:adbd:s0", strlen("u:r:adbd:s0") + 1, 0)) {
                stage = "preflight_exec";
                execve(ADBD, argv, env);
            }
        }
        note(stage, errno ? errno : ESRCH, ADBD);
        _exit(127);
    }
    close(out[1]);
    note("preflight_begin", 0, ADBD " --version");
    int status = 0;
    pid_t rc = 0;
    for (int i = 0; i < 30 && !rc; ++i) {
        poll_delay();
        rc = waitpid(pid, &status, WNOHANG);
        relay(out[0], "preflight_out");
    }
    if (rc <= 0) {
        int error = rc < 0 ? errno : ETIMEDOUT;
        kill(-pid, SIGKILL);
        kill(pid, SIGKILL);
        TEMP_FAILURE_RETRY(waitpid(pid, NULL, 0));
        relay(out[0], "preflight_out");
        stop("preflight_timeout", error, ADBD " --version");
    }
    relay(out[0], "preflight_out");
    close(out[0]);
    char detail[96];
    describe_status(detail, sizeof(detail), status);
    if (!WIFEXITED(status) || WEXITSTATUS(status))
        stop("preflight_failed", ENOEXEC, detail);
    note("preflight_status", 0, detail);
}

static void node(const char *path, const char *value)
{
    checked(put(path, value, strlen(value), 0), "attribute", path);
}

static void mkdir_node(const char *path, mode_t mode)
{
    checked(mkdir(path, mode), "mkdir", path);
}

static void build_gadget(void)
{
    if (mkdir(FFS, 0755) && errno != EEXIST)
        stop("ffs_parent", errno, FFS);
    checked(mount("tmpfs", FFS, "tmpfs", MS_NOSUID | MS_NODEV | MS_NOEXEC, "mode=0755"),
            "ffs_parent", FFS);
    mkdir_node(CFG, 0700);
    checked(mount("configfs", CFG, "configfs", MS_NOSUID | MS_NODEV | MS_NOEXEC, NULL),
            "configfs", CFG);
    DIR *dir = opendir(GADGETS);
    if (!dir)
        stop("configfs_gadgets", errno, GADGETS);
    struct dirent *entry;
    for (;;) {
        errno = 0;
        entry = readdir(dir);
        if (!entry) {
            if (errno)
                stop("configfs_readdir", errno, GADGETS);
            break;
        }
        if (strcmp(entry->d_name, ".") && strcmp(entry->d_name, ".."))
            stop("usb_owner", EBUSY, entry->d_name);
    }
    closedir(dir);
    mkdir_node(G, 0700);
    own_gadget = true;
    node(G "/idVendor", "0x22d9");
    node(G "/idProduct", "0x2767");
    node(G "/bcdUSB", "0x0200");
    node(G "/bcdDevice", "0x0400");
    node(G "/max_speed", "high-speed");
    mkdir_node(G "/strings/0x409", 0755);
    char serial[PROP_VALUE_MAX];
    property("ro.serialno", serial);
    if (!*serial)
        stop("serial", ENODATA, "ro.serialno");
    node(G "/strings/0x409/serialnumber", serial);
    node(G "/strings/0x409/manufacturer", "OPPO");
    node(G "/strings/0x409/product", "Find X3 early ADB");
    mkdir_node(C, 0755);
    mkdir_node(C "/strings/0x409", 0755);
    node(C "/strings/0x409/configuration", "adb");
    node(C "/MaxPower", "500");
    mkdir_node(F, 0755);
    mkdir_node(FFS "/adb", 0755);
    checked(mount("fx3adb", FFS "/adb", "functionfs", MS_NOSUID | MS_NODEV | MS_NOEXEC,
                  "uid=2000,gid=1000,rmode=0770,fmode=0660"),
            "functionfs", FFS "/adb");
    checked(access(FFS "/adb/ep0", R_OK | W_OK), "ep0", FFS "/adb/ep0");
}

static void provision_key(void)
{
    checked(mount("tmpfs", "/data", "tmpfs", MS_NOSUID | MS_NODEV | MS_NOEXEC,
                  "mode=0755,size=1m"), "private_data", "/data");
    mkdir_node("/data/misc", 0755);
    mkdir_node("/data/misc/adb", 0755);
    checked(put("/data/misc/adb/adb_keys", fx3_host_key, sizeof(fx3_host_key) - 1,
                O_CREAT | O_EXCL | O_NOFOLLOW), "public_key", "private adb_keys");
    checked(chmod("/data/misc/adb/adb_keys", 0644), "public_key_mode", "0644");
}

static void run_daemon(int out)
{
    /* The fork inherited cleanup handlers and kmsg. Report through kmsg, then _exit. */
    const char *stage = "daemon_stdio";
    if (dup2(out, 1) != 1 || dup2(out, 2) != 2)
        goto fail;
    stage = "daemon_pgid";
    if (setpgid(0, 0))
        goto fail;
    stage = "daemon_parent_death";
    if (prctl(PR_SET_PDEATHSIG, SIGKILL))
        goto fail;
    if (getppid() == 1) {
        errno = ESRCH;
        goto fail;
    }
    stage = "daemon_namespace";
    if (unshare(CLONE_NEWNS | CLONE_NEWNET))
        goto fail;
    stage = "daemon_socket_mount";
    if (mount("tmpfs", "/dev/socket", "tmpfs", MS_NOSUID | MS_NODEV | MS_NOEXEC, "mode=0755"))
        goto fail;
    /* Preserve the pathname returned by getsockname, with no public listener path. */
    struct sockaddr_un addr = {.sun_family = AF_UNIX, .sun_path = "/dev/socket/adbd"};
    stage = "daemon_auth_socket";
    int s = socket(AF_UNIX, SOCK_SEQPACKET, 0);
    if (s < 0 ||
        bind(s, (struct sockaddr *)&addr, offsetof(struct sockaddr_un, sun_path) + sizeof("/dev/socket/adbd")) ||
        listen(s, 4))
        goto fail;
    stage = "daemon_socket_restore";
    if (umount2("/dev/socket", MNT_DETACH))
        goto fail;
    note("daemon_auth_socket", 0, "/dev/socket/adbd (private FD)");
    char auth_env[64];
    snprintf(auth_env, sizeof(auth_env), "ANDROID_SOCKET_adbd=%d", s);
    char *const env[] = {"PATH=/system/bin:/system/xbin", "ANDROID_ROOT=/system",
                         "ANDROID_DATA=/data", "ANDROID_STORAGE=/storage",
                         "TMPDIR=/data/local/tmp", auth_env, NULL};
    char *const argv[] = {ADBD, "--device_banner=device", NULL};
    stage = "adbd_setexeccon";
    if (put("/proc/self/attr/exec", "u:r:adbd:s0", strlen("u:r:adbd:s0") + 1, 0))
        goto fail;
    stage = "adbd_exec";
    note("adbd_exec_begin", 0, ADBD);
    execve(ADBD, argv, env);
fail:
    note(stage, errno ? errno : ESRCH, ADBD);
    _exit(127);
}

static void daemon_alive(void)
{
    int status;
    pid_t rc = waitpid(daemon_pid, &status, WNOHANG);
    relay(daemon_out, "adbd_stderr");
    if (rc < 0)
        stop("adbd_waitpid", errno, ADBD);
    if (rc) {
        char detail[96];
        daemon_pid = -1;
        relay(daemon_out, "adbd_stderr");
        describe_status(detail, sizeof(detail), status);
        stop("adbd_exit", ECHILD, detail);
    }
}

int main(void)
{
    checked(fcntl(kmsg, F_SETFD, FD_CLOEXEC), "start", "preserve kmsg");
    wait_for_android();
    char enforcing[16];
    if (read_text("/sys/fs/selinux/enforce", enforcing, sizeof(enforcing)))
        stop("selinux_read", errno, "enforce");
    if (strcmp(enforcing, "0"))
        stop("selinux_gate", EPERM, "expected existing permissive");
    require_prop("ro.adb.secure", "1");
    require_prop("ro.secure", "1");
    require_prop("ro.debuggable", "0");
    network_gate();
    if (usb_taken())
        stop("usb_owner", EBUSY, "Android USB active");
    char prop[PROP_VALUE_MAX];
    property("sys.usb.ffs.ready", prop);
    if (*prop && strcmp(prop, "0"))
        stop("ffs_stale", EBUSY, "sys.usb.ffs.ready");
    property("persist.adb.tradeinmode", prop);
    note("tradeinmode_prop", 0, *prop ? prop : "(unset)");
    preflight();

    if (atexit(cleanup))
        stop("cleanup_registration", ENOMEM, "atexit");
    provision_key();
    build_gadget();
    int out[2];
    checked(pipe2(out, O_CLOEXEC | O_NONBLOCK), "adbd_pipe", "stdout/stderr relay");
    daemon_pid = fork();
    if (daemon_pid < 0)
        stop("adbd_fork", errno, ADBD);
    if (daemon_pid == 0)
        run_daemon(out[1]);
    close(out[1]);
    daemon_out = out[0];
    note("adbd_fork", 0, ADBD);

    long deadline = seconds() + 8;
    for (;;) {
        daemon_alive();
        if (usb_taken())
            stop("usb_owner", EBUSY, "before bind");
        property("sys.usb.ffs.ready", prop);
        if (!strcmp(prop, "1") && !access(FFS "/adb/ep1", F_OK) &&
            !access(FFS "/adb/ep2", F_OK))
            break;
        if (seconds() >= deadline) {
            int ep1 = access(FFS "/adb/ep1", F_OK);
            note("ffs_ep1", ep1 < 0 ? errno : 0, FFS "/adb/ep1");
            int ep2 = access(FFS "/adb/ep2", F_OK);
            note("ffs_ep2", ep2 < 0 ? errno : 0, FFS "/adb/ep2");
            note("ffs_ready_property", 0, *prop ? prop : "(unset)");
            stop("ffs_ready_timeout", ETIMEDOUT, "property and ep1/ep2 required");
        }
        poll_delay();
    }
    note("ffs_ready", 0, "adbd descriptors/strings and ep1/ep2");
    checked(symlink(F, C "/f1"), "ffs_link", C "/f1");
    linked = true;
    char state[64], previous[64] = "";
    checked(read_text(UDC_FUNCTION, state, sizeof(state)), "udc_function", UDC_FUNCTION);
    if (*state || usb_taken())
        stop("usb_owner", EBUSY, "UDC or Android USB active before bind");
    note("udc_bind_begin", 0, UDC);
    node(G "/UDC", UDC);
    bound = true;
    checked(read_text(G "/UDC", state, sizeof(state)), "udc_readback", G "/UDC");
    if (strcmp(state, UDC))
        stop("udc_readback_mismatch", EIO, state);
    checked(read_text(UDC_FUNCTION, state, sizeof(state)), "udc_function", UDC_FUNCTION);
    if (strcmp(state, "fx3_adb"))
        stop("udc_function_mismatch", EBUSY, state);
    note("udc_bound", 0, UDC);

    deadline = seconds() + 85;
    while (seconds() < deadline) {
        daemon_alive();
        if (usb_taken())
            stop("usb_handoff", 0, "Android USB becomes active");
        if (read_text(UDC_STATE, state, sizeof(state)))
            stop("udc_state_read", errno, UDC_STATE);
        if (strcmp(state, previous)) {
            note("udc_state", 0, state);
            strcpy(previous, state);
        }
        poll_delay();
    }
    stop("window_end", 0, "85 seconds from successful bind");
}

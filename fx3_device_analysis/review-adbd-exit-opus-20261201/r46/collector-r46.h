/* r46 read-only collector, included by early-adb-r46.c.
 *
 * Forked from wait_for_android() after the chroot to PID 1's EROFS root
 * and before the helper's private mount namespace is created, so the child
 * keeps PID 1's live mount/pid/net namespaces without setns.  It only
 * reads and writes bounded FX3COL lines to the inherited kmsg fd.
 */
#include <poll.h>
#include <sys/sysmacros.h>

#define COL_MAX_LINE 400

static long col_now_ms(void)
{
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC, &ts))
        return -1;
    return ts.tv_sec * 1000L + ts.tv_nsec / 1000000L;
}

static void col_note(const char *fmt, ...)
{
    char line[512];
    va_list ap;
    int n;
    va_start(ap, fmt);
    n = vsnprintf(line, sizeof(line), fmt, ap);
    va_end(ap);
    if (n <= 0)
        return;
    if ((size_t)n >= sizeof(line))
        n = sizeof(line) - 1;
    dprintf(kmsg, "<5>FX3COL %.*s\n", n, line);
}

static bool col_has(const char *line, const char *const keys[])
{
    if (!keys)
        return true;
    for (size_t i = 0; keys[i]; ++i)
        if (strcasestr(line, keys[i]))
            return true;
    return false;
}

static void col_stat(const char *path)
{
    struct stat st;
    if (lstat(path, &st)) {
        col_note("stat %s lstat_errno=%d", path, errno);
        return;
    }
    col_note("stat %s mode=0%o rdev=%u:%u size=%lld", path, st.st_mode,
             major(st.st_rdev), minor(st.st_rdev), (long long)st.st_size);
    if (S_ISLNK(st.st_mode)) {
        char target[256];
        ssize_t n = readlink(path, target, sizeof(target) - 1);
        if (n >= 0) {
            target[n] = 0;
            col_note("link %s -> %s", path, target);
        }
    }
}

static void col_namespace(const char *tag, const char *path)
{
    char target[128];
    ssize_t n = readlink(path, target, sizeof(target) - 1);
    if (n < 0) {
        col_note("ns %s errno=%d", tag, errno);
        return;
    }
    target[n] = 0;
    col_note("ns %s %s", tag, target);
}

static void col_mounts(const char *path, const char *tag)
{
    FILE *f = fopen(path, "r");
    char line[512];
    int n = 0;
    if (!f) {
        col_note("mount %s open_errno=%d", tag, errno);
        return;
    }
    while (fgets(line, sizeof(line), f) && n < 14) {
        size_t len;
        if (!strstr(line, " /data ") && !strstr(line, " /metadata ") &&
            !strstr(line, "binderfs") && !strstr(line, " /dev "))
            continue;
        len = strlen(line);
        while (len && line[len - 1] == '\n')
            line[--len] = 0;
        col_note("mount %s %s", tag, line);
        ++n;
    }
    fclose(f);
}

static void col_props(void)
{
    static const char *const names[] = {
        "init.svc.keystore2", "init.svc.vendor.keymaster-4-1",
        "init.svc.vendor.qseecomd", "init.svc.qseecom-service",
        "init.svc.vold", "init.svc.logd", "init.svc.servicemanager",
        "init.svc.hwservicemanager", "sys.boot_completed",
        "sys.usb.ffs.ready", "sys.usb.config", "ro.boot.verifiedbootstate",
    };
    for (size_t i = 0; i < sizeof(names) / sizeof(names[0]); ++i) {
        char value[PROP_VALUE_MAX];
        property(names[i], value);
        col_note("prop %s=%s", names[i], value);
    }
}

/* Run a fixed Android tool with a hard deadline and bounded output. */
static void col_run(const char *tag, char *const argv[], int timeout_ms,
                    int max_bytes, const char *const keys[])
{
    int p[2];
    pid_t pid;
    long end;
    char line[COL_MAX_LINE];
    size_t used = 0;
    int total = 0;
    int lines = 0;
    bool timed_out = false;
    int status = 0;

    if (pipe2(p, O_CLOEXEC)) {
        col_note("cmd %s pipe_errno=%d", tag, errno);
        return;
    }
    pid = fork();
    if (pid < 0) {
        col_note("cmd %s fork_errno=%d", tag, errno);
        close(p[0]);
        close(p[1]);
        return;
    }
    if (pid == 0) {
        char *const env[] = {"PATH=/system/bin:/system/xbin",
                             "ANDROID_ROOT=/system", "ANDROID_DATA=/data",
                             NULL};
        dup2(p[1], 1);
        dup2(p[1], 2);
        close(p[0]);
        close(p[1]);
        execve(argv[0], argv, env);
        _exit(127);
    }
    close(p[1]);
    fcntl(p[0], F_SETFL, O_NONBLOCK);
    end = col_now_ms() + timeout_ms;

    for (;;) {
        struct pollfd pfd = {.fd = p[0], .events = POLLIN};
        char buf[1024];
        ssize_t n;
        int pr = poll(&pfd, 1, 50);
        if (pr < 0 && errno != EINTR)
            break;
        if (pr > 0) {
            n = read(p[0], buf, sizeof(buf));
            if (n == 0)
                break;
            if (n < 0) {
                if (errno != EAGAIN && errno != EINTR)
                    break;
            } else {
                for (ssize_t i = 0; i < n; ++i) {
                    char c = buf[i];
                    if (c != '\n') {
                        if (used < sizeof(line) - 1)
                            line[used++] = (c >= 0x20 && c < 0x7f) ? c : '?';
                        continue;
                    }
                    line[used] = 0;
                    if (used && lines < 64 && total < max_bytes &&
                        col_has(line, keys)) {
                        col_note("cmd %s: %s", tag, line);
                        total += (int)used;
                        ++lines;
                    }
                    used = 0;
                }
            }
        }
        if (col_now_ms() >= end) {
            timed_out = true;
            break;
        }
    }
    if (used) {
        line[used] = 0;
        if (lines < 64 && total < max_bytes && col_has(line, keys))
            col_note("cmd %s: %s", tag, line);
    }
    kill(pid, SIGKILL);
    if (waitpid(pid, &status, 0) == pid)
        col_note("cmd %s done bytes=%d lines=%d timeout=%d status=0x%x", tag,
                 total, lines, timed_out ? 1 : 0, status);
    else
        col_note("cmd %s wait_errno=%d", tag, errno);
    close(p[0]);
}

static void col_pids(void)
{
    static const char *const names[] = {"keymaster", "keystore2", "vold",
                                        "qseecomd", "hwservicemanager"};
    DIR *dir = opendir("/proc");
    struct dirent *de;
    int found = 0;
    if (!dir) {
        col_note("pids opendir_errno=%d", errno);
        return;
    }
    while ((de = readdir(dir)) && found < 10) {
        char path[128];
        char comm[64];
        char status[512];
        char wchan[128];
        bool numeric = de->d_name[0] != 0;
        for (size_t i = 0; de->d_name[i]; ++i)
            if (de->d_name[i] < '0' || de->d_name[i] > '9')
                numeric = false;
        if (!numeric)
            continue;
        snprintf(path, sizeof(path), "/proc/%s/comm", de->d_name);
        if (read_text(path, comm, sizeof(comm)))
            continue;
        bool match = false;
        for (size_t i = 0; i < sizeof(names) / sizeof(names[0]); ++i)
            if (strstr(comm, names[i]))
                match = true;
        if (!match)
            continue;
        snprintf(path, sizeof(path), "/proc/%s/status", de->d_name);
        if (read_text(path, status, sizeof(status))) {
            col_note("pid %s comm=%s status_errno=%d", de->d_name, comm, errno);
            ++found;
            continue;
        }
        char state[32] = "";
        char *nl = strchr(status, '\n');
        if (nl)
            *nl = 0;
        if (!strncmp(status, "State:", 6))
            snprintf(state, sizeof(state), "%s", status + 6);
        snprintf(path, sizeof(path), "/proc/%s/wchan", de->d_name);
        if (read_text(path, wchan, sizeof(wchan)))
            snprintf(wchan, sizeof(wchan), "errno=%d", errno);
        col_note("pid %s comm=%s state=%s wchan=%s", de->d_name, comm, state,
                 wchan);
        ++found;
    }
    closedir(dir);
}

static void col_sample(int n)
{
    static char *const svc_keystore[] = {
        "/system/bin/service", "check",
        "android.system.keystore2.IKeystoreService/default", NULL};
    static char *const svc_keymint[] = {
        "/system/bin/service", "check",
        "android.hardware.security.keymint.IKeyMintDevice/default", NULL};
    static char *const svc_vold[] = {"/system/bin/service", "check", "vold",
                                     NULL};
    static char *const svc_list[] = {"/system/bin/service", "list", NULL};
    static char *const lshal[] = {"/system/bin/lshal", NULL};
    static char *const logcat[] = {"/system/bin/logcat", "-d", "-b", "all",
                                   "-t", "120", NULL};
    static const char *const svc_keys[] = {"keystore", "keymaster", "keymint",
                                           "vold", "qseecom", NULL};
    static const char *const hal_keys[] = {"keymaster", "keymint", "keystore",
                                           NULL};
    static const char *const log_keys[] = {"keystore", "keymaster", "keymint",
                                           "qseecom", "vold", NULL};

    col_note("sample=%d uptime=%ld", n, seconds());
    col_stat("/dev/qseecom");
    col_stat("/dev/binder");
    col_stat("/dev/binderfs");
    col_stat("/dev/socket/logdr");
    col_namespace("1/mnt", "/proc/1/ns/mnt");
    col_namespace("1/pid", "/proc/1/ns/pid");
    col_namespace("1/net", "/proc/1/ns/net");
    col_namespace("self/mnt", "/proc/self/ns/mnt");
    col_mounts("/proc/1/mountinfo", "1");
    col_mounts("/proc/self/mountinfo", "self");
    col_props();
    col_run("svc_keystore", svc_keystore, 700, 1024, NULL);
    col_run("svc_keymint", svc_keymint, 700, 1024, NULL);
    col_run("svc_vold", svc_vold, 700, 1024, NULL);
    col_run("svc_list", svc_list, 700, 4096, svc_keys);
    if (n != 2)
        col_run("lshal", lshal, 700, 4096, hal_keys);
    col_run("logcat", logcat, 900, 6144, log_keys);
    col_pids();
}

static void collector_main(void)
{
    static const int sample_at[] = {6, 13, 25};
    signal(SIGPIPE, SIG_IGN);
    for (int fd = 3; fd < 1024; ++fd)
        if (fd != kmsg)
            close(fd);
    if (__system_properties_init())
        col_note("property_init_errno=%d", errno);
    for (size_t i = 0; i < sizeof(sample_at) / sizeof(sample_at[0]); ++i) {
        long now = seconds();
        if (now < sample_at[i]) {
            struct timespec ts = {.tv_sec = sample_at[i], .tv_nsec = 0};
            clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &ts, NULL);
        } else if (now > sample_at[i] + 2) {
            col_note("sample_skip want=%d now=%ld", sample_at[i], now);
            continue;
        }
        col_sample((int)i + 1);
    }
    col_note("collector_done");
    _exit(0);
}

static void collector_start(void)
{
    pid_t pid = fork();
    if (pid < 0) {
        note("collector_fork", errno, "read-only collector");
        return;
    }
    if (pid == 0)
        collector_main();
    note("collector_fork", 0, "global namespaces, read-only");
}

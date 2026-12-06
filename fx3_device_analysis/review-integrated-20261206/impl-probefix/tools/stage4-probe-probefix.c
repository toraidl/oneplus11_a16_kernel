// SPDX-License-Identifier: Apache-2.0
#define _GNU_SOURCE
#include <ctype.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <poll.h>
#include <sched.h>
#include <signal.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static long long monotonic_ms(void)
{
	struct timespec now;

	if (clock_gettime(CLOCK_MONOTONIC, &now) < 0)
		return -1;
	return now.tv_sec * 1000LL + now.tv_nsec / 1000000;
}

/* One small write per completed field preserves partial snapshots on timeout. */
static void output(const char *format, ...)
{
	char out[256];
	va_list args;
	int n;

	va_start(args, format);
	n = vsnprintf(out, sizeof(out), format, args);
	va_end(args);
	if (n > 0 && n < (int)sizeof(out) &&
	    write(STDOUT_FILENO, out, (size_t)n) != n)
		_exit(1);
}

static void safe_token(char *value)
{
	for (; *value; value++) {
		unsigned char c = *value;

		if (!isalnum(c) && !strchr("._/,:@+-", c))
			*value = '_';
	}
}

static int read_text(int dir, const char *name, char *out, size_t cap)
{
	int fd = openat(dir, name, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
	ssize_t n;

	if (fd < 0)
		return -errno;
	n = read(fd, out, cap - 1);
	int result = n < 0 ? -errno : 0;

	close(fd);
	if (result)
		return result;
	while (n && (out[n - 1] == '\r' || out[n - 1] == '\n'))
		n--;
	out[n] = 0;
	return 0;
}

static void sample_class(const char *name, const char *path, const char *attribute)
{
	DIR *dir = opendir(path);
	unsigned int count = 0;
	struct dirent *entry;
	int error;

	if (!dir) {
		output(" %s_count=error_%d", name, errno);
		return;
	}
	for (;;) {
		errno = 0;
		entry = readdir(dir);
		if (!entry) {
			error = errno;
			break;
		}
		if (entry->d_name[0] == '.')
			continue;
		if (++count <= 2) {
			char value[48], node[64];
			int child = openat(dirfd(dir), entry->d_name,
					   O_RDONLY | O_DIRECTORY | O_CLOEXEC);
			int rc = child < 0 ? -errno :
				read_text(child, attribute, value, sizeof(value));

			if (child >= 0)
				close(child);
			if (rc)
				snprintf(value, sizeof(value), "error_%d", -rc);
			snprintf(node, sizeof(node), "%.63s", entry->d_name);
			safe_token(node);
			safe_token(value);
			output(" %s%u=%s:%s", name, count, node, value);
		}
	}
	closedir(dir);
	if (error)
		output(" %s_count=error_%d", name, error);
	else
		output(" %s_count=%u", name, count);
}

/* Linux /proc/<pid>/stat fields 3 through 22. The command may contain ')'. */
static int main_stat(char *stat, char *state, unsigned long long *start,
		     unsigned long long *user, unsigned long long *system)
{
	char *arg = strrchr(stat, ')');
	char *next, *save;

	if (!arg || arg[1] != ' ')
		return 0;
	next = strtok_r(arg + 2, " ", &save);
	for (int field = 3; field <= 22 && next; field++, next = strtok_r(NULL, " ", &save)) {
		if (field == 3)
			*state = next[0];
		else if (field == 14)
			*user = strtoull(next, NULL, 10);
		else if (field == 15)
			*system = strtoull(next, NULL, 10);
		else if (field == 22) {
			*start = strtoull(next, NULL, 10);
			return 1;
		}
	}
	return 0;
}

static void sample_system_server(void)
{
	DIR *proc = opendir("/proc");
	struct dirent *entry;
	int stat_error = 0, scan_error;

	if (!proc) {
		output(" ss_pid=proc_error_%d", errno);
		return;
	}
	for (;;) {
		errno = 0;
		entry = readdir(proc);
		if (!entry) {
			scan_error = errno;
			break;
		}
		const char *pid = entry->d_name;
		if (strspn(pid, "0123456789") != strlen(pid) || strlen(pid) > 10)
			continue;
		char path[48], stat[1024], comm[64], wchan[64], state = '?';
		unsigned long long start = 0, user = 0, system = 0;
		int dir = openat(dirfd(proc), pid, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
		if (dir < 0) {
			if (errno == EACCES || errno == EPERM)
				stat_error = -errno;
			continue;
		}
		int rc = read_text(dir, "comm", comm, sizeof(comm));
		if (rc || strcmp(comm, "system_server")) {
			if (rc == -EACCES || rc == -EPERM)
				stat_error = rc;
			rc = read_text(dir, "cmdline", comm, sizeof(comm));
			if (rc || strcmp(comm, "system_server")) {
				close(dir);
				continue;
			}
		}
		/* Opening the PID directory also prevents wchan/stat from drifting
		 * to a different process if PID reuse occurs mid-sample. */
		snprintf(path, sizeof(path), "task/%.10s/stat", pid);
		rc = read_text(dir, path, stat, sizeof(stat));
		if (rc || !main_stat(stat, &state, &start, &user, &system)) {
			stat_error = rc ? rc : -EINVAL;
			close(dir);
			continue;
		}
		long long observed = monotonic_ms();
		snprintf(path, sizeof(path), "task/%.10s/wchan", pid);
		if (read_text(dir, path, wchan, sizeof(wchan)))
			strcpy(wchan, "unknown");
		close(dir);
		safe_token(wchan);
		output(" ss_pid=%s ss_start_ticks=%llu ss_main_obs_ms=%lld ss_main_state=%c",
		       pid, start, observed, state);
		output(" ss_main_uticks=%llu ss_main_sticks=%llu ss_main_wchan=%s",
		       user, system, wchan);
		closedir(proc);
		return;
	}
	closedir(proc);
	if (stat_error || scan_error)
		output(" ss_pid=scan_error_%d", scan_error ? scan_error : -stat_error);
	else
		output(" ss_pid=none");
}

static pid_t blocked_command;

struct hal_result {
	int list_seen;
	char instance[112];
};

static int soundtrigger_instance(const char *line, char *instance, size_t cap)
{
	static const char prefix[] = "android.hardware.soundtrigger";
	const char *begin = strstr(line, prefix);
	size_t length = 0;

	if (!begin)
		return 0;
	if (begin != line && begin[-1] != ' ' && begin[-1] != '\t')
		return 0;
	while (begin[length] && !strchr(" \r\n\t", begin[length]))
		length++;
	/* AIDL service list puts a single colon after each registration name. */
	if (length && begin[length - 1] == ':')
		length--;
	if (length >= cap)
		return 0;
	size_t n = sizeof(prefix) - 1;
	if (begin[n] == '@') {
		const char *p = begin + ++n;
		const char *end = p + strspn(p, "0123456789.");
		if (end == p)
			return 0;
		n = (size_t)(end - begin);
		if (strncmp(begin + n, "::", 2))
			return 0;
		n += 2;
	} else {
		n += strspn(begin + n, "0123456789");
		if (begin[n++] != '.')
			return 0;
	}
	static const char suffix[] = "ISoundTriggerHw/default";
	if (n + sizeof(suffix) - 1 != length ||
	    memcmp(begin + n, suffix, sizeof(suffix) - 1))
		return 0;
	memcpy(instance, begin, length);
	instance[length] = 0;
	return 1;
}

static void observe_hal_line(const char *line, struct hal_result *result)
{
	/* A successfully empty/nonstandard dump cannot distinguish an absent
	 * instance from an unavailable or permission-filtered manager. */
	if (strstr(line, "::I") || strstr(line, "Found ") || strchr(line, '['))
		result->list_seen = 1;
	(void)soundtrigger_instance(line, result->instance, sizeof(result->instance));
}

/* Drain command output without caching a service list or logging unrelated data.
 * Return timeout/error explicitly even if some partial output arrived. */
static int run_command(const char *const argv[], int budget_ms, char *property,
		       struct hal_result *hal)
{
	char line[512];
	size_t used = 0;
	int drop_line = 0, status = 0, ended = 0, eof = 0, fd[2], execerr[2];
	long long start = monotonic_ms();

	if (blocked_command)
		return -EBUSY;
	if (argv[0][0] != '/')
		return -EINVAL;
	if (start < 0)
		return -errno;
	if (pipe2(fd, O_CLOEXEC) < 0)
		return -errno;
	if (pipe2(execerr, O_CLOEXEC | O_NONBLOCK) < 0) {
		int error = errno;

		close(fd[0]);
		close(fd[1]);
		return -error;
	}
	pid_t child = fork();
	int fork_error = errno;
	if (child == 0) {
		int null = open("/dev/null", O_RDWR | O_CLOEXEC);

		close(fd[0]);
		close(execerr[0]);
		if (dup2(fd[1], STDOUT_FILENO) >= 0) {
			close(fd[1]);
			if (null >= 0) {
				dup2(null, STDIN_FILENO);
				dup2(null, STDERR_FILENO);
				close(null);
			}
			execv(argv[0], (char *const *)argv);
		}
		int error = errno;
		ssize_t written;

		do {
			written = write(execerr[1], &error, sizeof(error));
		} while (written < 0 && errno == EINTR);
		_exit(1);
	}
	close(execerr[1]);
	close(fd[1]);
	if (child < 0) {
		close(execerr[0]);
		close(fd[0]);
		return -fork_error;
	}
	int result = -ETIMEDOUT;
	for (;;) {
		long long now = monotonic_ms();
		if (now < 0 || now - start >= budget_ms)
			break;
		if (!ended)
			ended = waitpid(child, &status, WNOHANG) == child;
		if (ended && eof) {
			result = WIFEXITED(status) ? WEXITSTATUS(status) :
				WIFSIGNALED(status) ? 128 + WTERMSIG(status) : -EIO;
			break;
		}
		const struct timespec pause = { .tv_nsec = 5000000 };
		if (eof) {
			nanosleep(&pause, NULL);
			continue;
		}
		struct pollfd watch = { .fd = fd[0], .events = POLLIN };
		int ready = poll(&watch, 1, 5);
		if (ready <= 0)
			continue;
		char data[1024];
		ssize_t got = read(fd[0], data, sizeof(data));
		if (got < 0) {
			if (errno == EINTR)
				continue;
			result = -errno;
			break;
		}
		if (!got) {
			eof = 1;
			continue;
		}
		for (ssize_t i = 0; i < got; i++) {
			if (data[i] == '\n') {
				line[used] = 0;
				if (!drop_line && hal)
					observe_hal_line(line, hal);
				if (!drop_line && property && !*property && used)
					snprintf(property, 92, "%.91s", line);
				drop_line = 0;
				used = 0;
			} else if (used < sizeof(line) - 1) {
				line[used++] = data[i];
			} else {
				drop_line = 1;
			}
		}
	}
	close(fd[0]);
	int exec_error;
	ssize_t read_error;

	do {
		read_error = read(execerr[0], &exec_error, sizeof(exec_error));
	} while (read_error < 0 && errno == EINTR);
	close(execerr[0]);
	if (read_error == sizeof(exec_error))
		result = -exec_error;
	if (!ended) {
		const struct timespec pause = { .tv_nsec = 5000000 };

		kill(child, SIGKILL);
		for (int i = 0; i < 10; i++) {
			if (waitpid(child, &status, WNOHANG) == child)
				return result;
			nanosleep(&pause, NULL);
		}
		blocked_command = child;
	}
	return result;
}

static void command_error(const char *field, int rc)
{
	if (rc < 0)
		output(" %s=errno_%d", field, -rc);
	else
		output(" %s=exit_%d", field, rc);
}

static void sample_property(const char *field, const char *name)
{
	const char *argv[] = { "/system/bin/getprop", name, NULL };
	char value[92] = "";
	int rc = run_command(argv, 225, value, NULL);

	safe_token(value);
	if (rc)
		command_error(field, rc);
	else
		output(" %s=%s", field, *value ? value : "empty");
}

static void sample_hal(const char *field, const char *const argv[])
{
	struct hal_result result = {0};
	int rc = run_command(argv, 850, NULL, &result);

	if (rc)
		command_error(field, rc);
	else if (*result.instance)
		output(" %s=%s", field, result.instance);
	else
		output(" %s=%s", field, result.list_seen ? "not_listed" : "list_unverified");
}

/*
 * The smb5 "battery" supply has no fuel gauge behind it on this board, so
 * POWER_SUPPLY_PROP_CAPACITY reads back as unavailable and Android's
 * BatteryService powers the device off about 100 s after boot. smb5 accepts
 * a write to that attribute (smb5_batt_prop_is_writeable) and stores it in
 * chg->fake_capacity, which smblib_get_prop_batt_capacity() returns before
 * consulting the bms channel, so a userspace write is enough.
 *
 * This runs inside the sampler, which has already joined the live mount
 * namespace, and reports the outcome inline in the sample line so it lands
 * in the proven boot_progress channel instead of the event path.
 */
static void guard_capacity(void)
{ /* synthetic capacity writer removed for real-BMS milestone A */ }


/*
 * Persistent /data capture without KernelSU.
 *
 * This process already runs as root inside the live mount namespace, which is
 * exactly what the earlier KSU-only plan needed. Once /data is mounted it
 * starts /fx3-persist.sh (shipped in this ramdisk), which keeps logcat, kmsg
 * and a 5 s state snapshot under /data/local/tmp/fx3log. That directory
 * survives USB loss, system_server restarts and a hard freeze, and is readable
 * from stock after any reset.
 *
 * The script is idempotent: it refuses to start twice by checking its own pid
 * file against /proc, so a stale file after reboot does not block a new run.
 */
static char persist_script_buf[32768];
static size_t persist_script_len;

static void load_ramdisk_persist_script(void)
{
	int fd = open("/fx3-persist.sh", O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
	size_t total = 0;

	persist_script_len = 0;
	if (fd < 0)
		return;
	while (total < sizeof(persist_script_buf)) {
		ssize_t n = read(fd, persist_script_buf + total,
				 sizeof(persist_script_buf) - total);
		if (n < 0) {
			if (errno == EINTR)
				continue;
			close(fd);
			return;
		}
		if (n == 0) {
			close(fd);
			if (total > 0)
				persist_script_len = total;
			return;
		}
		total += (size_t)n;
	}
	/* Reject scripts >= sizeof(persist_script_buf) if more bytes remain. */
	for (;;) {
		char extra;
		ssize_t n = read(fd, &extra, 1);
		if (n < 0 && errno == EINTR)
			continue;
		close(fd);
		if (n == 0)
			persist_script_len = total;
		return;
	}
}

static int persist_pid_alive(void)
{
	FILE *f = fopen("/dev/.fx3-persist.pid", "r");
	long pid = 0;
	char path[48];
	struct stat st;

	if (!f)
		return 0;
	if (fscanf(f, "%ld", &pid) != 1 || pid <= 0) {
		fclose(f);
		return 0;
	}
	fclose(f);
	snprintf(path, sizeof(path), "/proc/%ld", pid);
	return stat(path, &st) == 0;
}

static void start_persist(void)
{
	static const char tmp_path[] = "/dev/.fx3-persist.sh.tmp";
	static const char dst_path[] = "/dev/.fx3-persist.sh";
	struct stat st;
	int fd, err = 0;
	size_t written = 0;
	pid_t p;

	if (stat("/data/local/tmp", &st) != 0) {
		output(" persist=no_data");
		return;
	}
	if (persist_pid_alive()) {
		output(" persist=running");
		return;
	}
	if (persist_script_len == 0) {
		output(" persist=no_ramdisk_script");
		return;
	}
	fd = open(tmp_path, O_WRONLY | O_CREAT | O_TRUNC | O_NOFOLLOW | O_CLOEXEC,
		  0700);
	if (fd < 0) {
		output(" persist=stage_err_%d", errno);
		return;
	}
	while (written < persist_script_len) {
		ssize_t n = write(fd, persist_script_buf + written,
				  persist_script_len - written);
		if (n < 0) {
			if (errno == EINTR)
				continue;
			err = errno;
			break;
		}
		if (n == 0) {
			err = EIO;
			break;
		}
		written += (size_t)n;
	}
	if (close(fd) < 0 && !err)
		err = errno;
	if (err || written != persist_script_len) {
		unlink(tmp_path);
		output(" persist=stage_err_%d", err ? err : EIO);
		return;
	}
	if (rename(tmp_path, dst_path) < 0) {
		err = errno;
		unlink(tmp_path);
		output(" persist=stage_err_%d", err);
		return;
	}
	p = fork();
	if (p == 0) {
		setsid();
		execl("/system/bin/sh", "sh", dst_path, (char *)NULL);
		_exit(127);
	}
	output(" persist=fork_%d", (int)p);
}

/*
 * Once-per-boot planting of the three one-shot ADSP/APR/Bolero bring-up
 * triggers in /data/local/tmp so 5.15 boots autonomously without manual
 * trigger planting on stock 4.19.
 *
 * All downstream consumers keep their exact one-shot validation and unlink
 * semantics:
 *   - /data/local/tmp/fx3_adsp_start     = "start\n"    (6 B, deadline 44 s)
 *   - /data/local/tmp/fx3_populate_start = "populate\n" (9 B, deadline ~134 s)
 *   - /data/local/tmp/fx3_bolero_release = "release\n"  (8 B, polled until armed)
 *
 * A RAM-only sentinel in /dev (tmpfs, cleared on every reboot) ensures
 * planting runs at most once per boot; atomic .tmp + rename prevents any
 * consumer from observing a partial file.
 */
static int plant_one_trigger(const char *path, const char *tmp_path,
			     const char *content, size_t len)
{
	struct stat st;
	int fd, err;
	ssize_t n;

	if (lstat(path, &st) == 0)
		return 0;
	fd = open(tmp_path, O_WRONLY | O_CREAT | O_TRUNC | O_NOFOLLOW | O_CLOEXEC,
		  0600);
	if (fd < 0)
		return -errno;
	n = write(fd, content, len);
	err = n < 0 ? errno : EIO;
	if (close(fd) < 0 && n == (ssize_t)len) {
		n = -1;
		err = errno;
	}
	if (n != (ssize_t)len) {
		unlink(tmp_path);
		return -err;
	}
	if (rename(tmp_path, path) < 0) {
		err = errno;
		unlink(tmp_path);
		return -err;
	}
	return 1;
}

static void plant_audio_triggers(void)
{
	static const char sentinel[] = "/dev/.fx3_audio_triggers_planted";
	static const struct {
		const char *path;
		const char *tmp;
		const char *content;
		size_t len;
	} triggers[] = {
		{ "/data/local/tmp/fx3_adsp_start",
		  "/data/local/tmp/.fx3_adsp_start.tmp", "start\n", 6 },
		{ "/data/local/tmp/fx3_populate_start",
		  "/data/local/tmp/.fx3_populate_start.tmp", "populate\n", 9 },
		{ "/data/local/tmp/fx3_bolero_release",
		  "/data/local/tmp/.fx3_bolero_release.tmp", "release\n", 8 },
	};
	struct stat st;
	int planted = 0, rc = 0, sfd;
	size_t i;

	if (stat(sentinel, &st) == 0) {
		output(" audio_trig=done");
		return;
	}
	if (stat("/data/local/tmp", &st) != 0 || !S_ISDIR(st.st_mode)) {
		output(" audio_trig=no_data");
		return;
	}
	for (i = 0; i < sizeof(triggers) / sizeof(triggers[0]); i++) {
		int r = plant_one_trigger(triggers[i].path, triggers[i].tmp,
					  triggers[i].content, triggers[i].len);
		if (r < 0) {
			rc = r;
			break;
		}
		if (r > 0)
			planted++;
	}
	if (rc < 0) {
		output(" audio_trig=errno_%d", -rc);
		return;
	}
	sfd = open(sentinel, O_WRONLY | O_CREAT | O_TRUNC | O_NOFOLLOW | O_CLOEXEC,
		   0600);
	if (sfd >= 0)
		close(sfd);
	output(" audio_trig=planted_%d", planted);
}

static void sample(int mount_ns)
{
	static const char *const hidl[] = {
		"/system/bin/lshal", "list", "-n", "-i", "--types=b", NULL,
	};
	static const char *const aidl[] = { "/system/bin/service", "list", NULL };

	/* The long-lived worker inherited the ramdisk root. Joining the
	 * pre-handoff mount namespace refreshes this sample's root and cwd
	 * through the kernel's live mount tree, including an MS_MOVE to /.
	 * No proc PID symlink or old ramdisk mountpoint is needed. */
	int rc = mount_ns < 0 ? mount_ns :
		setns(mount_ns, CLONE_NEWNS) < 0 ? -errno : 0;
	if (rc)
		output(" view_errno=%d", -rc);
	else
		output(" view=init_mount_ns");
	if (mount_ns >= 0)
		close(mount_ns);
	guard_capacity();
	plant_audio_triggers();
	start_persist();
	sample_class("udc", "/sys/class/udc", "state");
	sample_class("role", "/sys/class/usb_role", "role");
	sample_system_server();
	sample_property("usb_config", "sys.usb.config");
	sample_property("usb_state", "sys.usb.state");
	sample_property("adbd", "init.svc.adbd");
	sample_property("boot_completed", "sys.boot_completed");
	sample_property("zygote", "init.svc.zygote");
	sample_property("bootanim", "init.svc.bootanim");
	sample_hal("st_hidl", hidl);
	sample_hal("st_aidl", aidl);
	if (blocked_command)
		output(" command_stuck=1");
	/* Keep the sampler alive until any uninterruptible command can be
	 * reaped. The logger keeps ticking and starts no second sampler. */
	if (blocked_command)
		while (waitpid(blocked_command, NULL, 0) < 0 && errno == EINTR)
			;
}

int main(int argc, char **argv)
{
	if (argc != 2)
		return 1;
	char *end;
	long nsarg = strtol(argv[1], &end, 10);
	long hello = 0;
	int mount_ns;

	if (end == argv[1] || *end || nsarg < INT_MIN || nsarg > INT_MAX) {
		hello = -EINVAL;
		mount_ns = -EINVAL;
	} else {
		mount_ns = (int)nsarg;
	}
	if (write(STDOUT_FILENO, &hello, sizeof(hello)) != sizeof(hello) || hello)
		return 1;
	load_ramdisk_persist_script();
	for (;;) {
		char request;
		struct pollfd watch = { .fd = STDIN_FILENO, .events = POLLIN };
		ssize_t n;

		if (poll(&watch, 1, -1) < 0) {
			if (errno == EINTR)
				continue;
			return 1;
		}
		n = read(STDIN_FILENO, &request, 1);
		if (n < 0 && (errno == EAGAIN || errno == EINTR))
			continue;
		if (n != 1)
			return n ? 1 : 0;
		if (request != 'S')
			continue;
		pid_t child = fork();
		if (!child) {
			sample(mount_ns);
			_exit(0);
		}
		if (child < 0) {
			output(" sample_error=fork_%d", errno);
		} else {
			int status = 0;
			pid_t result;

			do {
				result = waitpid(child, &status, 0);
			} while (result < 0 && errno == EINTR);
			if (result != child || !WIFEXITED(status) || WEXITSTATUS(status))
				output(" sample_error=child_exit");
		}
		output("\n");
	}
}

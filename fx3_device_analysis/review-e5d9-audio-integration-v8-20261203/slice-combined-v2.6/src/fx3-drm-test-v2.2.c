// SPDX-License-Identifier: Apache-2.0
#define _GNU_SOURCE
#define FX3_DIAG_TAG "E5D9V22"

#include <dirent.h>
#include <stdbool.h>
#include <linux/magic.h>
#include <sys/reboot.h>
#include <sys/stat.h>
#include <sys/vfs.h>
#include <sys/wait.h>
#include "pid1-diag-helper.h"

#define ADSP "17300000.qcom,lpass"
#define FW_DIR "vendor/firmware_mnt/image"
#define FW_NAME "adsp.mdt"
#define FW_PARAM "sys/module/firmware_class/parameters/path"
#define PAS "sys/module/qcom_q6v5_pas/parameters/"
#define Q6 "sys/module/qcom_q6v5/parameters/"
#define START_FLOOR 6000
#define PREFLIGHT_END 44000
#define OBSERVE_MS 8000
#define WATCHDOG_S 180
#define WATCHDOG_CANCEL "dev/fx3-e5bq-watchdog.cancel"
#define START_TRIGGER "data/local/tmp/fx3_adsp_start"
#define START_TRIGGER_CONTENT "start\n"
#define TRIGGER_POLL_MS 100
#define POPULATE_TRIGGER "data/local/tmp/fx3_populate_start"
#define POPULATE_TRIGGER_CONTENT "populate\n"
#define POPULATE_GATE_PARAM "sys/module/q6_dlkm/parameters/fx3_populate_gate"
#define POPULATE_POLL_MS 130000
#define POPULATE_PARAM_WAIT_MS 10000
#define POPULATE_MIRROR_MS 175000

static int sink = -1;

static void record(const char *fmt, ...)
{
	char buf[2500], kmsg[1024];
	int prefix, n;
	va_list ap;

	prefix = snprintf(buf, sizeof(buf), "t_ms=%lld ", boot_ms());
	if (prefix < 0 || (size_t)prefix >= sizeof(buf))
		return;
	va_start(ap, fmt);
	n = vsnprintf(buf + prefix, sizeof(buf) - (size_t)prefix, fmt, ap);
	va_end(ap);
	if (n >= 0 && (size_t)(n + prefix) < sizeof(buf) - 1) {
		buf[prefix + n] = '\n';
		if (sink >= 0)
			(void)write(sink, buf, (size_t)(prefix + n + 1));
		if (kmsg_fd >= 0) {
			int kn = snprintf(kmsg, sizeof(kmsg), "FX3SEL " FX3_DIAG_TAG " %.*s\n",
					  900, buf);

			if (kn > 0 && (size_t)kn < sizeof(kmsg))
				(void)write(kmsg_fd, kmsg, (size_t)kn);
		}
	}
}

static int watchdog_cancelled(void)
{
	struct stat st;
	int root = pid1_root();
	int rc;

	if (root < 0)
		return root;
	if (fstatat(root, WATCHDOG_CANCEL, &st, AT_SYMLINK_NOFOLLOW) == 0)
		rc = 1;
	else
		rc = errno == ENOENT ? 0 : -errno;
	close(root);
	return rc;
}

static void watchdog_run(void)
{
	const struct timespec deadline = { .tv_sec = WATCHDOG_S };
	pid_t syncer;
	int rc, status;

	if (setsid() < 0) {
		record("watchdog setsid_rc=%d; watchdog disabled", -errno);
		mark("watchdog setsid_rc=%d; watchdog disabled", -errno);
		_exit(1);
	}
	record("watchdog detached sid=%ld deadline_s=%d", (long)getsid(0), WATCHDOG_S);
	record("watchdog sync_early fork_enter");
	syncer = fork();
	if (!syncer) {
		sync();
		record("watchdog sync_early done");
		_exit(0);
	}
	if (syncer < 0) {
		record("watchdog sync_early fork_rc=%d; watchdog continues", -errno);
	} else {
		while (boot_ms() < (long long)WATCHDOG_S * 1000) {
			pid_t finished = waitpid(syncer, &status, WNOHANG);

			if (finished == syncer) {
				record("watchdog sync_early reaped status=%d", status);
				break;
			}
			if (finished < 0 && errno != EINTR) {
				record("watchdog sync_early waitpid_rc=%d", -errno);
				break;
			}
			pause_ms(TRIGGER_POLL_MS);
		}
		if (boot_ms() >= (long long)WATCHDOG_S * 1000)
			record("watchdog sync_early still_running_at_deadline; watchdog continues");
	}

	do {
		rc = clock_nanosleep(CLOCK_BOOTTIME, TIMER_ABSTIME, &deadline, NULL);
	} while (rc == EINTR);
	if (rc) {
		mark("FX3E5C4 watchdog sleep_rc=%d", -rc);
		_exit(1);
	}

	rc = watchdog_cancelled();
	if (rc) {
		mark("FX3E5C4 watchdog cancel_check=%d", rc);
		_exit(rc < 0);
	}

	record("FX3E5C4 watchdog reboot=RB_AUTOBOOT");
	mark("FX3E5C4 watchdog reboot=RB_AUTOBOOT");
	reboot(RB_AUTOBOOT);
	mark("FX3E5C4 watchdog reboot_rc=%d", -errno);
	_exit(1);
}

static void start_watchdog(void)
{
	pid_t child = fork();

	if (!child)
		watchdog_run();
	if (child < 0)
		record("watchdog fork_rc=%d", -errno);
	else
		record("watchdog_armed pid=%ld deadline_s=%d",
		       (long)child, WATCHDOG_S);
}

static void spawn_e5d9_display_helper(void)
{
	pid_t child = fork();

	if (child < 0) {
		mark("E5D9 display helper fork_rc=%d", -errno);
		return;
	}
	if (child != 0) {
		record("E5D9 display helper pid=%ld", (long)child);
		return;
	}
	if (setsid() < 0)
		mark("E5D9 display helper setsid_rc=%d", -errno);
	execl("/fx3-drm-test-e5d9-display", "/fx3-drm-test-e5d9-display", (char *)NULL);
	mark("E5D9 display helper exec_rc=%d", -errno);
	_exit(127);
}

static int open_sink(int root)
{
	int dev, fd, rc;
	struct statfs fs;

	dev = openat(root, "dev", O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
	if (dev < 0)
		return -errno;
	rc = fstatfs(dev, &fs) < 0 ? -errno : 0;
	if (rc || fs.f_type != TMPFS_MAGIC) {
		close(dev);
		return rc ? rc : -ENODEV;
	}
	fd = openat(dev, "fx3-e5bq-diag.txt", O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW |
		    O_APPEND | O_CLOEXEC, 0644);
	rc = fd < 0 ? -errno : 0;
	close(dev);
	if (rc)
		return rc;
	if (fchmod(fd, 0644) < 0) {
		rc = -errno;
		close(fd);
		return rc;
	}
	return fd;
}

static int find_adsp(int root)
{
	int fd, found = -ENOENT;
	DIR *dir;
	struct dirent *entry;

	fd = openat(root, "sys/class/remoteproc", O_RDONLY | O_DIRECTORY | O_CLOEXEC);
	if (fd < 0)
		return -errno;
	dir = fdopendir(fd);
	if (!dir) {
		int rc = -errno;

		close(fd);
		return rc;
	}
	while ((entry = readdir(dir))) {
		char name[96], fw[96];
		int rproc;

		if (strncmp(entry->d_name, "remoteproc", 10))
			continue;
		rproc = openat(fd, entry->d_name, O_PATH | O_DIRECTORY | O_CLOEXEC);
		if (rproc < 0)
			continue;
		if (!read_attr(rproc, "name", name, sizeof(name)) && !strcmp(name, ADSP)) {
			int rc = read_attr(rproc, "firmware", fw, sizeof(fw));

			found = rc ? rc : strcmp(fw, FW_NAME) ? -EINVAL : rproc;
			if (found == rproc)
				break;
		}
		close(rproc);
	}
	closedir(dir);
	return found;
}

static int check_firmware(int root)
{
	char magic[4];
	ssize_t n;
	int fd = openat(root, FW_DIR "/" FW_NAME, O_RDONLY | O_CLOEXEC);
	int rc;

	if (fd < 0)
		return -errno;
	n = read(fd, magic, sizeof(magic));
	rc = n < 0 ? -errno : 0;
	close(fd);
	if (!rc && (n != sizeof(magic) || memcmp(magic, "\177ELF", 4)))
		rc = -ENOEXEC;
	return rc;
}

static int configure_firmware(int root)
{
	static const char vendor[] = "/vendor/firmware";
	static const char image[] = "/vendor/firmware_mnt/image";
	char current[512], merged[768], setting[800];
	const char *p;
	size_t used;
	int rc, n;

	rc = read_attr(root, FW_PARAM, current, sizeof(current));
	if (rc)
		return rc;

	/* Keep every existing search directory, but normalize vendor first. */
	used = (size_t)snprintf(merged, sizeof(merged), "%s", vendor);
	if (used >= sizeof(merged))
		return -ENAMETOOLONG;
	p = current;
	while (*p) {
		const char *end = strchr(p, ',');
		size_t len = end ? (size_t)(end - p) : strlen(p);

		if (!((len == sizeof(vendor) - 1 && !strncmp(p, vendor, len)) ||
		      (len == sizeof(image) - 1 && !strncmp(p, image, len)))) {
			if (used + len + 2 > sizeof(merged))
				return -ENAMETOOLONG;
			merged[used++] = ',';
			memcpy(merged + used, p, len);
			used += len;
			merged[used] = '\0';
		}
		if (!end)
			break;
		p = end + 1;
	}
	if (used + sizeof(image) + 1 > sizeof(merged))
		return -ENAMETOOLONG;
	merged[used++] = ',';
	memcpy(merged + used, image, sizeof(image));
	used += sizeof(image) - 1;

	if (strcmp(current, merged)) {
		n = snprintf(setting, sizeof(setting), "%s\n", merged);
		if (n < 0 || (size_t)n >= sizeof(setting))
			return -ENAMETOOLONG;
		rc = write_attr(root, FW_PARAM, setting);
		record("fw_path_normalize rc=%d path=%s", rc, merged);
		if (rc)
			return rc;
	} else {
		record("fw_path_preserved path=%s", current);
	}

	rc = read_attr(root, FW_PARAM, current, sizeof(current));
	if (!rc && strcmp(current, merged))
		rc = -EINVAL;
	record("fw_path_readback rc=%d path=%s", rc, rc ? "?" : current);
	return rc;
}

static void snapshot(int root, int adsp, const char *phase, int fw, int param,
		     const char *start_result)
{
	char trace[2200], state[32];
	int rc = adsp < 0 ? adsp : read_attr(adsp, "state", state, sizeof(state));

	record("checkpoint=%s fw_rc=%d param_rc=%d state_rc=%d state=%s start_result=%s",
	       phase, fw, param, rc, rc ? "?" : state, start_result);
	rc = read_attr(root, PAS "fx3_probe_trace", trace, sizeof(trace));
	record("probe_trace rc=%d %s", rc, rc ? "?" : trace);
	rc = read_attr(root, Q6 "fx3_probe_trace", trace, sizeof(trace));
	record("q6v5_probe_trace rc=%d %s", rc, rc ? "?" : trace);
	rc = read_attr(root, PAS "fx3_start_trace", trace, sizeof(trace));
	record("start_trace rc=%d %s", rc, rc ? "?" : trace);
}

static int start_and_observe(int root, int adsp)
{
	char start_trace[2200], previous[2200] = "";
	long long deadline;
	pid_t worker;
	int status, rc;

	snapshot(root, adsp, "before_start", 0, 0, "not_sent");
	worker = fork();
	if (worker < 0) {
		record("start_worker fork_rc=%d", -errno);
		return 1;
	}
	if (!worker) {
		char state[32];

		if (setsid() < 0) {
			record("start_worker setsid_rc=%d; start not attempted", -errno);
			_exit(1);
		}
		record("start_worker detached sid=%ld", (long)getsid(0));
		record("start_write_enter name=" ADSP);
		rc = write_attr(adsp, "state", "start\n");
		record("start_write_rc=%d errno=%d", rc, rc < 0 ? -rc : 0);
		status = read_attr(adsp, "state", state, sizeof(state));
		record("state_after_write_rc=%d state=%s", status, status ? "?" : state);
		mark("rproc_start rc=%d state=%s", rc, status ? "?" : state);
		_exit(rc || status || strcmp(state, "running") ? 1 : 0);
	}

	deadline = boot_ms() + OBSERVE_MS;
	do {
		pid_t finished;

		rc = read_attr(root, PAS "fx3_start_trace", start_trace, sizeof(start_trace));
		if (!rc && strcmp(start_trace, previous)) {
			record("start_trace_update %s", start_trace);
			strcpy(previous, start_trace);
		}
		finished = waitpid(worker, &status, WNOHANG);
		if (finished == worker) {
			snapshot(root, adsp, "worker_finished", 0, 0, "see_start_write_rc");
			return !WIFEXITED(status) || WEXITSTATUS(status);
		}
		if (finished < 0 && errno != EINTR) {
			record("start_worker waitpid_rc=%d", -errno);
			return 1;
		}
		pause_ms(100);
	} while (boot_ms() < deadline);

	record("start_observation_timeout rc=%d actual_start_result=pending worker=%ld",
	       -ETIMEDOUT, (long)worker);
	snapshot(root, adsp, "observer_timeout", 0, 0, "pending");
	mark("start observation deadline worker=%ld", (long)worker);
	return 1;
}

/* Return 1 only after consuming one exact, regular-file trigger; 0 means
 * absent, and a negative errno/value means present but invalid or unreadable. */
static int consume_start_trigger(int root)
{
	char content[sizeof(START_TRIGGER_CONTENT) + 1];
	ssize_t n;
	struct stat st;
	int fd, rc;

	fd = openat(root, START_TRIGGER, O_RDONLY | O_NONBLOCK | O_NOFOLLOW | O_CLOEXEC);
	if (fd < 0)
		return errno == ENOENT ? 0 : -errno;
	if (fstat(fd, &st) < 0) {
		rc = -errno;
		close(fd);
		return rc;
	}
	if (!S_ISREG(st.st_mode)) {
		close(fd);
		return -EINVAL;
	}
	do {
		n = read(fd, content, sizeof(content));
	} while (n < 0 && errno == EINTR);
	rc = n < 0 ? -errno : 0;
	close(fd);
	if (rc)
		return rc;
	if ((size_t)n != sizeof(START_TRIGGER_CONTENT) - 1 ||
	    memcmp(content, START_TRIGGER_CONTENT, sizeof(START_TRIGGER_CONTENT) - 1))
		return -EINVAL;
	if (unlinkat(root, START_TRIGGER, 0) < 0)
		return -errno;
	return 1;
}

/* The population trigger is intentionally independent from the ADSP-start
 * trigger.  Only one exact regular file is accepted and it is unlinked before
 * the sysfs latch is written.
 */
static int consume_populate_trigger(int root)
{
	char content[sizeof(POPULATE_TRIGGER_CONTENT) + 1];
	struct stat st;
	ssize_t n;
	int fd, rc;

	fd = openat(root, POPULATE_TRIGGER,
		    O_RDONLY | O_NONBLOCK | O_NOFOLLOW | O_CLOEXEC);
	if (fd < 0)
		return errno == ENOENT ? 0 : -errno;
	if (fstat(fd, &st) < 0) {
		rc = -errno;
		close(fd);
		return rc;
	}
	if (!S_ISREG(st.st_mode)) {
		close(fd);
		return -EINVAL;
	}
	do {
		n = read(fd, content, sizeof(content));
	} while (n < 0 && errno == EINTR);
	rc = n < 0 ? -errno : 0;
	close(fd);
	if (rc)
		return rc;
	if ((size_t)n != sizeof(POPULATE_TRIGGER_CONTENT) - 1 ||
	    memcmp(content, POPULATE_TRIGGER_CONTENT,
		   sizeof(POPULATE_TRIGGER_CONTENT) - 1))
		return -EINVAL;
	if (unlinkat(root, POPULATE_TRIGGER, 0) < 0)
		return -errno;
	return 1;
}

static void mirror_populate_kmsg(int fd)
{
	char line[4096], diag[4352];
	ssize_t n;

	if (fd < 0 || sink < 0)
		return;
	for (;;) {
		char *message, *marker;
		int out;

		n = read(fd, line, sizeof(line) - 1);
		if (n < 0) {
			if (errno == EINTR)
				continue;
			if (errno == EPIPE) {
				(void)lseek(fd, 0, SEEK_END);
				continue;
			}
			return;
		}
		if (!n)
			return;
		line[n] = '\0';
		message = strchr(line, ';');
		if (!message)
			continue;
		message++;
		marker = strstr(message, "FX3E5D9 populate_gate_open");
		if (!marker)
			marker = strstr(message, "FX3E5D9 populate_enter");
		if (!marker)
			marker = strstr(message, "FX3E5D9 populate_return");
		if (!marker)
			continue;
		out = snprintf(diag, sizeof(diag), "t_ms=%lld %.*s\n", boot_ms(),
			       (int)(sizeof(diag) - 64), marker);
		if (out > 0 && (size_t)out < sizeof(diag))
			(void)write(sink, diag, (size_t)out);
	}
}

static void populate_gate_monitor(void)
{
	long long start = boot_ms();
	long long poll_deadline = start + POPULATE_POLL_MS;
	long long request_deadline = LLONG_MAX;
	long long mirror_deadline = start + POPULATE_MIRROR_MS;
	bool trigger_seen = false, request_sent = false;
	bool timeout_logged = false, invalid_logged = false;
	int kmsg, last_request_rc = 0;

	kmsg = openat(proc_fd, "1/root/dev/kmsg",
		      O_RDONLY | O_NONBLOCK | O_CLOEXEC);
	if (kmsg >= 0)
		(void)lseek(kmsg, 0, SEEK_END);
	else
		record("populate_kmsg_mirror_open_rc=%d", -errno);
	record("populate_gate_monitor_start poll_timeout_ms=%d mirror_ms=%d",
	       POPULATE_POLL_MS, POPULATE_MIRROR_MS);

	while (boot_ms() < mirror_deadline) {
		long long now = boot_ms();
		int root = pid1_root();

		if (root >= 0) {
			if (!trigger_seen && !timeout_logged && now < poll_deadline) {
				int rc = consume_populate_trigger(root);

				if (rc == 1) {
					trigger_seen = true;
					request_deadline = now + POPULATE_PARAM_WAIT_MS;
					record("populate_trigger_consumed path=/%s content=populate\\n",
					       POPULATE_TRIGGER);
				} else if (rc < 0 && !invalid_logged) {
					invalid_logged = true;
					record("populate_trigger_invalid rc=%d; gate remains closed", rc);
				}
			}
			if (trigger_seen && !request_sent && now < request_deadline) {
				last_request_rc = write_attr(root, POPULATE_GATE_PARAM,
							     "open\n");
				if (!last_request_rc) {
					request_sent = true;
					record("populate_gate_request_sent path=/%s", POPULATE_GATE_PARAM);
				} else if (last_request_rc != -ENOENT &&
					   last_request_rc != -EACCES &&
					   last_request_rc != -ENODEV) {
					record("populate_gate_request_failed rc=%d; gate remains closed",
					       last_request_rc);
					request_sent = true;
				}
			}
			close(root);
		}
		if (!timeout_logged && now >= poll_deadline) {
			timeout_logged = true;
			if (!trigger_seen)
				record("populate_gate_timeout trigger_seen=0 fallback=closed");
		}
		if (trigger_seen && !request_sent && now >= request_deadline) {
			request_sent = true;
			record("populate_gate_request_timeout rc=%d fallback=closed",
			       last_request_rc);
		}
		mirror_populate_kmsg(kmsg);
		pause_ms(TRIGGER_POLL_MS);
	}
	mirror_populate_kmsg(kmsg);
	if (kmsg >= 0)
		close(kmsg);
	record("populate_gate_monitor_exit trigger_seen=%u request_sent=%u",
	       trigger_seen ? 1 : 0, request_sent ? 1 : 0);
}

static void spawn_populate_gate_monitor(void)
{
	pid_t child = fork();

	if (child < 0) {
		record("populate_gate_monitor_fork_rc=%d; gate remains closed", -errno);
		return;
	}
	if (child) {
		record("populate_gate_monitor_pid=%ld", (long)child);
		return;
	}
	if (setsid() < 0) {
		record("populate_gate_monitor_setsid_rc=%d; gate remains closed", -errno);
		_exit(1);
	}
	populate_gate_monitor();
	_exit(0);
}

/* E5C4: start the stock vendor.pd_mapper binary from this early helper.
 * Zero first-stage fstab change: the helper follows PID 1 across switch_root
 * via /proc/1/root (pid1_root()), so /vendor is visible post-switch. The
 * mapper child chroots to PID 1's root, drops to system:system (stock
 * service user/group in init.target.rc) and execs /vendor/bin/pd-mapper.
 * Runs outside init supervision by design (see REPORT.md). */
#define MAPPER_PATH "/vendor/bin/pd-mapper"
#define AID_SYSTEM 1000

static void spawn_pd_mapper(int root)
{
	pid_t child;

	(void)root;
	child = fork();
	if (child < 0) {
		record("pd_mapper fork_rc=%d", -errno);
		mark("FX3E5C4 pd_mapper fork_rc=%d", -errno);
		return;
	}
	if (child != 0) {
		record("FX3E5C4 pd_mapper spawn pid=%ld", (long)child);
		mark("FX3E5C4 pd_mapper spawn pid=%ld", (long)child);
		return;
	}
	/* Mapper child: detach, adopt PID 1's post-switch root, drop privs, exec. */
	if (setsid() < 0)
		record("pd_mapper setsid_rc=%d", -errno);
	{
		int pr = pid1_root();

		if (pr < 0) {
			record("pd_mapper pid1_root_rc=%d", pr);
		} else {
			if (fchdir(pr) != 0)
				record("pd_mapper fchdir_rc=%d", -errno);
			else if (chroot(".") != 0)
				record("pd_mapper chroot_rc=%d", -errno);
			close(pr);
		}
	}
	if (chdir("/") != 0)
		record("pd_mapper chdir_rc=%d", -errno);
	{
		struct stat st;
		int rc = stat(MAPPER_PATH, &st);

		record("pd_mapper stat rc=%d size=%lld", rc, rc ? -1LL : (long long)st.st_size);
		if (rc) {
			mark("FX3E5C4 pd_mapper stat_rc=%d", rc);
			_exit(99);
		}
	}
	if (setgid(AID_SYSTEM) != 0)
		record("pd_mapper setgid_rc=%d", -errno);
	if (setuid(AID_SYSTEM) != 0) {
		record("pd_mapper setuid_rc=%d", -errno);
		mark("FX3E5C4 pd_mapper setuid_rc=%d", -errno);
		_exit(98);
	}
	record("pd_mapper exec_enter path=" MAPPER_PATH);
	mark("FX3E5C4 pd_mapper exec path=" MAPPER_PATH);
	execl(MAPPER_PATH, MAPPER_PATH, (char *)NULL);
	record("pd_mapper exec_rc=%d", -errno);
	mark("FX3E5C4 pd_mapper exec_rc=%d", -errno);
	_exit(127);
}

int main(int argc, char **argv)
{
	static const long long points[] = { 4000, 5500, 6000, 7000, 10000, 18000, 24000 };
	static const char *const labels[] = { "4", "5.5", "6", "7", "10", "18", "24" };
	size_t point = 0;
	int fw = -ENOENT, param = -EAGAIN, adsp_rc = -ENOENT;
	bool configured = false, trigger_seen = false, bad_trigger_logged = false;

	init_diagnostics(argc, argv);
	if (setsid() < 0) {
		record("helper setsid_rc=%d; trigger poll aborted", -errno);
		mark("helper setsid_rc=%d; trigger poll aborted", -errno);
		return 1;
	}
	record("helper_detached sid=%ld; bounded trigger poll will not hold init",
	       (long)getsid(0));
	while (boot_ms() < PREFLIGHT_END) {
		int root = pid1_root(), adsp;

		if (root < 0) {
			pause_ms(100);
			continue;
		}
		if (sink < 0) {
			sink = open_sink(root);
			if (sink < 0) {
				close(root);
				pause_ms(100);
				continue;
			}
			char id[64];

			int rc = read_attr(proc_fd, "sys/kernel/random/boot_id", id, sizeof(id));
			record("boot_id=%s euid=%ld", rc ? "?" : id, (long)geteuid());
			start_watchdog();
			spawn_e5d9_display_helper();
			spawn_populate_gate_monitor();
		}
		adsp = find_adsp(root);
		adsp_rc = adsp < 0 ? adsp : 0;
		fw = check_firmware(root);
		if (!configured && !fw && !faccessat(root, FW_PARAM, F_OK, 0)) {
			configured = true;
			param = configure_firmware(root);
		}
		while (point < sizeof(points) / sizeof(points[0]) && boot_ms() >= points[point]) {
			snapshot(root, adsp, labels[point], fw, param, "not_sent");
			point++;
		}
		if (!trigger_seen) {
			int trigger_rc = consume_start_trigger(root);

			if (trigger_rc == 1) {
				trigger_seen = true;
				record("start_trigger_consumed path=/" START_TRIGGER " content=start\\n");
			} else if (trigger_rc < 0 && !bad_trigger_logged) {
				bad_trigger_logged = true;
				record("start_trigger_invalid path=/" START_TRIGGER " rc=%d; waiting for a valid trigger",
				       trigger_rc);
			}
		}
		if (trigger_seen && boot_ms() >= START_FLOOR && adsp >= 0 && !fw && !param) {
			char state[32];
			int rc = read_attr(adsp, "state", state, sizeof(state));
			int start_rc = rc;

			if (!rc && !strcmp(state, "offline"))
				start_rc = start_and_observe(root, adsp);
			else {
				record("start_not_sent state_rc=%d state=%s reason=triggered_but_not_offline",
				       rc, rc ? "?" : state);
				if (!rc)
					start_rc = -EALREADY;
			}
			if (!start_rc)
				spawn_pd_mapper(root);
			else
				record("pd_mapper skipped start_rc=%d", start_rc);
			close(adsp);
			close(root);
			return start_rc != 0;
		}
		if (adsp >= 0)
			close(adsp);
		close(root);
		pause_ms(TRIGGER_POLL_MS);
	}
	record("trigger_poll_timeout deadline_ms=%d interval_ms=%d trigger_seen=%d start_result=not_sent fw_rc=%d param_rc=%d adsp_rc=%d fallback=safe_baseline",
	       PREFLIGHT_END, TRIGGER_POLL_MS, trigger_seen, fw, param, adsp_rc);
	mark("trigger_poll_timeout deadline_ms=%d trigger_seen=%d fallback=safe_baseline",
	     PREFLIGHT_END, trigger_seen);
	return 0;
}

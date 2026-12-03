// SPDX-License-Identifier: Apache-2.0
#define _GNU_SOURCE
#define FX3_DIAG_TAG "E5BM"

#include <dirent.h>
#include <linux/magic.h>
#include <linux/sync_file.h>
#include <stdbool.h>
#include <stdint.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/vfs.h>
#include "pid1-diag-helper.h"

#define TRACE_NAME "fx3e5bh"
#define DEBUGFS "sys/kernel/debug"
#define DRI DEBUGFS "/dri/0"
#define BL_DIR "sys/class/backlight/panel0-backlight"
#define MOD_PARAMS "sys/module/msm_drm/parameters"
#define KGSL_PARAMS "sys/module/msm_kgsl/parameters"
#define KGSL_STAGE_FILE "data/local/tmp/fx3_kgsl_stage"
#define KGSL_WDT_FILE "data/local/tmp/fx3_kgsl_wdt_sec"
#define BL_LEVEL 400
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))

static DIR *open_dir(int root, const char *path)
{
	int fd = openat(root, path, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
	DIR *dir;

	if (fd < 0)
		return NULL;
	dir = fdopendir(fd);
	if (!dir) {
		int error = errno;

		close(fd);
		errno = error;
	}
	return dir;
}

static int dump_file(FILE *out, int root, const char *path, unsigned int max_kib)
{
	char buf[4096];
	size_t left = (size_t)max_kib * 1024;
	int fd = openat(root, path, O_RDONLY | O_CLOEXEC);
	int rc = 0;

	fprintf(out, "\n--- %s ---\n", path);
	if (fd < 0) {
		rc = -errno;
	} else {
		while (left) {
			ssize_t n = read(fd, buf, left < sizeof(buf) ? left : sizeof(buf));

			if (n < 0) {
				if (errno == EINTR)
					continue;
				rc = -errno;
			}
			if (n <= 0)
				break;
			fwrite(buf, 1, (size_t)n, out);
			left -= (size_t)n;
		}
		close(fd);
	}
	fprintf(out, "\nread_rc=%d errno=%d%s\n", rc, rc < 0 ? -rc : 0,
		left ? "" : " capped");
	return rc;
}

static FILE *open_output_mode(int root, const char *name, bool append)
{
	int dev, fd;
	FILE *out;
	struct statfs fs;
	int flags = O_CREAT | O_NOFOLLOW | O_WRONLY | O_CLOEXEC;

	flags |= append ? O_APPEND : O_EXCL;
	dev = openat(root, "dev", O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
	if (dev < 0)
		return NULL;
	if (fstatfs(dev, &fs) < 0) {
		int error = errno;

		close(dev);
		errno = error;
		return NULL;
	}
	if (fs.f_type != TMPFS_MAGIC) {
		close(dev);
		errno = ENODEV;
		return NULL;
	}
	fd = openat(dev, name, flags, 0644);
	if (fd < 0) {
		int error = errno;

		close(dev);
		errno = error;
		return NULL;
	}
	close(dev);
	if (fchmod(fd, 0644) < 0) {
		int error = errno;

		close(fd);
		errno = error;
		return NULL;
	}
	out = fdopen(fd, append ? "a" : "w");
	if (!out) {
		int error = errno;

		close(fd);
		errno = error;
	}
	return out;
}

static FILE *open_output(int root, const char *name)
{
	return open_output_mode(root, name, false);
}

static int read_link(int root, const char *path, char *value, size_t size)
{
	ssize_t n = readlinkat(root, path, value, size - 1);

	if (n < 0)
		return -errno;
	value[n] = 0;
	return 0;
}

static void dump_sync_file(FILE *out, int pidfd, int number)
{
	struct sync_fence_info fences[16];
	struct sync_file_info info = {0};
	char path[64], kind[64];
	int fd, rc;

	if (pidfd < 0)
		return;
	fd = syscall(SYS_pidfd_getfd, pidfd, number, 0);
	if (fd < 0) {
		fprintf(out, "sync_file fd=%d pidfd_getfd_rc=%d\n", number, -errno);
		return;
	}
	snprintf(path, sizeof(path), "self/fd/%d", fd);
	rc = read_link(proc_fd, path, kind, sizeof(kind));
	if (rc || strcmp(kind, "anon_inode:[sync_file]")) {
		fprintf(out, "sync_file fd=%d recheck_rc=%d\n", number, rc ? rc : -ESTALE);
		goto done;
	}
	if (ioctl(fd, SYNC_IOC_FILE_INFO, &info) < 0) {
		fprintf(out, "sync_file fd=%d info_rc=%d\n", number, -errno);
		goto done;
	}
	fprintf(out, "sync_file fd=%d name=%.32s status=%d num_fences=%u\n",
		number, info.name, info.status, info.num_fences);
	if (!info.num_fences || info.num_fences > ARRAY_SIZE(fences))
		goto done;
	info.sync_fence_info = (uintptr_t)fences;
	if (ioctl(fd, SYNC_IOC_FILE_INFO, &info) < 0) {
		fprintf(out, "sync_file fd=%d details_rc=%d\n", number, -errno);
		goto done;
	}
	for (unsigned int i = 0; i < info.num_fences && i < ARRAY_SIZE(fences); i++)
		fprintf(out, "  driver=%.32s timeline=%.32s status=%d timestamp_ns=%llu\n",
			fences[i].driver_name, fences[i].obj_name, fences[i].status,
			(unsigned long long)fences[i].timestamp_ns);
done:
	close(fd);
}

static bool graphics_fd(const char *name)
{
	return strstr(name, "dmabuf") || strstr(name, "dma_buf") ||
	       strstr(name, "[sync_file]") || strstr(name, "/dev/dri/") ||
	       strstr(name, "/dev/kgsl") || strstr(name, "/dev/dma_heap/") ||
	       strstr(name, "/dev/ion") || strstr(name, "/dev/graphics/");
}

static bool decimal_name(const char *name)
{
	return *name && strspn(name, "0123456789") == strlen(name);
}

static void dump_process_fds(FILE *out, int task, int pid)
{
	char link[512], info_path[48];
	unsigned int count = 0;
	DIR *fds = open_dir(task, "fd");
	struct dirent *entry;
	int pidfd;

	if (!fds) {
		fprintf(out, "fd directory rc=%d\n", -errno);
		return;
	}
	pidfd = syscall(SYS_pidfd_open, pid, 0);
	fprintf(out, "pidfd_open_rc=%d\n", pidfd < 0 ? -errno : 0);
	while (count < 1024 && (entry = readdir(fds))) {
		int rc;

		if (!decimal_name(entry->d_name))
			continue;
		count++;
		rc = read_link(dirfd(fds), entry->d_name, link, sizeof(link));
		fprintf(out, "fd/%s -> %s rc=%d\n", entry->d_name, rc ? "?" : link, rc);
		if (rc || !graphics_fd(link))
			continue;
		snprintf(info_path, sizeof(info_path), "fdinfo/%.24s", entry->d_name);
		dump_file(out, task, info_path, 4);
		if (!strcmp(link, "anon_inode:[sync_file]"))
			dump_sync_file(out, pidfd, atoi(entry->d_name));
	}
	fprintf(out, "fd_count=%u%s\n", count, count == 1024 ? " capped" : "");
	if (pidfd >= 0)
		close(pidfd);
	closedir(fds);
}

static void dump_processes(FILE *out, int root)
{
	DIR *proc = open_dir(proc_fd, ".");
	struct dirent *entry;
	unsigned int count = 0;

	fprintf(out, "\n--- selected processes ---\n");
	if (!proc) {
		fprintf(out, "proc directory rc=%d\n", -errno);
		return;
	}
	while ((entry = readdir(proc))) {
		char name[192], kgsl[96];
		const char *base;
		bool graphics, framework;
		int task;

		if (!decimal_name(entry->d_name))
			continue;
		task = openat(dirfd(proc), entry->d_name, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
		if (task < 0)
			continue;
		if (read_attr(task, "cmdline", name, sizeof(name))) {
			close(task);
			continue;
		}
		base = strrchr(name, '/');
		base = base ? base + 1 : name;
		graphics = !strcmp(base, "bootanimation") || !strcmp(base, "surfaceflinger") ||
			   strcasestr(base, "composer");
		framework = !strcmp(base, "system_server");
		if (graphics || framework) {
			count++;
			fprintf(out, "\nprocess pid=%s executable=%s t_ms=%lld\n",
				entry->d_name, name, boot_ms());
			dump_file(out, task, "stat", 4);
			if (graphics) {
				dump_process_fds(out, task, atoi(entry->d_name));
				snprintf(kgsl, sizeof(kgsl), DEBUGFS "/kgsl/proc/%.24s/mem",
					 entry->d_name);
				dump_file(out, root, kgsl, 512);
			} else {
				dump_file(out, task, "wchan", 4);
				dump_file(out, task, "stack", 8);
			}
		}
		close(task);
	}
	closedir(proc);
	fprintf(out, "selected_process_count=%u\n", count);
}

static void dump_drm_objects(FILE *out, int root)
{
	DIR *dir = open_dir(root, DRI);
	struct dirent *entry;

	if (!dir) {
		fprintf(out, "opendir " DRI " rc=%d\n", -errno);
		return;
	}
	while ((entry = readdir(dir))) {
		char path[128];
		bool crtc = !strncmp(entry->d_name, "crtc", 4);
		bool encoder = !strncmp(entry->d_name, "encoder", 7);

		if (!crtc && !encoder)
			continue;
		snprintf(path, sizeof(path), DRI "/%.72s/status", entry->d_name);
		dump_file(out, root, path, 128);
		if (crtc) {
			snprintf(path, sizeof(path), DRI "/%.72s/fence_status", entry->d_name);
			dump_file(out, root, path, 128);
		}
	}
	closedir(dir);
}

static void dump_dsi(FILE *out, int root)
{
	DIR *debug = open_dir(root, DEBUGFS);
	struct dirent *entry;

	if (!debug) {
		fprintf(out, "opendir " DEBUGFS " rc=%d\n", -errno);
		return;
	}
	while ((entry = readdir(debug))) {
		DIR *panel;
		struct dirent *ctrl;
		int fd;

		if (entry->d_name[0] == '.' ||
		    (!strcasestr(entry->d_name, "dsi") && !strcasestr(entry->d_name, "s6e") &&
		     !strcasestr(entry->d_name, "samsung") && !strcasestr(entry->d_name, "panel")))
			continue;
		fd = openat(dirfd(debug), entry->d_name, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
		if (fd < 0) {
			fprintf(out, "DSI opendir %s rc=%d\n", entry->d_name, -errno);
			continue;
		}
		panel = fdopendir(fd);
		if (!panel) {
			close(fd);
			continue;
		}
		fprintf(out, "\nDSI directory=%s\n", entry->d_name);
		dump_file(out, fd, "dump_info", 32);
		while ((ctrl = readdir(panel))) {
			char path[128];

			if (!strcasestr(ctrl->d_name, "dsi") && !strcasestr(ctrl->d_name, "ctrl"))
				continue;
			snprintf(path, sizeof(path), "%.96s/state_info", ctrl->d_name);
			dump_file(out, fd, path, 32);
		}
		closedir(panel);
	}
	closedir(debug);
}

static void trace_window(FILE *out, int root)
{
	static const struct {
		const char *name;
		const char *filter;
	} events[] = {
		{ "sde/tracing_mark_write",
		  "trace_name ~ \"*ptr_irq\" || trace_name ~ \"*done_irq\" || "
		  "trace_name ~ \"*te_irq*\" || trace_name ~ \"*commit_done*\" || trace_name ~ \"*kickoff*\"\n" },
		{ "sde/sde_evtlog",
		  "evtlog_tag ~ \"*ptr*\" || evtlog_tag ~ \"*commit*\" || "
		  "evtlog_tag ~ \"*pp_done*\" || evtlog_tag ~ \"*ctl_done*\" || "
		  "evtlog_tag ~ \"*kickoff*\" || evtlog_tag ~ \"*tearcheck*\"\n" },
		{ "sde/sde_hw_fence_status", NULL },
		{ "drm/drm_vblank_event", NULL },
		{ "drm/drm_vblank_event_delivered", NULL },
		{ "dma_fence/dma_fence_wait_start", NULL },
		{ "dma_fence/dma_fence_wait_end", NULL },
		{ "dma_fence/dma_fence_signaled", NULL },
	};
	int instances, trace, rc;
	unsigned int enabled = 0;
	struct statfs fs;

	instances = openat(root, "sys/kernel/tracing/instances", O_RDONLY | O_DIRECTORY | O_CLOEXEC);
	if (instances < 0)
		instances = openat(root, DEBUGFS "/tracing/instances", O_RDONLY | O_DIRECTORY | O_CLOEXEC);
	if (instances < 0) {
		fprintf(out, "tracefs instances rc=%d\n", -errno);
		return;
	}
	rc = fstatfs(instances, &fs) < 0 ? -errno : 0;
	if (rc || fs.f_type != TRACEFS_MAGIC) {
		fprintf(out, "tracefs instances filesystem rc=%d\n", rc ? rc : -ENODEV);
		close(instances);
		return;
	}
	if (mkdirat(instances, TRACE_NAME, 0700) < 0) {
		fprintf(out, "tracefs private instance create rc=%d\n", -errno);
		close(instances);
		return;
	}
	trace = openat(instances, TRACE_NAME, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
	if (trace < 0) {
		fprintf(out, "tracefs instance open rc=%d\n", -errno);
		goto cleanup;
	}
	rc = write_attr(trace, "tracing_on", "0\n");
	fprintf(out, "tracefs stop-before-configure rc=%d\n", rc);
	if (rc)
		goto close_trace;
	fprintf(out, "tracefs clock boot rc=%d\n", write_attr(trace, "trace_clock", "boot\n"));
	rc = write_attr(trace, "buffer_size_kb", "64\n");
	fprintf(out, "tracefs buffer_size_kb=64 per CPU rc=%d\n", rc);
	if (rc)
		goto close_trace;
	for (size_t i = 0; i < ARRAY_SIZE(events); i++) {
		char path[128];

		if (events[i].filter) {
			snprintf(path, sizeof(path), "events/%s/filter", events[i].name);
			rc = write_attr(trace, path, events[i].filter);
			fprintf(out, "tracefs filter %s rc=%d\n", events[i].name, rc);
		}
		snprintf(path, sizeof(path), "events/%s/enable", events[i].name);
		rc = write_attr(trace, path, "1\n");
		fprintf(out, "tracefs enable %s rc=%d\n", events[i].name, rc);
		enabled += !rc;
	}
	if (!enabled)
		goto close_trace;
	fprintf(out, "trace_window_start_ms=%lld\n", boot_ms());
	rc = write_attr(trace, "tracing_on", "1\n");
	fprintf(out, "tracefs start rc=%d\n", rc);
	if (!rc) {
		pause_ms(1200);
		rc = write_attr(trace, "tracing_on", "0\n");
		fprintf(out, "trace_window_end_ms=%lld stop_rc=%d\n", boot_ms(), rc);
		if (!rc) {
			dump_file(out, trace, "trace_clock", 4);
			dump_file(out, trace, "trace", 1536);
		}
	}
close_trace:
	close(trace);
cleanup:
	rc = unlinkat(instances, TRACE_NAME, AT_REMOVEDIR);
	fprintf(out, "tracefs instance cleanup rc=%d\n", rc < 0 ? -errno : 0);
	close(instances);
}

static void bl_record(FILE *out, int fd, const char *phase)
{
	static const char *const attrs[] = {
		"brightness", "actual_brightness", "bl_power", "max_brightness",
	};

	for (size_t i = 0; i < ARRAY_SIZE(attrs); i++) {
		char value[48];
		int rc = read_attr(fd, attrs[i], value, sizeof(value));

		fprintf(out, "t_ms=%lld %s %s=%s rc=%d errno=%d\n", boot_ms(), phase,
			attrs[i], rc ? "?" : value, rc, rc < 0 ? -rc : 0);
	}
}

static void dump_disp_trace_checkpoint(int root, const char *tag)
{
	FILE *out = open_output_mode(root, "fx3-e5bh-disp-trace.txt", true);
	char id[64], val[64];
	int rc, fd;

	if (!out) {
		mark("disp_trace tag=%s open_rc=%d", tag, -errno);
		return;
	}
	rc = read_attr(proc_fd, "sys/kernel/random/boot_id", id, sizeof(id));
	fprintf(out, "\n=== tag=%s t_ms=%lld boot_id=%s ===\n",
		tag, boot_ms(), rc ? "?" : id);
	rc = read_attr(root, "sys/class/drm/card0-DSI-1/enabled", val, sizeof(val));
	fprintf(out, "dsi_enabled=%s rc=%d\n", rc ? "?" : val, rc);
	rc = read_attr(root, "sys/class/drm/card0-DSI-1/dpms", val, sizeof(val));
	fprintf(out, "dsi_dpms=%s rc=%d\n", rc ? "?" : val, rc);
	fd = openat(root, BL_DIR, O_PATH | O_DIRECTORY | O_CLOEXEC);
	if (fd >= 0) {
		bl_record(out, fd, tag);
		close(fd);
	}
	dump_file(out, root, MOD_PARAMS "/fx3_disp_state", 8);
	dump_file(out, root, MOD_PARAMS "/fx3_disp_trace", 8);
	dump_file(out, root, KGSL_PARAMS "/fx3_kgsl_stop_stage", 1);
	dump_file(out, root, KGSL_PARAMS "/fx3_kgsl_wdt_sec", 1);
	dump_file(out, root, KGSL_PARAMS "/fx3_kgsl_last_stage", 1);
	dump_file(out, root, KGSL_PARAMS "/fx3_kgsl_done_stage", 1);
	fclose(out);
}

static void maybe_write_brightness(FILE *out, int root, long long point, bool *attempted)
{
	int fd, rc;
	char enabled[32], max[32], id[64], *end;
	long level;
	FILE *light;

	fd = openat(root, BL_DIR, O_PATH | O_DIRECTORY | O_CLOEXEC);
	if (fd < 0) {
		fprintf(out, "backlight_open_rc=%d\n", -errno);
		return;
	}
	bl_record(out, fd, *attempted ? "bl_followup" : "bl_pre");
	if (*attempted || point < 24000)
		goto done;

	rc = read_attr(root, "sys/class/drm/card0-DSI-1/enabled", enabled, sizeof(enabled));
	fprintf(out, "dsi_enabled_rc=%d state=%s\n", rc, rc ? "?" : enabled);
	if (rc || strcmp(enabled, "enabled"))
		goto done;
	rc = read_attr(fd, "max_brightness", max, sizeof(max));
	if (rc)
		goto done;
	errno = 0;
	level = strtol(max, &end, 10);
	if (errno || end == max || *end || level < BL_LEVEL) {
		fprintf(out, "bl_limit_invalid raw=%s\n", max);
		goto done;
	}

	dump_disp_trace_checkpoint(root, "pre_bl_write");

	light = open_output(root, "fx3-e5bh-backlight.txt");
	if (light) {
		rc = read_attr(proc_fd, "sys/kernel/random/boot_id", id, sizeof(id));
		fprintf(light, "boot_id=%s\n", rc ? "?" : id);
		bl_record(light, fd, "bl_pre");
		fprintf(light, "t_ms=%lld bl_write_enter level=%d\n", boot_ms(), BL_LEVEL);
		fflush(light);
	} else {
		fprintf(out, "bl_log_open_rc=%d\n", -errno);
	}
	*attempted = true;
	fprintf(out, "t_ms=%lld bl_write_enter level=%d\n", boot_ms(), BL_LEVEL);
	fflush(out);
	mark("bl_write_enter level=%d", BL_LEVEL);
	rc = write_attr(fd, "brightness", "400\n");
	fprintf(out, "t_ms=%lld bl_write rc=%d errno=%d level=%d\n",
		boot_ms(), rc, rc < 0 ? -rc : 0, BL_LEVEL);
	mark("bl_write rc=%d errno=%d level=%d", rc, rc < 0 ? -rc : 0, BL_LEVEL);
	bl_record(out, fd, "bl_post");
	fflush(out);
	if (light) {
		fprintf(light, "t_ms=%lld bl_write rc=%d errno=%d level=%d\n",
			boot_ms(), rc, rc < 0 ? -rc : 0, BL_LEVEL);
		bl_record(light, fd, "bl_post");
		dump_file(light, root, MOD_PARAMS "/fx3_disp_state", 8);
		fclose(light);
	}
	dump_disp_trace_checkpoint(root, "post_bl_write");
done:
	close(fd);
}

static void capture_sample(int root, long long point, bool *attempted)
{
	char name[64], id[64], tag[32];
	int rc;
	FILE *out;

	snprintf(tag, sizeof(tag), "snap_%02lld", point / 1000);
	dump_disp_trace_checkpoint(root, tag);

	snprintf(name, sizeof(name), "fx3-e5bh-kernel-%02lld.txt", point / 1000);
	out = open_output(root, name);
	if (!out) {
		mark("kernel_snapshot target_ms=%lld open_rc=%d", point, -errno);
		return;
	}
	rc = read_attr(proc_fd, "sys/kernel/random/boot_id", id, sizeof(id));
	fprintf(out, "boot_id=%s target_ms=%lld start_ms=%lld\n",
		rc ? "?" : id, point, boot_ms());
	maybe_write_brightness(out, root, point, attempted);
	dump_file(out, root, MOD_PARAMS "/fx3_disp_state", 8);
	dump_file(out, root, MOD_PARAMS "/fx3_disp_trace", 8);
	trace_window(out, root);
	dump_file(out, root, DRI "/state", 1024);
	dump_file(out, root, DRI "/clients", 128);
	dump_file(out, root, DRI "/framebuffer", 256);
	dump_drm_objects(out, root);
	dump_dsi(out, root);
	dump_file(out, root, DEBUGFS "/dma_buf/bufinfo", 1024);
	dump_file(out, root, DEBUGFS "/kgsl/kgsl-3d0/globals", 256);
	dump_file(out, root, "proc/interrupts", 128);
	dump_file(out, root, "proc/cmdline", 4);
	dump_processes(out, root);
	fprintf(out, "end_ms=%lld\n", boot_ms());
	rc = fclose(out) < 0 ? -errno : 0;
	mark("kernel_snapshot target_ms=%lld file=/dev/%s rc=%d", point, name, rc);
}

static bool parse_int_range(const char *s, long min_v, long max_v, long *out_v)
{
	char *end = NULL;
	long v;

	while (*s == ' ' || *s == '\t')
		s++;
	if (!*s)
		return false;
	errno = 0;
	v = strtol(s, &end, 10);
	if (errno || end == s)
		return false;
	while (*end == ' ' || *end == '\t' || *end == '\r' || *end == '\n')
		end++;
	if (*end || v < min_v || v > max_v)
		return false;
	*out_v = v;
	return true;
}

static void apply_kgsl_param_file(int root, const char *file_path,
				  const char *param_path, const char *label,
				  long min_v, long max_v, bool *done)
{
	char raw[64], rb[64], buf[32];
	long val;
	int rc;

	if (*done)
		return;
	rc = read_attr(root, file_path, raw, sizeof(raw));
	if (rc)
		return;
	if (!parse_int_range(raw, min_v, max_v, &val)) {
		mark("%s_invalid raw=%s", label, raw);
		*done = true;
		return;
	}
	snprintf(buf, sizeof(buf), "%ld\n", val);
	rc = write_attr(root, param_path, buf);
	if (rc) {
		/* sysfs param may not be mounted yet; retry until deadline */
		return;
	}
	rb[0] = '\0';
	(void)read_attr(root, param_path, rb, sizeof(rb));
	mark("%s_apply val=%ld readback=%s rc=%d", label, val, rb[0] ? rb : "?", rc);
	{
		FILE *log = open_output_mode(root, "fx3-e5bm-kgsl-stage.txt", true);

		if (log) {
			fprintf(log, "t_ms=%lld %s_apply file=%s val=%ld readback=%s rc=%d\n",
				boot_ms(), label, file_path, val, rb[0] ? rb : "?", rc);
			fclose(log);
		}
	}
	*done = true;
}

static void wait_and_apply_kgsl_config(long long until_ms,
				       bool *stage_applied, bool *wdt_applied)
{
	while (boot_ms() < until_ms) {
		if (!*stage_applied || !*wdt_applied) {
			int root = pid1_root();

			if (root >= 0) {
				apply_kgsl_param_file(root, KGSL_STAGE_FILE,
						      KGSL_PARAMS "/fx3_kgsl_stop_stage",
						      "kgsl_stage", 0, 11, stage_applied);
				apply_kgsl_param_file(root, KGSL_WDT_FILE,
						      KGSL_PARAMS "/fx3_kgsl_wdt_sec",
						      "kgsl_wdt", 0, 600, wdt_applied);
				close(root);
			}
		}
		pause_ms(150);
	}
}

int main(int argc, char **argv)
{
	static const struct {
		long long ms;
		bool full;
		const char *tag;
	} schedule[] = {
		{  8000, true,  "t08" },
		{ 16000, false, "t16_flash_window" },
		{ 20000, false, "t20_esd_window" },
		{ 24000, true,  "t24" },
		{ 32000, false, "t32_post_bl" },
		{ 52000, true,  "t52" },
		{ 80000, true,  "t80" },
	};
	bool brightness_attempted = false;
	bool stage_applied = false;
	bool wdt_applied = false;

	init_diagnostics(argc, argv);
	for (size_t i = 0; i < ARRAY_SIZE(schedule); i++) {
		int root = -ENOENT;

		if (schedule[i].ms <= 16000)
			wait_and_apply_kgsl_config(schedule[i].ms,
						   &stage_applied, &wdt_applied);
		else
			while (boot_ms() < schedule[i].ms)
				pause_ms(200);
		while (boot_ms() < schedule[i].ms + 4500) {
			root = pid1_root();
			if (root >= 0)
				break;
			pause_ms(200);
		}
		if (root < 0) {
			mark("kernel_snapshot target_ms=%lld root_rc=%d", schedule[i].ms, root);
			continue;
		}
		if (schedule[i].ms == 8000) {
			apply_kgsl_param_file(root, KGSL_STAGE_FILE,
					      KGSL_PARAMS "/fx3_kgsl_stop_stage",
					      "kgsl_stage", 0, 11, &stage_applied);
			apply_kgsl_param_file(root, KGSL_WDT_FILE,
					      KGSL_PARAMS "/fx3_kgsl_wdt_sec",
					      "kgsl_wdt", 0, 600, &wdt_applied);
			if (!stage_applied)
				mark("kgsl_stage_pending_or_default val=0");
		}
		if (schedule[i].full)
			capture_sample(root, schedule[i].ms, &brightness_attempted);
		else
			dump_disp_trace_checkpoint(root, schedule[i].tag);
		close(root);
	}
	return 0;
}

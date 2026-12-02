// SPDX-License-Identifier: Apache-2.0
#define _GNU_SOURCE 1
/* Find X3 one-shot, early KMS probe. Only the worker uses DRM. */
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <limits.h>
#include <signal.h>
#include <sched.h>
#include <stdbool.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <sys/prctl.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#include <drm/drm.h>
#include <drm/drm_fourcc.h>
#include <drm/drm_mode.h>

struct fx3_msm_event_req {
	uint32_t object_id;
	uint32_t object_type;
	uint32_t event;
	uint64_t client_context;
	uint32_t index;
};
_Static_assert(sizeof(struct fx3_msm_event_req) == 32, "drm_msm_event_req ABI");
#define FX3_DRM_IOCTL_MSM_REGISTER_EVENT \
	DRM_IOW(DRM_COMMAND_BASE + 0x41, struct fx3_msm_event_req)
#define FX3_DRM_EVENT_SDE_HW_RECOVERY 0x80000007U

#define DISCOVERY_END_MS 4800
#define LAST_COMMIT_MS 5200
#define KMS_DEADLINE_MS 8000
#define WORKER_END_MS 50000
#define WATCH_END_MS 53000

static int kmsg_fd = -1;
static int proc_fd = -1;
static int dbg_fd = -1;

struct output {
	uint32_t connector, crtc, pipe;
	bool old_target_listed, old_target_equal;
	struct drm_mode_modeinfo mode;
};

struct buffer {
	uint32_t fb;
	void *memory;
	size_t size;
};

static int64_t boot_ms(void)
{
	struct timespec ts;

	if (clock_gettime(CLOCK_BOOTTIME, &ts) < 0)
		return INT64_MAX;
	return (int64_t)ts.tv_sec * 1000 + ts.tv_nsec / 1000000;
}

static bool sleep_until(int64_t ms)
{
	struct timespec ts = { .tv_sec = ms / 1000, .tv_nsec = ms % 1000 * 1000000 };
	int rc;

	do {
		rc = clock_nanosleep(CLOCK_BOOTTIME, TIMER_ABSTIME, &ts, NULL);
	} while (rc == EINTR);
	return rc == 0;
}

static void mark(const char *fmt, ...)
{
	char body[416], line[512];
	va_list ap;
	int n;

	va_start(ap, fmt);
	vsnprintf(body, sizeof(body), fmt, ap);
	va_end(ap);
	n = snprintf(line, sizeof(line), "FX3SEL E5AO t_ms=%" PRId64 " %s\n",
		     boot_ms(), body);
	if (n < 0 || (size_t)n >= sizeof(line))
		return;
	if (kmsg_fd < 0 || write(kmsg_fd, line, (size_t)n) != n)
		(void)write(STDERR_FILENO, line, (size_t)n);
}

/* Read one small procfs record without a pathname through the old root. */
static int proc_read(pid_t pid, const char *name, char *buf, size_t size)
{
	char path[64];
	ssize_t count;
	int fd, error;

	if (proc_fd < 0)
		return ENOENT;
	snprintf(path, sizeof(path), "%d/%s", pid, name);
	fd = openat(proc_fd, path, O_RDONLY | O_CLOEXEC);
	if (fd < 0)
		return errno;
	count = read(fd, buf, size - 1);
	error = errno;
	close(fd);
	if (count < 0)
		return error;
	buf[count] = 0;
	return 0;
}

static void status_field(const char *buf, const char *key, char *out, size_t size)
{
	size_t len = strlen(key);
	const char *p = buf;

	while (*p) {
		if (!strncmp(p, key, len) && p[len] == ':') {
			p += len + 1;
			p += strspn(p, " \t");
			size_t count = strcspn(p, "\n");

			if (count >= size)
				count = size - 1;
			memcpy(out, p, count);
			out[count] = 0;
			return;
		}
		p += strcspn(p, "\n");
		if (*p)
			p++;
	}
}

static void task_status(const char *phase, pid_t pid)
{
	char status[4096], state[32] = "-", ppid[16] = "-";
	char pgid[32] = "-", sid[32] = "-", pending[24] = "-", shared[24] = "-";
	char wchan[96] = "-";
	int rc = proc_read(pid, "status", status, sizeof(status));
	int wrc = proc_read(pid, "wchan", wchan, sizeof(wchan));

	if (!rc) {
		status_field(status, "State", state, sizeof(state));
		status_field(status, "PPid", ppid, sizeof(ppid));
		status_field(status, "NSpgid", pgid, sizeof(pgid));
		status_field(status, "NSsid", sid, sizeof(sid));
		status_field(status, "SigPnd", pending, sizeof(pending));
		status_field(status, "ShdPnd", shared, sizeof(shared));
	}
	if (!wrc)
		wchan[strcspn(wchan, "\r\n")] = 0;
	mark("%s pid=%d status_errno=%d ppid=%s pgid=%s sid=%s state=\"%s\" "
	     "sigpnd=%s shdpnd=%s wchan=%s wchan_errno=%d",
	     phase, pid, rc, ppid, pgid, sid, state, pending, shared, wchan, wrc);
}

static void task_identity(const char *role, const char *comm)
{
	char cgroup[256] = "-";
	int named = prctl(PR_SET_NAME, (unsigned long)comm, 0UL, 0UL, 0UL);
	int name_error = named < 0 ? errno : 0;
	pid_t session = setsid();
	int session_error = session < 0 ? errno : 0;
	int rc = proc_read(getpid(), "cgroup", cgroup, sizeof(cgroup));

	for (char *p = cgroup; *p; p++)
		if (*p == '\n' || *p == '\r')
			*p = ' ';
	mark("task_start role=%s name=%s name_errno=%d setsid_errno=%d "
	     "pid=%d ppid=%d pgid=%d sid=%d cgroup_errno=%d cgroup=\"%s\"",
	     role, comm, name_error, session_error, getpid(), getppid(), getpgrp(),
	     getsid(0), rc, cgroup);
	task_status(role, getpid());
}

/* Mirror the DRM timing/flags comparison and report the remaining fields. */
static bool same_mode(const struct drm_mode_modeinfo *a,
                      const struct drm_mode_modeinfo *b)
{
	return a->clock == b->clock && a->flags == b->flags &&
		a->hdisplay == b->hdisplay && a->hsync_start == b->hsync_start &&
		a->hsync_end == b->hsync_end && a->htotal == b->htotal &&
		a->hskew == b->hskew && a->vdisplay == b->vdisplay &&
		a->vsync_start == b->vsync_start && a->vsync_end == b->vsync_end &&
		a->vtotal == b->vtotal && a->vscan == b->vscan;
}

static void log_mode(const char *phase, const struct drm_mode_modeinfo *m)
{
	mark("%s name=%.32s clock_khz=%u h=%u/%u/%u/%u hskew=%u "
	     "v=%u/%u/%u/%u vscan=%u refresh=%u flags=%#x type=%#x",
	     phase, m->name, m->clock, m->hdisplay, m->hsync_start,
	     m->hsync_end, m->htotal, m->hskew, m->vdisplay,
	     m->vsync_start, m->vsync_end, m->vtotal, m->vscan,
	     m->vrefresh, m->flags, m->type);
}

static int discover(int fd, struct output *out)
{
	uint32_t connectors[16], crtcs[32];
	struct drm_mode_card_res res = {
		.connector_id_ptr = (uintptr_t)connectors,
		.crtc_id_ptr = (uintptr_t)crtcs,
		.count_connectors = sizeof(connectors) / sizeof(connectors[0]),
		.count_crtcs = sizeof(crtcs) / sizeof(crtcs[0]),
	};
	const struct drm_mode_modeinfo expected = {
		.clock = 347310,
		.hdisplay = 1080, .hsync_start = 1144, .hsync_end = 1146, .htotal = 1194,
		.vdisplay = 2412, .vsync_start = 2414, .vsync_end = 2416, .vtotal = 2424,
	};

	if (ioctl(fd, DRM_IOCTL_MODE_GETRESOURCES, &res) < 0)
		return -1;
	if (res.count_connectors > sizeof(connectors) / sizeof(connectors[0]) ||
	    res.count_crtcs > sizeof(crtcs) / sizeof(crtcs[0])) {
		errno = EOVERFLOW;
		return -1;
	}

	for (uint32_t i = 0; i < res.count_connectors; i++) {
		struct drm_mode_modeinfo modes[64];
		uint32_t encoders[8];
		struct drm_mode_get_connector conn = {
			.connector_id = connectors[i],
			.count_modes = 1,
			.modes_ptr = (uintptr_t)modes,
		};

		if (ioctl(fd, DRM_IOCTL_MODE_GETCONNECTOR, &conn) < 0)
			return -1;
		if (conn.connector_type != DRM_MODE_CONNECTOR_DSI ||
		    conn.connector_type_id != 1)
			continue;

		/* Cold bind never populated a splash mode or a legacy route. */
		conn = (struct drm_mode_get_connector){ .connector_id = connectors[i] };
		if (ioctl(fd, DRM_IOCTL_MODE_GETCONNECTOR, &conn) < 0)
			return -1;
		conn.count_modes = sizeof(modes) / sizeof(modes[0]);
		conn.modes_ptr = (uintptr_t)modes;
		conn.count_encoders = sizeof(encoders) / sizeof(encoders[0]);
		conn.encoders_ptr = (uintptr_t)encoders;
		conn.count_props = 0;
		if (ioctl(fd, DRM_IOCTL_MODE_GETCONNECTOR, &conn) < 0)
			return -1;
		if (conn.connection != 1 || conn.encoder_id || conn.count_encoders != 1 ||
		    conn.count_modes > sizeof(modes) / sizeof(modes[0])) {
			errno = EINVAL;
			return -1;
		}

		const struct drm_mode_modeinfo *mode = NULL;
		for (uint32_t k = 0; k < conn.count_modes; k++) {
			if (!strncmp(modes[k].name, "1080x2412x120cmd", sizeof(modes[k].name)) &&
			    modes[k].vrefresh == 120 && same_mode(&modes[k], &expected)) {
				mode = &modes[k];
				break;
			}
		}
		if (!mode) {
			errno = ENOENT;
			return -1;
		}

		struct drm_mode_get_encoder enc = { .encoder_id = encoders[0] };
		if (ioctl(fd, DRM_IOCTL_MODE_GETENCODER, &enc) < 0)
			return -1;
		if (enc.crtc_id) {
			errno = EBUSY;
			return -1;
		}
		for (uint32_t j = 0; j < res.count_crtcs; j++) {
			struct drm_mode_crtc initial = { .crtc_id = crtcs[j] };

			if (!(enc.possible_crtcs & (1U << j)))
				continue;
			if (ioctl(fd, DRM_IOCTL_MODE_GETCRTC, &initial) < 0)
				return -1;
			mark("cold_initial conn=%u enc=%u crtc=%u pipe=%u fb=%u valid=%u",
			     conn.connector_id, enc.encoder_id, crtcs[j], j,
			     initial.fb_id, initial.mode_valid);
			if (initial.fb_id || initial.mode_valid) {
				errno = EBUSY;
				return -1;
			}
			*out = (struct output){
				.connector = conn.connector_id, .crtc = crtcs[j],
				.pipe = j, .mode = *mode,
			};
			log_mode("cold_target", mode);
			return 0;
		}
	}
	errno = EAGAIN;
	return -1;
}

static void fill_pattern(const struct drm_mode_create_dumb *dumb, void *memory)
{
	static const uint32_t colors[] = {
		0x00ff0000, 0x0000ff00, 0x000000ff, 0x00ffffff,
		0x00ffff00, 0x0000ffff, 0x00ff00ff, 0x00000000,
	};
	uint32_t n = sizeof(colors) / sizeof(colors[0]);

	for (uint32_t y = 0; y < dumb->height; y++) {
		uint32_t *row = (uint32_t *)((char *)memory + (size_t)y * dumb->pitch);

		for (uint32_t x = 0; x < dumb->width; x++)
			row[x] = colors[x * n / dumb->width];
	}
}

static int make_buffer(int fd, const struct drm_mode_modeinfo *mode,
		       struct buffer *buf)
{
	struct drm_mode_create_dumb dumb = {
		.width = mode->hdisplay, .height = mode->vdisplay, .bpp = 32,
	};
	struct drm_mode_map_dumb map = { 0 };
	const char *step = "create_dumb";

	if (ioctl(fd, DRM_IOCTL_MODE_CREATE_DUMB, &dumb) < 0)
		goto fail;
	if (dumb.pitch < dumb.width * 4 || dumb.pitch % 4 ||
	    dumb.size < (uint64_t)dumb.pitch * dumb.height || dumb.size > SIZE_MAX) {
		errno = EOVERFLOW;
		step = "dumb_layout";
		goto fail;
	}
	map.handle = dumb.handle;
	step = "map_dumb";
	if (ioctl(fd, DRM_IOCTL_MODE_MAP_DUMB, &map) < 0)
		goto fail;
	step = "mmap";
	void *memory = mmap(NULL, (size_t)dumb.size, PROT_READ | PROT_WRITE,
			    MAP_SHARED, fd, (off_t)map.offset);
	if (memory == MAP_FAILED)
		goto fail;
	buf->memory = memory;
	buf->size = (size_t)dumb.size;
	fill_pattern(&dumb, memory);

	struct drm_mode_fb_cmd2 fb = {
		.width = dumb.width, .height = dumb.height, .pixel_format = DRM_FORMAT_XRGB8888,
		.handles = { dumb.handle }, .pitches = { dumb.pitch },
	};
	step = "addfb2";
	if (ioctl(fd, DRM_IOCTL_MODE_ADDFB2, &fb) < 0)
		goto fail;
	buf->fb = fb.fb_id;
	mark("buffer frame=A fb=%u pitch=%u size=%zu pattern=vertical",
	     buf->fb, dumb.pitch, buf->size);
	return 0;

fail:
	mark("buffer_fail frame=A step=%s errno=%d", step, errno);
	return -1;
}

/* ---- panic guard: debugfs evtlog/panic off in a private mount ns ---- */

static void backlight_on(void);

static int read_text_at(int dirfd, const char *path, char *buf, size_t cap)
{
	int fd = openat(dirfd, path, O_RDONLY | O_CLOEXEC);
	ssize_t n;

	if (fd < 0)
		return errno;
	n = read(fd, buf, cap - 1);
	close(fd);
	if (n < 0)
		return errno;
	if ((size_t)n >= cap)
		n = (ssize_t)cap - 1;
	buf[n] = 0;
	return 0;
}

static void open_debugfs(void)
{
	int fd = open("/sys/kernel/debug", O_RDONLY | O_DIRECTORY | O_CLOEXEC);
	int probe, mrc;

	if (fd >= 0) {
		probe = openat(fd, "dri/0/debug", O_RDONLY | O_DIRECTORY | O_CLOEXEC);
		if (probe >= 0) {
			close(probe);
			dbg_fd = fd;
			mark("debugfs source=sys_kernel_debug fd_ok=1");
			return;
		}
		close(fd);
	}
	/* SwitchRoot enumerates every old-root mount; keep this private. */
	if (unshare(CLONE_NEWNS) < 0) {
		mark("debugfs_unshare_fail errno=%d", errno);
		return;
	}
	if (mkdir("/fx3dbg", 0700) < 0 && errno != EEXIST) {
		mark("debugfs_fail step=mkdir errno=%d", errno);
		return;
	}
	mrc = mount("debugfs", "/fx3dbg", "debugfs",
		    MS_NOSUID | MS_NODEV | MS_NOEXEC, NULL);
	if (mrc < 0) {
		mark("debugfs_mount_fail errno=%d", errno);
		return;
	}
	dbg_fd = open("/fx3dbg", O_RDONLY | O_DIRECTORY | O_CLOEXEC);
	mark("debugfs source=private_mount fd_ok=%d", dbg_fd >= 0);
}

static int write_u32_dbg(const char *path, unsigned value, long *readback)
{
	char text[24], back[32];
	int fd, rc;
	size_t len;

	*readback = -1;
	if (dbg_fd < 0)
		return ENOENT;
	fd = openat(dbg_fd, path, O_WRONLY | O_CLOEXEC);
	if (fd < 0)
		return errno;
	len = (size_t)snprintf(text, sizeof(text), "%u\n", value);
	rc = write(fd, text, len) == (ssize_t)len ? 0 : errno;
	close(fd);
	if (rc)
		return rc;
	rc = read_text_at(dbg_fd, path, back, sizeof(back));
	if (!rc)
		*readback = strtol(back, NULL, 0);
	return rc;
}

static bool debugfs_guard(void)
{
	char name[64] = "-";
	long enable_back, panic_back;
	int nrc = read_text_at(dbg_fd, "dri/0/name", name, sizeof(name));
	int erc = write_u32_dbg("dri/0/debug/enable", 0, &enable_back);
	int prc = write_u32_dbg("dri/0/debug/panic", 0, &panic_back);
	bool ok = !nrc && strstr(name, "msm_drm") && !erc && !prc &&
		  enable_back == 0 && panic_back == 0;

	mark("guard_debugfs name_errno=%d name=\"%.40s\" enable_errno=%d enable=%ld "
	     "panic_errno=%d panic=%ld ok=%d", nrc, name, erc, enable_back,
	     prc, panic_back, ok);
	return ok;
}

static void clock_counts(const char *phase)
{
	static const char *const names[] = {
		"disp_cc_mdss_byte0_clk_src",
		"disp_cc_mdss_esc0_clk_src",
		"disp_cc_mdss_pclk0_clk_src",
		"disp_cc_mdss_byte0_clk",
		"disp_cc_mdss_byte0_intf_clk",
		"disp_cc_mdss_esc0_clk",
		"disp_cc_mdss_pclk0_clk",
		"dsi0_phy_pll_out_dsiclk",
		"dsi0pll_vco_clk",
	};

	for (size_t i = 0; i < sizeof(names) / sizeof(names[0]); i++) {
		char path[128], prep[32], enable[32];
		int prc, erc;

		snprintf(path, sizeof(path), "clk/%s/clk_prepare_count", names[i]);
		prc = read_text_at(dbg_fd, path, prep, sizeof(prep));
		snprintf(path, sizeof(path), "clk/%s/clk_enable_count", names[i]);
		erc = read_text_at(dbg_fd, path, enable, sizeof(enable));
		mark("clock_count phase=%s clk=%s prepare=%ld enable=%ld prepare_errno=%d enable_errno=%d",
		     phase, names[i], prc ? -1L : strtol(prep, NULL, 10),
		     erc ? -1L : strtol(enable, NULL, 10), prc, erc);
	}
}

static int run_kms(int fd)
{
	struct buffer a = { 0 };
	struct output out;
	const char *step = "set_master";

	if (ioctl(fd, DRM_IOCTL_SET_MASTER, 0) < 0)
		goto fail;

	step = "guard";
	open_debugfs();
	bool debug_guard = debugfs_guard();
	mark("guard_result debugfs=%d", debug_guard);
	if (!debug_guard) {
		mark("guard_stop no_commit=1 reason=debugfs");
		return 1;
	}

	step = "discover";
	while (discover(fd, &out) < 0) {
		int64_t now = boot_ms();

		if (errno != EAGAIN || now >= DISCOVERY_END_MS || !sleep_until(now + 100))
			goto fail;
	}
	clock_counts("before_a");

	step = "buffer";
	if (make_buffer(fd, &out.mode, &a) < 0)
		goto fail;

	step = "setcrtc";
	if (boot_ms() >= LAST_COMMIT_MS) {
		errno = ETIMEDOUT;
		goto fail;
	}
	struct drm_mode_crtc mode_crtc = {
		.crtc_id = out.crtc,
		.fb_id = a.fb,
		.x = 0, .y = 0,
		.mode_valid = 1,
		.mode = out.mode,
		.count_connectors = 1,
		.set_connectors_ptr = (uintptr_t)&out.connector,
	};
	mark("setcrtc_begin frame=A fb=%u", a.fb);
	if (ioctl(fd, DRM_IOCTL_MODE_SETCRTC, &mode_crtc) < 0)
		goto fail;
	mark("setcrtc_result frame=A rc=0 fb=%u", a.fb);

	step = "post_commit_getcrtc";
	struct drm_mode_crtc current = { .crtc_id = out.crtc };
	if (ioctl(fd, DRM_IOCTL_MODE_GETCRTC, &current) < 0)
		goto fail;
	bool match = current.fb_id == a.fb && current.mode_valid &&
		same_mode(&current.mode, &out.mode);
	mark("post_commit_crtc fb=%u valid=%u match=%u", current.fb_id,
	     current.mode_valid, match);
	if (match)
		backlight_on();
	return match ? 0 : 2;

fail:
	mark("probe_stop step=%s errno=%d", step, errno);
	return 1;
}

/*
 * The SDC FHD timing's on-command has sleep-out (0x11) and TE-on (0x35) but
 * no DISPLAY_ON: the panel sends 0x29 only from DSI_CMD_POST_ON_BACKLIGHT,
 * i.e. oplus_panel_post_on_backlight() on the first non-zero backlight
 * (dsi_display_set_backlight).  Without a compositor nobody sets it, so the
 * panel stays display-off (0x0A reads 0x99) and ESD reports PANEL_DEAD.
 */
#define BL_DIR "/sys/class/backlight/panel0-backlight"
#define BL_LEVEL 400 /* qcom,mdss-brightness-default-level = <0x190> */
/* E5ar: the backlight class node is registered after the first commit. */
#define BL_WAIT_MS 6000
#define BL_POLL_MS 100

static void backlight_on(void)
{
	char text[24], power[16] = "-", actual[16] = "-", bright[16] = "-";
	int fd, rc = 0;
	size_t len;
	int64_t start = boot_ms(), waited;
	bool ready;

	/* Bounded: one poll every 100 ms, at most 4.5 s, then give up. */
	mark("backlight_wait start path=%s timeout_ms=%d poll_ms=%d",
	     BL_DIR "/brightness", BL_WAIT_MS, BL_POLL_MS);
	for (;;) {
		ready = access(BL_DIR "/brightness", W_OK) == 0;
		waited = boot_ms() - start;
		if (ready || waited >= BL_WAIT_MS)
			break;
		(void)sleep_until(boot_ms() + BL_POLL_MS);
	}
	if (!ready) {
		mark("backlight_wait ready=0 waited_ms=%d errno=%d", BL_WAIT_MS, errno);
		return;
	}
	mark("backlight_wait ready=1 waited_ms=%" PRId64, waited);

	int prc = read_text_at(AT_FDCWD, BL_DIR "/bl_power", power, sizeof(power));
	fd = open(BL_DIR "/brightness", O_WRONLY | O_CLOEXEC);
	if (fd < 0) {
		rc = errno;
	} else {
		len = (size_t)snprintf(text, sizeof(text), "%d\n", BL_LEVEL);
		if (write(fd, text, len) != (ssize_t)len)
			rc = errno ? errno : EIO;
		close(fd);
	}
	int brc = read_text_at(AT_FDCWD, BL_DIR "/brightness", bright, sizeof(bright));
	int arc = read_text_at(AT_FDCWD, BL_DIR "/actual_brightness", actual, sizeof(actual));
	strtok(power, "\n");
	strtok(bright, "\n");
	strtok(actual, "\n");
	mark("backlight_on level=%d waited_ms=%" PRId64 " write_errno=%d bl_power=%s power_errno=%d "
	     "brightness=%s brightness_errno=%d actual=%s actual_errno=%d",
	     BL_LEVEL, waited, rc, power, prc, bright, brc, actual, arc);
}

static int supervise(pid_t worker)
{
	int status;
	bool deadline = false;

	for (;;) {
		pid_t rc = waitpid(worker, &status, WNOHANG);

		if (rc == worker) {
			mark("worker_reaped pid=%d exited=%d code=%d signaled=%d signal=%d",
			     worker, WIFEXITED(status), WIFEXITED(status) ? WEXITSTATUS(status) : -1,
			     WIFSIGNALED(status), WIFSIGNALED(status) ? WTERMSIG(status) : 0);
			return WIFEXITED(status) ? WEXITSTATUS(status) : 1;
		}
		if (rc < 0 && errno != EINTR) {
			mark("waitpid_fail pid=%d errno=%d", worker, errno);
			return 1;
		}
		mark("watch_heartbeat pid=%d ppid=%d pgid=%d sid=%d worker=%d",
		     getpid(), getppid(), getpgrp(), getsid(0), worker);
		task_status("worker_status", worker);
		int64_t now = boot_ms();

		if (!deadline && now >= KMS_DEADLINE_MS) {
			mark("watch_probe_window_end worker=%d check_worker_idle=1", worker);
			deadline = true;
		}
		if (now >= WATCH_END_MS || !sleep_until(now + 2000)) {
			mark("worker_unreaped pid=%d", worker);
			return 1;
		}
	}
}

static int inherited_fd(const char *arg)
{
	char *tail;
	long value = strtol(arg, &tail, 10);

	if (tail == arg || *tail || value < 3 || value > INT_MAX ||
	    fcntl((int)value, F_GETFD) < 0)
		return -1;
	return (int)value;
}

int main(int argc, char **argv)
{
	int card_fd = -1;

	if (argc == 4) {
		kmsg_fd = inherited_fd(argv[1]);
		proc_fd = inherited_fd(argv[2]);
		card_fd = inherited_fd(argv[3]);
	}
	if (kmsg_fd < 0)
		kmsg_fd = open("/dev/kmsg", O_WRONLY | O_NONBLOCK | O_CLOEXEC);
	if (proc_fd < 0)
		proc_fd = open("/proc", O_RDONLY | O_DIRECTORY | O_CLOEXEC);
	if (card_fd < 0) {
		mark("card_fd_invalid");
		return 1;
	}
	task_identity("watch", "fx3-e5ao-watch");
	/* Keep E5af's disposition for ordinary group/terminal signals. */
	(void)signal(SIGTERM, SIG_IGN);
	(void)signal(SIGHUP, SIG_IGN);
	(void)signal(SIGINT, SIG_IGN);

	pid_t worker = fork();

	if (worker < 0) {
		mark("fork_fail errno=%d", errno);
		return 1;
	}
	if (worker != 0) {
		close(card_fd);
		return supervise(worker);
	}

	task_identity("worker", "fx3-e5ao-kms");
	int ret = run_kms(card_fd);

	if (ret != 0) {
		/* A failed probe must not hold DRM master: it can block the
		 * Android display stack and the reboot path. */
		(void)ioctl(card_fd, DRM_IOCTL_DROP_MASTER, 0);
		mark("worker_exit_fail ret=%d drop_master=1", ret);
		if (close(card_fd) < 0)
			mark("close_fail errno=%d", errno);
		return ret;
	}

	/* Hold the FB fd, but release master at 12 s so the Android
	 * display stack and a bounded reboot are not blocked. */
	if (boot_ms() < 5400) {
		(void)sleep_until(5400);
		clock_counts("idle");
	}
	if (boot_ms() < 9800) {
		(void)sleep_until(9800);
		clock_counts("after_esd_window");
	}
	if (boot_ms() < 12000)
		(void)sleep_until(12000);
	mark("master_release_begin");
	(void)ioctl(card_fd, DRM_IOCTL_DROP_MASTER, 0);
	mark("master_release_end");

	mark("worker_idle ret=%d holding_card=1 until_ms=%d", ret, WORKER_END_MS);
	if (boot_ms() < WORKER_END_MS)
		(void)sleep_until(WORKER_END_MS);
	mark("close_begin ret=%d", ret);
	if (close(card_fd) < 0) {
		mark("close_fail errno=%d", errno);
		ret = 1;
	}
	mark("worker_exit ret=%d", ret);
	return ret;
}

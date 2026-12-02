// SPDX-License-Identifier: Apache-2.0
/*
 * Find X3 one-shot early KMS probe, E5ai.
 *
 * Differences from E5ag:
 *  - Guard against the SDE frame-done-timeout fatal dump/panic path before
 *    any commit (debugfs evtlog/panic off, or SDE HW-recovery listener).
 *  - Commit A at the CRTC's active (splash) mode instead of forcing
 *    1080x2412@120.
 *  - B1 page flip immediately after A (inside the encoder idle window),
 *    then an idle gap, then B2 (flip back to A) after idle power collapse.
 *  - /proc/interrupts and clock debugfs snapshots around every step.
 *  - No vblank sampling; the DRM fd is held until 45 s.
 */
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <limits.h>
#include <poll.h>
#include <signal.h>
#include <stdbool.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/mount.h>
#include <sys/prctl.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#include <drm/drm.h>
#include <drm/drm_fourcc.h>
#include <drm/drm_mode.h>

/* Set to 0 for the conservative variant that never re-enters idle-exit. */
#ifndef FX3_B2_ENABLE
#define FX3_B2_ENABLE 1
#endif

#define DISCOVERY_END_MS 22000
#define LAST_COMMIT_MS 12000
#define B2_MAX_AFTER_A_MS 3000
#define IDLE_GAP_MS 1500
#define EVENT_WAIT_MS 1500
#define KMS_HOLD_UNTIL_MS 45000
#define POST_ESD_SNAPSHOT_AFTER_A_MS 6500
#define WORKER_END_MS 50000
#define WATCH_END_MS 53000
#define COOKIE_B1 UINT64_C(0x4535414900000001)
#define COOKIE_B2 UINT64_C(0x4535414900000002)

/* Vendor msm_drm custom event UAPI (display-drivers sde_drm.h). */
struct fx3_msm_event_req {
	__u32 object_id;
	__u32 object_type;
	__u32 event;
	__u64 client_context;
	__u32 index;
};
_Static_assert(sizeof(struct fx3_msm_event_req) == 32, "drm_msm_event_req ABI");
#define FX3_DRM_IOCTL_MSM_REGISTER_EVENT \
	DRM_IOW(DRM_COMMAND_BASE + 0x41, struct fx3_msm_event_req)
#define FX3_DRM_EVENT_PANEL_DEAD 0x80000006U
#define FX3_DRM_EVENT_SDE_HW_RECOVERY 0x80000007U

static int kmsg_fd = -1;
static int proc_fd = -1;
static int dbg_fd = -1;

struct output {
	uint32_t connector, encoder, crtc, pipe, count_modes;
	struct drm_mode_modeinfo modes[64];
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
	n = snprintf(line, sizeof(line), "FX3SEL E5AI t_ms=%" PRId64 " %s\n",
		     boot_ms(), body);
	if (n < 0 || (size_t)n >= sizeof(line))
		return;
	if (kmsg_fd < 0 || write(kmsg_fd, line, (size_t)n) != n)
		(void)write(STDERR_FILENO, line, (size_t)n);
}

/* Read a small file relative to a directory fd. */
static int read_at(int dirfd, const char *path, char *buf, size_t size)
{
	ssize_t count;
	int fd, error;

	if (dirfd < 0)
		return ENOENT;
	fd = openat(dirfd, path, O_RDONLY | O_CLOEXEC);
	if (fd < 0)
		return errno;
	count = read(fd, buf, size - 1);
	error = errno;
	close(fd);
	if (count < 0)
		return error;
	buf[count] = 0;
	buf[strcspn(buf, "\r\n")] = 0;
	return 0;
}

static int proc_read(pid_t pid, const char *name, char *buf, size_t size)
{
	char path[64];

	snprintf(path, sizeof(path), "%d/%s", pid, name);
	return read_at(proc_fd, path, buf, size);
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
	char path[64];
	int fd, rc, wrc;
	ssize_t count;

	/* status needs more than one line, so read it unfiltered. */
	snprintf(path, sizeof(path), "%d/status", pid);
	fd = proc_fd < 0 ? -1 : openat(proc_fd, path, O_RDONLY | O_CLOEXEC);
	rc = fd < 0 ? (proc_fd < 0 ? ENOENT : errno) : 0;
	if (fd >= 0) {
		count = read(fd, status, sizeof(status) - 1);
		rc = count < 0 ? errno : 0;
		status[count < 0 ? 0 : count] = 0;
		close(fd);
	}
	wrc = proc_read(pid, "wchan", wchan, sizeof(wchan));
	if (!rc) {
		status_field(status, "State", state, sizeof(state));
		status_field(status, "PPid", ppid, sizeof(ppid));
		status_field(status, "NSpgid", pgid, sizeof(pgid));
		status_field(status, "NSsid", sid, sizeof(sid));
		status_field(status, "SigPnd", pending, sizeof(pending));
		status_field(status, "ShdPnd", shared, sizeof(shared));
	}
	mark("%s pid=%d status_errno=%d ppid=%s pgid=%s sid=%s state=\"%s\" "
	     "sigpnd=%s shdpnd=%s wchan=%s wchan_errno=%d",
	     phase, pid, rc, ppid, pgid, sid, state, pending, shared, wchan, wrc);
}

static void task_identity(const char *role, const char *comm)
{
	int named = prctl(PR_SET_NAME, (unsigned long)comm, 0UL, 0UL, 0UL);
	int name_error = named < 0 ? errno : 0;
	pid_t session = setsid();
	int session_error = session < 0 ? errno : 0;

	mark("task_start role=%s name=%s name_errno=%d setsid_errno=%d "
	     "pid=%d ppid=%d pgid=%d sid=%d",
	     role, comm, name_error, session_error, getpid(), getppid(), getpgrp(),
	     getsid(0));
	task_status(role, getpid());
}

/* ---- debugfs access and the fatal-dump guard ---- */

static void open_debugfs(void)
{
	int fd = open("/sys/kernel/debug", O_RDONLY | O_DIRECTORY | O_CLOEXEC);
	int probe, mrc, merr = 0;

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
	/* Private, immediately detached mount; the directory fd keeps it alive. */
	if (mkdir("/fx3dbg", 0700) < 0 && errno != EEXIST) {
		mark("debugfs_fail step=mkdir errno=%d", errno);
		return;
	}
	mrc = mount("debugfs", "/fx3dbg", "debugfs", MS_NOSUID | MS_NODEV | MS_NOEXEC, NULL);
	if (mrc < 0)
		merr = errno;
	if (!mrc)
		dbg_fd = open("/fx3dbg", O_RDONLY | O_DIRECTORY | O_CLOEXEC);
	if (!mrc)
		(void)umount2("/fx3dbg", MNT_DETACH);
	(void)rmdir("/fx3dbg");
	mark("debugfs source=private_mount mount_errno=%d fd_ok=%d", merr, dbg_fd >= 0);
}

static int write_u32_dbg(const char *path, unsigned value, long *readback)
{
	char text[24], back[32];
	int fd, len, rc;

	*readback = -1;
	if (dbg_fd < 0)
		return ENOENT;
	fd = openat(dbg_fd, path, O_WRONLY | O_CLOEXEC);
	if (fd < 0)
		return errno;
	len = snprintf(text, sizeof(text), "%u\n", value);
	rc = write(fd, text, (size_t)len) == len ? 0 : errno;
	close(fd);
	if (rc)
		return rc;
	rc = read_at(dbg_fd, path, back, sizeof(back));
	if (!rc)
		*readback = strtol(back, NULL, 0);
	return rc;
}

/*
 * sde_dbg_dump() returns immediately when the evtlog enable mask is 0, which
 * removes both the SDE_DBG_BUILT_IN_ALL register/debug-bus dump and the
 * SDE_DBG_DUMP(0, "panic") call on a command-mode frame-done timeout.
 * panic=0 is a second, independent off switch inside _sde_dump_array().
 */
static bool debugfs_guard(void)
{
	char name[64] = "-";
	long enable_back, panic_back;
	int nrc = read_at(dbg_fd, "dri/0/name", name, sizeof(name));
	int erc = write_u32_dbg("dri/0/debug/enable", 0, &enable_back);
	int prc = write_u32_dbg("dri/0/debug/panic", 0, &panic_back);
	bool ok = !nrc && strstr(name, "msm_drm") && !erc && !prc &&
		  enable_back == 0 && panic_back == 0;

	mark("guard_debugfs name_errno=%d name=\"%.40s\" enable_errno=%d enable=%ld "
	     "panic_errno=%d panic=%ld ok=%d", nrc, name, erc, enable_back, prc,
	     panic_back, ok);
	return ok;
}

static int register_event(int fd, uint32_t conn, uint32_t event)
{
	struct fx3_msm_event_req req = {
		.object_id = conn, .object_type = DRM_MODE_OBJECT_CONNECTOR,
		.event = event, .client_context = 0x4535414900000000ULL | event,
	};
	int rc = ioctl(fd, FX3_DRM_IOCTL_MSM_REGISTER_EVENT, &req);
	int error = rc < 0 ? errno : 0;

	mark("register_event conn=%u event=%#x rc=%d errno=%d", conn, event, rc, error);
	return rc < 0 ? error : 0;
}

/* ---- snapshots ---- */

static void irq_snapshot(const char *tag)
{
	static char buf[131072];
	static const char *const keys[] = { "msm_drm", "mdss", "dsi", "sde", "MDSS" };
	size_t used = 0;
	ssize_t got;
	int fd, lines = 0;

	if (proc_fd < 0 || (fd = openat(proc_fd, "interrupts", O_RDONLY | O_CLOEXEC)) < 0) {
		mark("irq_fail tag=%s errno=%d", tag, proc_fd < 0 ? ENOENT : errno);
		return;
	}
	while (used < sizeof(buf) - 1 &&
	       (got = read(fd, buf + used, sizeof(buf) - 1 - used)) > 0)
		used += (size_t)got;
	close(fd);
	buf[used] = 0;
	for (char *line = buf, *next; *line; line = next) {
		next = line + strcspn(line, "\n");
		if (*next)
			*next++ = 0;
		bool match = false;

		for (size_t k = 0; k < sizeof(keys) / sizeof(keys[0]); k++)
			if (strstr(line, keys[k]))
				match = true;
		if (!match)
			continue;
		char *p = line + strspn(line, " ");
		char *colon = strchr(p, ':');
		uint64_t total = 0;

		if (!colon)
			continue;
		*colon = 0;
		char *q = colon + 1;

		for (;;) {
			q += strspn(q, " ");
			if (*q < '0' || *q > '9')
				break;
			char *end;
			unsigned long long v = strtoull(q, &end, 10);

			if (*end && *end != ' ')
				break;
			total += v;
			q = end;
		}
		mark("irq tag=%s irq=%.12s total=%" PRIu64 " desc=\"%.80s\"", tag, p, total, q);
		if (++lines >= 24)
			break;
	}
	mark("irq_done tag=%s lines=%d", tag, lines);
}

static void clk_snapshot(const char *tag)
{
	static const char *const names[] = {
		"dsi0pll_vco_clk", "dsi0_phy_pll_out_dsiclk", "dsi0_phy_pll_out_byteclk",
		"disp_cc_mdss_pclk0_clk_src", "disp_cc_mdss_pclk0_clk",
		"disp_cc_mdss_byte0_clk_src", "disp_cc_mdss_byte0_clk",
		"disp_cc_mdss_byte0_intf_clk", "disp_cc_mdss_esc0_clk",
		"disp_cc_mdss_mdp_clk",
	};

	for (size_t i = 0; i < sizeof(names) / sizeof(names[0]); i++) {
		char path[128], rate[32] = "-", prep[16] = "-", en[16] = "-";
		int r1, r2, r3;

		snprintf(path, sizeof(path), "clk/%s/clk_rate", names[i]);
		r1 = read_at(dbg_fd, path, rate, sizeof(rate));
		snprintf(path, sizeof(path), "clk/%s/clk_prepare_count", names[i]);
		r2 = read_at(dbg_fd, path, prep, sizeof(prep));
		snprintf(path, sizeof(path), "clk/%s/clk_enable_count", names[i]);
		r3 = read_at(dbg_fd, path, en, sizeof(en));
		mark("clk tag=%s name=%s rate=%s prepare=%s enable=%s errno=%d/%d/%d",
		     tag, names[i], rate, prep, en, r1, r2, r3);
	}
}

static void snapshot(const char *tag)
{
	irq_snapshot(tag);
	clk_snapshot(tag);
}

static void sync_state_probe(void)
{
	static const char *const paths[] = {
		"/sys/devices/platform/soc/af00000.qcom,dispcc/state_synced",
		"/sys/bus/platform/devices/af00000.qcom,dispcc/state_synced",
	};

	for (size_t i = 0; i < sizeof(paths) / sizeof(paths[0]); i++) {
		char value[16] = "-";
		int rc = read_at(AT_FDCWD, paths[i], value, sizeof(value));

		mark("dispcc_state_synced path=%zu value=%s errno=%d", i, value, rc);
	}
}

/* ---- KMS ---- */

static void log_mode(const char *what, const struct drm_mode_modeinfo *m)
{
	mark("%s name=%.32s clock_khz=%u h=%u/%u/%u/%u v=%u/%u/%u/%u vrefresh=%u "
	     "flags=%#x type=%#x", what, m->name, m->clock, m->hdisplay, m->hsync_start,
	     m->hsync_end, m->htotal, m->vdisplay, m->vsync_start, m->vsync_end,
	     m->vtotal, m->vrefresh, m->flags, m->type);
}

static bool same_timing(const struct drm_mode_modeinfo *a, const struct drm_mode_modeinfo *b)
{
	return a->clock == b->clock && a->hdisplay == b->hdisplay &&
	       a->hsync_start == b->hsync_start && a->hsync_end == b->hsync_end &&
	       a->htotal == b->htotal && a->vdisplay == b->vdisplay &&
	       a->vsync_start == b->vsync_start && a->vsync_end == b->vsync_end &&
	       a->vtotal == b->vtotal && a->vrefresh == b->vrefresh && a->flags == b->flags;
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

	if (ioctl(fd, DRM_IOCTL_MODE_GETRESOURCES, &res) < 0)
		return -1;
	if (res.count_connectors > sizeof(connectors) / sizeof(connectors[0]) ||
	    res.count_crtcs > sizeof(crtcs) / sizeof(crtcs[0])) {
		errno = EOVERFLOW;
		return -1;
	}
	for (uint32_t i = 0; i < res.count_connectors; i++) {
		struct drm_mode_get_connector conn = { .connector_id = connectors[i] };

		/* Cached metadata first, without forcing a probe of others. */
		conn.count_modes = 1;
		conn.modes_ptr = (uintptr_t)out->modes;
		if (ioctl(fd, DRM_IOCTL_MODE_GETCONNECTOR, &conn) < 0)
			return -1;
		if (conn.connector_type != DRM_MODE_CONNECTOR_DSI ||
		    conn.connector_type_id != 1)
			continue;
		conn = (struct drm_mode_get_connector){ .connector_id = connectors[i] };
		if (ioctl(fd, DRM_IOCTL_MODE_GETCONNECTOR, &conn) < 0)
			return -1;
		if (conn.connection != 1 || !conn.count_modes) {
			errno = EAGAIN;
			return -1;
		}
		if (conn.count_modes > sizeof(out->modes) / sizeof(out->modes[0])) {
			errno = EOVERFLOW;
			return -1;
		}
		conn.modes_ptr = (uintptr_t)out->modes;
		conn.count_encoders = 0;
		conn.count_props = 0;
		if (ioctl(fd, DRM_IOCTL_MODE_GETCONNECTOR, &conn) < 0)
			return -1;
		if (conn.connection != 1 || !conn.count_modes ||
		    conn.count_modes > sizeof(out->modes) / sizeof(out->modes[0])) {
			errno = EAGAIN;
			return -1;
		}

		struct drm_mode_get_encoder enc = { .encoder_id = conn.encoder_id };

		if (!enc.encoder_id) {
			errno = EAGAIN;
			return -1;
		}
		if (ioctl(fd, DRM_IOCTL_MODE_GETENCODER, &enc) < 0)
			return -1;
		for (uint32_t j = 0; j < res.count_crtcs; j++) {
			if (crtcs[j] != enc.crtc_id || !(enc.possible_crtcs & (1U << j)))
				continue;
			out->connector = conn.connector_id;
			out->encoder = enc.encoder_id;
			out->crtc = enc.crtc_id;
			out->pipe = j;
			out->count_modes = conn.count_modes;
			mark("route conn=%u encoder=%u crtc=%u pipe=%u modes=%u",
			     out->connector, out->encoder, out->crtc, j, conn.count_modes);
			return 0;
		}
		errno = EAGAIN;
		return -1;
	}
	errno = EAGAIN;
	return -1;
}

static void fill_pattern(const struct drm_mode_create_dumb *dumb, void *memory,
			 bool horizontal)
{
	static const uint32_t colors[] = {
		0x00ff0000, 0x0000ff00, 0x000000ff, 0x00ffffff,
		0x00ffff00, 0x0000ffff, 0x00ff00ff, 0x00000000,
	};
	uint32_t n = sizeof(colors) / sizeof(colors[0]);

	for (uint32_t y = 0; y < dumb->height; y++) {
		uint32_t *row = (uint32_t *)((char *)memory + (size_t)y * dumb->pitch);

		for (uint32_t x = 0; x < dumb->width; x++)
			row[x] = horizontal ? colors[n - 1 - y * n / dumb->height]
					    : colors[x * n / dumb->width];
	}
}

static int make_buffer(int fd, const struct drm_mode_modeinfo *mode,
		       bool horizontal, struct buffer *buf)
{
	struct drm_mode_create_dumb dumb = {
		.width = mode->hdisplay, .height = mode->vdisplay, .bpp = 32,
	};
	struct drm_mode_map_dumb map = { 0 };
	const char *step = "create_dumb";
	char frame = horizontal ? 'B' : 'A';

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
	fill_pattern(&dumb, memory, horizontal);

	struct drm_mode_fb_cmd2 fb = {
		.width = dumb.width, .height = dumb.height, .pixel_format = DRM_FORMAT_XRGB8888,
		.handles = { dumb.handle }, .pitches = { dumb.pitch },
	};
	step = "addfb2";
	if (ioctl(fd, DRM_IOCTL_MODE_ADDFB2, &fb) < 0)
		goto fail;
	buf->fb = fb.fb_id;
	mark("buffer frame=%c fb=%u size=%ux%u pitch=%u bytes=%zu pattern=%s", frame,
	     buf->fb, dumb.width, dumb.height, dumb.pitch, buf->size,
	     horizontal ? "horizontal_reversed" : "vertical");
	return 0;

fail:
	mark("buffer_fail frame=%c step=%s errno=%d", frame, step, errno);
	return -1;
}

static bool verify_crtc(int fd, const struct output *out, const char *frame, uint32_t fb)
{
	struct drm_mode_crtc crtc = { .crtc_id = out->crtc };
	int rc = ioctl(fd, DRM_IOCTL_MODE_GETCRTC, &crtc);
	int error = rc < 0 ? errno : 0;
	bool match = rc == 0 && crtc.fb_id == fb && crtc.mode_valid == 1 &&
		     same_timing(&crtc.mode, &out->mode);

	mark("getcrtc frame=%s crtc=%u fb=%u expected_fb=%u mode_valid=%u size=%ux%u "
	     "clock_khz=%u match=%d errno=%d", frame, out->crtc, crtc.fb_id, fb,
	     crtc.mode_valid, crtc.mode.hdisplay, crtc.mode.vdisplay, crtc.mode.clock,
	     match, error);
	return match;
}

/* Wait for a flip completion with the given cookie; log any vendor events. */
static bool wait_events(int fd, uint32_t crtc, uint64_t cookie, const char *frame,
			int timeout_ms)
{
	int64_t end = boot_ms() + timeout_ms;

	for (;;) {
		struct pollfd pfd = { .fd = fd, .events = POLLIN };
		int64_t remaining = end - boot_ms();
		unsigned char data[1024];
		ssize_t got;
		int rc;

		if (remaining <= 0) {
			if (cookie)
				mark("flip_event_timeout frame=%s", frame);
			return false;
		}
		rc = poll(&pfd, 1, (int)remaining);
		if (rc == 0 || (rc < 0 && errno == EINTR))
			continue;
		if (rc < 0 || !(pfd.revents & POLLIN)) {
			mark("event_poll_fail errno=%d revents=%#x", rc < 0 ? errno : 0, pfd.revents);
			return false;
		}
		got = read(fd, data, sizeof(data));
		if (got < 0 && (errno == EAGAIN || errno == EINTR))
			continue;
		if (got <= 0) {
			mark("event_read_fail rc=%zd errno=%d", got, got < 0 ? errno : 0);
			return false;
		}
		bool hit = false;

		for (size_t offset = 0; offset < (size_t)got;) {
			struct drm_event header;
			size_t left = (size_t)got - offset;

			if (left < sizeof(header))
				goto malformed;
			memcpy(&header, data + offset, sizeof(header));
			if (header.length < sizeof(header) || header.length > left)
				goto malformed;
			if (header.type == DRM_EVENT_FLIP_COMPLETE &&
			    header.length >= sizeof(struct drm_event_vblank)) {
				struct drm_event_vblank e;

				memcpy(&e, data + offset, sizeof(e));
				mark("flip_event frame=%s cookie=%#" PRIx64 " crtc=%u seq=%u "
				     "event_sec=%u event_usec=%u", frame, (uint64_t)e.user_data,
				     e.crtc_id, e.sequence, e.tv_sec, e.tv_usec);
				if (cookie && e.user_data == cookie &&
				    (!e.crtc_id || e.crtc_id == crtc))
					hit = true;
			} else if (header.type & 0x80000000U) {
				uint32_t value = 0;
				size_t head = sizeof(header) + sizeof(struct fx3_msm_event_req);

				if (header.length >= head + 1)
					memcpy(&value, data + offset + head,
					       header.length - head >= 4 ? 4 : 1);
				mark("vendor_event type=%#x len=%u value=%#x", header.type,
				     header.length, value);
			} else {
				mark("other_event type=%#x len=%u", header.type, header.length);
			}
			offset += header.length;
		}
		if (hit)
			return true;
	}
malformed:
	mark("event_malformed");
	return false;
}

static int flip(int fd, const struct output *out, uint32_t fb, uint64_t cookie,
		const char *frame, int64_t since)
{
	struct drm_mode_crtc_page_flip req = {
		.crtc_id = out->crtc, .fb_id = fb, .flags = DRM_MODE_PAGE_FLIP_EVENT,
		.user_data = cookie,
	};
	int rc, error;

	mark("flip_begin frame=%s fb=%u cookie=%#" PRIx64 " since_a_ms=%" PRId64,
	     frame, fb, cookie, boot_ms() - since);
	rc = ioctl(fd, DRM_IOCTL_MODE_PAGE_FLIP, &req);
	error = rc < 0 ? errno : 0;
	mark("flip_result frame=%s rc=%d errno=%d fb=%u", frame, rc, error, fb);
	return rc < 0 ? error : 0;
}

static int run_kms(int fd)
{
	static struct output out;
	struct buffer a = { 0 }, b = { 0 };
	int ret = 1, error, rc;
	bool debug_guard, event_guard = false, b1_event = false, b2_event = false;
	int64_t a_done, next;

	if (ioctl(fd, DRM_IOCTL_SET_MASTER, 0) < 0) {
		mark("master_fail errno=%d", errno);
		goto cleanup;
	}
	mark("master_ok");
	for (;;) {
		if (discover(fd, &out) == 0)
			break;
		error = errno;
		int64_t now = boot_ms();

		if (error != EAGAIN || now >= DISCOVERY_END_MS || !sleep_until(now + 100)) {
			mark("route_fail errno=%d", error);
			goto cleanup;
		}
	}

	/* Guard first: no commit is allowed without a verified panic guard. */
	open_debugfs();
	debug_guard = debugfs_guard();
	(void)register_event(fd, out.connector, FX3_DRM_EVENT_PANEL_DEAD);
	if (!debug_guard)
		event_guard = !register_event(fd, out.connector, FX3_DRM_EVENT_SDE_HW_RECOVERY);
	mark("guard_result debugfs=%d recovery_event=%d", debug_guard, event_guard);
	if (!debug_guard && !event_guard) {
		mark("guard_stop no_commit=1");
		goto cleanup;
	}
	sync_state_probe();

	struct drm_mode_crtc initial = { .crtc_id = out.crtc };

	if (ioctl(fd, DRM_IOCTL_MODE_GETCRTC, &initial) < 0) {
		mark("initial_getcrtc_fail errno=%d", errno);
		goto cleanup;
	}
	mark("initial_crtc fb=%u mode_valid=%u", initial.fb_id, initial.mode_valid);
	log_mode("initial_mode", &initial.mode);
	for (uint32_t i = 0; i < out.count_modes; i++) {
		log_mode("conn_mode", &out.modes[i]);
		if (same_timing(&out.modes[i], &initial.mode))
			mark("initial_mode_match index=%u", i);
	}
	/* Single variable: keep the active mode; never fall back to another. */
	if (initial.fb_id != 0 || initial.mode_valid != 1 || !initial.mode.hdisplay ||
	    !initial.mode.vdisplay || boot_ms() >= DISCOVERY_END_MS) {
		mark("initial_guard fb=%u mode_valid=%u", initial.fb_id, initial.mode_valid);
		goto cleanup;
	}
	out.mode = initial.mode;
	if (make_buffer(fd, &out.mode, false, &a) || make_buffer(fd, &out.mode, true, &b))
		goto cleanup;
	snapshot("S0_pre_a");
	if (boot_ms() >= LAST_COMMIT_MS) {
		mark("commit_deadline frame=A");
		goto cleanup;
	}

	struct drm_mode_crtc set = {
		.crtc_id = out.crtc, .fb_id = a.fb, .mode_valid = 1,
		.set_connectors_ptr = (uintptr_t)&out.connector, .count_connectors = 1,
		.mode = out.mode,
	};
	int64_t a_begin = boot_ms();

	mark("setcrtc_begin frame=A fb=%u mode=%.32s", a.fb, out.mode.name);
	rc = ioctl(fd, DRM_IOCTL_MODE_SETCRTC, &set);
	error = rc < 0 ? errno : 0;
	a_done = boot_ms();
	mark("setcrtc_result frame=A rc=%d errno=%d fb=%u dur_ms=%" PRId64, rc, error,
	     a.fb, a_done - a_begin);
	if (rc < 0)
		goto cleanup;

	/* B1 immediately: keep the encoder in its ON resource state. */
	if (!flip(fd, &out, b.fb, COOKIE_B1, "B1", a_done))
		b1_event = wait_events(fd, out.crtc, COOKIE_B1, "B1", EVENT_WAIT_MS);
	(void)verify_crtc(fd, &out, "A", a.fb);
	(void)verify_crtc(fd, &out, "B1", b.fb);
	snapshot("S1_after_b1");

	/* Idle gap: the encoder enters IDLE_PC about 72 ms after the last frame. */
	next = boot_ms() + IDLE_GAP_MS;
	(void)sleep_until(next);
	snapshot("S2_idle");

	if (!FX3_B2_ENABLE)
		mark("b2_skip reason=disabled_at_build");
	else if (!debug_guard)
		mark("b2_skip reason=no_debugfs_guard");
	else if (boot_ms() - a_done > B2_MAX_AFTER_A_MS || boot_ms() >= LAST_COMMIT_MS)
		mark("b2_skip reason=esd_window since_a_ms=%" PRId64, boot_ms() - a_done);
	else {
		if (!flip(fd, &out, a.fb, COOKIE_B2, "B2", a_done))
			b2_event = wait_events(fd, out.crtc, COOKIE_B2, "B2", EVENT_WAIT_MS);
		(void)verify_crtc(fd, &out, "B2", a.fb);
		snapshot("S3_after_b2");
	}
	mark("kms_result a=1 b1_event=%d b2_event=%d guard_debugfs=%d guard_event=%d",
	     b1_event, b2_event, debug_guard, event_guard);
	ret = b1_event ? 0 : 2;

	/* One snapshot after the first ESD status check (about A + 5 s). */
	(void)sleep_until(a_done + POST_ESD_SNAPSHOT_AFTER_A_MS);
	(void)wait_events(fd, out.crtc, 0, "-", 1);
	snapshot("S4_post_esd");
	/* Keep the FBs scanned out and master held while the host captures. */
	(void)sleep_until(KMS_HOLD_UNTIL_MS);

cleanup:
	mark("cleanup_begin ret=%d", ret);
	if (b.size)
		(void)munmap(b.memory, b.size);
	if (a.size)
		(void)munmap(a.memory, a.size);
	/* Closing the owner fd releases its FBs, GEM handles, events and master. */
	if (close(fd) < 0) {
		mark("close_fail errno=%d", errno);
		ret = 1;
	}
	if (dbg_fd >= 0)
		close(dbg_fd);
	mark("cleanup_done ret=%d", ret);
	return ret;
}

static int supervise(pid_t worker)
{
	int status;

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
		mark("watch_heartbeat pid=%d worker=%d", getpid(), worker);
		task_status("worker_status", worker);
		int64_t now = boot_ms();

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
	mark("build b2_enable=%d idle_gap_ms=%d", FX3_B2_ENABLE, IDLE_GAP_MS);
	task_identity("watch", "fx3-e5ai-watch");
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

	task_identity("worker", "fx3-e5ai-kms");
	int ret = run_kms(card_fd);

	mark("worker_idle ret=%d until_ms=%d", ret, WORKER_END_MS);
	if (boot_ms() < WORKER_END_MS)
		(void)sleep_until(WORKER_END_MS);
	mark("worker_exit ret=%d", ret);
	return ret;
}

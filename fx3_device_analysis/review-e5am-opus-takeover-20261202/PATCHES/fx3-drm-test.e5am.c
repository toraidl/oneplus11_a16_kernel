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
	n = snprintf(line, sizeof(line), "FX3SEL E5AI t_ms=%" PRId64 " %s\n",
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

	if (ioctl(fd, DRM_IOCTL_MODE_GETRESOURCES, &res) < 0)
		return -1;
	if (res.count_connectors > sizeof(connectors) / sizeof(connectors[0]) ||
	    res.count_crtcs > sizeof(crtcs) / sizeof(crtcs[0])) {
		errno = EOVERFLOW;
		return -1;
	}

	for (uint32_t i = 0; i < res.count_connectors; i++) {
		struct drm_mode_modeinfo modes[64];
		struct drm_mode_get_connector conn = {
			.connector_id = connectors[i],
			.count_modes = sizeof(modes) / sizeof(modes[0]),
			.modes_ptr = (uintptr_t)modes,
		};

		/* A nonzero count requests cached modes without forcing detect. */
		if (ioctl(fd, DRM_IOCTL_MODE_GETCONNECTOR, &conn) < 0)
			return -1;
		if (conn.connector_type != DRM_MODE_CONNECTOR_DSI ||
		    conn.connector_type_id != 1)
			continue;
		if (conn.count_modes > sizeof(modes) / sizeof(modes[0])) {
			errno = EOVERFLOW;
			return -1;
		}
		if (conn.connection != 1 || !conn.encoder_id)
			break;
		struct drm_mode_get_encoder enc = { .encoder_id = conn.encoder_id };

		if (ioctl(fd, DRM_IOCTL_MODE_GETENCODER, &enc) < 0)
			return -1;
		for (uint32_t j = 0; j < res.count_crtcs; j++) {
			if (crtcs[j] != enc.crtc_id || !(enc.possible_crtcs & (1U << j)))
				continue;
			struct drm_mode_crtc initial = { .crtc_id = enc.crtc_id };

			if (ioctl(fd, DRM_IOCTL_MODE_GETCRTC, &initial) < 0)
				return -1;
			mark("initial_crtc conn=%u enc=%u crtc=%u pipe=%u fb=%u mode_valid=%u",
			     conn.connector_id, enc.encoder_id, enc.crtc_id,
			     j, initial.fb_id, initial.mode_valid);
			if (initial.mode_valid)
				log_mode("initial_mode", &initial.mode);
			if (initial.fb_id || !initial.mode_valid || initial.x || initial.y ||
			    !initial.mode.clock || !initial.mode.hdisplay || !initial.mode.vdisplay) {
				errno = EINVAL;
				return -1;
			}
			*out = (struct output){
				.connector = conn.connector_id, .crtc = enc.crtc_id,
				.pipe = j, .mode = initial.mode,
			};
			const struct drm_mode_modeinfo *old_target = NULL;
			bool initial_listed = false;

			for (uint32_t k = 0; k < conn.count_modes; k++) {
				const struct drm_mode_modeinfo *m = &modes[k];

				initial_listed |= same_mode(m, &initial.mode);
				if (strncmp(m->name, "1080x2412x120cmd", sizeof(m->name)) ||
				    m->hdisplay != 1080 || m->vdisplay != 2412 || m->vrefresh != 120)
					continue;
				if (!old_target || (m->type & DRM_MODE_TYPE_PREFERRED))
					old_target = m;
				if (old_target->type & DRM_MODE_TYPE_PREFERRED)
					break;
			}
			/* The earlier loop may stop at a preferred E5ag target. */
			for (uint32_t k = 0; !initial_listed && k < conn.count_modes; k++)
				initial_listed = same_mode(&modes[k], &initial.mode);
			if (old_target) {
				log_mode("e5ag_target", old_target);
				out->old_target_listed = true;
				out->old_target_equal = same_mode(old_target, &initial.mode);
			}
			mark("mode_compare initial_listed=%u target_listed=%u target_equal=%u",
			     initial_listed, out->old_target_listed, out->old_target_equal);
			if (!initial_listed) {
				errno = EAGAIN;
				return -1;
			}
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

struct property {
	const char *name;
	uint32_t id;
	uint64_t value;
};

static int read_properties(int fd, uint32_t object, uint32_t type,
                           struct property *wanted, size_t count)
{
	uint32_t ids[128];
	uint64_t values[128];
	struct drm_mode_obj_get_properties props = {
		.obj_id = object, .obj_type = type,
		.count_props = sizeof(ids) / sizeof(ids[0]),
		.props_ptr = (uintptr_t)ids, .prop_values_ptr = (uintptr_t)values,
	};

	if (ioctl(fd, DRM_IOCTL_MODE_OBJ_GETPROPERTIES, &props) < 0)
		return -1;
	if (props.count_props > sizeof(ids) / sizeof(ids[0])) {
		errno = EOVERFLOW;
		return -1;
	}
	size_t found = 0;

	for (uint32_t i = 0; i < props.count_props && found < count; i++) {
		struct drm_mode_get_property prop = { .prop_id = ids[i] };

		if (ioctl(fd, DRM_IOCTL_MODE_GETPROPERTY, &prop) < 0)
			return -1;
		for (size_t j = 0; j < count; j++) {
			if (!wanted[j].id &&
			    !strncmp(prop.name, wanted[j].name, sizeof(prop.name))) {
				wanted[j].id = ids[i];
				wanted[j].value = values[i];
				found++;
				break;
			}
		}
	}
	if (found != count) {
		errno = ENOENT;
		return -1;
	}
	return 0;
}

static int find_primary(int fd, const struct output *out, uint32_t *primary)
{
	uint32_t ids[64];
	struct drm_mode_get_plane_res res = {
		.plane_id_ptr = (uintptr_t)ids,
		.count_planes = sizeof(ids) / sizeof(ids[0]),
	};

	if (ioctl(fd, DRM_IOCTL_MODE_GETPLANERESOURCES, &res) < 0)
		return -1;
	if (res.count_planes > sizeof(ids) / sizeof(ids[0])) {
		errno = EOVERFLOW;
		return -1;
	}
	for (uint32_t i = 0; i < res.count_planes; i++) {
		struct drm_mode_get_plane plane = { .plane_id = ids[i] };
		struct property type = { .name = "type" };

		if (ioctl(fd, DRM_IOCTL_MODE_GETPLANE, &plane) < 0)
			return -1;
		if (!(plane.possible_crtcs & (1U << out->pipe)))
			continue;
		if (read_properties(fd, ids[i], DRM_MODE_OBJECT_PLANE, &type, 1) < 0)
			return -1;
		/* DRM_PLANE_TYPE_PRIMARY in drm_plane.h. */
		if (type.value != 1)
			continue;
		mark("plane_scan id=%u fb=%u crtc=%u possible=0x%x", ids[i],
		     plane.fb_id, plane.crtc_id, plane.possible_crtcs);
		/* A plane attached to another CRTC is not usable without a
		 * modeset.  A non-zero FB on this CRTC is the splash frame; the
		 * atomic plane update replaces it. */
		if (plane.crtc_id && plane.crtc_id != out->crtc)
			continue;
		if (!*primary)
			*primary = ids[i];
	}
	if (!*primary) {
		errno = ENOENT;
		return -1;
	}
	return 0;
}


/* ---- panic guard: debugfs evtlog/panic off in a private mount ns ---- */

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

static int register_event(int fd, uint32_t conn, uint32_t event)
{
	struct fx3_msm_event_req req = {
		.object_id = conn, .object_type = DRM_MODE_OBJECT_CONNECTOR,
		.event = event, .client_context = 0x4535414A00000000ULL | event,
	};
	int rc = ioctl(fd, FX3_DRM_IOCTL_MSM_REGISTER_EVENT, &req);
	int error = rc < 0 ? errno : 0;

	mark("register_event conn=%u event=%#x rc=%d errno=%d", conn, event, rc, error);
	return rc < 0 ? error : 0;
}

static int run_kms(int fd)
{
	struct buffer a = { 0 };
	struct output out;
	struct drm_set_client_cap cap = { .capability = DRM_CLIENT_CAP_ATOMIC, .value = 1 };
	struct property connector = { .name = "CRTC_ID" };
	struct property crtc[] = { { .name = "ACTIVE" }, { .name = "MODE_ID" } };
	struct property plane[] = {
		{ .name = "FB_ID" }, { .name = "CRTC_ID" },
		{ .name = "CRTC_X" }, { .name = "CRTC_Y" },
		{ .name = "CRTC_W" }, { .name = "CRTC_H" },
		{ .name = "SRC_X" }, { .name = "SRC_Y" },
		{ .name = "SRC_W" }, { .name = "SRC_H" },
	};
	uint32_t primary = 0;
	const char *step = "set_master";

	if (ioctl(fd, DRM_IOCTL_SET_MASTER, 0) < 0)
		goto fail;
	step = "atomic_cap";
	if (ioctl(fd, DRM_IOCTL_SET_CLIENT_CAP, &cap) < 0)
		goto fail;
	step = "discover";
	while (discover(fd, &out) < 0) {
		int64_t now = boot_ms();

		if (errno != EAGAIN || now >= DISCOVERY_END_MS || !sleep_until(now + 100))
			goto fail;
	}

	step = "read_route";
	if (read_properties(fd, out.connector, DRM_MODE_OBJECT_CONNECTOR, &connector, 1) < 0 ||
	    read_properties(fd, out.crtc, DRM_MODE_OBJECT_CRTC, crtc, 2) < 0)
		goto fail;
	if (connector.value != out.crtc || crtc[0].value != 1 || !crtc[1].value) {
		errno = EINVAL;
		goto fail;
	}
	step = "primary";
	if (find_primary(fd, &out, &primary) < 0 ||
	    read_properties(fd, primary, DRM_MODE_OBJECT_PLANE, plane,
			    sizeof(plane) / sizeof(plane[0])) < 0)
		goto fail;
	mark("atomic_route plane=%u plane_fb=%" PRIu64 " plane_crtc=%" PRIu64
	     " connector_crtc=%" PRIu64 " active=%" PRIu64 " mode_id=%" PRIu64,
	     primary, plane[0].value, plane[1].value, connector.value, crtc[0].value, crtc[1].value);
	if (plane[1].value && plane[1].value != out.crtc) {
		errno = EBUSY;
		goto fail;
	}
	if (plane[0].value)
		mark("plane_splash_fb fb=%" PRIu64 " replacing", plane[0].value);

	step = "guard";
	open_debugfs();
	bool debug_guard = debugfs_guard();
	mark("guard_result debugfs=%d", debug_guard);
	if (!debug_guard) {
		/* A recovery listener avoids panic(), not the dump itself.  Do
		 * not commit without the evtlog-off guard. */
		(void)register_event(fd, out.connector, FX3_DRM_EVENT_SDE_HW_RECOVERY);
		mark("guard_stop no_commit=1 reason=debugfs");
		return 1;
	}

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
	/* E5am takeover: commit CRTC inactive so the splash handoff is torn down. */
	step = "takeover_off";
	struct drm_mode_crtc off_crtc = { .crtc_id = out.crtc };
	mark("takeover_off_begin crtc=%u", out.crtc);
	if (ioctl(fd, DRM_IOCTL_MODE_SETCRTC, &off_crtc) < 0)
		goto fail;
	{
		struct drm_mode_crtc chk = { .crtc_id = out.crtc };
		int grc = ioctl(fd, DRM_IOCTL_MODE_GETCRTC, &chk);

		mark("takeover_off_result rc=0 getcrtc_rc=%d fb=%u mode_valid=%u",
		     grc, chk.fb_id, chk.mode_valid);
		if (grc < 0 || chk.mode_valid != 0) {
			errno = EPROTO;
			goto fail;
		}
	}
	/* Off window: > IDLE_POWERCOLLAPSE (72 ms), lets the DSI0 PLL unprepare. */
	{
		struct timespec ts = { .tv_sec = 0, .tv_nsec = 500 * 1000000L };

		while (nanosleep(&ts, &ts) < 0 && errno == EINTR)
			;
	}
	mark("takeover_off_done");
	step = "setcrtc";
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
	return match ? 0 : 2;

fail:
	mark("probe_stop step=%s errno=%d", step, errno);
	return 1;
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
	task_identity("watch", "fx3-e5ai-watch");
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

	task_identity("worker", "fx3-e5ai-kms");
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

// SPDX-License-Identifier: Apache-2.0
/* Find X3 one-shot, early KMS probe. Only the worker uses DRM. */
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
#include <sys/prctl.h>
#include <sys/time.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#include <drm/drm.h>
#include <drm/drm_fourcc.h>
#include <drm/drm_mode.h>

#define DISCOVERY_END_MS 22000
#define LAST_COMMIT_MS 25000
#define KMS_DEADLINE_MS 32000
#define WORKER_END_MS 50000
#define WATCH_END_MS 53000
#define FLIP_COOKIE UINT64_C(0x4535414700000002)

static int kmsg_fd = -1;
static int proc_fd = -1;
static volatile sig_atomic_t alarm_hit;

struct output {
	uint32_t connector, crtc, pipe;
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
	n = snprintf(line, sizeof(line), "FX3SEL E5AG t_ms=%" PRId64 " %s\n",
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

static void on_alarm(int sig)
{
	(void)sig;
	alarm_hit = 1;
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
		struct drm_mode_modeinfo modes[64];
		const struct drm_mode_modeinfo *mode = NULL;

		/* Read cached connector metadata without forcing a probe of others. */
		conn.count_modes = 1;
		conn.modes_ptr = (uintptr_t)modes;
		if (ioctl(fd, DRM_IOCTL_MODE_GETCONNECTOR, &conn) < 0)
			return -1;
		if (conn.connector_type != DRM_MODE_CONNECTOR_DSI ||
		    conn.connector_type_id != 1)
			continue;
		/* Force the primary connector's mode probe as in E5af. */
		conn = (struct drm_mode_get_connector){ .connector_id = connectors[i] };
		if (ioctl(fd, DRM_IOCTL_MODE_GETCONNECTOR, &conn) < 0)
			return -1;
		if (conn.connection != 1 || !conn.count_modes) {
			errno = EAGAIN;
			return -1;
		}
		conn.count_modes = sizeof(modes) / sizeof(modes[0]);
		conn.modes_ptr = (uintptr_t)modes;
		conn.count_encoders = 0;
		conn.count_props = 0;
		if (ioctl(fd, DRM_IOCTL_MODE_GETCONNECTOR, &conn) < 0)
			return -1;
		if (conn.connection != 1 || !conn.count_modes) {
			errno = EAGAIN;
			return -1;
		}
		if (conn.count_modes > sizeof(modes) / sizeof(modes[0])) {
			errno = EOVERFLOW;
			return -1;
		}
		for (uint32_t j = 0; j < conn.count_modes; j++) {
			const struct drm_mode_modeinfo *m = &modes[j];

			if (strncmp(m->name, "1080x2412x120cmd", sizeof(m->name)) ||
			    m->hdisplay != 1080 || m->vdisplay != 2412 || m->vrefresh != 120)
				continue;
			if (!mode || (m->type & DRM_MODE_TYPE_PREFERRED))
				mode = m;
			if (mode->type & DRM_MODE_TYPE_PREFERRED)
				break;
		}
		if (!mode) {
			errno = ENOENT;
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
			*out = (struct output){ conn.connector_id, enc.crtc_id, j, *mode };
			mark("route conn=%u encoder=%u crtc=%u pipe=%u mode=%.32s clock_khz=%u "
			     "htotal=%u vtotal=%u flags=%#x type=%#x modes=%u",
			     out->connector, enc.encoder_id, out->crtc, j, mode->name,
			     mode->clock, mode->htotal, mode->vtotal, mode->flags,
			     mode->type, conn.count_modes);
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
	mark("buffer frame=%c fb=%u pitch=%u size=%zu pattern=%s", frame, buf->fb,
	     dumb.pitch, buf->size, horizontal ? "horizontal_reversed" : "vertical");
	return 0;

fail:
	mark("buffer_fail frame=%c step=%s errno=%d", frame, step, errno);
	return -1;
}

static bool verify_crtc(int fd, const struct output *out, char frame, uint32_t fb)
{
	struct drm_mode_crtc crtc = { .crtc_id = out->crtc };
	int rc = ioctl(fd, DRM_IOCTL_MODE_GETCRTC, &crtc);
	int error = rc < 0 ? errno : 0;
	bool match = rc == 0 && crtc.fb_id == fb && crtc.mode_valid == 1 &&
		crtc.mode.hdisplay == out->mode.hdisplay &&
		crtc.mode.vdisplay == out->mode.vdisplay && crtc.mode.clock == out->mode.clock &&
		crtc.mode.htotal == out->mode.htotal && crtc.mode.vtotal == out->mode.vtotal;

	mark("getcrtc frame=%c crtc=%u fb=%u expected_fb=%u mode_valid=%u "
	     "size=%ux%u clock_khz=%u match=%d errno=%d",
	     frame, out->crtc, crtc.fb_id, fb, crtc.mode_valid, crtc.mode.hdisplay,
	     crtc.mode.vdisplay, crtc.mode.clock, match, error);
	return match;
}

static void sample_vblank(int fd, const struct output *out, char frame)
{
	struct drm_crtc_get_sequence base = { .crtc_id = out->crtc };
	struct itimerval timeout = { .it_value = { .tv_usec = 600000 } };
	const struct itimerval cancel = { 0 };
	union drm_wait_vblank wait = { 0 };
	int rc, error;
	bool advanced;

	if (ioctl(fd, DRM_IOCTL_CRTC_GET_SEQUENCE, &base) < 0) {
		mark("vblank_base_fail frame=%c errno=%d", frame, errno);
		return;
	}
	wait.request.type = _DRM_VBLANK_RELATIVE |
		(out->pipe << _DRM_VBLANK_HIGH_CRTC_SHIFT);
	wait.request.sequence = 1;
	alarm_hit = 0;
	mark("vblank_begin frame=%c crtc=%u pipe=%u base=%" PRIu64 " mode_enabled=%u",
	     frame, out->crtc, out->pipe, (uint64_t)base.sequence, base.active);
	if (setitimer(ITIMER_REAL, &timeout, NULL) < 0) {
		mark("vblank_timer_fail frame=%c errno=%d", frame, errno);
		return;
	}
	rc = ioctl(fd, DRM_IOCTL_WAIT_VBLANK, &wait);
	error = rc < 0 ? errno : 0;
	(void)setitimer(ITIMER_REAL, &cancel, NULL);
	/* A disabled counter can wake the wait without reaching the target. */
	advanced = rc == 0 && (int32_t)(wait.reply.sequence - (uint32_t)base.sequence) > 0 &&
		(wait.reply.tval_sec != 0 || wait.reply.tval_usec != 0);
	mark("vblank_result frame=%c rc=%d errno=%d alarm=%d advanced=%d seq=%u "
	     "event_sec=%ld event_usec=%ld", frame, rc, error, (int)alarm_hit, advanced,
	     rc == 0 ? wait.reply.sequence : 0, rc == 0 ? wait.reply.tval_sec : 0L,
	     rc == 0 ? wait.reply.tval_usec : 0L);
}

static bool wait_flip(int fd, uint32_t crtc)
{
	int64_t end = boot_ms();

	if (end >= KMS_DEADLINE_MS)
		return false;
	end += 1800;
	for (;;) {
		struct pollfd pfd = { .fd = fd, .events = POLLIN };
		int64_t remaining = end - boot_ms();
		unsigned char data[512];
		ssize_t got;
		int rc;

		if (remaining <= 0) {
			mark("flip_event_timeout frame=B");
			return false;
		}
		rc = poll(&pfd, 1, (int)remaining);
		if (rc == 0 || (rc < 0 && errno == EINTR))
			continue;
		if (rc < 0 || !(pfd.revents & POLLIN)) {
			mark("flip_poll_fail errno=%d revents=%#x", rc < 0 ? errno : 0, pfd.revents);
			return false;
		}
		got = read(fd, data, sizeof(data));
		if (got < 0 && (errno == EAGAIN || errno == EINTR))
			continue;
		if (got <= 0) {
			mark("flip_read_fail rc=%zd errno=%d", got, got < 0 ? errno : 0);
			return false;
		}
		for (size_t offset = 0; offset < (size_t)got;) {
			struct drm_event header;
			size_t left = (size_t)got - offset;

			if (left < sizeof(header))
				goto malformed;
			memcpy(&header, data + offset, sizeof(header));
			if (header.length < sizeof(header) || header.length > left)
				goto malformed;
			if (header.type == DRM_EVENT_FLIP_COMPLETE) {
				struct drm_event_vblank e;

				if (header.length < sizeof(e))
					goto malformed;
				memcpy(&e, data + offset, sizeof(e));
				if (e.user_data == FLIP_COOKIE && (!e.crtc_id || e.crtc_id == crtc)) {
					mark("flip_event frame=B cookie=%#" PRIx64 " crtc=%u seq=%u "
					     "event_sec=%u event_usec=%u", (uint64_t)e.user_data,
					     e.crtc_id, e.sequence, e.tv_sec, e.tv_usec);
					return true;
				}
			}
			offset += header.length;
		}
	}
malformed:
	mark("flip_event_malformed");
	return false;
}

static int run_kms(int fd)
{
	struct buffer a = { 0 }, b = { 0 };
	struct output out;
	struct sigaction sa = { .sa_handler = on_alarm };
	int ret = 1, error, rc;
	int64_t flip_at, hold_until;
	bool b_event, b_match;

	sigemptyset(&sa.sa_mask);
	if (sigaction(SIGALRM, &sa, NULL) < 0) {
		mark("sigaction_fail errno=%d", errno);
		goto cleanup;
	}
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

	/* Avoid taking over an existing framebuffer. The E5af splash had fb=0. */
	struct drm_mode_crtc initial = { .crtc_id = out.crtc };
	if (ioctl(fd, DRM_IOCTL_MODE_GETCRTC, &initial) < 0) {
		mark("initial_getcrtc_fail errno=%d", errno);
		goto cleanup;
	}
	mark("initial_crtc fb=%u mode_valid=%u", initial.fb_id, initial.mode_valid);
	if (initial.fb_id != 0 || boot_ms() >= DISCOVERY_END_MS) {
		mark("initial_guard fb=%u", initial.fb_id);
		goto cleanup;
	}
	if (make_buffer(fd, &out.mode, false, &a) || make_buffer(fd, &out.mode, true, &b))
		goto cleanup;
	if (boot_ms() >= LAST_COMMIT_MS) {
		mark("commit_deadline frame=A");
		goto cleanup;
	}
	struct drm_mode_crtc set = {
		.crtc_id = out.crtc, .fb_id = a.fb, .mode_valid = 1,
		.set_connectors_ptr = (uintptr_t)&out.connector, .count_connectors = 1,
		.mode = out.mode,
	};
	mark("setcrtc_begin frame=A fb=%u", a.fb);
	rc = ioctl(fd, DRM_IOCTL_MODE_SETCRTC, &set);
	error = rc < 0 ? errno : 0;
	mark("setcrtc_result frame=A rc=%d errno=%d fb=%u", rc, error, a.fb);
	if (rc < 0 || boot_ms() >= LAST_COMMIT_MS || !verify_crtc(fd, &out, 'A', a.fb))
		goto cleanup;
	flip_at = boot_ms();
	if (flip_at >= LAST_COMMIT_MS)
		goto cleanup;
	flip_at += 2500;
	sample_vblank(fd, &out, 'A');
	if (flip_at >= LAST_COMMIT_MS || !sleep_until(flip_at) || boot_ms() >= LAST_COMMIT_MS) {
		mark("commit_deadline frame=B");
		goto cleanup;
	}

	struct drm_mode_crtc_page_flip flip = {
		.crtc_id = out.crtc, .fb_id = b.fb, .flags = DRM_MODE_PAGE_FLIP_EVENT,
		.user_data = FLIP_COOKIE,
	};
	mark("flip_begin frame=B fb=%u cookie=%#" PRIx64, b.fb, FLIP_COOKIE);
	rc = ioctl(fd, DRM_IOCTL_MODE_PAGE_FLIP, &flip);
	error = rc < 0 ? errno : 0;
	mark("flip_result frame=B rc=%d errno=%d fb=%u", rc, error, b.fb);
	if (rc < 0)
		goto cleanup;
	hold_until = boot_ms();
	if (hold_until >= KMS_DEADLINE_MS - 4000)
		goto cleanup;
	hold_until += 3600;
	b_event = wait_flip(fd, out.crtc);
	b_match = verify_crtc(fd, &out, 'B', b.fb);
	if (boot_ms() < KMS_DEADLINE_MS - 3000)
		sample_vblank(fd, &out, 'B');
	if (boot_ms() < hold_until)
		(void)sleep_until(hold_until);
	mark("kms_result a_state=1 b_state=%d b_event=%d", b_match, b_event);
	ret = b_match && b_event ? 0 : 2;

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
	mark("cleanup_done ret=%d", ret);
	return ret;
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
			mark("watch_kms_deadline worker=%d check_cleanup_done=1", worker);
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
	task_identity("watch", "fx3-e5ag-watch");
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

	task_identity("worker", "fx3-e5ag-kms");
	int ret = run_kms(card_fd);

	mark("worker_idle ret=%d until_ms=%d", ret, WORKER_END_MS);
	if (boot_ms() < WORKER_END_MS)
		(void)sleep_until(WORKER_END_MS);
	mark("worker_exit ret=%d", ret);
	return ret;
}

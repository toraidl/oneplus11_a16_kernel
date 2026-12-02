// SPDX-License-Identifier: Apache-2.0
// Minimal static DRM probe/modeset helper for the FX3 5.15 bring-up.
// Reads /dev/dri/card0 resources, prints the primary DSI connector modes,
// creates a linear XRGB8888 dumb buffer and issues one legacy SETCRTC.
// It never touches panel rails, PHY/PLL registers or the SMMU directly.

#include <errno.h>
#include <fcntl.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mount.h>
#include <signal.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/mman.h>
#include <unistd.h>

#include <drm/drm.h>
#include <drm/drm_mode.h>
#include <drm/drm_fourcc.h>

#ifndef DRM_MODE_CONNECTED
#define DRM_MODE_CONNECTED 1
#endif

static int kmsg_fd = -1;

static void mark(const char *fmt, ...)
{
	char buf[512];
	va_list ap;
	int n;

	va_start(ap, fmt);
	n = vsnprintf(buf, sizeof(buf), fmt, ap);
	va_end(ap);
	if (n < 0)
		return;
	printf("%s\n", buf);
	fflush(stdout);
	if (kmsg_fd >= 0)
		(void)write(kmsg_fd, buf, (size_t)n);
}

static int xioctl(int fd, unsigned long req, void *arg)
{
	int rc;

	do {
		rc = ioctl(fd, req, arg);
	} while (rc < 0 && errno == EINTR);
	return rc;
}

static int get_resources(int fd, struct drm_mode_card_res *res,
			 uint32_t **conns, uint32_t **crtcs, uint32_t **encs)
{
	memset(res, 0, sizeof(*res));
	if (xioctl(fd, DRM_IOCTL_MODE_GETRESOURCES, res) < 0)
		return -1;

	*conns = calloc(res->count_connectors ? res->count_connectors : 1,
			sizeof(uint32_t));
	*crtcs = calloc(res->count_crtcs ? res->count_crtcs : 1,
			sizeof(uint32_t));
	*encs = calloc(res->count_encoders ? res->count_encoders : 1,
		       sizeof(uint32_t));
	if (!*conns || !*crtcs || !*encs)
		return -1;

	res->connector_id_ptr = (uint64_t)(uintptr_t)*conns;
	res->crtc_id_ptr = (uint64_t)(uintptr_t)*crtcs;
	res->encoder_id_ptr = (uint64_t)(uintptr_t)*encs;
	if (xioctl(fd, DRM_IOCTL_MODE_GETRESOURCES, res) < 0)
		return -1;
	return 0;
}

static int get_connector(int fd, uint32_t id, struct drm_mode_get_connector *c,
			 struct drm_mode_modeinfo **modes, uint32_t **encs)
{
	memset(c, 0, sizeof(*c));
	c->connector_id = id;
	if (xioctl(fd, DRM_IOCTL_MODE_GETCONNECTOR, c) < 0)
		return -1;

	*modes = calloc(c->count_modes ? c->count_modes : 1,
			sizeof(struct drm_mode_modeinfo));
	*encs = calloc(c->count_encoders ? c->count_encoders : 1,
		       sizeof(uint32_t));
	if (!*modes || !*encs)
		return -1;

	mark("FX3SEL E5U connector_counts id=%u modes=%u encs=%u props=%u",
	     c->connector_id, c->count_modes, c->count_encoders,
	     c->count_props);
	c->modes_ptr = (uint64_t)(uintptr_t)*modes;
	c->encoders_ptr = (uint64_t)(uintptr_t)*encs;
	/* Properties are not needed; a non-zero count with a NULL pointer
	 * makes the kernel's copy_to_user fail with EFAULT. */
	c->props_ptr = 0;
	c->prop_values_ptr = 0;
	c->count_props = 0;
	if (xioctl(fd, DRM_IOCTL_MODE_GETCONNECTOR, c) < 0)
		return -1;
	return 0;
}

/* Poll until the connected primary connector has modes.  The card is
 * registered before the DSI connector may finish its initial probe, so
 * a single immediate GETCONNECTOR is not reliable at early boot. */
static int display_ready(int fd)
{
	struct drm_mode_card_res res;
	struct drm_mode_get_connector c;
	uint32_t *conns;
	uint32_t i;
	int ready = 0;

	memset(&res, 0, sizeof(res));
	if (xioctl(fd, DRM_IOCTL_MODE_GETRESOURCES, &res) < 0)
		return 0;
	if (!res.count_connectors)
		return 0;
	conns = calloc(res.count_connectors, sizeof(uint32_t));
	if (!conns)
		return 0;
	res.connector_id_ptr = (uint64_t)(uintptr_t)conns;
	/* Only connectors are needed.  Non-zero crtc/encoder/fb counts with
	 * NULL pointers make the kernel's copy_to_user fail with EFAULT,
	 * which kept display_ready at 0 for the whole 20 s in E5ac. */
	res.count_crtcs = 0;
	res.crtc_id_ptr = 0;
	res.count_encoders = 0;
	res.encoder_id_ptr = 0;
	res.count_fbs = 0;
	res.fb_id_ptr = 0;
	if (xioctl(fd, DRM_IOCTL_MODE_GETRESOURCES, &res) < 0)
		goto out;
	for (i = 0; i < res.count_connectors; i++) {
		memset(&c, 0, sizeof(c));
		c.connector_id = conns[i];
		c.count_props = 0;
		c.props_ptr = 0;
		c.prop_values_ptr = 0;
		if (xioctl(fd, DRM_IOCTL_MODE_GETCONNECTOR, &c) < 0)
			continue;
		if (c.connection == DRM_MODE_CONNECTED && c.count_modes) {
			ready = 1;
			break;
		}
	}
out:
	free(conns);
	return ready;
}

static void dump_crtc_status(uint32_t crtc_id, const char *tag)
{
	char path[64], buf[1024];
	int f, n;
	char *v, *e;

	snprintf(path, sizeof(path), "/debug/dri/0/crtc%u/status", crtc_id);
	f = open(path, O_RDONLY | O_CLOEXEC);
	if (f < 0) {
		mark("FX3SEL E5U dbg_%s open_failed errno=%d", tag, errno);
		return;
	}
	n = (int)read(f, buf, sizeof(buf) - 1);
	close(f);
	if (n <= 0) {
		mark("FX3SEL E5U dbg_%s read_failed n=%d", tag, n);
		return;
	}
	buf[n] = 0;
	v = strstr(buf, "vblank");
	if (!v) {
		mark("FX3SEL E5U dbg_%s no_vblank", tag);
		return;
	}
	e = strchr(v, '\n');
	if (e)
		*e = 0;
	mark("FX3SEL E5U dbg_%s %s", tag, v);
}

static int read_fb_count(uint32_t crtc_id)
{
	char path[64], buf[1024];
	int f, n;
	char *v;

	snprintf(path, sizeof(path), "/debug/dri/0/crtc%u/status", crtc_id);
	f = open(path, O_RDONLY | O_CLOEXEC);
	if (f < 0)
		return -1;
	n = (int)read(f, buf, sizeof(buf) - 1);
	close(f);
	if (n <= 0)
		return -1;
	buf[n] = 0;
	v = strstr(buf, "total_framecount:");
	if (!v)
		return -1;
	return atoi(v + strlen("total_framecount:"));
}

static void print_mode(const struct drm_mode_modeinfo *m)
{
	printf("  mode '%s' %ux%u@%u clock=%u flags=0x%x type=0x%x\n",
	       m->name, m->hdisplay, m->vdisplay, m->vrefresh, m->clock,
	       m->flags, m->type);
}

static const struct drm_mode_modeinfo *pick_mode(
		const struct drm_mode_get_connector *c,
		const struct drm_mode_modeinfo *modes)
{
	uint32_t i;

	for (i = 0; i < c->count_modes; i++)
		if (modes[i].type & DRM_MODE_TYPE_PREFERRED)
			return &modes[i];
	return c->count_modes ? &modes[0] : NULL;
}

static void fill_bars(uint8_t *p, uint32_t w, uint32_t h, uint32_t pitch)
{
	static const uint32_t colors[] = {
		0x00ff0000, 0x0000ff00, 0x000000ff, 0x00ffffff,
		0x00ffff00, 0x0000ffff, 0x00ff00ff, 0x00000000,
	};
	uint32_t x, y, bar, n = sizeof(colors) / sizeof(colors[0]);

	for (y = 0; y < h; y++) {
		uint32_t *row = (uint32_t *)(p + (size_t)y * pitch);
		for (x = 0; x < w; x++) {
			bar = (uint32_t)((uint64_t)x * n / (w ? w : 1));
			if (bar >= n)
				bar = n - 1;
			row[x] = colors[bar];
		}
	}
}

int main(void)
{
	static const char *const paths[] = { "/dev/dri/card0", "/card0" };
	const char *path = paths[0];
	struct drm_mode_card_res res;
	struct drm_mode_get_connector *conn = NULL;
	struct drm_mode_modeinfo *modes = NULL;
	uint32_t *encs = NULL, *conns = NULL, *crtcs = NULL, *card_encs = NULL;
	struct drm_mode_get_encoder enc;
	struct drm_mode_crtc crtc;
	struct drm_mode_create_dumb dumb;
	struct drm_mode_map_dumb map;
	struct drm_mode_fb_cmd2 fb2;
	struct drm_mode_fb_cmd fb1;
	const struct drm_mode_modeinfo *mode = NULL;
	uint32_t conn_id = 0, enc_id = 0, crtc_id = 0, fb_id = 0;
	uint32_t i, j;
	uint8_t *vaddr = NULL;
	int fd, ret = 1;

	kmsg_fd = open("/dev/kmsg", O_WRONLY | O_CLOEXEC);
	(void)setsid();
	(void)signal(SIGTERM, SIG_IGN);
	(void)signal(SIGINT, SIG_IGN);
	(void)signal(SIGHUP, SIG_IGN);
	mark("FX3SEL E5U drm_test_start");

	mkdir("/debug", 0755);
	if (mount("debugfs", "/debug", "debugfs", 0, NULL) < 0)
		mark("FX3SEL E5U debugfs_mount_failed errno=%d", errno);
	else
		mark("FX3SEL E5U debugfs_mount_ok");

	fd = -1;
	for (i = 0; i < sizeof(paths) / sizeof(paths[0]); i++) {
		path = paths[i];
		fd = open(path, O_RDWR | O_CLOEXEC);
		if (fd >= 0)
			break;
		mark("FX3SEL E5U open_try path=%s errno=%d", path, errno);
	}
	if (fd < 0) {
		mark("FX3SEL E5U open_failed");
		return 1;
	}
	mark("FX3SEL E5U open_ok path=%s", path);
	if (xioctl(fd, DRM_IOCTL_SET_MASTER, 0) < 0)
		mark("FX3SEL E5U set_master_failed errno=%d (continuing)", errno);
	else
		mark("FX3SEL E5U set_master_ok");

	for (i = 0; i < 40; i++) {
		if (display_ready(fd))
			break;
		usleep(500000);
	}
	mark("FX3SEL E5U display_ready=%d waited_ms=%u", i < 40, i * 500);

	if (get_resources(fd, &res, &conns, &crtcs, &card_encs) < 0) {
		mark("FX3SEL E5U getresources_failed errno=%d", errno);
		goto out;
	}
	mark("FX3SEL E5U resources conns=%u crtcs=%u encs=%u fbs=%u",
	     res.count_connectors, res.count_crtcs, res.count_encoders,
	     res.count_fbs);

	for (i = 0; i < res.count_connectors; i++) {
		conn = calloc(1, sizeof(*conn));
		if (!conn)
			goto out;
		if (get_connector(fd, conns[i], conn, &modes, &encs) < 0) {
			mark("FX3SEL E5U getconnector_failed id=%u errno=%d",
			     conns[i], errno);
			free(conn);
			conn = NULL;
			continue;
		}
		mark("FX3SEL E5U connector id=%u type=%u type_id=%u status=%u modes=%u encoder=%u",
		     conn->connector_id, conn->connector_type,
		     conn->connector_type_id, conn->connection,
		     conn->count_modes, conn->encoder_id);
		for (j = 0; j < conn->count_modes && j < 4; j++)
			print_mode(&modes[j]);

		if (!conn_id && conn->connection == DRM_MODE_CONNECTED &&
		    conn->count_modes) {
			conn_id = conn->connector_id;
			enc_id = conn->encoder_id;
			if (!enc_id && conn->count_encoders)
				enc_id = encs[0];
			mode = pick_mode(conn, modes);
			/* Keep conn/modes alive for the chosen connector. */
			free(encs);
			encs = NULL;
			free(conns);
			conns = NULL;
			/* Keep crtcs/card_encs for the possible_crtcs fallback. */
			break;
		}
		free(modes);
		modes = NULL;
		free(encs);
		encs = NULL;
		free(conn);
		conn = NULL;
	}

	if (!conn_id || !mode) {
		mark("FX3SEL E5U no_connected_connector_with_modes");
		goto out;
	}

	memset(&enc, 0, sizeof(enc));
	enc.encoder_id = enc_id;
	if (xioctl(fd, DRM_IOCTL_MODE_GETENCODER, &enc) < 0) {
		mark("FX3SEL E5U getencoder_failed id=%u errno=%d", enc_id, errno);
		goto out;
	}
	crtc_id = enc.crtc_id;
	if (!crtc_id && enc.possible_crtcs) {
		uint32_t bit = (uint32_t)__builtin_ctz(enc.possible_crtcs);
		if (bit < res.count_crtcs)
			crtc_id = crtcs ? crtcs[bit] : 0;
	}
	mark("FX3SEL E5U encoder id=%u crtc=%u possible=0x%x",
	     enc_id, crtc_id, enc.possible_crtcs);
	if (!crtc_id) {
		mark("FX3SEL E5U no_crtc_for_connector");
		goto out;
	}

	memset(&crtc, 0, sizeof(crtc));
	crtc.crtc_id = crtc_id;
	if (xioctl(fd, DRM_IOCTL_MODE_GETCRTC, &crtc) < 0)
		mark("FX3SEL E5U getcrtc_failed errno=%d (continuing)", errno);
	else
		mark("FX3SEL E5U crtc current fb=%u mode_valid=%u",
		     crtc.fb_id, crtc.mode_valid);

	memset(&dumb, 0, sizeof(dumb));
	dumb.width = mode->hdisplay;
	dumb.height = mode->vdisplay;
	dumb.bpp = 32;
	if (xioctl(fd, DRM_IOCTL_MODE_CREATE_DUMB, &dumb) < 0) {
		mark("FX3SEL E5U create_dumb_failed %ux%u errno=%d",
		     dumb.width, dumb.height, errno);
		goto out;
	}
	mark("FX3SEL E5U dumb handle=%u pitch=%u size=%llu",
	     dumb.handle, dumb.pitch, (unsigned long long)dumb.size);

	memset(&map, 0, sizeof(map));
	map.handle = dumb.handle;
	if (xioctl(fd, DRM_IOCTL_MODE_MAP_DUMB, &map) < 0) {
		mark("FX3SEL E5U map_dumb_failed errno=%d", errno);
		goto destroy_dumb;
	}
	vaddr = mmap(NULL, dumb.size, PROT_READ | PROT_WRITE, MAP_SHARED, fd,
		     (off_t)map.offset);
	if (vaddr == MAP_FAILED) {
		mark("FX3SEL E5U mmap_failed errno=%d", errno);
		vaddr = NULL;
		goto destroy_dumb;
	}
	fill_bars(vaddr, dumb.width, dumb.height, dumb.pitch);
	mark("FX3SEL E5U buffer_filled");

	memset(&fb2, 0, sizeof(fb2));
	fb2.width = dumb.width;
	fb2.height = dumb.height;
	fb2.pixel_format = DRM_FORMAT_XRGB8888;
	fb2.handles[0] = dumb.handle;
	fb2.pitches[0] = dumb.pitch;
	fb2.offsets[0] = 0;
	if (xioctl(fd, DRM_IOCTL_MODE_ADDFB2, &fb2) < 0) {
		mark("FX3SEL E5U addfb2_failed errno=%d; trying legacy addfb",
		     errno);
		memset(&fb1, 0, sizeof(fb1));
		fb1.width = dumb.width;
		fb1.height = dumb.height;
		fb1.pitch = dumb.pitch;
		fb1.bpp = 32;
		fb1.depth = 24;
		fb1.handle = dumb.handle;
		if (xioctl(fd, DRM_IOCTL_MODE_ADDFB, &fb1) < 0) {
			mark("FX3SEL E5U addfb_failed errno=%d", errno);
			goto munmap;
		}
		fb_id = fb1.fb_id;
	} else {
		fb_id = fb2.fb_id;
	}
	mark("FX3SEL E5U addfb_ok fb=%u", fb_id);

	memset(&crtc, 0, sizeof(crtc));
	crtc.set_connectors_ptr = (uint64_t)(uintptr_t)&conn_id;
	crtc.count_connectors = 1;
	crtc.crtc_id = crtc_id;
	crtc.fb_id = fb_id;
	crtc.x = 0;
	crtc.y = 0;
	crtc.mode_valid = 1;
	memcpy(&crtc.mode, mode, sizeof(crtc.mode));
	mark("FX3SEL E5U setcrtc_before conn=%u crtc=%u fb=%u %ux%u@%u",
	     conn_id, crtc_id, fb_id, mode->hdisplay, mode->vdisplay,
	     mode->vrefresh);
	if (xioctl(fd, DRM_IOCTL_MODE_SETCRTC, &crtc) < 0) {
		mark("FX3SEL E5U setcrtc_failed errno=%d (%s)",
		     errno, strerror(errno));
		goto rmfb;
	}
	mark("FX3SEL E5U setcrtc_ok conn=%u crtc=%u fb=%u",
	     conn_id, crtc_id, fb_id);
	dump_crtc_status(crtc_id, "after_setcrtc");
	mark("FX3SEL E5U hold_begin_20s fbcount=%d", read_fb_count(crtc_id));
	for (i = 0; i < 5; i++) {
		sleep(4);
		dump_crtc_status(crtc_id, "hold");
	}
	mark("FX3SEL E5U hold_end fbcount=%d", read_fb_count(crtc_id));
	mark("FX3SEL E5U commit_done");
	ret = 0;

rmfb:
	if (fb_id)
		(void)xioctl(fd, DRM_IOCTL_MODE_RMFB, &fb_id);
munmap:
	if (vaddr)
		munmap(vaddr, dumb.size);
destroy_dumb:
	if (dumb.handle)
		(void)xioctl(fd, DRM_IOCTL_MODE_DESTROY_DUMB, &dumb.handle);
out:
	(void)xioctl(fd, DRM_IOCTL_DROP_MASTER, 0);
	if (conn)
		free(conn);
	if (modes)
		free(modes);
	if (encs)
		free(encs);
	if (conns)
		free(conns);
	if (crtcs)
		free(crtcs);
	if (card_encs)
		free(card_encs);
	close(fd);
	mark("FX3SEL E5U drm_test_exit ret=%d", ret);
	if (kmsg_fd >= 0)
		close(kmsg_fd);
	return ret;
}

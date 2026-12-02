// SPDX-License-Identifier: Apache-2.0
#define _GNU_SOURCE
#define FX3_DIAG_TAG "E5BB"

#include "pid1-diag-helper.h"

#define BL_DIR "sys/class/backlight/panel0-backlight"
#define BL_LEVEL 400
#define BL_TARGET "400\n"

static void record_backlight(int fd, const char *phase)
{
	static const char *const keys[] = { "brightness", "actual_brightness", "bl_power" };

	for (size_t i = 0; i < sizeof(keys) / sizeof(keys[0]); i++) {
		char value[32];
		int rc = read_attr(fd, keys[i], value, sizeof(value));

		mark("%s %s=%s rc=%d", phase, keys[i], rc ? "?" : value, rc);
	}
}

static int find_backlight(int root)
{
	int rc, fd;
	char enabled[32], max[32], *end;
	long limit;

	rc = read_attr(root, "sys/class/drm/card0-DSI-1/enabled", enabled, sizeof(enabled));
	if (rc || strcmp(enabled, "enabled"))
		return rc ? rc : -EAGAIN;
	fd = openat(root, BL_DIR, O_PATH | O_DIRECTORY | O_CLOEXEC);
	if (fd < 0)
		return -errno;
	rc = read_attr(fd, "max_brightness", max, sizeof(max));
	if (!rc) {
		errno = 0;
		limit = strtol(max, &end, 10);
		if (errno || end == max || *end || limit < BL_LEVEL)
			rc = -ERANGE;
	}
	if (!rc)
		return fd;
	close(fd);
	return rc;
}

int main(int argc, char **argv)
{
	int root = -ENOENT, bl = -ENOENT, rc;

	init_diagnostics(argc, argv);
	while (boot_ms() < 65000) {
		if (boot_ms() >= 20000) {
			root = pid1_root();
			if (root >= 0) {
				bl = find_backlight(root);
				close(root);
				if (bl >= 0)
					break;
			}
		}
		pause_ms(200);
	}
	if (bl < 0) {
		mark("bl_wait_timeout root_rc=%d backlight_rc=%d", root < 0 ? root : 0, bl);
		return 1;
	}

	record_backlight(bl, "bl_pre");
	mark("bl_write_begin level=%d", BL_LEVEL);
	rc = write_attr(bl, "brightness", BL_TARGET);
	mark("bl_write rc=%d errno=%d level=%d", rc, rc < 0 ? -rc : 0, BL_LEVEL);
	record_backlight(bl, "bl_post");
	if (!rc) {
		pause_ms(1000);
		record_backlight(bl, "bl_1s");
		pause_ms(4000);
		record_backlight(bl, "bl_5s");
	}
	close(bl);
	return rc != 0;
}

// SPDX-License-Identifier: Apache-2.0
#define _GNU_SOURCE
#define FX3_DIAG_TAG "E5BA"

#include <dirent.h>
#include "pid1-diag-helper.h"

#define FW_DIR "vendor/firmware_mnt/image"
#define FW_PATH "/" FW_DIR
#define FW_NAME "adsp.mdt"
#define ADSP_NAME "17300000.qcom,lpass"

static int find_adsp(int root)
{
	int fd = openat(root, "sys/class/remoteproc", O_RDONLY | O_DIRECTORY | O_CLOEXEC);
	DIR *dir;
	struct dirent *de;
	int found = -ENOENT;

	if (fd < 0)
		return -errno;
	dir = fdopendir(fd);
	if (!dir) {
		int rc = -errno;

		close(fd);
		return rc;
	}
	while ((de = readdir(dir))) {
		char name[80], firmware[80];
		int entry;

		if (strncmp(de->d_name, "remoteproc", 10))
			continue;
		entry = openat(fd, de->d_name, O_PATH | O_DIRECTORY | O_CLOEXEC);
		if (entry < 0)
			continue;
		if (!read_attr(entry, "name", name, sizeof(name)) &&
		    !strcmp(name, ADSP_NAME)) {
			int rc = read_attr(entry, "firmware", firmware, sizeof(firmware));

			found = rc ? rc : strcmp(firmware, FW_NAME) ? -EINVAL : entry;
			if (found == entry)
				break;
		}
		close(entry);
	}
	closedir(dir);
	return found;
}

static int verify_firmware(int root)
{
	char param[256];
	unsigned char magic[4];
	int rc, fd;
	ssize_t n;

	rc = read_attr(root, "sys/module/firmware_class/parameters/path", param,
		       sizeof(param));
	if (rc)
		return rc;
	if (strcmp(param, FW_PATH))
		return -EINVAL;
	fd = openat(root, FW_DIR "/" FW_NAME, O_RDONLY | O_CLOEXEC);
	if (fd < 0)
		return -errno;
	n = read(fd, magic, sizeof(magic));
	rc = n < 0 ? -errno : n != sizeof(magic) || memcmp(magic, "\177ELF", 4) ?
	     -ENOEXEC : 0;
	close(fd);
	return rc;
}

int main(int argc, char **argv)
{
	long long deadline = 45000;
	int root = -ENOENT, fw = -ENOENT, adsp = -ENOENT, state_rc = -ENOENT;
	char state[32];

	init_diagnostics(argc, argv);
	while (boot_ms() < deadline) {
		int rc;

		root = pid1_root();
		if (root >= 0) {
			fw = verify_firmware(root);
			adsp = find_adsp(root);
			close(root);
			if (adsp >= 0) {
				state_rc = read_attr(adsp, "state", state, sizeof(state));
				if (!fw && !state_rc) {
					mark("fw_ready path=%s firmware=%s", FW_PATH, FW_NAME);
					mark("rproc_before name=%s state=%s", ADSP_NAME, state);
					if (!strcmp(state, "running") || !strcmp(state, "attached")) {
						mark("rproc_already state=%s", state);
						close(adsp);
						return 0;
					}
					if (strcmp(state, "offline")) {
						mark("rproc_unexpected_state state=%s", state);
						close(adsp);
						return 1;
					}
					mark("rproc_start_begin name=%s", ADSP_NAME);
					rc = write_attr(adsp, "state", "start\n");
					mark("rproc_start name=%s rc=%d", ADSP_NAME, rc);
					state_rc = read_attr(adsp, "state", state, sizeof(state));
					mark("rproc_after name=%s rc=%d state=%s",
					     ADSP_NAME, state_rc, state_rc ? "?" : state);
					close(adsp);
					return rc || state_rc || strcmp(state, "running");
				}
				close(adsp);
			}
		}
		pause_ms(200);
	}
	mark("rproc_wait_timeout root_rc=%d firmware_rc=%d adsp_rc=%d state_rc=%d",
	     root < 0 ? root : 0, fw, adsp < 0 ? adsp : 0, state_rc);
	return 1;
}

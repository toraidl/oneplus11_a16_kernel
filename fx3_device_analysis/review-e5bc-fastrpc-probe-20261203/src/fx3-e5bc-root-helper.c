// SPDX-License-Identifier: Apache-2.0
#define _GNU_SOURCE
#define FX3_DIAG_TAG "E5BC"

#include <dirent.h>
#include <linux/magic.h>
#include <sys/stat.h>
#include <sys/vfs.h>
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


#define DIAG_FILE "fx3-e5bc-diag.txt"
#define LPASS "sys/bus/platform/devices/" ADSP_NAME

static FILE *open_diagnostics(int root, int *rc)
{
	struct statfs fs;
	struct stat st;
	FILE *out;
	int dev, fd;

	dev = openat(root, "dev", O_PATH | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
	if (dev < 0) {
		*rc = -errno;
		return NULL;
	}
	if (fstatfs(dev, &fs) < 0) {
		*rc = -errno;
		close(dev);
		return NULL;
	}
	if (fs.f_type != TMPFS_MAGIC) {
		*rc = -ENODEV;
		close(dev);
		return NULL;
	}
	fd = openat(dev, DIAG_FILE, O_WRONLY | O_APPEND | O_CREAT | O_NOFOLLOW |
		    O_CLOEXEC | O_NONBLOCK, 0644);
	*rc = fd < 0 ? -errno : 0;
	close(dev);
	if (fd < 0)
		return NULL;
	if (fstat(fd, &st) < 0) {
		*rc = -errno;
		close(fd);
		return NULL;
	}
	if (!S_ISREG(st.st_mode) || st.st_uid != 0) {
		*rc = -EINVAL;
		close(fd);
		return NULL;
	}
	if (fchmod(fd, 0644) < 0) {
		*rc = -errno;
		close(fd);
		return NULL;
	}
	out = fdopen(fd, "a");
	if (!out) {
		*rc = -errno;
		close(fd);
	}
	return out;
}

static void diag_status(FILE *out, const char *kind, const char *path, int rc,
			unsigned int rows)
{
	fprintf(out, "\n%s path=/%s rc=%d errno=%d rows=%u\n",
		kind, path, rc, rc < 0 ? -rc : 0, rows);
}

static void dump_file(FILE *out, int root, const char *path,
		      const char *filter1, const char *filter2, const char *filter3)
{
	char line[512];
	unsigned int scanned = 0, kept = 0;
	int fd, rc = 0;
	FILE *in;

	fprintf(out, "\n--- /%s ---\n", path);
	fd = openat(root, path, O_RDONLY | O_CLOEXEC);
	if (fd < 0) {
		diag_status(out, "open", path, -errno, 0);
		return;
	}
	in = fdopen(fd, "r");
	if (!in) {
		rc = -errno;
		close(fd);
		diag_status(out, "fdopen", path, rc, 0);
		return;
	}
	while (scanned < 4096 && fgets(line, sizeof(line), in)) {
		scanned++;
		if (!filter1 || strcasestr(line, filter1) ||
		    (filter2 && strcasestr(line, filter2)) ||
		    (filter3 && strcasestr(line, filter3))) {
			fputs(line, out);
			kept++;
		}
	}
	if (ferror(in))
		rc = errno ? -errno : -EIO;
	else if (scanned == 4096)
		rc = -EOVERFLOW;
	fclose(in);
	diag_status(out, "read", path, rc, kept);
}

static void dump_dir(FILE *out, int root, const char *path, const char *filter)
{
	int fd, rc;
	unsigned int kept = 0;
	DIR *dir;
	struct dirent *entry;

	fprintf(out, "\n--- /%s ---\n", path);
	fd = openat(root, path, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
	if (fd < 0) {
		diag_status(out, "opendir", path, -errno, 0);
		return;
	}
	dir = fdopendir(fd);
	if (!dir) {
		rc = -errno;
		close(fd);
		diag_status(out, "fdopendir", path, rc, 0);
		return;
	}
	for (;;) {
		errno = 0;
		entry = readdir(dir);
		if (!entry) {
			rc = -errno;
			break;
		}
		if (entry->d_name[0] == '.')
			continue;
		if (!filter || strcasestr(entry->d_name, filter)) {
			fprintf(out, "%s\n", entry->d_name);
			kept++;
		}
	}
	closedir(dir);
	diag_status(out, "readdir", path, rc, kept);
}

static void dump_link(FILE *out, int root, const char *path)
{
	char value[512];
	ssize_t n = readlinkat(root, path, value, sizeof(value) - 1);
	int rc = n < 0 ? -errno : 0;

	if (!rc) {
		value[n] = 0;
		fprintf(out, "\n/%s -> %s\n", path, value);
	}
	diag_status(out, "readlink", path, rc, !rc);
}

static void collect_diagnostics(int root, const char *phase, int fw_rc, int rproc_rc,
				int start_rc, const char *state)
{
	char boot_id[64];
	int rc;
	FILE *out = open_diagnostics(root, &rc);

	if (!out) {
		mark("diag phase=%s sink_rc=%d", phase, rc);
		return;
	}
	rc = read_attr(proc_fd, "sys/kernel/random/boot_id", boot_id, sizeof(boot_id));
	fprintf(out, "\n=== E5BC phase=%s t_ms=%lld boot_id=%s euid=%ld ===\n",
		phase, boot_ms(), rc ? "?" : boot_id, (long)geteuid());
	fprintf(out, "firmware_rc=%d rproc_rc=%d start_rc=%d state=%s\n",
		fw_rc, rproc_rc, start_rc, state);
	dump_file(out, root, "sys/module/qcom_q6v5_pas/parameters/fx3_probe_trace",
		  NULL, NULL, NULL);
	dump_file(out, root, "sys/module/qcom_q6v5/parameters/fx3_probe_trace",
		  NULL, NULL, NULL);
	dump_file(out, root, "sys/kernel/debug/devices_deferred", NULL, NULL, NULL);
	dump_dir(out, root, "sys/bus/platform/drivers/qcom_scm", NULL);
	dump_dir(out, root, "sys/bus/platform/devices", "scm");
	dump_link(out, root, "sys/bus/platform/devices/soc:qcom,scm/driver");
	dump_link(out, root, "sys/bus/platform/devices/qcom_scm/driver");
	dump_link(out, root, "sys/bus/platform/devices/firmware:qcom_scm/driver");
	dump_file(out, root, "sys/kernel/debug/clk/clk_summary", "xo", "rpmh", NULL);
	dump_file(out, root, "sys/kernel/debug/regulator/regulator_summary",
		  "pm8150_l11_level", "pm8150_l4_level", ADSP_NAME);
	dump_file(out, root, "proc/interrupts", "pdc", "smp2p", "ipcc");
	dump_dir(out, root, "sys/bus/platform/drivers/qcom_q6v5_pas", NULL);
	dump_link(out, root, LPASS "/driver");
	dump_file(out, root, LPASS "/uevent", NULL, NULL, NULL);
	dump_file(out, root, LPASS "/modalias", NULL, NULL, NULL);
	dump_file(out, root, "proc/cmdline", NULL, NULL, NULL);
	dump_file(out, root, "sys/module/firmware_class/parameters/path", NULL, NULL, NULL);
	rc = fclose(out) < 0 ? -errno : 0;
	mark("diag phase=%s sink_rc=%d", phase, rc);
}

static void collect_with_current_root(const char *phase, int fw_rc, int rproc_rc,
				      int start_rc, const char *state)
{
	int root = pid1_root();

	if (root < 0) {
		mark("diag phase=%s root_rc=%d", phase, root);
		return;
	}
	collect_diagnostics(root, phase, fw_rc, rproc_rc, start_rc, state);
	close(root);
}

int main(int argc, char **argv)
{
	static const long long times[] = { 8000, 18000, 34000 };
	const long long deadline = 45000;
	size_t next = 0;
	int root = -ENOENT, fw = -ENOENT, adsp = -ENOENT, state_rc = -ENOENT;
	char state[32];

	init_diagnostics(argc, argv);
	while (boot_ms() < deadline) {
		int rc;

		root = pid1_root();
		if (root >= 0) {
			fw = verify_firmware(root);
			adsp = find_adsp(root);
			if (next < sizeof(times) / sizeof(times[0]) && boot_ms() >= times[next]) {
				collect_diagnostics(root, "poll", fw, adsp < 0 ? adsp : 0, 0, "?");
				next++;
			}
			close(root);
			if (adsp >= 0) {
				state_rc = read_attr(adsp, "state", state, sizeof(state));
				if (!fw && !state_rc) {
					mark("fw_ready path=%s firmware=%s", FW_PATH, FW_NAME);
					mark("rproc_before name=%s state=%s", ADSP_NAME, state);
					if (!strcmp(state, "running") || !strcmp(state, "attached")) {
						collect_with_current_root("already_up", 0, 0, 0, state);
						mark("rproc_already state=%s", state);
						close(adsp);
						return 0;
					}
					if (strcmp(state, "offline")) {
						collect_with_current_root("unexpected_state", 0, 0, -EINVAL, state);
						mark("rproc_unexpected_state state=%s", state);
						close(adsp);
						return 1;
					}
					collect_with_current_root("before_start", 0, 0, 0, state);
					if (boot_ms() >= deadline) {
						mark("rproc_start_deadline state=%s", state);
						close(adsp);
						return 1;
					}
					mark("rproc_start_begin name=%s", ADSP_NAME);
					rc = write_attr(adsp, "state", "start\n");
					mark("rproc_start name=%s rc=%d", ADSP_NAME, rc);
					state_rc = read_attr(adsp, "state", state, sizeof(state));
					mark("rproc_after name=%s rc=%d state=%s",
					     ADSP_NAME, state_rc, state_rc ? "?" : state);
					collect_with_current_root("after_start", 0, state_rc, rc,
								  state_rc ? "?" : state);
					close(adsp);
					return rc || state_rc || strcmp(state, "running");
				}
				close(adsp);
			}
		}
		pause_ms(200);
	}
	collect_with_current_root("wait_timeout", fw, adsp < 0 ? adsp : state_rc, -ETIMEDOUT, "?");
	mark("rproc_wait_timeout root_rc=%d firmware_rc=%d adsp_rc=%d state_rc=%d",
	     root < 0 ? root : 0, fw, adsp < 0 ? adsp : 0, state_rc);
	return 1;
}

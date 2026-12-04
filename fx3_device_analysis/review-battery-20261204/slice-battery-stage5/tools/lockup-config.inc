/* Use a temporary procfs view before stock init creates and moves its /proc.
 * Proc sysctls here are global. Leave the stock mount points untouched. */
static const struct lockup_knob {
	const char *name;
	const char *value;
} lockup_knobs[] = {
	{ "panic", "20\n" },
	{ "panic_on_warn", "0\n" },
	{ "panic_on_oops", "1\n" },
	{ "hung_task_timeout_secs", "60\n" },
	{ "hung_task_panic", "1\n" },
	{ "softlockup_panic", "1\n" },
	{ "hardlockup_panic", "1\n" },
	{ "panic_on_rcu_stall", "1\n" },
	/* Retain the Stage 1 CPU backtraces where available. */
	{ "hung_task_all_cpu_backtrace", "1\n" },
	{ "softlockup_all_cpu_backtrace", "1\n" },
};

static void lockup_result(char *line, u32 *pos, u32 cap, const char *name, long rc)
{
	sappend(line, pos, cap, " ");
	sappend(line, pos, cap, name);
	sappend(line, pos, cap, "=");
	append_s64(line, pos, cap, rc);
}

static long write_lockup_knob(long procfd, const struct lockup_knob *knob)
{
	char path[96];
	u32 pos = 0, len = slen(knob->value);
	long fd, result;

	if (procfd < 0)
		return procfd;
	sappend(path, &pos, sizeof(path), "sys/kernel/");
	sappend(path, &pos, sizeof(path), knob->name);
	path[pos] = 0;
	fd = sc4(SYS_openat, procfd, (long)path, O_WRONLY | O_CLOEXEC, 0);
	if (fd < 0)
		return fd;
	result = write_all(fd, knob->value, len);
	sys_close(fd);
	if (result < 0)
		return result;
	return result == (long)len ? 0 : -EIO;
}

static u32 configure_lockups(char *line, u32 cap, long *nsfd)
{
	const char *path = "/fx3-stage4-proc";
	long dir_rc, mount_rc, procfd, detach_rc = 0, remove_rc = 0;
	u32 pos = 0;

	dir_rc = sc3(SYS_mkdirat, AT_FDCWD, (long)path, 0700);
	mount_rc = dir_rc < 0 ? dir_rc :
		sc5(SYS_mount, (long)"proc", (long)path, (long)"proc", 0, 0);
	procfd = mount_rc < 0 ? mount_rc :
		sc4(SYS_openat, AT_FDCWD, (long)path, O_RDONLY | O_DIRECTORY | O_CLOEXEC, 0);
	*nsfd = procfd < 0 ? procfd :
		sc4(SYS_openat, procfd, (long)"self/ns/mnt", O_RDONLY | O_CLOEXEC, 0);

	sappend(line, &pos, cap, "FX3ST4 lockup_config");
	lockup_result(line, &pos, cap, "proc_mount_rc", mount_rc);
	lockup_result(line, &pos, cap, "probe_ns_rc", *nsfd < 0 ? *nsfd : 0);
	for (u32 i = 0; i < sizeof(lockup_knobs) / sizeof(lockup_knobs[0]); i++)
		lockup_result(line, &pos, cap, lockup_knobs[i].name,
			      write_lockup_knob(procfd, &lockup_knobs[i]));
	if (procfd >= 0)
		sys_close(procfd);
	if (mount_rc == 0)
		detach_rc = sc3(SYS_umount2, (long)path, MNT_DETACH, 0);
	if (dir_rc == 0)
		remove_rc = sc3(SYS_unlinkat, AT_FDCWD, (long)path, AT_REMOVEDIR);
	lockup_result(line, &pos, cap, "detach_rc", detach_rc);
	lockup_result(line, &pos, cap, "remove_rc", remove_rc);
	sappend(line, &pos, cap, "\n");
	return pos;
}

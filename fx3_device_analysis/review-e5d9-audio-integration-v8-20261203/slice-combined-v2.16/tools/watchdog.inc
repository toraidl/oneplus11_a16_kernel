// SPDX-License-Identifier: GPL-2.0-only
#define WD_DEFAULT_S 180U
#define WD_CONTROL_CUTOFF_MS 30000ULL
#define WD_CONTROL_MIN_S 15U
#define WD_CONTROL_MAX_S 120U
#define WD_CONTROL_LEAD_MS 3000ULL
#define WD_CHECK_MS 250U
#define WD_FIRST_SLOT EVN_SLOT_COUNT
#define WD_FIRST_BLOCK (1U + DISK_BLOCK_COUNT)
#define WD_CLOCK_BOOTTIME 7
#define WD_TIMER_ABSTIME 1

enum wd_event_id {
	WD_ARMED,
	WD_CANCELLED,
	WD_DEADLINE,
	WD_RESET_REQUEST,
	WD_RESET_RETURN,
	WD_EVENT_COUNT
};

_Static_assert(WD_FIRST_BLOCK + WD_EVENT_COUNT == EVN_FIRST_BLOCK,
	       "watchdog and audio must own distinct pages");

struct wd_event {
	u32 seq;
	u32 len;
	u64 at_ms;
	char text[EVN_CACHE_CAP];
};

static const char *const wd_names[WD_EVENT_COUNT] = {
	"ARMED", "CANCELLED", "DEADLINE", "RESET_REQUEST", "RESET_RETURN"
};

/* All new slots use the existing on-disk format. The watchdog has its own
 * sequence domain, with sequence 65 for the first watchdog event. */
static void wd_encode_page(u8 *page, u32 event, const struct wd_event *rec)
{
	zmem(page, DISK_BLOCK_SIZE);
	cmem(page, EVN_MAGIC, 8);
	put32le(page + 8, EVN_VERSION);
	put32le(page + 12, rec->seq);
	put64le(page + 16, boot_magic);
	put64le(page + 24, rec->at_ms);
	put32le(page + 32, WD_FIRST_SLOT + event);
	put32le(page + 36, rec->len);
	put32le(page + 44, crc32_ieee(rec->text, rec->len));
	put32le(page + 48, crc32_ieee(page, EVN_HDR_CRC_LEN));
	cmem(page + EVN_DATA_OFF, rec->text, rec->len);
}

static unsigned int wd_parse_control(const char *buf, u32 len)
{
	u32 i, seconds = 0;

	if (len && buf[len - 1] == '\n')
		len--;
	if (!len || len > 3)
		return 0;
	for (i = 0; i < len; i++) {
		if (buf[i] < '0' || buf[i] > '9')
			return 0;
		seconds = seconds * 10 + (u32)(buf[i] - '0');
	}
	return seconds >= WD_CONTROL_MIN_S && seconds <= WD_CONTROL_MAX_S ?
	       seconds : 0;
}

#if !defined(FX3_HOST_TEST) || defined(FX3_WD_HOST_TEST)
#define WD_SYS_CAPGET 90
#define WD_SYS_CLOCK_NANOSLEEP 115
#define WD_SYS_RT_SIGPROCMASK 135
#define WD_SYS_RT_SIGTIMEDWAIT 137
#define WD_SYS_GETPGID 155
#define WD_SYS_GETSID 156
#define WD_SYS_SETSID 157
#define WD_SYS_GETPPID 173
#define WD_SYS_MMAP 222
#define WD_SYS_MUNMAP 215
#define WD_SIGUSR1 10
#define WD_SIG_BLOCK 0
#define WD_CAP_VERSION 0x20080522U
#define WD_CAP_SYS_BOOT 22
#define WD_MAP_SHARED_ANONYMOUS 0x21
#define WD_PROT_READ_WRITE 3
#define WD_CONTROL_PATH "data/local/tmp/fx3_wd_control_secs"

struct wd_shared {
	unsigned int control_secs;
	u32 arm_error;
	struct wd_event events[WD_EVENT_COUNT];
};

struct wd_identity {
	long pid, ppid, pgid, sid;
	u64 effective, permitted, inheritable;
	char token[37];
	char cgroup[120];
};

struct wd_caps {
	u32 effective, permitted, inheritable;
};

struct wd_siginfo {
	s32 signo, error, code, padding, pid;
	u32 uid;
	u8 rest[104];
};

_Static_assert(sizeof(struct wd_siginfo) == 128, "arm64 siginfo size");

static struct wd_shared *wd;
static u32 wd_next_seq = WD_FIRST_SLOT;

static long wd_read_fd(long fd, char *buf, u32 size)
{
	u32 used = 0;

	while (used < size) {
		long rc = sc3(SYS_read, fd, (long)(buf + used), size - used);

		if (rc == -EINTR)
			continue;
		if (rc < 0)
			return rc;
		if (!rc)
			break;
		used += (u32)rc;
	}
	return (long)used;
}

static long wd_read_at(long dirfd, const char *name, char *buf, u32 size)
{
	long fd = sc4(SYS_openat, dirfd, (long)name,
		      O_RDONLY | O_NONBLOCK | O_NOFOLLOW | O_CLOEXEC, 0);
	long rc;

	if (fd < 0)
		return fd;
	rc = wd_read_fd(fd, buf, size - 1);
	sys_close(fd);
	if (rc >= 0)
		buf[rc] = 0;
	return rc;
}

__attribute__((noinline))
static u64 wd_now(void)
{
	struct timespec ts;

	if (sc3(SYS_clock_gettime, WD_CLOCK_BOOTTIME, (long)&ts, 0) < 0)
		return 0;
	return (u64)ts.sec * 1000ULL + (u64)ts.nsec / 1000000ULL;
}

static long wd_sleep_until(u64 ms)
{
	struct timespec ts = {
		.sec = (long)(ms / 1000),
		.nsec = (long)((ms % 1000) * 1000000ULL),
	};
	long rc;

	do {
		rc = sc4(WD_SYS_CLOCK_NANOSLEEP, WD_CLOCK_BOOTTIME,
			 WD_TIMER_ABSTIME, (long)&ts, 0);
	} while (rc == -EINTR);
	return rc;
}

static void wd_control_reader(void)
{
	for (;;) {
		u64 now = wd_now();
		long proc, root, fd;
		struct arm64_stat st;
		char buf[8];
		long rc;
		unsigned int seconds;

		if (now >= WD_CONTROL_CUTOFF_MS)
			return;
		proc = drm_open_proc();
		if (proc >= 0) {
			root = sc4(SYS_openat, proc, (long)"1/root",
				   O_RDONLY | O_DIRECTORY | O_CLOEXEC, 0);
			sys_close(proc);
			if (root >= 0) {
				fd = sc4(SYS_openat, root, (long)WD_CONTROL_PATH,
					 O_RDONLY | O_NONBLOCK | O_NOFOLLOW | O_CLOEXEC, 0);
				sys_close(root);
				if (fd >= 0) {
					rc = sc3(SYS_fstat, fd, (long)&st, 0);
					if (!rc && (st.st_mode & S_IFMT) == S_IFREG) {
						rc = wd_read_fd(fd, buf, sizeof(buf));
						seconds = rc > 0 && rc < (long)sizeof(buf) ?
							  wd_parse_control(buf, (u32)rc) : 0;
						now = wd_now();
						if (seconds && now < WD_CONTROL_CUTOFF_MS &&
						    (u64)seconds * 1000 > now + WD_CONTROL_LEAD_MS) {
							__atomic_store_n(&wd->control_secs, seconds,
									 __ATOMIC_RELEASE);
							sys_close(fd);
							return;
						}
					}
					sys_close(fd);
				}
			}
		}
		nsleep_ms(WD_CHECK_MS);
	}
}

static long wd_get_identity(long pfd, struct wd_identity *id)
{
	struct { u32 version; s32 pid; } hdr = {WD_CAP_VERSION, 0};
	struct wd_caps caps[2];
	long rc;
	u32 i;

	id->pid = sc1(SYS_getpid, 0);
	id->ppid = sc1(WD_SYS_GETPPID, 0);
	id->pgid = sc1(WD_SYS_GETPGID, 0);
	id->sid = sc1(WD_SYS_GETSID, 0);
	if (id->pid <= 1 || id->ppid != 1 || id->pgid != id->pid || id->sid != id->pid)
		return -EINVAL;
	rc = sc3(WD_SYS_CAPGET, (long)&hdr, (long)caps, 0);
	if (rc < 0)
		return rc;
	id->effective = ((u64)caps[1].effective << 32) | caps[0].effective;
	id->permitted = ((u64)caps[1].permitted << 32) | caps[0].permitted;
	id->inheritable = ((u64)caps[1].inheritable << 32) | caps[0].inheritable;
	if (!(id->effective & (1ULL << WD_CAP_SYS_BOOT)))
		return -EACCES;

	/* Read from the pinned proc mount during arming, before the timer loop. */
	rc = wd_read_at(pfd, "sys/kernel/random/boot_id", id->token, sizeof(id->token));
	if (rc != 36)
		return rc < 0 ? rc : -EIO;
	rc = wd_read_at(pfd, "self/cgroup", id->cgroup, sizeof(id->cgroup));
	if (rc < 0)
		sappend(id->cgroup, &(u32){0}, sizeof(id->cgroup), "unavailable");
	else if (rc == 0)
		sappend(id->cgroup, &(u32){0}, sizeof(id->cgroup), "no-controllers");
	for (i = 0; id->cgroup[i]; i++) {
		if (id->cgroup[i] == '\n')
			id->cgroup[i] = ',';
	}
	return 0;
}

__attribute__((noinline))
static void wd_record(enum wd_event_id event, const struct wd_identity *id,
		      u64 now, unsigned int seconds, int control, long rc)
{
	struct wd_event *rec = &wd->events[event];
	char *b = rec->text;
	u32 p = 0;
	u32 seq = ++wd_next_seq;

	sappend(b, &p, sizeof(rec->text), "FX3WD state=");
	sappend(b, &p, sizeof(rec->text), wd_names[event]);
	sappend(b, &p, sizeof(rec->text), " run_token=");
	sappend(b, &p, sizeof(rec->text), id->token);
	sappend(b, &p, sizeof(rec->text), " boot_magic=");
	append_hex64(b, &p, sizeof(rec->text), boot_magic);
	sappend(b, &p, sizeof(rec->text), " seq=");
	append_u64(b, &p, sizeof(rec->text), seq);
	sappend(b, &p, sizeof(rec->text), " boottime_ms=");
	append_u64(b, &p, sizeof(rec->text), now);
	sappend(b, &p, sizeof(rec->text), " pid=");
	append_u64(b, &p, sizeof(rec->text), id->pid);
	sappend(b, &p, sizeof(rec->text), " sid=");
	append_u64(b, &p, sizeof(rec->text), id->sid);
	sappend(b, &p, sizeof(rec->text), " backend=sysrq-b mode=");
	sappend(b, &p, sizeof(rec->text), control ? "control" : "default");
	sappend(b, &p, sizeof(rec->text), " deadline_s=");
	append_u64(b, &p, sizeof(rec->text), seconds);
	if (event == WD_ARMED) {
		sappend(b, &p, sizeof(rec->text), " ppid=");
		append_u64(b, &p, sizeof(rec->text), id->ppid);
		sappend(b, &p, sizeof(rec->text), " pgid=");
		append_u64(b, &p, sizeof(rec->text), id->pgid);
		sappend(b, &p, sizeof(rec->text), " cap_eff=");
		append_hex64(b, &p, sizeof(rec->text), id->effective);
		sappend(b, &p, sizeof(rec->text), " cap_prm=");
		append_hex64(b, &p, sizeof(rec->text), id->permitted);
		sappend(b, &p, sizeof(rec->text), " cap_inh=");
		append_hex64(b, &p, sizeof(rec->text), id->inheritable);
		sappend(b, &p, sizeof(rec->text), " cgroup=");
		sappend(b, &p, sizeof(rec->text), id->cgroup);
	} else if (event == WD_CANCELLED) {
		sappend(b, &p, sizeof(rec->text), " sender_pid=");
		append_u64(b, &p, sizeof(rec->text), (u64)rc);
	} else if (event == WD_RESET_RETURN) {
		sappend(b, &p, sizeof(rec->text), " result=failed write_rc=");
		append_s64(b, &p, sizeof(rec->text), rc);
		sappend(b, &p, sizeof(rec->text), " errno=");
		append_s64(b, &p, sizeof(rec->text), rc < 0 ? -rc : 0);
	}
	sappend(b, &p, sizeof(rec->text), "\n");
	rec->len = p;
	rec->at_ms = now;
	__atomic_store_n(&rec->seq, seq, __ATOMIC_RELEASE);
}

/* Explicit sender-generated, boot-local cancellation. There is no cancel file,
 * EOF condition, parent socket, or logger dependency. */
static long wd_cancel_sender(const u64 *mask)
{
	const struct timespec zero = {0, 0};
	struct wd_siginfo info;
	long rc = sc4(WD_SYS_RT_SIGTIMEDWAIT, (long)mask, (long)&info, (long)&zero, 8);

	return rc == WD_SIGUSR1 && info.code == 0 && info.uid == 0 && info.pid > 0 ?
	       info.pid : 0;
}

/* Keep the reset operation auditable in the packed ELF. The records here
 * are release stores into resident shared memory. The sole syscall is write. */
__attribute__((noinline))
static long wd_dispatch(long sysrq_fd)
{
	const char action = 'b';

	return sc3(SYS_write, sysrq_fd, (long)&action, 1);
}

__attribute__((noinline))
static void wd_expire(long sysrq_fd, const struct wd_identity *id, u64 now,
		      unsigned int seconds, int control)
{
	long rc;

	wd_record(WD_DEADLINE, id, now, seconds, control, 0);
	wd_record(WD_RESET_REQUEST, id, now, seconds, control, 0);
	rc = wd_dispatch(sysrq_fd);
	wd_record(WD_RESET_RETURN, id, wd_now(), seconds, control, rc);
}

static long wd_reset_child(void)
{
	const u64 mask = 1ULL << (WD_SIGUSR1 - 1);
	struct wd_identity id;
	long pfd = -ENOENT, sysrq_fd = -ENOENT;
	unsigned int seconds = WD_DEFAULT_S;
	unsigned int control = 0;
	long rc;
	u64 now;

	zmem(&id, sizeof(id));
	rc = sc1(WD_SYS_SETSID, 0);
	if (rc < 0)
		return rc;
	rc = sc4(WD_SYS_RT_SIGPROCMASK, WD_SIG_BLOCK, (long)&mask, 0, 8);
	if (rc < 0)
		return rc;

	while (wd_now() < WD_DEFAULT_S * 1000ULL) {
		pfd = drm_open_proc();
		if (pfd >= 0) {
			sysrq_fd = sc4(SYS_openat, pfd, (long)"sysrq-trigger",
				       O_WRONLY | O_NONBLOCK | O_NOFOLLOW | O_CLOEXEC, 0);
			if (sysrq_fd >= 0)
				break;
			sys_close(pfd);
		}
		nsleep_ms(20);
	}
	if (sysrq_fd < 0)
		return sysrq_fd;
	rc = wd_get_identity(pfd, &id);
	sys_close(pfd);
	if (rc < 0)
		return rc;

	/* The default timer is already running in boot time. A separate reader
	 * may nominate a control deadline before the bounded selection window. */
	for (;;) {
		u64 wake;

		now = wd_now();
		control = __atomic_load_n(&wd->control_secs, __ATOMIC_ACQUIRE);
		if (control || now >= WD_CONTROL_CUTOFF_MS)
			break;
		wake = now + WD_CHECK_MS;
		if (wake > WD_CONTROL_CUTOFF_MS)
			wake = WD_CONTROL_CUTOFF_MS;
		rc = wd_sleep_until(wake);
		if (rc < 0)
			return rc;
	}
	if (control && (u64)control * 1000 > now)
		seconds = control;
	else
		control = 0;
	wd_record(WD_ARMED, &id, now, seconds, control != 0, 0);

	for (;;) {
		u64 deadline = (u64)seconds * 1000;
		u64 wake;
		long sender;

		now = wd_now();
		if (now >= deadline)
			break;
		sender = wd_cancel_sender(&mask);
		if (sender) {
			wd_record(WD_CANCELLED, &id, now, seconds, control != 0, sender);
			return 0;
		}
		wake = now + WD_CHECK_MS;
		rc = wd_sleep_until(wake < deadline ? wake : deadline);
		if (rc < 0)
			return rc;
	}

	wd_expire(sysrq_fd, &id, now, seconds, control != 0);
	return 1; /* The reset write returned. */
}

static int wd_reserve_named(long root)
{
	char buf[512];
	long n = wd_read_at(root, "sys/class/block/sdf17/uevent", buf, sizeof(buf));
	char *line = buf;
	u32 i;

	for (i = 0; n > 0 && i < (u32)n; i++) {
		if (buf[i] != '\n')
			continue;
		buf[i] = 0;
		if (seqstr(line, "PARTNAME=opporeserve5") ||
		    seqstr(line, "PARTNAME=oplusreserve5"))
			return 1;
		line = buf + i + 1;
	}
	return 0;
}

static long wd_open_reserve(long proc)
{
	static char partitions[16384];
	const char *node = "dev/fx3-wd-reserve";
	unsigned int maj = 0, min = 0;
	u64 blocks = 0, bytes = 0;
	struct arm64_stat st;
	long fd = -ENODEV, rc;
	long root = sc4(SYS_openat, proc, (long)"1/root", O_RDONLY | O_DIRECTORY | O_CLOEXEC, 0);

	if (root < 0)
		return root;
	if (!wd_reserve_named(root))
		goto out;
	rc = wd_read_at(proc, "partitions", partitions, sizeof(partitions));
	if (rc <= 0 || rc >= (long)sizeof(partitions) - 1 ||
	    parse_partitions_for_sdf17(partitions, &maj, &min, &blocks) != 1 ||
	    blocks != RESERVE_BLOCKS_1K)
		goto out;
	rc = sc4(SYS_mknodat, root, (long)node, S_IFBLK | 0600,
		 (long)encode_dev(maj, min));
	if (rc < 0 && rc != -EEXIST) {
		fd = rc;
		goto out;
	}
	fd = sc4(SYS_openat, root, (long)node,
		 O_RDWR | O_NONBLOCK | O_NOFOLLOW | O_CLOEXEC, 0);
	if (fd < 0)
		goto out;
	rc = sc3(SYS_fstat, fd, (long)&st, 0);
	if (rc >= 0 && (st.st_mode & S_IFMT) == S_IFBLK &&
	    st.st_rdev == encode_dev(maj, min) &&
	    sc3(SYS_ioctl, fd, BLKGETSIZE64, (long)&bytes) == 0 &&
	    bytes == RESERVE_SIZE)
		goto out;
	sys_close(fd);
	fd = -ENODEV;
out:
	sys_close(root);
	return fd;
}

static void wd_commit_report(long wfd, u32 event, long wr, long sync_rc)
{
	char buf[176];
	u32 p = 0;

	sappend(buf, &p, sizeof(buf), "FX3WD event_commit state=");
	sappend(buf, &p, sizeof(buf), wd_names[event]);
	sappend(buf, &p, sizeof(buf), " boot_magic=");
	append_hex64(buf, &p, sizeof(buf), boot_magic);
	sappend(buf, &p, sizeof(buf), " pwrite_rc=");
	append_s64(buf, &p, sizeof(buf), wr);
	if (wr == DISK_BLOCK_SIZE) {
		sappend(buf, &p, sizeof(buf), " fsync_rc=");
		append_s64(buf, &p, sizeof(buf), sync_rc);
	} else {
		sappend(buf, &p, sizeof(buf), " fsync_rc=skipped");
	}
	sappend(buf, &p, sizeof(buf), wr == DISK_BLOCK_SIZE && sync_rc == 0 ?
		" result=committed\n" : " result=unconfirmed\n");
	write_kmsg_best_effort(wfd, buf, p);
}

static void wd_event_writer(long wfd)
{
	static u8 page[DISK_BLOCK_SIZE] __attribute__((aligned(4096)));
	u32 announced = 0, attempted = 0;
	long fd = -ENODEV, pfd = -ENOENT;
	u64 next_open = 0;

	for (;;) {
		u32 e;
		long error = (long)(s32)__atomic_load_n(&wd->arm_error, __ATOMIC_ACQUIRE);

		if (error < 0)
			parent_emit(wfd, "WD_RESET_CHILD_FAILURE", error, 0, 0);
		for (e = 0; e < WD_EVENT_COUNT; e++) {
			struct wd_event *rec = &wd->events[e];
			u32 bit = 1U << e;
			long wr, sync_rc = -EIO;
			u64 off;

			if (!__atomic_load_n(&rec->seq, __ATOMIC_ACQUIRE))
				continue;
			if (!(announced & bit)) {
				write_kmsg_best_effort(wfd, rec->text, rec->len);
				announced |= bit;
			}
			if (attempted & bit)
				continue;
			if (fd < 0 && wd_now() >= next_open) {
				next_open = wd_now() + WD_CHECK_MS;
				if (pfd < 0)
					pfd = drm_open_proc();
				if (pfd >= 0)
					fd = wd_open_reserve(pfd);
			}
			if (fd < 0)
				continue;
			off = DISK_BASE_OFF + (u64)(WD_FIRST_BLOCK + e) * DISK_BLOCK_SIZE;
			wd_encode_page(page, e, rec);
			do {
				wr = sc4(SYS_pwrite64, fd, (long)page, sizeof(page), (long)off);
			} while (wr == -EINTR);
			if (wr == sizeof(page)) {
				do {
					sync_rc = sc1(SYS_fsync, fd);
				} while (sync_rc == -EINTR);
			}
			attempted |= bit;
			wd_commit_report(wfd, e, wr, sync_rc);
		}
		if (error < 0 || (attempted & ((1U << WD_CANCELLED) | (1U << WD_RESET_RETURN))))
			return;
		nsleep_ms(15);
	}
}

static void wd_start(long wfd)
{
	long mem = sc6(WD_SYS_MMAP, 0, sizeof(*wd), WD_PROT_READ_WRITE,
		       WD_MAP_SHARED_ANONYMOUS, -1, 0);
	long pid;

	if (mem < 0 && mem >= -4095) {
		parent_emit(wfd, "WD_MAILBOX_FAILURE", mem, 0, 0);
		return;
	}
	wd = (struct wd_shared *)mem;
	pid = sc5(SYS_clone, SIGCHLD, 0, 0, 0, 0);
	if (pid == 0) {
		long rc = wd_reset_child();

		if (rc < 0)
			__atomic_store_n(&wd->arm_error, (u32)rc, __ATOMIC_RELEASE);
		sc1(SYS_exit, rc != 0);
	}
	if (pid < 0) {
		parent_emit(wfd, "WD_RESET_FORK_FAILURE", pid, 0, 0);
		goto out;
	}

	pid = sc5(SYS_clone, SIGCHLD, 0, 0, 0, 0);
	if (pid == 0) {
		wd_control_reader();
		sc1(SYS_exit, 0);
	}
	if (pid < 0)
		parent_emit(wfd, "WD_CONTROL_FORK_FAILURE", pid, 0, 0);

	pid = sc5(SYS_clone, SIGCHLD, 0, 0, 0, 0);
	if (pid == 0) {
		wd_event_writer(wfd);
		sc1(SYS_exit, 0);
	}
	if (pid < 0)
		parent_emit(wfd, "WD_WRITER_FORK_FAILURE", pid, 0, 0);
out:
	sc3(WD_SYS_MUNMAP, (long)wd, sizeof(*wd), 0);
}
#endif /* !FX3_HOST_TEST */

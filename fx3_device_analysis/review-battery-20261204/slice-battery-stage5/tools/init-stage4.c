typedef unsigned long long u64;
typedef unsigned int u32;
typedef unsigned char u8;
typedef int s32;
typedef long s64;

_Static_assert(sizeof(int) == 4, "pipe2 writes two 32-bit ints");

#define AT_FDCWD (-100)
#define O_RDONLY 0
#define O_DIRECTORY 040000
#define O_WRONLY 1
#define O_RDWR 2
#define O_NONBLOCK 00004000
#define O_NOFOLLOW 0100000 /* arm64 arch/arm64/include/uapi/asm/fcntl.h */
#define O_CREAT 0100
#define O_TRUNC 01000
#define O_CLOEXEC 02000000
_Static_assert(O_NOFOLLOW == 0100000, "arm64 O_NOFOLLOW ABI");
#define S_IFCHR 0020000
#define S_IFBLK 0060000
#define S_IFREG 0100000
#define S_IFMT 00170000
#define AT_SYMLINK_NOFOLLOW 0x100
#define AT_REMOVEDIR 0x200
#define MNT_DETACH 2
#define SIGCHLD 17
#define CLOCK_MONOTONIC 1

#define SYS_ioctl 29
#define SYS_wait4 260
#define SYS_unlinkat 35
#define SYS_mknodat 33
#define SYS_mkdirat 34
#define SYS_umount2 39
#define SYS_mount 40
#define S_IFDIR 0040000
#define SYS_openat 56
#define SYS_close 57
#define SYS_pipe2 59
#define SYS_read 63
#define SYS_write 64
#define SYS_pwrite64 68
#define SYS_fsync 82
#define SYS_exit 93
#define SYS_nanosleep 101
#define SYS_clock_gettime 113
#define SYS_getpid 172
#define SYS_newfstatat 79
#define SYS_fstat 80
#define SYS_clone 220
#define SYS_execve 221
#define SYS_execveat 281
#define SYS_fstatfs 44
#define SYS_fchdir 50
#define SYS_chroot 51
#define AT_EMPTY_PATH 0x1000
#define SYS_dup3 24
#define SYS_fcntl 25
#define SYS_reboot 142
#define F_SETFL 4
#define LINUX_REBOOT_MAGIC1 0xfee1dead
#define LINUX_REBOOT_MAGIC2 672274793
#define LINUX_REBOOT_CMD_RESTART 0x1234567

#define EINTR 4
#define EAGAIN 11
#define EACCES 13
#define EEXIST 17
#define EINVAL 22
#define EIO 5
#define EOVERFLOW 75
#define ENOENT 2
#define ENODEV 19
#define EPIPE 32

#define BLKGETSIZE64 0x80081272UL

#define MEM_SLOT_SIZE 2048U
#define MEM_SLOT_COUNT 2048U
#define MEM_RING_BYTES (MEM_SLOT_SIZE * MEM_SLOT_COUNT)
#define MEM_REC_CAP (MEM_SLOT_SIZE - 16U)

#define DISK_BASE_OFF (62ULL * 1024ULL * 1024ULL)
#define DISK_AREA_LEN (2ULL * 1024ULL * 1024ULL)
#define DISK_BLOCK_SIZE 4096U
/* Stage 4 retention layout inside the 2 MiB tail (512 pages):
 *   page 0            FX3E4LG1 main-ring header (block_count=364)
 *   pages 1..364      circular main ring data blocks
 *   pages 365..445    81 FX3EVN01 pages, slots 78 and 79 alternate
 *   pages 446..509    64 CRC-/boot-ID-bound FX3CKP01 checkpoint slots
 *   page 510          FX3HBT01 independent logger heartbeat
 *   page 511          FX3MKR01 marker page (unchanged offset 0x1ff000)
 * The dedicated FX3EVN01 event area lives outside both the main ring and the
 * 64-slot FX3CKP01 checkpoint ring: slots 0..77 are first-occurrence pages,
 * and slots 78 and 79 preserve CRC-/boot-ID-bound last_known records. The first
 * occurrence pages cover outer
 * populate, release, Bolero macros, SWR masters, WCD938x, WSA SWR skip, and
 * kona machine-driver card registration, helper watchdog configuration, and
 * the first and first completed Android boot-progress samples. Slot 80
 * records the pre-handoff lockup configuration.
 */
#define DISK_BLOCK_COUNT 364U
#define DISK_PAYLOAD_OFF 64U
#define DISK_PAYLOAD_CAP (DISK_BLOCK_SIZE - DISK_PAYLOAD_OFF)
#define RESERVE_SIZE (64ULL * 1024ULL * 1024ULL)
#define RESERVE_BLOCKS_1K (RESERVE_SIZE / 1024ULL)
#define BLOCK_COMMIT 0xc0ffee01U

#define EVN_VERSION 1U
#define EVN_SLOT_COUNT 81U
#define LAST_KNOWN_FIRST 78U
#define LAST_KNOWN_COUNT 2U
#define LOCKUP_EVENT_SLOT 80U
#define EVN_FIRST_BLOCK (1U + DISK_BLOCK_COUNT)
#define EVN_MAGIC "FX3EVN01"
#define EVN_HDR_CRC_LEN 48U
#define EVN_DATA_OFF 56U
#define EVN_DATA_CAP (DISK_BLOCK_SIZE - EVN_DATA_OFF)
#define EVN_CACHE_CAP 2400U
#define PROGRESS_RECORD_CAP 2000U

#define CKP_VERSION 1U
#define CKP_SLOT_COUNT 64U
#define CKP_PROGRESS_SLOTS 48U
#define CKP_FIRST_BLOCK (EVN_FIRST_BLOCK + EVN_SLOT_COUNT)
#define CKP_HB_BLOCK (CKP_FIRST_BLOCK + CKP_SLOT_COUNT)
#define CKP_MAGIC "FX3CKP01"
#define CKP_HB_MAGIC "FX3HBT01"
#define CKP_DATA_OFF 48U
#define CKP_DATA_CAP (DISK_BLOCK_SIZE - CKP_DATA_OFF)
#define CKP_HDR_CRC_LEN 44U
#define CKP_HB_HDR_LEN 96U
#define CKP_HB_DATA_OFF 104U
#define CKP_HB_DATA_CAP (DISK_BLOCK_SIZE - CKP_HB_DATA_OFF)
#define CKP_HB_MIN_INTERVAL_MS 2000ULL

typedef char ckp_layout_must_fit_tail[
	(CKP_HB_BLOCK + 2U == DISK_AREA_LEN / DISK_BLOCK_SIZE) ? 1 : -1];
typedef char evn_ckp_offset_stable[
	(CKP_FIRST_BLOCK == 446U && CKP_HB_BLOCK == 510U) ? 1 : -1];

#define RECF_TRUNCATED 1U
#define RECF_CONTROL 2U
#define RECF_ERROR 4U
#define RECF_SEQGAP 8U
#define RECF_KMSG_RAW 0U

struct arm64_timespec {
	long sec;
	long nsec;
};

struct arm64_stat {
	u64 st_dev;
	u64 st_ino;
	u32 st_mode;
	u32 st_nlink;
	u32 st_uid;
	u32 st_gid;
	u64 st_rdev;
	u64 __pad1;
	s64 st_size;
	s32 st_blksize;
	s32 __pad2;
	s64 st_blocks;
	s64 st_atime;
	s64 st_atime_nsec;
	s64 st_mtime;
	s64 st_mtime_nsec;
	s64 st_ctime;
	s64 st_ctime_nsec;
	u32 __unused4;
	u32 __unused5;
};

typedef char arm64_stat_must_match_kernel_abi[
	(sizeof(struct arm64_stat) == 128) ? 1 : -1];

struct memslot {
	u64 seq;
	u32 len;
	u32 flags;
	u8 data[MEM_REC_CAP];
};

#ifndef FX3_HOST_TEST
static inline long sc1(long n, long a)
{
	register long x0 asm("x0") = a;
	register long x8 asm("x8") = n;
	asm volatile("svc #0" : "+r"(x0) : "r"(x8) : "memory");
	return x0;
}

static inline long sc3(long n, long a, long b, long c)
{
	register long x0 asm("x0") = a;
	register long x1 asm("x1") = b;
	register long x2 asm("x2") = c;
	register long x8 asm("x8") = n;
	asm volatile("svc #0" : "+r"(x0) : "r"(x1), "r"(x2), "r"(x8) : "memory");
	return x0;
}

static inline long sc4(long n, long a, long b, long c, long d)
{
	register long x0 asm("x0") = a;
	register long x1 asm("x1") = b;
	register long x2 asm("x2") = c;
	register long x3 asm("x3") = d;
	register long x8 asm("x8") = n;
	asm volatile("svc #0" : "+r"(x0) : "r"(x1), "r"(x2), "r"(x3), "r"(x8) : "memory");
	return x0;
}

static inline long sc5(long n, long a, long b, long c, long d, long e)
{
	register long x0 asm("x0") = a;
	register long x1 asm("x1") = b;
	register long x2 asm("x2") = c;
	register long x3 asm("x3") = d;
	register long x4 asm("x4") = e;
	register long x8 asm("x8") = n;
	asm volatile("svc #0" : "+r"(x0) : "r"(x1), "r"(x2), "r"(x3), "r"(x4), "r"(x8) : "memory");
	return x0;
}
#endif /* !FX3_HOST_TEST */

static long write_all(long fd, const void *buf, u32 len)
{
	u32 done = 0;
	while (done < len) {
		long r = sc3(SYS_write, fd, (long)((const u8 *)buf + done), len - done);
		if (r == -EINTR)
			continue;
		if (r < 0)
			return r;
		if (r == 0)
			return -EIO;
		done += (u32)r;
	}
	return (long)done;
}

#ifndef FX3_HOST_TEST
void *memcpy(void *dst, const void *src, unsigned long n)
{
	u8 *d = (u8 *)dst;
	const u8 *s = (const u8 *)src;
	unsigned long i;
	for (i = 0; i < n; i++)
		d[i] = s[i];
	return dst;
}

void *memset(void *dst, int c, unsigned long n)
{
	u8 *d = (u8 *)dst;
	unsigned long i;
	for (i = 0; i < n; i++)
		d[i] = (u8)c;
	return dst;
}
#endif /* !FX3_HOST_TEST */

static void zmem(void *dst, unsigned long n)
{
	u8 *d = (u8 *)dst;
	unsigned long i;
	for (i = 0; i < n; i++)
		d[i] = 0;
}

static void cmem(void *dst, const void *src, unsigned long n)
{
	u8 *d = (u8 *)dst;
	const u8 *s = (const u8 *)src;
	unsigned long i;
	for (i = 0; i < n; i++)
		d[i] = s[i];
}

static u32 slen(const char *s)
{
	u32 n = 0;
	while (s[n])
		n++;
	return n;
}

static void sappend(char *dst, u32 *pos, u32 cap, const char *s)
{
	while (*s && *pos + 1 < cap)
		dst[(*pos)++] = *s++;
	dst[*pos] = 0;
}

static void append_u64(char *dst, u32 *pos, u32 cap, u64 v)
{
	char tmp[24];
	u32 n = 0;
	if (!v) {
		if (*pos + 1 < cap)
			dst[(*pos)++] = '0';
		dst[*pos] = 0;
		return;
	}
	while (v && n < sizeof(tmp)) {
		tmp[n++] = (char)('0' + (v % 10));
		v /= 10;
	}
	while (n && *pos + 1 < cap)
		dst[(*pos)++] = tmp[--n];
	dst[*pos] = 0;
}

static void append_s64(char *dst, u32 *pos, u32 cap, s64 v)
{
	if (v < 0) {
		if (*pos + 1 < cap)
			dst[(*pos)++] = '-';
		v = -v;
	}
	append_u64(dst, pos, cap, (u64)v);
}

static void append_hex64(char *dst, u32 *pos, u32 cap, u64 v)
{
	int i;
	sappend(dst, pos, cap, "0x");
	for (i = 15; i >= 0; i--) {
		u32 x = (u32)((v >> (i * 4)) & 0xf);
		if (*pos + 1 < cap)
			dst[(*pos)++] = (char)(x < 10 ? '0' + x : 'a' + x - 10);
	}
	dst[*pos] = 0;
}

static void put32le(u8 *p, u32 v)
{
	p[0] = (u8)v;
	p[1] = (u8)(v >> 8);
	p[2] = (u8)(v >> 16);
	p[3] = (u8)(v >> 24);
}

static void put64le(u8 *p, u64 v)
{
	put32le(p, (u32)v);
	put32le(p + 4, (u32)(v >> 32));
}

static u32 crc32_ieee(const void *data, u32 len)
{
	static u32 table[256];
	static int ready;
	u32 c = 0xffffffffU;
	u32 i;
	int k;
	const u8 *p = (const u8 *)data;
	if (!ready) {
		for (i = 0; i < 256; i++) {
			u32 x = i;
			for (k = 0; k < 8; k++)
				x = (x & 1) ? (x >> 1) ^ 0xedb88320U : x >> 1;
			table[i] = x;
		}
		ready = 1;
	}
	for (i = 0; i < len; i++)
		c = table[(c ^ p[i]) & 0xff] ^ (c >> 8);
	return c ^ 0xffffffffU;
}

static long sys_close(long fd)
{
	return sc1(SYS_close, fd);
}

static u64 time_error_count;
static void emit_event(const char *ev, s64 err, u64 off, u64 aux, u32 flags);

static void nsleep_ms(long ms)
{
	struct arm64_timespec ts;
	struct arm64_timespec rem;
	long r;
	ts.sec = ms / 1000;
	ts.nsec = (ms % 1000) * 1000000L;
	for (;;) {
		r = sc3(SYS_nanosleep, (long)&ts, (long)&rem, 0);
		if (r == 0)
			return;
		if (r == -EINTR) {
			ts = rem;
			continue;
		}
		emit_event("NANOSLEEP", r, 0, (u64)ms, RECF_ERROR);
		return;
	}
}

static void report_time_error(long r)
{
	time_error_count++;
	if (time_error_count <= 3 || (time_error_count % 256) == 0)
		emit_event("CLOCK_GETTIME", r, 0, time_error_count, RECF_ERROR);
}

static long now_ms_checked(u64 *out)
{
	struct arm64_timespec ts;
	long r = sc3(SYS_clock_gettime, CLOCK_MONOTONIC, (long)&ts, 0);
	if (r < 0) {
		report_time_error(r);
		return r;
	}
	*out = (u64)ts.sec * 1000ULL + (u64)ts.nsec / 1000000ULL;
	return 0;
}

static u64 now_ms(void)
{
	u64 v = 0;
	(void)now_ms_checked(&v);
	return v;
}

static u64 now_ns(void)
{
	struct arm64_timespec ts;
	long r = sc3(SYS_clock_gettime, CLOCK_MONOTONIC, (long)&ts, 0);
	if (r < 0) {
		report_time_error(r);
		return 0;
	}
	return (u64)ts.sec * 1000000000ULL + (u64)ts.nsec;
}

static u64 encode_dev(unsigned int maj, unsigned int min)
{
	return ((u64)(maj & 0xfff) << 8) | (min & 0xff) |
	       ((u64)(min & ~0xff) << 12) | (((u64)maj & ~0xfff) << 32);
}

static unsigned int decode_dev_major(u64 dev)
{
	return (unsigned int)(((dev >> 8) & 0xfff) | ((dev >> 32) & ~0xfffULL));
}

static unsigned int decode_dev_minor(u64 dev)
{
	return (unsigned int)((dev & 0xff) | ((dev >> 12) & ~0xffULL));
}

static int seqstr(const char *a, const char *b)
{
	while (*a && *a == *b) {
		a++;
		b++;
	}
	return *a == *b;
}

static int disk_opened;
static u64 disk_next_seq = 1;
static struct memslot memring[MEM_SLOT_COUNT];
static u64 mem_next_seq = 1;
static u64 lost_count;
static u64 ram_evicted_unpersisted;
static u64 disk_ring_overrun_records;
static u64 boot_magic;
static u64 eintr_count;
static u64 eagain_count;
static u64 short_read_count;
static u64 kmsg_write_errors;
static u64 kmsg_epipe_count;
static u64 kmsg_seq_gap_events;
static u64 kmsg_seq_gap_records;
static u64 disk_ring_wrap_count;
static u64 proc_poll_error_count;
static long kmsg_write_fd = -1;

static void emit_checkpoint_record(const char *buf, u32 len);

static u64 append_mem_record(u32 flags, const void *data, u32 len)
{
	u64 seq = mem_next_seq++;
	u32 idx = (u32)((seq - 1) % MEM_SLOT_COUNT);
	struct memslot *s = &memring[idx];
	if (s->seq && (!disk_opened || s->seq >= disk_next_seq)) {
		lost_count++;
		ram_evicted_unpersisted++;
	}
	if (len > MEM_REC_CAP) {
		len = MEM_REC_CAP;
		flags |= RECF_TRUNCATED;
	}
	s->seq = seq;
	s->flags = flags;
	s->len = len;
	if (len)
		cmem(s->data, data, len);
	return seq;
}

static u64 oldest_valid_seq(void)
{
	if (mem_next_seq == 1)
		return 1;
	if (mem_next_seq <= MEM_SLOT_COUNT)
		return 1;
	return mem_next_seq - MEM_SLOT_COUNT;
}

static int get_mem_record(u64 seq, const u8 **data, u32 *len, u32 *flags)
{
	u32 idx = (u32)((seq - 1) % MEM_SLOT_COUNT);
	struct memslot *s = &memring[idx];
	if (s->seq != seq)
		return 0;
	*data = s->data;
	*len = s->len;
	*flags = s->flags;
	return 1;
}

static void write_kmsg_best_effort(long fd, const char *s, u32 len)
{
	long r;
	if (fd < 0)
		return;
	r = write_all(fd, s, len);
	if (r < 0 || (u32)r != len) {
		char b[128];
		u32 p = 0;
		kmsg_write_errors++;
		sappend(b, &p, sizeof(b), "FX3E4L EV=KMSG_WRITE ERR=");
		append_s64(b, &p, sizeof(b), r);
		sappend(b, &p, sizeof(b), " OFF=0x0 AUX=");
		append_u64(b, &p, sizeof(b), len);
		sappend(b, &p, sizeof(b), "\n");
		append_mem_record(RECF_CONTROL | RECF_ERROR, b, p);
	}
}

static void emit_event(const char *ev, s64 err, u64 off, u64 aux, u32 flags)
{
	char b[192];
	u32 p = 0;
	sappend(b, &p, sizeof(b), "FX3E4L EV=");
	sappend(b, &p, sizeof(b), ev);
	sappend(b, &p, sizeof(b), " ERR=");
	append_s64(b, &p, sizeof(b), err);
	sappend(b, &p, sizeof(b), " OFF=");
	append_hex64(b, &p, sizeof(b), off);
	sappend(b, &p, sizeof(b), " AUX=");
	append_u64(b, &p, sizeof(b), aux);
	sappend(b, &p, sizeof(b), "\n");
	append_mem_record(flags | RECF_CONTROL, b, p);
	write_kmsg_best_effort(kmsg_write_fd, b, p);
}

static void close_logger_fd(long fd, const char *ev, u64 off)
{
	long r = sys_close(fd);
	if (r < 0)
		emit_event(ev, r, off, (u64)fd, RECF_ERROR);
}

static int fsync_logger_fd(long fd, u64 off, const char *ev)
{
	int attempt;
	for (attempt = 0; attempt < 4; attempt++) {
		long r = sc1(SYS_fsync, fd);
		if (r == 0)
			return 1;
		emit_event(ev, r, off, (u64)attempt, RECF_ERROR);
		if (r != -EINTR)
			return 0;
	}
	emit_event(ev, -EINTR, off, 4, RECF_ERROR);
	return 0;
}

static void emit_proc_poll_error(s64 err)
{
	proc_poll_error_count++;
	if (proc_poll_error_count <= 3 || (proc_poll_error_count % 256) == 0)
		emit_event("PROC_PART_POLL", err, 0, proc_poll_error_count, RECF_ERROR);
}

static u64 parse_kmsg_seq(const u8 *b, u32 n, int *ok)
{
	u32 i = 0;
	u64 v = 0;
	*ok = 0;
	while (i < n && b[i] >= '0' && b[i] <= '9')
		i++;
	if (i == n || b[i] != ',')
		return 0;
	i++;
	if (i == n || b[i] < '0' || b[i] > '9')
		return 0;
	while (i < n && b[i] >= '0' && b[i] <= '9') {
		v = v * 10 + (u64)(b[i] - '0');
		i++;
	}
	if (i == n || b[i] != ',')
		return 0;
	*ok = 1;
	return v;
}

static int contains_tag(const u8 *buf, u32 len, const char *tag, u32 tlen)
{
	u32 i;

	if (len < tlen)
		return 0;
	for (i = 0; i + tlen <= len; i++) {
		u32 j;

		for (j = 0; j < tlen; j++)
			if (buf[i + j] != (u8)tag[j])
				break;
		if (j == tlen)
			return 1;
	}
	return 0;
}

static int contains_fx3sel(const u8 *buf, u32 len)
{
	return contains_tag(buf, len, "FX3SEL", 6);
}

static char last_audio_marker[384] = "none";

static void remember_audio_marker(const u8 *buf, u32 len)
{
	static const char *const tags[] = {
		"FX3V211 phase_", "FX3E5D9 populate_", "FX3E5D9 q6core_",
		"FX3E5BQ ", "FX3E5BV ", "FX3V220 ",
	};
	u32 i, start = 0, end, out = 0;

	for (i = 0; i < sizeof(tags) / sizeof(tags[0]); i++)
		if (contains_tag(buf, len, tags[i], slen(tags[i])))
			break;
	if (i == sizeof(tags) / sizeof(tags[0]))
		return;
	while (start < len && buf[start] != ';' && buf[start] != '\n')
		start++;
	if (start < len && buf[start] == ';')
		start++;
	while (start < len && (buf[start] == ' ' || buf[start] == '\t'))
		start++;
	end = start;
	while (end < len && buf[end] != '\n' && buf[end] != '\r' && out + 1 < sizeof(last_audio_marker))
		last_audio_marker[out++] = (char)buf[end++];
	last_audio_marker[out] = 0;
}

static int first_line_end(u8 c);

#define KMSG_CONTEXT_LINES 3U
#define KMSG_CONTEXT_CHARS 80U

struct kmsg_context_line {
	u64 timestamp_us;
	char message[KMSG_CONTEXT_CHARS + 1];
};

static struct kmsg_context_line kmsg_context[KMSG_CONTEXT_LINES];
static u32 kmsg_context_next, kmsg_context_count;

/* /dev/kmsg framing: priority,sequence,timestamp,flags[,caller];message. */
static void remember_kmsg_context(const u8 *buf, u32 len)
{
	u32 i = 0, commas = 0, n = 0;
	u64 timestamp_us = 0;
	struct kmsg_context_line *line;

	while (i < len && commas < 2)
		commas += buf[i++] == ',';
	if (i == len || buf[i] < '0' || buf[i] > '9')
		return;
	while (i < len && buf[i] >= '0' && buf[i] <= '9')
		timestamp_us = timestamp_us * 10 + buf[i++] - '0';
	if (i == len || buf[i] != ',')
		return;
	while (i < len && buf[i] != ';' && !first_line_end(buf[i]))
		i++;
	if (i == len || buf[i++] != ';')
		return;
	line = &kmsg_context[kmsg_context_next];
	line->timestamp_us = timestamp_us;
	while (i < len && n < KMSG_CONTEXT_CHARS && !first_line_end(buf[i]))
		line->message[n++] = (char)buf[i++];
	line->message[n] = 0;
	kmsg_context_next = (kmsg_context_next + 1) % KMSG_CONTEXT_LINES;
	if (kmsg_context_count < KMSG_CONTEXT_LINES)
		kmsg_context_count++;
}

static int is_apexd_loop_retry(const u8 *buf, u32 len)
{
	return contains_tag(buf, len, "Failed to create a new loop device", 34);
}

static void persist_marker(const u8 *line, u32 len);
static void persist_checkpoint(const u8 *line, u32 len);
static void persist_heartbeat(const u8 *line, u32 len);
static void record_durable_event(u32 slot, const u8 *line, u32 len);
static void flush_pending_durable_events(void);

static int capture_kmsg_head;
static long disk_fd = -1;

#include "phase-capture.inc"

static int is_populate_enter(const u8 *buf, u32 len)
{
	return contains_tag(buf, len, "FX3E5D9 populate_enter", 22);
}

/*
 * Bounded kmsg head copy after populate_enter. The common admission filter
 * runs upstream. Heartbeats use their own channel. The head file is volatile.
 */
#define KMSG_HEAD_CAP (512UL * 1024UL)
#define KMSG_HEAD_PATH "/fx3-kmsg-after-populate.log"
static long kmsg_head_fd = -1;
static int kmsg_head_opened;
static u64 kmsg_head_bytes;
static u64 kmsg_head_records;
static u64 kmsg_head_skip_full;
static u64 kmsg_head_skip_filtered;
static u64 kmsg_head_write_errors;

static void kmsg_head_retain(const u8 *buf, u32 len)
{
	char b[160];
	u32 p = 0;
	long r;

	if (contains_tag(buf, len, "FX3SEL hb ", 10)) {
		kmsg_head_skip_filtered++;
		return;
	}
	if (!kmsg_head_opened) {
		kmsg_head_opened = 1;
		kmsg_head_fd = sc4(SYS_openat, AT_FDCWD, (long)KMSG_HEAD_PATH,
				   O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0600);
		if (kmsg_head_fd < 0) {
			sappend(b, &p, sizeof(b), "FX3E5D10 kmsg_head_open_fail rc=");
			append_s64(b, &p, sizeof(b), kmsg_head_fd);
			sappend(b, &p, sizeof(b), "\n");
			write_kmsg_best_effort(kmsg_write_fd, b, p);
		}
	}
	if (kmsg_head_fd < 0)
		return;
	if (kmsg_head_bytes + len > KMSG_HEAD_CAP) {
		if (kmsg_head_skip_full == 0) {
			sappend(b, &p, sizeof(b), "FX3E5D10 kmsg_head_full bytes=");
			append_u64(b, &p, sizeof(b), kmsg_head_bytes);
			sappend(b, &p, sizeof(b), " records=");
			append_u64(b, &p, sizeof(b), kmsg_head_records);
			sappend(b, &p, sizeof(b), "\n");
			write_kmsg_best_effort(kmsg_write_fd, b, p);
		}
		kmsg_head_skip_full++;
		return;
	}
	r = write_all(kmsg_head_fd, buf, len);
	if (r != (long)len) {
		kmsg_head_write_errors++;
		return;
	}
	kmsg_head_bytes += len;
	kmsg_head_records++;
}

static int drain_kmsg(int kfd, int max_records)
{
	static u8 rbuf[8192];
	static int have_kernel_seq;
	static u64 last_kernel_seq;
	static u64 apexd_loop_spam_count;
	int got = 0;
	for (int reads = 0; reads < max_records; reads++) {
		long n = sc3(SYS_read, kfd, (long)rbuf, sizeof(rbuf));
		if (n > 0) {
			int ok = 0;
			u64 ks = parse_kmsg_seq(rbuf, (u32)n, &ok);
			u32 fl = RECF_KMSG_RAW;
			int admission;
			if (ok && have_kernel_seq && ks > last_kernel_seq + 1) {
				u64 gap = ks - last_kernel_seq - 1;
				lost_count += gap;
				kmsg_seq_gap_events++;
				kmsg_seq_gap_records += gap;
				if (kmsg_seq_gap_events == 1)
					emit_event("KMSG_SEQ_GAP_FIRST", 0, 0, gap,
						   RECF_SEQGAP | RECF_ERROR);
			}
			if (ok) {
				have_kernel_seq = 1;
				last_kernel_seq = ks;
			}
			if ((u32)n > MEM_REC_CAP)
				fl |= RECF_TRUNCATED;
			if ((u32)n < sizeof(rbuf))
				short_read_count++;
			admission = retry_admission(rbuf, (u32)n);
			if (!admission) {
				got++;
				continue;
			}
			if (admission != 2 && is_apexd_loop_retry(rbuf, (u32)n)) {
				apexd_loop_spam_count++;
				if (apexd_loop_spam_count > 3 &&
				    (apexd_loop_spam_count % 500) != 0) {
					got++;
					continue;
				}
			}
			remember_audio_marker(rbuf, (u32)n);
			remember_kmsg_context(rbuf, (u32)n);
			append_mem_record(fl, rbuf, (u32)n);
			phase_observe(rbuf, (u32)n);
			durable_event_observe(rbuf, (u32)n);
			if (contains_fx3sel(rbuf, (u32)n))
				persist_marker(rbuf, (u32)n);
			if (is_populate_enter(rbuf, (u32)n))
				capture_kmsg_head = 1;
			if (capture_kmsg_head)
				kmsg_head_retain(rbuf, (u32)n);
			if (contains_tag(rbuf, (u32)n, "FX3SEL hb ", 10))
				persist_heartbeat(rbuf, (u32)n);
			else if (admission == 2 ||
				 contains_tag(rbuf, (u32)n, "FX3", 3))
				persist_checkpoint(rbuf, (u32)n);
			got++;
			continue;
		}
		if (n == -EAGAIN) {
			eagain_count++;
			break;
		}
		if (n == -EINTR) {
			eintr_count++;
			if (eintr_count < 4 || (eintr_count % 256) == 0)
				emit_event("KMSG_READ_EINTR", n, 0, eintr_count, RECF_ERROR);
			continue;
		}
		if (n == -EPIPE) {
			lost_count++;
			kmsg_epipe_count++;
			have_kernel_seq = 0;
			if (kmsg_epipe_count == 1)
				emit_event("KMSG_EPIPE_FIRST", n, 0, 1,
					   RECF_SEQGAP | RECF_ERROR);
			continue;
		}
		if (n == -EACCES) {
			static u64 eacces_count;
			eacces_count++;
			if (eacces_count <= 3 || (eacces_count % 256) == 0)
				emit_event("KMSG_READ_EACCES", n, 0, eacces_count, RECF_ERROR);
			break;
		}
		if (n == 0) {
			emit_event("KMSG_EOF", 0, 0, 0, RECF_ERROR);
			return -1;
		}
		emit_event("KMSG_READ", n, 0, 0, RECF_ERROR);
		return -1;
	}
	return got;
}

static int parse_partitions_for_sdf17(char *txt, unsigned int *maj, unsigned int *min, u64 *blocks)
{
	char *s = txt;
	while (*s) {
		unsigned int a = 0, b = 0;
		u64 z = 0;
		char name[64];
		int n = 0;
		while (*s == ' ' || *s == '\n')
			s++;
		if (!*s)
			break;
		while (*s >= '0' && *s <= '9')
			a = a * 10 + (unsigned int)(*s++ - '0');
		while (*s == ' ')
			s++;
		while (*s >= '0' && *s <= '9')
			b = b * 10 + (unsigned int)(*s++ - '0');
		while (*s == ' ')
			s++;
		while (*s >= '0' && *s <= '9')
			z = z * 10 + (u64)(*s++ - '0');
		while (*s == ' ')
			s++;
		while (*s && *s != '\n' && n < 63)
			name[n++] = *s++;
		name[n] = 0;
		while (*s && *s != '\n')
			s++;
		if (seqstr(name, "sdf17")) {
			*maj = a;
			*min = b;
			*blocks = z;
			return 1;
		}
	}
	return 0;
}

static int scan_sdf17(unsigned int *maj, unsigned int *min, u64 *blocks)
{
	static char buf[16384];
	long fd = sc4(SYS_openat, AT_FDCWD, (long)"/proc/partitions", O_RDONLY | O_NONBLOCK, 0);
	u32 used = 0;
	if (fd < 0) {
		emit_proc_poll_error(fd);
		return -1;
	}
	for (;;) {
		long n;
		if (used >= sizeof(buf) - 1) {
			emit_event("PROC_PART_TOO_LARGE", -EOVERFLOW, used, sizeof(buf),
				   RECF_ERROR);
			close_logger_fd(fd, "PROC_PART_CLOSE_TOO_LARGE", used);
			return -1;
		}
		n = sc3(SYS_read, fd, (long)(buf + used), sizeof(buf) - 1 - used);
		if (n > 0) {
			used += (u32)n;
			continue;
		}
		if (n == 0)
			break;
		if (n == -EINTR)
			continue;
		emit_event("PROC_PART_READ", n, used, 0, RECF_ERROR);
		close_logger_fd(fd, "PROC_PART_CLOSE_READ_FAIL", used);
		return -1;
	}
	close_logger_fd(fd, "PROC_PART_CLOSE", 0);
	buf[used] = 0;
	return parse_partitions_for_sdf17(buf, maj, min, blocks);
}

static u32 disk_write_index;
static u64 disk_blocks_written;
static u32 disk_slot_records[DISK_BLOCK_COUNT];
static int overwrite_pending;
static int overwrite_counted;
static u32 overwrite_records;
static u64 disk_retry_after_ms;
static int disk_frozen;
static int disk_io_fail_count;
static int sdf17_geometry_bad;
static int sdf17_timeout_reported;
static int sdf17_seen_reported;

static u8 blockbuf[DISK_BLOCK_SIZE] __attribute__((aligned(4096)));
static u8 headerbuf[DISK_BLOCK_SIZE] __attribute__((aligned(4096)));
static u32 block_payload_len;
static u32 block_record_count;
static u64 block_first_seq;
static u64 block_last_seq;
static int block_dirty;
static u64 block_last_append_ms;

static void make_header(u8 *h, u32 next_head, u64 next_blocks_written)
{
	zmem(h, DISK_BLOCK_SIZE);
	cmem(h, "FX3E4LG1", 8);
	put32le(h + 8, 1);
	put32le(h + 12, DISK_BLOCK_SIZE);
	put32le(h + 16, DISK_BLOCK_COUNT);
	put32le(h + 20, next_head);
	put64le(h + 24, mem_next_seq - 1);
	put64le(h + 32, lost_count);
	put64le(h + 40, boot_magic);
	put64le(h + 48, next_blocks_written);
	put32le(h + 56, crc32_ieee(h, 56));
}

static int write_exact_block(long fd, const u8 *buf, u64 off, const char *ev, int *partial_write)
{
	int attempt;
	for (attempt = 0; attempt < 4; attempt++) {
		long r = sc4(SYS_pwrite64, fd, (long)buf, DISK_BLOCK_SIZE, (long)off);
		if (r == DISK_BLOCK_SIZE)
			return 1;
		if (r == -EINTR) {
			emit_event(ev, r, off, (u64)attempt, RECF_ERROR);
			continue;
		}
		if (r >= 0 && r < DISK_BLOCK_SIZE) {
			/* Retry the complete aligned block at the same offset. */
			if (r > 0 && partial_write)
				*partial_write = 1;
			emit_event("RESV5_PWRITE_SHORT", r, off, (u64)attempt, RECF_ERROR);
			continue;
		}
		emit_event(ev, r, off, (u64)attempt, RECF_ERROR);
		return 0;
	}
	emit_event(ev, -EIO, off, 4, RECF_ERROR);
	return 0;
}

static void prepare_block(void)
{
	u64 write_no = disk_blocks_written + 1;
	zmem(blockbuf, DISK_PAYLOAD_OFF);
	if (block_payload_len < DISK_PAYLOAD_CAP)
		zmem(blockbuf + DISK_PAYLOAD_OFF + block_payload_len,
		     DISK_PAYLOAD_CAP - block_payload_len);
	cmem(blockbuf, "FX3BLK01", 8);
	put64le(blockbuf + 8, block_first_seq);
	put32le(blockbuf + 16, block_record_count);
	put32le(blockbuf + 20, block_payload_len);
	put32le(blockbuf + 24, crc32_ieee(blockbuf + DISK_PAYLOAD_OFF, block_payload_len));
	put32le(blockbuf + 28, BLOCK_COMMIT);
	put32le(blockbuf + 32, disk_write_index);
	put32le(blockbuf + 36, 0);
	put64le(blockbuf + 40, boot_magic);
	put64le(blockbuf + 48, write_no);
	put32le(blockbuf + 56, crc32_ieee(blockbuf, 56));
}

static void account_overwrite_begin(u32 target)
{
	if (!overwrite_pending && disk_slot_records[target]) {
		overwrite_pending = 1;
		overwrite_counted = 0;
		overwrite_records = disk_slot_records[target];
	}
}

static void account_overwrite_touched(u32 target, u64 block_off)
{
	if (overwrite_pending && !overwrite_counted) {
		lost_count += overwrite_records;
		disk_ring_overrun_records += overwrite_records;
		disk_ring_wrap_count++;
		overwrite_counted = 1;
		if (disk_ring_wrap_count == 1)
			emit_event("DISK_RING_WRAP_FIRST", 0, block_off,
				   overwrite_records, RECF_CONTROL);
	}
	(void)target;
}

static int disk_note_io_failure(void)
{
	if (disk_frozen)
		return 0;
	if (++disk_io_fail_count >= 4) {
		disk_frozen = 1;
		emit_event("DISK_FROZEN_EIO", -EIO, 0, (u64)disk_io_fail_count,
			   RECF_ERROR);
	}
	return 0;
}

static int flush_disk_block(void)
{
	u32 target;
	u32 next_head;
	u64 next_blocks;
	u64 boff;
	int partial_write = 0;
	if (!block_dirty)
		return 1;
	if (disk_frozen)
		return 0;
	if (disk_write_index >= DISK_BLOCK_COUNT) {
		emit_event("DISK_INDEX", -EINVAL, 0, disk_write_index, RECF_ERROR);
		return 0;
	}
	target = disk_write_index;
	next_head = (target + 1) % DISK_BLOCK_COUNT;
	next_blocks = disk_blocks_written + 1;
	boff = DISK_BASE_OFF + DISK_BLOCK_SIZE + (u64)target * DISK_BLOCK_SIZE;
	account_overwrite_begin(target);
	prepare_block();
	if (!write_exact_block(disk_fd, blockbuf, boff, "RESV5_PWRITE_BLOCK", &partial_write)) {
		if (partial_write)
			account_overwrite_touched(target, boff);
		return disk_note_io_failure();
	}
	account_overwrite_touched(target, boff);
	/* r35: single fsync after header commit cuts SYNCHRONIZE_CACHE flushes in half;
	 * block CRC32 + BLOCK_COMMIT + header CRC32 preserve crash consistency. */
	make_header(headerbuf, next_head, next_blocks);
	if (!write_exact_block(disk_fd, headerbuf, DISK_BASE_OFF, "RESV5_PWRITE_HEADER", 0))
		return disk_note_io_failure();
	if (!fsync_logger_fd(disk_fd, DISK_BASE_OFF, "RESV5_FSYNC_HEADER"))
		return disk_note_io_failure();
	disk_slot_records[target] = block_record_count;
	disk_write_index = next_head;
	disk_blocks_written = next_blocks;
	disk_next_seq = block_last_seq + 1;
	block_payload_len = 0;
	block_record_count = 0;
	block_first_seq = 0;
	block_last_seq = 0;
	block_dirty = 0;
	overwrite_pending = 0;
	overwrite_counted = 0;
	overwrite_records = 0;
	disk_io_fail_count = 0;
	return 1;
}

static u8 marker_page[DISK_BLOCK_SIZE] __attribute__((aligned(4096)));
static u32 marker_seq;

static void persist_marker(const u8 *line, u32 len)
{
	long r;

	if (disk_fd < 0)
		return;
	if (len > DISK_BLOCK_SIZE - 16)
		len = DISK_BLOCK_SIZE - 16;
	zmem(marker_page, sizeof(marker_page));
	cmem(marker_page, "FX3MKR01", 8);
	put32le(marker_page + 8, ++marker_seq);
	put32le(marker_page + 12, len);
	cmem(marker_page + 16, line, len);
	r = sc4(SYS_pwrite64, disk_fd, (long)marker_page, DISK_BLOCK_SIZE,
		(long)(RESERVE_SIZE - DISK_BLOCK_SIZE));
	if (r == DISK_BLOCK_SIZE)
		(void)sc3(SYS_fsync, disk_fd, 0, 0);
}

/*
 * v2.6+ evidence retention. The circular main ring retains its newest pages;
 * it freezes only after repeated disk I/O failures. The marker page holds only
 * the newest FX3SEL line and is overwritten by the kernel heartbeat every
 * ~0.5 s. These two bounded channels are written directly to fixed pages in
 * the tail, are CRC-checked and carry the logger boot_magic, and do not pass
 * through the main ring:
 *   - FX3CKP01 ring: last CKP_SLOT_COUNT non-heartbeat lines selected by
 *     drain_kmsg(): 48 progress samples and 16 phase/critical edges.
 *   - FX3HBT01 page: independent logger liveness record (counters + newest
 *     heartbeat line), refreshed at most every CKP_HB_MIN_INTERVAL_MS.
 * Heartbeat lines never consume checkpoint slots.
 */
static u8 evn_page[DISK_BLOCK_SIZE] __attribute__((aligned(4096)));
struct durable_evn_slot {
	int recorded;
	int written;
	u32 seq;
	u32 len;
	u32 flags;
	u64 t_ms;
	u8 data[EVN_CACHE_CAP];
};
static struct durable_evn_slot evn_slots[EVN_SLOT_COUNT];
static u32 evn_seq;
static u32 evn_written;
static u32 evn_write_errors;

static u64 evn_page_off(u32 slot)
{
	return DISK_BASE_OFF + (u64)(EVN_FIRST_BLOCK + slot) * DISK_BLOCK_SIZE;
}

static void write_durable_event_slot(u32 slot)
{
	struct durable_evn_slot *s;
	long r;

	if (disk_fd < 0 || slot >= EVN_SLOT_COUNT)
		return;
	s = &evn_slots[slot];
	if (!s->recorded || s->written)
		return;
	zmem(evn_page, sizeof(evn_page));
	cmem(evn_page, EVN_MAGIC, 8);
	put32le(evn_page + 8, EVN_VERSION);
	put32le(evn_page + 12, s->seq);
	put64le(evn_page + 16, boot_magic);
	put64le(evn_page + 24, s->t_ms);
	put32le(evn_page + 32, slot);
	put32le(evn_page + 36, s->len);
	put32le(evn_page + 40, s->flags);
	put32le(evn_page + 44, crc32_ieee(s->data, s->len));
	put32le(evn_page + 48, crc32_ieee(evn_page, EVN_HDR_CRC_LEN));
	put32le(evn_page + 52, 0);
	if (s->len)
		cmem(evn_page + EVN_DATA_OFF, s->data, s->len);
	r = sc4(SYS_pwrite64, disk_fd, (long)evn_page, DISK_BLOCK_SIZE,
		(long)evn_page_off(slot));
	if (r != DISK_BLOCK_SIZE) {
		evn_write_errors++;
		return;
	}
	if (sc1(SYS_fsync, disk_fd) < 0) {
		evn_write_errors++;
		return;
	}
	s->written = 1;
	evn_written++;
}

static void record_durable_event(u32 slot, const u8 *line, u32 len)
{
	struct durable_evn_slot *s;
	u32 flags = 0;

	if (slot >= EVN_SLOT_COUNT)
		return;
	s = &evn_slots[slot];
	if (s->recorded)
		return;
	if (len > EVN_CACHE_CAP) {
		len = EVN_CACHE_CAP;
		flags |= RECF_TRUNCATED;
	}
	s->recorded = 1;
	s->written = 0;
	s->seq = ++evn_seq;
	s->t_ms = now_ms();
	s->len = len;
	s->flags = flags;
	if (len)
		cmem(s->data, line, len);
	write_durable_event_slot(slot);
}

/* Reuse the failed destination until it is synced. The other page is left
 * untouched, even on a long sequence of partial writes or sync errors. */
static void persist_last_known(const u8 *line, u32 len)
{
	static int alternate;
	u32 slot = LAST_KNOWN_FIRST + !!alternate;

	evn_slots[slot].recorded = 0;
	evn_slots[slot].written = 0;
	record_durable_event(slot, line, len);
	if (evn_slots[slot].written)
		alternate = !alternate;
}

static void flush_pending_durable_events(void)
{
	static u64 retry_after;
	u64 now = now_ms();
	u32 i;

	if (disk_fd < 0 || now < retry_after)
		return;
	retry_after = now + 1000;
	for (i = 0; i < EVN_SLOT_COUNT; i++) {
		if (i >= LAST_KNOWN_FIRST && i < LAST_KNOWN_FIRST + LAST_KNOWN_COUNT)
			continue;
		if (evn_slots[i].recorded && !evn_slots[i].written)
			write_durable_event_slot(i);
	}
}

static u8 ckp_page[DISK_BLOCK_SIZE] __attribute__((aligned(4096)));
static u8 hb_page[DISK_BLOCK_SIZE] __attribute__((aligned(4096)));
static u32 ckp_seq;
static u32 ckp_progress_head;
static u32 ckp_event_head;
static u32 ckp_written;
static u32 ckp_write_errors;
static u32 hb_seq;
static u32 hb_write_errors;
static u64 hb_last_write_ms;
static u8 hb_last_line[CKP_HB_DATA_CAP];
static u32 hb_last_len;

static u64 ckp_page_off(u32 slot)
{
	return DISK_BASE_OFF +
	       (u64)(CKP_FIRST_BLOCK + (slot % CKP_SLOT_COUNT)) * DISK_BLOCK_SIZE;
}

static void write_checkpoint(const u8 *line, u32 len, int progress)
{
	u32 flags = 0;
	long r;

	u32 slot;

	if (disk_fd < 0)
		return;
	slot = progress ? ckp_progress_head : CKP_PROGRESS_SLOTS + ckp_event_head;
	if (len > CKP_DATA_CAP) {
		len = CKP_DATA_CAP;
		flags |= RECF_TRUNCATED;
	}
	zmem(ckp_page, sizeof(ckp_page));
	cmem(ckp_page, CKP_MAGIC, 8);
	put32le(ckp_page + 8, CKP_VERSION);
	put32le(ckp_page + 12, ++ckp_seq);
	put64le(ckp_page + 16, boot_magic);
	put64le(ckp_page + 24, now_ms());
	put32le(ckp_page + 32, len);
	put32le(ckp_page + 36, flags);
	put32le(ckp_page + 40, crc32_ieee(line, len));
	put32le(ckp_page + 44, crc32_ieee(ckp_page, CKP_HDR_CRC_LEN));
	if (len)
		cmem(ckp_page + CKP_DATA_OFF, line, len);
	r = sc4(SYS_pwrite64, disk_fd, (long)ckp_page, DISK_BLOCK_SIZE,
		(long)ckp_page_off(slot));
	if (r != DISK_BLOCK_SIZE) {
		ckp_write_errors++;
		return;
	}
	if (sc1(SYS_fsync, disk_fd) < 0) {
		ckp_write_errors++;
		return;
	}
	if (progress)
		ckp_progress_head = (ckp_progress_head + 1) % CKP_PROGRESS_SLOTS;
	else
		ckp_event_head = (ckp_event_head + 1) % (CKP_SLOT_COUNT - CKP_PROGRESS_SLOTS);
	ckp_written++;
}

static void persist_checkpoint(const u8 *line, u32 len)
{
	write_checkpoint(line, len, 0);
}

static void persist_heartbeat(const u8 *line, u32 len)
{
	u64 now;
	long r;

	if (line && len > CKP_HB_DATA_CAP)
		len = CKP_HB_DATA_CAP;
	if (line) {
		cmem(hb_last_line, line, len);
		hb_last_len = len;
	} else if (hb_last_len) {
		line = hb_last_line;
		len = hb_last_len;
	} else {
		len = 0;
	}
	if (disk_fd < 0)
		return;
	now = now_ms();
	if (hb_last_write_ms && now - hb_last_write_ms < CKP_HB_MIN_INTERVAL_MS)
		return;
	hb_last_write_ms = now;
	zmem(hb_page, sizeof(hb_page));
	cmem(hb_page, CKP_HB_MAGIC, 8);
	put32le(hb_page + 8, CKP_VERSION);
	put32le(hb_page + 12, ++hb_seq);
	put64le(hb_page + 16, boot_magic);
	put64le(hb_page + 24, now);
	put64le(hb_page + 32, mem_next_seq);
	put64le(hb_page + 40, disk_next_seq);
	put64le(hb_page + 48, disk_blocks_written);
	put64le(hb_page + 56, lost_count);
	put64le(hb_page + 64, ram_evicted_unpersisted);
	put32le(hb_page + 72, ckp_seq);
	put32le(hb_page + 76, ckp_write_errors);
	put64le(hb_page + 80, kmsg_write_errors);
	put32le(hb_page + 88, len);
	put32le(hb_page + 92, disk_frozen ? 1U : 0U);
	put32le(hb_page + 96, crc32_ieee(hb_page, CKP_HB_HDR_LEN));
	put32le(hb_page + 100, crc32_ieee(line ? line : (const u8 *)"", len));
	if (len)
		cmem(hb_page + CKP_HB_DATA_OFF, line, len);
	r = sc4(SYS_pwrite64, disk_fd, (long)hb_page, DISK_BLOCK_SIZE,
		(long)(DISK_BASE_OFF + (u64)CKP_HB_BLOCK * DISK_BLOCK_SIZE));
	if (r != DISK_BLOCK_SIZE) {
		hb_write_errors++;
		return;
	}
	if (sc1(SYS_fsync, disk_fd) < 0)
		hb_write_errors++;
}

static int append_record_to_disk_block(u64 seq)
{
	const u8 *data;
	u32 len;
	u32 flags;
	u32 need;
	u32 pos;
	if (!get_mem_record(seq, &data, &len, &flags)) {
		disk_next_seq = oldest_valid_seq();
		return 2;
	}
	need = 16 + len;
	if (need > DISK_PAYLOAD_CAP) {
		emit_event("RECORD_TOO_LARGE", 0, 0, len, RECF_ERROR);
		disk_next_seq = seq + 1;
		return 2;
	}
	if (block_payload_len + need > DISK_PAYLOAD_CAP) {
		if (!flush_disk_block())
			return 0;
	}
	if (!block_dirty) {
		zmem(blockbuf, DISK_BLOCK_SIZE);
		block_first_seq = seq;
		block_payload_len = 0;
		block_record_count = 0;
	}
	pos = DISK_PAYLOAD_OFF + block_payload_len;
	put64le(blockbuf + pos, seq);
	put32le(blockbuf + pos + 8, flags);
	put32le(blockbuf + pos + 12, len);
	cmem(blockbuf + pos + 16, data, len);
	block_payload_len += need;
	block_record_count++;
	block_last_seq = seq;
	block_dirty = 1;
	block_last_append_ms = now_ms();
	disk_next_seq = seq + 1;
	return 1;
}

static int process_disk(int max_records)
{
	int done = 0;
	u64 now = now_ms();
	u64 oldest;
	if (!disk_opened || disk_frozen || now < disk_retry_after_ms)
		return 0;
	oldest = oldest_valid_seq();
	if (disk_next_seq < oldest)
		disk_next_seq = oldest;
	while (done < max_records && disk_next_seq < mem_next_seq) {
		int r = append_record_to_disk_block(disk_next_seq);
		if (!r) {
			disk_retry_after_ms = now_ms() + 250;
			break;
		}
		done++;
		if (block_payload_len + 256 > DISK_PAYLOAD_CAP) {
			if (!flush_disk_block()) {
				disk_retry_after_ms = now_ms() + 250;
				break;
			}
		}
	}
	if (block_dirty) {
		u64 age = now_ms() - block_last_append_ms;
		if (block_payload_len + 256 > DISK_PAYLOAD_CAP || age >= 250 ||
		    (disk_next_seq >= mem_next_seq && age >= 50)) {
			if (!flush_disk_block())
				disk_retry_after_ms = now_ms() + 250;
		}
	}
	return done;
}

static int check_sdf17_stat(const struct arm64_stat *st, unsigned int maj,
			    unsigned int min, const char *type_ev, const char *dev_ev)
{
	u64 expected = encode_dev(maj, min);
	if ((st->st_mode & S_IFMT) != S_IFBLK) {
		emit_event(type_ev, -ENODEV, expected, st->st_mode, RECF_ERROR);
		return 0;
	}
	if (decode_dev_major(st->st_rdev) != maj || decode_dev_minor(st->st_rdev) != min) {
		emit_event(dev_ev, -ENODEV, expected, st->st_rdev, RECF_ERROR);
		return 0;
	}
	return 1;
}

/* 1 = verified, 0 = absent, -1 = syscall error, -2 = wrong node. */
static int stat_sdf17_path(struct arm64_stat *st, unsigned int maj, unsigned int min)
{
	long r = sc4(SYS_newfstatat, AT_FDCWD, (long)"/dev/sdf17", (long)st,
		     AT_SYMLINK_NOFOLLOW);
	if (r == -ENOENT)
		return 0;
	if (r < 0) {
		emit_event("SDF17_FSTATAT", r, encode_dev(maj, min), 0, RECF_ERROR);
		return -1;
	}
	return check_sdf17_stat(st, maj, min, "SDF17_NODE_TYPE_MISMATCH",
				"SDF17_NODE_RDEV_MISMATCH") ? 1 : -2;
}

static int ensure_sdf17_node(unsigned int maj, unsigned int min)
{
	struct arm64_stat st;
	int state = stat_sdf17_path(&st, maj, min);
	long r;
	if (state == 1)
		return 1;
	if (state == -1)
		return 0;
	if (state == -2) {
		r = sc3(SYS_unlinkat, AT_FDCWD, (long)"/dev/sdf17", 0);
		if (r < 0 && r != -ENOENT) {
			emit_event("SDF17_UNLINK_INVALID", r, encode_dev(maj, min), 0, RECF_ERROR);
			return 0;
		}
	}
	r = sc4(SYS_mknodat, AT_FDCWD, (long)"/dev/sdf17", S_IFBLK | 0600,
		(long)encode_dev(maj, min));
	if (r < 0 && r != -EEXIST) {
		emit_event("SDF17_MKNOD", r, encode_dev(maj, min), 0, RECF_ERROR);
		return 0;
	}
	state = stat_sdf17_path(&st, maj, min);
	if (state != 1 && state != -1)
		emit_event("SDF17_NODE_RECREATE_FAILED", -ENODEV, encode_dev(maj, min),
			   state == -2 ? st.st_rdev : 0, RECF_ERROR);
	return state == 1;
}

static int verify_sdf17_fd(long fd, unsigned int maj, unsigned int min)
{
	struct arm64_stat st;
	long r = sc3(SYS_fstat, fd, (long)&st, 0);
	if (r < 0) {
		emit_event("SDF17_FSTAT_FD", r, encode_dev(maj, min), (u64)fd, RECF_ERROR);
		return -1;
	}
	return check_sdf17_stat(&st, maj, min, "SDF17_FD_TYPE_MISMATCH",
				"SDF17_FD_RDEV_MISMATCH") ? 1 : 0;
}

static void unlink_invalid_sdf17(unsigned int maj, unsigned int min)
{
	long r = sc3(SYS_unlinkat, AT_FDCWD, (long)"/dev/sdf17", 0);
	if (r < 0 && r != -ENOENT)
		emit_event("SDF17_UNLINK_FD_MISMATCH", r, encode_dev(maj, min), 0,
			   RECF_ERROR);
}

static void try_open_sdf17(void)
{
	unsigned int maj = 0, min = 0;
	u64 proc_blocks = 0;
	int sr = scan_sdf17(&maj, &min, &proc_blocks);
	u64 dev;
	long fd;
	long r;
	u64 bytes = 0;
	if (sr <= 0)
		return;
	if (proc_blocks != RESERVE_BLOCKS_1K) {
		emit_event("RESV5_PROC_GEOMETRY", 0, proc_blocks, ((u64)maj << 32) | min,
			   RECF_ERROR);
		sdf17_geometry_bad = 1;
		return;
	}
	if (!sdf17_seen_reported) {
		sdf17_seen_reported = 1;
		emit_event("SDF17_SEEN", 0, 0, ((u64)maj << 32) | min, RECF_CONTROL);
	}
	dev = encode_dev(maj, min);
	if (!ensure_sdf17_node(maj, min))
		return;
	fd = sc4(SYS_openat, AT_FDCWD, (long)"/dev/sdf17",
		 O_RDWR | O_NONBLOCK | O_NOFOLLOW | O_CLOEXEC, 0);
	if (fd < 0) {
		emit_event("RESV5_OPEN", fd, 0, dev, RECF_ERROR);
		return;
	}
	sr = verify_sdf17_fd(fd, maj, min);
	if (sr != 1) {
		close_logger_fd(fd, "SDF17_CLOSE_UNVERIFIED_FD", 0);
		if (sr == 0)
			unlink_invalid_sdf17(maj, min);
		return;
	}
	r = sc3(SYS_ioctl, fd, BLKGETSIZE64, (long)&bytes);
	if (r < 0) {
		emit_event("RESV5_BLKGETSIZE64", r, 0, dev, RECF_ERROR);
		close_logger_fd(fd, "RESV5_CLOSE_IOCTL_FAIL", 0);
		return;
	}
	if (bytes != RESERVE_SIZE) {
		emit_event("RESV5_GEOMETRY", 0, bytes, dev, RECF_ERROR);
		close_logger_fd(fd, "RESV5_CLOSE_BAD_GEOMETRY", 0);
		sdf17_geometry_bad = 1;
		return;
	}
	disk_fd = fd;
	disk_opened = 1;
	disk_next_seq = oldest_valid_seq();
	flush_pending_durable_events();
	emit_event("RESV5_OPEN_OK", 0, DISK_BASE_OFF, bytes, RECF_CONTROL);
}

#include "stage4-progress.inc"
#include "lockup-config.inc"

/*
 * Battery capacity guard.
 *
 * smb5's "battery" power_supply has no fuel gauge behind it on this board
 * (the real gauge, BQ27541, is not built), so POWER_SUPPLY_PROP_CAPACITY
 * reads back as unavailable and Android's BatteryService treats the pack
 * as empty and powers the device off. smb5 accepts a write to that same
 * capacity attribute and stores it in chg->fake_capacity, which
 * smblib_get_prop_batt_capacity() returns *before* consulting the bms
 * channel. Writing a plausible value therefore stops the shutdown without
 * touching the driver, the DTB, smb5 probe order or the USB path.
 *
 * The battery supply only appears after smb5 probes, so this retries
 * quietly until the attribute exists, then refreshes periodically in case
 * the value is reset. Failure never blocks boot; it is recorded once.
 */
#define FX3_CAPACITY_TARGET 80
static u64 cap_next_ms;
static int cap_written;
static int cap_attempts;
static int cap_reported;

static void capacity_guard(u64 now)
{
	static const char path[] = "/sys/class/power_supply/battery/capacity";
	char val[4] = { '8', '0', '\n', 0 };
	long fd, r;

	if (now < cap_next_ms)
		return;
	cap_next_ms = now + (cap_written ? 30000ULL : 2000ULL);
	cap_attempts++;
	fd = sc4(SYS_openat, AT_FDCWD, (long)path, O_WRONLY | O_CLOEXEC, 0);
	if (fd < 0) {
		if (!cap_reported && cap_attempts >= 30) {
			cap_reported = 1;
			emit_event("CAP_OPEN", fd, 0, (u64)cap_attempts, RECF_ERROR);
		}
		return;
	}
	r = write_all(fd, val, 3);
	sys_close(fd);
	if (r != 3) {
		if (!cap_reported) {
			cap_reported = 1;
			emit_event("CAP_WRITE", r, 0, (u64)cap_attempts, RECF_ERROR);
		}
		return;
	}
	if (!cap_written) {
		cap_written = 1;
		emit_event("CAP_WRITE_OK", 0, 0, FX3_CAPACITY_TARGET, RECF_CONTROL);
	}
}

static void logger_main(int kfd, int wfd, const char *lockup, u32 lockup_len)
{
	u64 start_ms = now_ms();
	u64 last_scan_ms = 0;
	kmsg_write_fd = wfd;
	boot_magic = 0x4658334534460000ULL ^ now_ns() ^ ((u64)sc1(SYS_getpid, 0) << 16);
	emit_event("LOGGER_READY", kfd < 0 ? kfd : 0, 0, MEM_RING_BYTES, RECF_CONTROL);
	append_mem_record(RECF_CONTROL, lockup, lockup_len);
	record_durable_event(LOCKUP_EVENT_SLOT, (const u8 *)lockup, lockup_len);
	for (;;) {
		int got = 0;
		int progressed = 0;
		if (kfd >= 0) {
			got = drain_kmsg(kfd, 24);
			if (got < 0) {
				close_logger_fd(kfd, "KMSG_CLOSE_AFTER_READ_FAIL", 0);
				kfd = -1;
				got = 0;
			}
		}
		{
			u64 now = now_ms();

			phase_poll(now);
			logger_tick(now);
			progress_poll(now);
			last_known_poll(now);
			capacity_guard(now);
		}
		if (!disk_opened && !sdf17_geometry_bad) {
			u64 t = now_ms();
			if (t - last_scan_ms >= 500) {
				last_scan_ms = t;
				try_open_sdf17();
			}
			if (!sdf17_timeout_reported && start_ms && t - start_ms > 120000) {
				sdf17_timeout_reported = 1;
				emit_event("SDF17_TIMEOUT", 0, 0, t - start_ms, RECF_ERROR);
			}
		} else if (disk_opened) {
			int d = process_disk(6);
			if (d > 0)
				progressed = 1;
			flush_pending_durable_events();
			/* Independent liveness channel: kept current even when
			 * the main ring is frozen and no kernel hb is readable. */
			persist_heartbeat((const u8 *)0, 0);
		}
		if (got)
			progressed = 1;
		if (!progressed)
			nsleep_ms(15);
	}
}

static void child_entry(int syncfd, long nsfd, const char *lockup, u32 lockup_len)
{
	long kfd = sc4(SYS_openat, AT_FDCWD, (long)"/dev/kmsg", O_RDONLY | O_NONBLOCK | O_CLOEXEC, 0);
	char c = (kfd >= 0) ? 'R' : 'r';

	/* Start while the ramdisk path is still available, before stock init. */
	start_progress_worker(nsfd);
	if (nsfd >= 0)
		sys_close(nsfd);
	if (syncfd >= 0) {
		long wr = write_all(syncfd, &c, 1);
		long cr = sys_close(syncfd);
		if (wr < 0 || wr != 1)
			emit_event("LOGGER_SYNC_WRITE", wr, 0, (u64)syncfd, RECF_ERROR);
		if (cr < 0)
			emit_event("LOGGER_SYNC_CLOSE", cr, 0, (u64)syncfd, RECF_ERROR);
	}
	logger_main(kfd, kmsg_write_fd, lockup, lockup_len);
	for (;;)
		nsleep_ms(1000);
}

static long check_std_fds(void)
{
	struct arm64_stat st;
	int i;
	for (i = 0; i < 3; i++) {
		long r = sc3(SYS_fstat, i, (long)&st, 0);
		if (r < 0)
			return r;
		if ((st.st_mode & S_IFMT) != S_IFCHR ||
		    decode_dev_major(st.st_rdev) != 1 ||
		    decode_dev_minor(st.st_rdev) != 3)
			return -ENODEV;
	}
	return 0;
}

static long ensure_std_fds(void)
{
	long nfd = sc4(SYS_openat, AT_FDCWD, (long)"/dev/null", O_RDWR, 0);
	int i;
	if (nfd < 0)
		return nfd;
	for (i = 0; i < 3; i++) {
		long r;
		if (nfd == i)
			continue;
		r = sc3(SYS_dup3, nfd, i, 0);
		if (r < 0) {
			(void)sc3(SYS_close, nfd, 0, 0);
			return r;
		}
	}
	if (nfd > 2)
		(void)sc3(SYS_close, nfd, 0, 0);
	return check_std_fds();
}

static long mknod_one(const char *path, long mode, unsigned int maj, unsigned int min)
{
	long r = sc4(SYS_mknodat, AT_FDCWD, (long)path, mode, (long)encode_dev(maj, min));
	if (r < 0 && r != -EEXIST)
		return r;
	return 0;
}

static long parent_kmsg(long fd, const char *s)
{
	if (fd < 0)
		return fd;
	return write_all(fd, s, slen(s));
}

static void parent_emit(long fd, const char *ev, s64 err, u64 off, u64 aux)
{
	char b[176];
	u32 p = 0;
	sappend(b, &p, sizeof(b), "FX3E4P EV=");
	sappend(b, &p, sizeof(b), ev);
	sappend(b, &p, sizeof(b), " ERR=");
	append_s64(b, &p, sizeof(b), err);
	sappend(b, &p, sizeof(b), " OFF=");
	append_hex64(b, &p, sizeof(b), off);
	sappend(b, &p, sizeof(b), " AUX=");
	append_u64(b, &p, sizeof(b), aux);
	sappend(b, &p, sizeof(b), "\n");
	parent_kmsg(fd, b);
}

static void parent_close(long wfd, long fd, const char *ev)
{
	long r = sys_close(fd);
	if (r < 0) {
		long outfd = wfd;
		int reopened = 0;
		if (fd == wfd) {
			outfd = sc4(SYS_openat, AT_FDCWD, (long)"/dev/kmsg", O_WRONLY | O_NONBLOCK | O_CLOEXEC, 0);
			reopened = outfd >= 0;
		}
		parent_emit(outfd, ev, r, 0, (u64)fd);
		if (reopened)
			sys_close(outfd);
	}
}

static void fatal_reboot(const char *ev, long err)
{
	long efd = sc4(SYS_openat, AT_FDCWD, (long)"/dev/kmsg",
		       O_WRONLY | O_NONBLOCK | O_CLOEXEC, 0);
	parent_emit(efd, ev, err, 0, 0);
	if (efd >= 0)
		(void)sc3(SYS_close, efd, 0, 0);
	(void)sc4(SYS_reboot, LINUX_REBOOT_MAGIC1, LINUX_REBOOT_MAGIC2,
		  LINUX_REBOOT_CMD_RESTART, 0);
	(void)sc3(SYS_exit, 1, 0, 0);
	for (;;)
		nsleep_ms(1000);
}


static void drm_diag(const char *ev, long a, long b)
{
	long f = sc4(SYS_openat, AT_FDCWD, (long)"/dev/kmsg",
		     O_WRONLY | O_CLOEXEC, 0);
	char buf[160];
	u32 p = 0;

	if (f < 0)
		return;
	sappend(buf, &p, sizeof(buf), "FX3SEL E5AI_INIT ");
	sappend(buf, &p, sizeof(buf), ev);
	sappend(buf, &p, sizeof(buf), " a=");
	append_s64(buf, &p, sizeof(buf), a);
	sappend(buf, &p, sizeof(buf), " b=");
	append_s64(buf, &p, sizeof(buf), b);
	sappend(buf, &p, sizeof(buf), "\n");
	(void)sc3(SYS_write, f, (long)buf, (long)p);
	(void)sc1(SYS_close, f);
}

static long drm_open_proc(void)
{
	long fd = sc4(SYS_openat, AT_FDCWD, (long)"/proc", O_RDONLY | O_DIRECTORY, 0);
	long status;

	if (fd < 0)
		return fd;
	status = sc4(SYS_openat, fd, (long)"self/status", O_RDONLY | O_CLOEXEC, 0);
	if (status < 0) {
		sys_close(fd);
		return status;
	}
	sys_close(status);
	return fd;
}

static void drm_test_child(void)
{
	long hfd, pfd, kfd, cfd, i;
	char proc_arg[24], kmsg_arg[24], card_arg[24];
	char *argv[5];
	char *envp[2];
	u32 pos;
	u64 now;

	drm_diag("child_start", 0, 0);
	hfd = sc4(SYS_openat, AT_FDCWD, (long)"/fx3-drm-test",
			  O_RDONLY | O_CLOEXEC | O_NOFOLLOW, 0);
	drm_diag("helper_open", hfd, 0);
	if (hfd < 0)
		return;

	/* Pin the existing files before PID 1 moves /dev and /proc.
	 * Only this child inherits these descriptors across exec. */
	kfd = sc4(SYS_openat, AT_FDCWD, (long)"/dev/kmsg", O_WRONLY | O_NONBLOCK, 0);
	pfd = drm_open_proc();
	cfd = sc4(SYS_mknodat, AT_FDCWD, (long)"/card0",
			  S_IFCHR | 0600, (long)encode_dev(226, 0));
	drm_diag("mknod_card0", cfd, 0);
	if (cfd < 0)
		return;

	cfd = -ENODEV;
	for (i = 0; i < 180; i++) {
		if (now_ms_checked(&now) < 0 || now >= 20000)
			break;
		if (pfd < 0)
			pfd = drm_open_proc();
		/* Preserve the open file even if SwitchRoot unlinks /card0. */
		cfd = sc4(SYS_openat, AT_FDCWD, (long)"/card0",
				  O_RDWR | O_NONBLOCK | O_NOFOLLOW, 0);
		if (cfd >= 0)
			break;
		if (i == 0 || i == 10 || i == 50 || i == 100)
			drm_diag("card_probe", i, cfd);
		if (cfd != -ENODEV && cfd != -ENOENT)
			break;
		nsleep_ms(100);
	}
	drm_diag(cfd >= 0 ? "card_ready" : "card_unavailable", i, cfd);
	drm_diag("helper_fds", kfd, pfd);
	if (cfd < 0)
		return;

	pos = 0;
	append_s64(kmsg_arg, &pos, sizeof(kmsg_arg), kfd);
	kmsg_arg[pos] = 0;
	pos = 0;
	append_s64(proc_arg, &pos, sizeof(proc_arg), pfd);
	proc_arg[pos] = 0;
	pos = 0;
	append_s64(card_arg, &pos, sizeof(card_arg), cfd);
	card_arg[pos] = 0;
	argv[0] = (char *)"/fx3-drm-test";
	argv[1] = kmsg_arg;
	argv[2] = proc_arg;
	argv[3] = card_arg;
	argv[4] = 0;
	envp[0] = (char *)"PATH=/sbin:/system/bin";
	envp[1] = 0;
	cfd = sc5(SYS_execveat, hfd, (long)"", (long)argv, (long)envp,
			 AT_EMPTY_PATH);
	drm_diag("execveat_fail", cfd, 0);
	cfd = sc3(SYS_execve, (long)"/fx3-drm-test", (long)argv, (long)envp);
	drm_diag("execve_fail", cfd, 0);
}

/*
 * v2.12 root-side Bolero gate release path.
 * /sys/module/bolero_cdc_dlkm/parameters/fx3_bolero_gate is mode 0600 (root
 * only) so an unprivileged shell cannot write it directly. This child follows
 * PID 1 across switch_root via /proc/1/root, polls for
 * /data/local/tmp/fx3_bolero_release, and performs a single one-shot write of
 * "release" only when the gate currently reads "armed". No retry loop.
 */
#define BOLERO_RELEASE_REQ_REL "data/local/tmp/fx3_bolero_release"
#define BOLERO_GATE_PARAM_REL "sys/module/bolero_cdc_dlkm/parameters/fx3_bolero_gate"
#define BOLERO_RELEASE_POLL_MS 100L

static int read_bolero_gate_state(long root_fd, char *state, u32 cap, long *rc_out)
{
	long fd, n;
	u32 pos = 0, len;

	if (cap < 2)
		return 0;
	state[0] = 0;
	fd = sc4(SYS_openat, root_fd, (long)BOLERO_GATE_PARAM_REL,
		 O_RDONLY | O_NOFOLLOW | O_CLOEXEC, 0);
	if (fd < 0) {
		*rc_out = fd;
		sappend(state, &pos, cap, fd == -ENOENT ? "absent" : "unreadable");
		return 0;
	}
	n = sc3(SYS_read, fd, (long)state, (long)(cap - 1));
	sys_close(fd);
	if (n <= 0) {
		*rc_out = n < 0 ? n : -EIO;
		pos = 0;
		sappend(state, &pos, cap, "empty");
		return 0;
	}
	len = (u32)n;
	while (len > 0 && (state[len - 1] == '\n' || state[len - 1] == '\r' ||
			   state[len - 1] == ' ' || state[len - 1] == '\t'))
		len--;
	state[len] = 0;
	if (!len) {
		*rc_out = -EIO;
		pos = 0;
		sappend(state, &pos, cap, "empty");
		return 0;
	}
	*rc_out = 0;
	return 1;
}

static int bolero_release_step(long root_fd, int *done, char *last_deferred, u32 last_cap)
{
	struct arm64_stat st;
	char gate_before[32];
	char gate_after[32];
	char line[256];
	u32 pos;
	long r, read_rc = 0, write_rc = 0, rb_rc = 0, unlink_rc = 0, wfd;

	if (*done)
		return 1;
	r = sc4(SYS_newfstatat, root_fd, (long)BOLERO_RELEASE_REQ_REL,
		(long)&st, AT_SYMLINK_NOFOLLOW);
	if (r < 0)
		return 0;

	if ((st.st_mode & S_IFMT) != S_IFREG) {
		if (!seqstr(last_deferred, "non_regular")) {
			pos = 0;
			sappend(last_deferred, &pos, last_cap, "non_regular");
			pos = 0;
			sappend(line, &pos, sizeof(line),
				"FX3V211 phase_release_deferred state=non_regular mode=");
			append_u64(line, &pos, sizeof(line), st.st_mode);
			sappend(line, &pos, sizeof(line), "\n");
			write_kmsg_best_effort(kmsg_write_fd, line, pos);
		}
		return 0;
	}

	(void)read_bolero_gate_state(root_fd, gate_before, sizeof(gate_before), &read_rc);
	if (!seqstr(gate_before, "armed")) {
		if (!seqstr(last_deferred, gate_before)) {
			pos = 0;
			sappend(last_deferred, &pos, last_cap, gate_before);
			pos = 0;
			sappend(line, &pos, sizeof(line), "FX3V211 phase_release_deferred state=");
			sappend(line, &pos, sizeof(line), gate_before);
			sappend(line, &pos, sizeof(line), " read_rc=");
			append_s64(line, &pos, sizeof(line), read_rc);
			sappend(line, &pos, sizeof(line), "\n");
			write_kmsg_best_effort(kmsg_write_fd, line, pos);
		}
		if (seqstr(gate_before, "released")) {
			*done = 1;
			return 1;
		}
		return 0;
	}

	/* One-shot per boot: mark done before attempting the write; never retry. */
	*done = 1;
	pos = 0;
	sappend(line, &pos, sizeof(line),
		"FX3V211 phase_release_requested gate_before=armed path=/data/local/tmp/fx3_bolero_release\n");
	write_kmsg_best_effort(kmsg_write_fd, line, pos);

	wfd = sc4(SYS_openat, root_fd, (long)BOLERO_GATE_PARAM_REL,
		  O_WRONLY | O_NOFOLLOW | O_CLOEXEC, 0);
	if (wfd >= 0) {
		long w = write_all(wfd, "release", 7);

		write_rc = (w == 7) ? 0 : (w < 0 ? w : -EIO);
		sys_close(wfd);
	} else {
		write_rc = wfd;
	}

	(void)read_bolero_gate_state(root_fd, gate_after, sizeof(gate_after), &rb_rc);
	unlink_rc = sc3(SYS_unlinkat, root_fd, (long)BOLERO_RELEASE_REQ_REL, 0);

	pos = 0;
	sappend(line, &pos, sizeof(line), "FX3V211 phase_release_done write_rc=");
	append_s64(line, &pos, sizeof(line), write_rc);
	sappend(line, &pos, sizeof(line), " gate_before=armed gate_after=");
	sappend(line, &pos, sizeof(line), gate_after);
	sappend(line, &pos, sizeof(line), " rb_rc=");
	append_s64(line, &pos, sizeof(line), rb_rc);
	sappend(line, &pos, sizeof(line), " unlink_rc=");
	append_s64(line, &pos, sizeof(line), unlink_rc);
	sappend(line, &pos, sizeof(line), "\n");
	write_kmsg_best_effort(kmsg_write_fd, line, pos);
	return 1;
}

#ifndef FX3_HOST_TEST
static void bolero_release_child(void)
{
	long pfd = -1;
	int done = 0;
	char last_deferred[32];

	last_deferred[0] = 0;
	while (pfd < 0) {
		pfd = drm_open_proc();
		if (pfd < 0)
			nsleep_ms(BOLERO_RELEASE_POLL_MS);
	}
	while (!done) {
		long root_fd = sc4(SYS_openat, pfd, (long)"1/root",
				   O_RDONLY | O_DIRECTORY | O_CLOEXEC, 0);

		if (root_fd >= 0) {
			(void)bolero_release_step(root_fd, &done, last_deferred,
						  sizeof(last_deferred));
			sys_close(root_fd);
		}
		if (!done)
			nsleep_ms(BOLERO_RELEASE_POLL_MS);
	}
	sys_close(pfd);
}
#endif /* !FX3_HOST_TEST */

#ifndef FX3_HOST_TEST
void _start(void)
{
	long err_kmsg_node;
	long err_console_node;
	long err_null_node;
	long wfd;
	int syncpipe[2] = {-1, -1};
	long pr = -1;
	long pid;
	long exr;
	long rr = -EIO;
	int logger_ack = 0;
	char lockup[768];
	u32 lockup_len;
	long nsfd;
	char *argv[2];
	char *envp[2];

	err_kmsg_node = mknod_one("/dev/kmsg", S_IFCHR | 0600, 1, 11);
	err_console_node = mknod_one("/dev/console", S_IFCHR | 0600, 5, 1);
	err_null_node = mknod_one("/dev/null", S_IFCHR | 0666, 1, 3);
	{
		long stdr = ensure_std_fds();

		if (stdr < 0)
			fatal_reboot("STD_FDS_FAIL", stdr);
	}

	wfd = sc4(SYS_openat, AT_FDCWD, (long)"/dev/kmsg",
		  O_WRONLY | O_NONBLOCK | O_CLOEXEC, 0);
	kmsg_write_fd = wfd;
	lockup_len = configure_lockups(lockup, sizeof(lockup), &nsfd);
	write_kmsg_best_effort(wfd, lockup, lockup_len);
	pr = sc4(SYS_pipe2, (long)syncpipe, O_NONBLOCK | O_CLOEXEC, 0, 0);
	if (pr < 0) {
		syncpipe[0] = -1;
		syncpipe[1] = -1;
	}
	pid = sc5(SYS_clone, SIGCHLD, 0, 0, 0, 0);
	if (pid == 0) {
		if (syncpipe[0] >= 0)
			parent_close(wfd, (long)syncpipe[0], "LOGGER_PIPE_CLOSE");
		child_entry((long)syncpipe[1], nsfd, lockup, lockup_len);
	}

	if (nsfd >= 0)
		sys_close(nsfd);
	if (syncpipe[1] >= 0)
		parent_close(wfd, (long)syncpipe[1], "LOGGER_PIPE_CLOSE");
	if (pid > 0 && syncpipe[0] >= 0) {
		char c = 0;
		u64 ack_start = 0;
		long clock_r = now_ms_checked(&ack_start);
		int ack_retries = 0;
		for (;;) {
			rr = sc3(SYS_read, syncpipe[0], (long)&c, 1);
			if (rr == -EINTR) {
				if (++ack_retries > 120)
					break;
				continue;
			}
			if (rr >= 0)
				break;
			if (rr == -EAGAIN) {
				u64 ack_now;
				if (++ack_retries > 120)
					break;
				if (clock_r == 0 &&
				    now_ms_checked(&ack_now) == 0 &&
				    ack_now - ack_start >= 1000)
					break;
				nsleep_ms(10);
				continue;
			}
			break;
		}
		if (rr < 0)
			parent_emit(wfd, rr == -EAGAIN ? "LOGGER_SYNC_TIMEOUT" : "LOGGER_SYNC", rr, 0, 0);
		else if (rr == 0)
			parent_emit(wfd, "LOGGER_SYNC_EOF", 0, 0, 0);
		else if (c != 'R')
			parent_emit(wfd, "LOGGER_KMSG_OPEN", 0, 0, c);
		else
			logger_ack = 1;
	}
	if (syncpipe[0] >= 0)
		parent_close(wfd, (long)syncpipe[0], "LOGGER_PIPE_CLOSE");
	if (err_kmsg_node)
		parent_emit(wfd, "MKNOD_KMSG", err_kmsg_node, 0, 0);
	if (err_console_node)
		parent_emit(wfd, "MKNOD_CONSOLE", err_console_node, 0, 0);
	if (err_null_node)
		parent_emit(wfd, "MKNOD_NULL", err_null_node, 0, 0);
	if (pr < 0)
		parent_emit(wfd, "LOGGER_PIPE", pr, 0, 0);
	if (pid < 0) {
		parent_emit(wfd, "FORK_FAIL_LOGGER_ABSENT", pid, 0, 0);
		parent_kmsg(wfd, "FX3E4: FORK_FAIL\n");
	}
	if (logger_ack)
		parent_kmsg(wfd, "FX3E4: LOGGER_ARMED\n");
	else
		parent_kmsg(wfd, "FX3E4: LOGGER_ARMED_UNCONFIRMED\n");
	{
		int ready[2] = {-1, -1};
		long early = sc4(SYS_pipe2, (long)ready, O_NONBLOCK | O_CLOEXEC, 0, 0);
		if (early >= 0)
			early = sc5(SYS_clone, SIGCHLD, 0, 0, 0, 0);
		if (early == 0) {
			char *early_argv[] = { (char *)"/fx3-early-adb", 0 };
			char *early_env[] = { 0 };
			long r;
			sys_close(ready[0]);
			r = wfd == 17 ? sc3(SYS_fcntl, wfd, 2 /* F_SETFD */, 0)
				      : sc3(SYS_dup3, wfd, 17, 0);
			if (r >= 0)
				r = ready[1] == 18 ? sc3(SYS_fcntl, ready[1], 2 /* F_SETFD */, 0)
						   : sc3(SYS_dup3, ready[1], 18, 0);
			if (r >= 0)
				r = sc3(SYS_execve, (long)early_argv[0],
					(long)early_argv, (long)early_env);
			parent_emit(wfd, "EARLY_ADB_START_FAIL", r, 0, 0);
			sc3(SYS_exit, 127, 0, 0);
		}
		parent_emit(wfd, "EARLY_ADB_FORK", early < 0 ? early : 0,
			    0, early > 0 ? (u64)early : 0);
		if (ready[1] >= 0)
			sys_close(ready[1]);
		if (early > 0) {
			char ack = 0;
			long result = -EAGAIN;
			for (int i = 0; i < 50; ++i) {
				result = sc3(SYS_read, ready[0], (long)&ack, 1);
				if (result != -EAGAIN && result != -EINTR)
					break;
				nsleep_ms(10);
			}
			parent_emit(wfd, "EARLY_ADB_PROBE_ACK",
				    result == 1 && ack == 'P' ? 0 : result < 0 ? result : -EIO, 0, 0);
		}
		if (ready[0] >= 0)
			sys_close(ready[0]);
	}
	parent_kmsg(wfd, "FX3E4: EXEC_STOCK_INIT\n");
	{
		long rpid = sc5(SYS_clone, SIGCHLD, 0, 0, 0, 0);

		if (rpid == 0) {
			bolero_release_child();
			sc1(SYS_exit, 0);
		}
		if (rpid < 0)
			parent_emit(wfd, "BOLERO_RELEASE_FORK_FAIL", rpid, 0, 0);
	}
	parent_close(wfd, wfd, "KMSG_WRITE_FD_CLOSE");

	{
		long dpid = sc5(SYS_clone, SIGCHLD, 0, 0, 0, 0);

		if (dpid == 0) {
			drm_test_child();
			sc1(SYS_exit, 1);
		}
		drm_diag("parent_fork", dpid, 0);
	}
	argv[0] = (char *)"/init";
	argv[1] = 0;
	envp[0] = (char *)"PATH=/sbin:/system/bin";
	envp[1] = 0;
	exr = sc3(SYS_execve, (long)"/init.stock", (long)argv, (long)envp);

	{
		fatal_reboot("EXEC_FAIL", exr);
	}
}
#endif /* !FX3_HOST_TEST */

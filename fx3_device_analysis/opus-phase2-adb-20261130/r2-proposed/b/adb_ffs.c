/* Phase2 ADB device glue: FunctionFS gadget + ADB server over ep1/ep2.
 *
 * This fragment is inserted into the S2 freestanding init after
 * configure_acm_gadget(), so it may use the init helpers defined earlier
 * (klog, addstr, num2str, exists, nsleep, sc3/sc4/sc5, read_text_value,
 * str_eq, gadget_mount_configfs, GADGET_ROOT, SYS_mkdirat, SYS_symlinkat).
 *
 * Facts this code depends on (all confirmed in the S2 kernel):
 *  - CONFIG_USB_F_FS=y and CONFIG_USB_CONFIGFS_F_FS=y are built in, so
 *    mount -t functionfs and configfs "functions/ffs.<name>" exist.
 *  - f_fs assigns ep1 to the first endpoint descriptor (0x81 IN) and ep2
 *    to the second (0x02 OUT).
 *  - f_fs reaches FFS_ACTIVE only after BOTH descriptors and strings were
 *    written to ep0; only then are /dev/usb-ffs/<name>/epN created.
 *  - The 5.15 strings format is the modern one: header (magic 2, length,
 *    str_count, lang_count), then per language a le16 lang id followed by
 *    NUL-terminated UTF-8 strings (see include/uapi/linux/usb/functionfs.h).
 */

#ifndef SYS_unlinkat
#define SYS_unlinkat 35
#endif
#ifndef SYS_umount2
#define SYS_umount2 39
#endif
#ifndef SYS_ppoll
#define SYS_ppoll 73
#endif

#define ADB_GADGET GADGET_ROOT
#define ADB_FFS_DIR "/dev/usb-ffs/adb"
#define ADB_EP0 ADB_FFS_DIR "/ep0"
#define ADB_EP_IN ADB_FFS_DIR "/ep1"
#define ADB_EP_OUT ADB_FFS_DIR "/ep2"
#define ADB_UDC_NAME "a600000.dwc3"
#define ADB_WINDOW_SECONDS 60
#define ADB_O_NONBLOCK 0x800
#define ADB_EAGAIN 11
#define ADB_EBUSY 16
#define ADB_EEXIST 17
#define ADB_AT_REMOVEDIR 0x200
#define ADB_CLOCK_MONOTONIC 1
#ifndef SYS_clock_gettime
#define SYS_clock_gettime 113
#endif

/* One interface, two bulk endpoints, adb's interface fingerprint
 * (class 0xff / subclass 0x42 / protocol 0x01).  FS+HS only.
 * Header: magic 3, length 66, flags 3, fs_count 3, hs_count 3. */
static const unsigned char adb_descs[] = {
	3, 0, 0, 0, 66, 0, 0, 0, 3, 0, 0, 0,
	3, 0, 0, 0,
	3, 0, 0, 0,
	9, 4, 0, 0, 2, 0xff, 0x42, 0x01, 1,
	7, 5, 0x81, 2, 64, 0, 0,
	7, 5, 0x02, 2, 64, 0, 0,
	9, 4, 0, 0, 2, 0xff, 0x42, 0x01, 1,
	7, 5, 0x81, 2, 0, 2, 0,
	7, 5, 0x02, 2, 0, 2, 0,
};

/* magic 2, length 26, str_count 1, lang_count 1, lang 0x0409,
 * string 1 = "FX3 ADB" (iInterface=1). */
static const unsigned char adb_strs[] = {
	2, 0, 0, 0, 26, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0,
	0x09, 0x04,
	'F', 'X', '3', ' ', 'A', 'D', 'B', 0,
};

static int adb_fd_ep0 = -1;
static int adb_fd_in = -1;
static int adb_fd_out = -1;
static struct adb_ctx adb_ctx;

static void adb_log(const char *msg, unsigned int value)
{
	char line[200], nb[24];
	int p = 0;

	num2str((long)value, nb);
	p = addstr(line, p, sizeof(line), "FX3ADB: ");
	p = addstr(line, p, sizeof(line), msg);
	p = addstr(line, p, sizeof(line), " val=");
	p = addstr(line, p, sizeof(line), nb);
	p = addstr(line, p, sizeof(line), "\n");
	klog(line);
}

static void adb_step(const char *name, long rc)
{
	char line[200], nb[24];
	int p = 0;

	num2str(rc, nb);
	p = addstr(line, p, sizeof(line), "FX3ADB: step=");
	p = addstr(line, p, sizeof(line), name);
	p = addstr(line, p, sizeof(line), " rc=");
	p = addstr(line, p, sizeof(line), nb);
	p = addstr(line, p, sizeof(line), "\n");
	klog(line);
}

static long adb_write_raw(const char *path, const void *buf, int len)
{
	long fd = sc4(SYS_openat, AT_FDCWD, (long)path, 1, 0);
	long n;

	if (fd < 0)
		return fd;
	n = sc3(SYS_write, fd, (long)buf, len);
	sc3(SYS_close, fd, 0, 0);
	return n;
}

static long adb_write_str(const char *path, const char *value)
{
	int len = 0;

	while (value[len])
		len++;
	return adb_write_raw(path, value, len);
}

static int adb_write_step(const char *name, const char *path, const char *value)
{
	long rc = adb_write_str(path, value);

	adb_step(name, rc);
	return rc >= 0;
}

static int adb_mkdir_step(const char *name, const char *path)
{
	long rc = sc3(SYS_mkdirat, AT_FDCWD, (long)path, 0755);

	adb_step(name, rc);
	return rc == 0 || rc == -ADB_EEXIST;
}

static void adb_sleep_ms(int ms)
{
	struct timespec ts = { 0, (long)ms * 1000000L };

	sc3(SYS_nanosleep, (long)&ts, 0, 0);
}

/* f_fs IN writes can return -EAGAIN until the host selects the
 * configuration (endpoint not enabled yet).  Retry briefly; a partial
 * write would desynchronise the packet stream, so treat it as fatal. */
static int adb_io_write(void *ctx, const unsigned char *buf, int len)
{
	int tries = 0;

	(void)ctx;
	for (;;) {
		long w = sc3(SYS_write, adb_fd_in, (long)buf, len);

		if (w == len)
			return 0;
		if (w > 0 && w < len)
			return -1;
		if ((w == -ADB_EAGAIN || w == -ADB_EBUSY) && tries < 25) {
			adb_sleep_ms(20);
			tries++;
			continue;
		}
		adb_log("ep1_write_error", (unsigned int)(-w));
		return -1;
	}
}

static void adb_io_log(void *ctx, const char *msg, unsigned int value)
{
	(void)ctx;
	adb_log(msg, value);
}

/* ---- minimal read-only shell ------------------------------------------ */

struct adb_sbuf {
	char *p;
	int len;
	int cap;
};

static void sb_put(struct adb_sbuf *b, const char *s, int n)
{
	int i;

	for (i = 0; i < n && b->len < b->cap - 1; i++)
		b->p[b->len++] = s[i];
}

static void sb_str(struct adb_sbuf *b, const char *s)
{
	int n = 0;

	while (s[n])
		n++;
	sb_put(b, s, n);
}

static int adb_tok_is(const char *s, int n, const char *t)
{
	int i = 0;

	while (t[i]) {
		if (i >= n || s[i] != t[i])
			return 0;
		i++;
	}
	return i == n;
}

static int adb_cat(struct adb_sbuf *b, const char *path, int n)
{
	char buf[512];
	long fd;
	int i;

	for (i = 0; i < n; i++)
		if (path[i] == 0)
			n = i;
	if (n <= 0 || path[0] != '/') {
		sb_str(b, "cat: path must be absolute\n");
		return 0;
	}
	/* openat needs a NUL-terminated path; copy into a local buffer. */
	{
		char p[200];
		int k;

		if (n >= (int)sizeof(p))
			n = (int)sizeof(p) - 1;
		for (k = 0; k < n; k++)
			p[k] = path[k];
		p[n] = 0;
		fd = sc4(SYS_openat, AT_FDCWD, (long)p, O_RDONLY, 0);
	}
	if (fd < 0) {
		sb_str(b, "cat: open failed\n");
		return 0;
	}
	for (;;) {
		long r = sc3(SYS_read, fd, (long)buf, sizeof(buf));

		if (r <= 0)
			break;
		if (r > b->cap - 1 - b->len) {
			sb_str(b, "\n[truncated]\n");
			break;
		}
		sb_put(b, buf, (int)r);
	}
	sc3(SYS_close, fd, 0, 0);
	return 0;
}

static int adb_kmsg(struct adb_sbuf *b)
{
	char buf[1024];
	long fd = sc4(SYS_openat, AT_FDCWD, (long)"/dev/kmsg",
		      O_RDONLY | ADB_O_NONBLOCK, 0);
	int records = 0;

	if (fd < 0) {
		sb_str(b, "dmesg: /dev/kmsg open failed\n");
		return 0;
	}
	while (records < 40) {
		long r = sc3(SYS_read, fd, (long)buf, sizeof(buf));

		if (r == -ADB_EAGAIN || r == -ADB_EBUSY)
			break;
		if (r < 0) {
			/* -EPIPE: a record larger than the buffer was dropped;
			 * any other error would loop forever, so stop. */
			if (r == -32)
				continue;
			break;
		}
		if (r == 0)
			break;
		if (r > b->cap - 1 - b->len)
			break;
		sb_put(b, buf, (int)r);
		records++;
	}
	sc3(SYS_close, fd, 0, 0);
	return 0;
}

static int adb_dev_exec(void *ctx, const char *cmd, int clen, char *out, int cap)
{
	struct adb_sbuf b;
	int n = 0;

	(void)ctx;
	for (n = 0; n < clen; n++)
		if (cmd[n] == 0) {
			clen = n;
			break;
		}
	/* strip leading blanks */
	while (clen > 0 && (cmd[0] == ' ' || cmd[0] == '\t')) {
		cmd++;
		clen--;
	}
	while (clen > 0 && (cmd[clen - 1] == ' ' || cmd[clen - 1] == '\t'))
		clen--;
	b.p = out;
	b.len = 0;
	b.cap = cap;
	if (clen == 0)
		return 0;

	if (adb_tok_is(cmd, clen, "echo")) {
		sb_str(&b, "\n");
	} else if (clen > 5 && cmd[0] == 'e' && cmd[1] == 'c' && cmd[2] == 'h' &&
		   cmd[3] == 'o' && cmd[4] == ' ') {
		sb_put(&b, cmd + 5, clen - 5);
		sb_str(&b, "\n");
	} else if (adb_tok_is(cmd, clen, "uname") ||
		   adb_tok_is(cmd, clen, "uname -a")) {
		sb_str(&b, "Linux 5.15.197-o-g5f6c469e916c-dirty aarch64\n");
	} else if (adb_tok_is(cmd, clen, "id")) {
		sb_str(&b, "uid=0(root) gid=0(root) groups=0(root)\n");
	} else if (adb_tok_is(cmd, clen, "cat")) {
		sb_str(&b, "cat: missing path\n");
	} else if (clen > 4 && cmd[0] == 'c' && cmd[1] == 'a' && cmd[2] == 't' &&
		   cmd[3] == ' ') {
		int off = 4;

		while (off < clen && cmd[off] == ' ')
			off++;
		adb_cat(&b, cmd + off, clen - off);
	} else if (adb_tok_is(cmd, clen, "dmesg") ||
		   adb_tok_is(cmd, clen, "dmesg -c")) {
		adb_kmsg(&b);
	} else if (adb_tok_is(cmd, clen, "help")) {
		sb_str(&b, "phase2-adb builtins: echo ARG | uname | id | cat PATH | "
			   "dmesg | phase2-exit | help\n");
	} else if (adb_tok_is(cmd, clen, "phase2-exit")) {
		return -1;
	} else {
		int k = clen > 48 ? 48 : clen;

		sb_str(&b, "sh: ");
		sb_put(&b, cmd, k);
		sb_str(&b, ": not found\n");
	}
	return b.len;
}

static struct adb_io adb_io_dev = {
	0, adb_io_write, adb_io_log, adb_dev_exec
};

/* ---- FFS events and packet pump --------------------------------------- */

static void adb_drain_events(void)
{
	char buf[48];
	long r;

	for (;;) {
		int i;

		r = sc3(SYS_read, adb_fd_ep0, (long)buf, sizeof(buf));
		if (r <= 0)
			return;
		for (i = 0; i + 12 <= (int)r; i += 12) {
			unsigned char type = (unsigned char)buf[i + 8];

			if (type == 2)
				adb_log("ffs_enabled", 1);
			else if (type == 3)
				adb_log("ffs_disabled", 1);
			else if (type == 5)
				adb_log("ffs_suspend", 1);
			else if (type == 6)
				adb_log("ffs_resume", 1);
			else if (type == 4)
				adb_log("ffs_setup", 1);
		}
		if (r < (long)sizeof(buf))
			return;
	}
}

/* f_fs epfiles do not implement ->poll (only ep0 does); a ppoll on ep2 would
 * return the default mask immediately and turn the window into a busy loop.
 * Poll only ep0 and pump ep2 with non-blocking reads driven by a monotonic
 * deadline. */
static unsigned char adb_rx[24 + ADB_MAXDATA];
static int adb_rx_have;
static int adb_rx_need = 24;

static void adb_pump_rx(void)
{
	for (;;) {
		long r;

		if (adb_rx_have == 24) {
			unsigned int dl = adb_get32(adb_rx + 12);

			if (dl > ADB_MAXDATA) {
				adb_log("rx_bad_length", dl);
				adb_rx_have = 0;
				adb_rx_need = 24;
				return;
			}
			adb_rx_need = 24 + (int)dl;
		}
		if (adb_rx_have == adb_rx_need) {
			adb_feed(&adb_ctx, adb_rx, adb_rx_have);
			adb_rx_have = 0;
			adb_rx_need = 24;
			if (adb_ctx.want_exit)
				return;
			continue;
		}
		r = sc3(SYS_read, adb_fd_out, (long)(adb_rx + adb_rx_have),
			adb_rx_need - adb_rx_have);
		if (r > 0) {
			adb_rx_have += (int)r;
			continue;
		}
		return;
	}
}

static long adb_now_ms(void)
{
	struct timespec ts = { 0, 0 };

	sc3(SYS_clock_gettime, ADB_CLOCK_MONOTONIC, (long)&ts, 0);
	return ts.sec * 1000 + ts.nsec / 1000000;
}

static void adb_serve(int seconds)
{
	struct adb_pollfd {
		int fd;
		short events;
		short revents;
	} pfd;
	long deadline;
	int guard = seconds * 10 + 600;

	adb_init(&adb_ctx, &adb_io_dev);
	adb_rx_have = 0;
	adb_rx_need = 24;
	deadline = adb_now_ms() + (long)seconds * 1000;
	klog("FX3ADB: serve start\n");
	while (adb_now_ms() < deadline && guard-- > 0) {
		struct timespec ts = { 0, 100000000 };
		long r;

		pfd.fd = adb_fd_ep0;
		pfd.events = 1;
		pfd.revents = 0;
		r = sc5(SYS_ppoll, (long)&pfd, 1, (long)&ts, 0, 0);
		if (r > 0 && (pfd.revents & 1))
			adb_drain_events();
		adb_pump_rx();
		if (adb_ctx.want_exit) {
			klog("FX3ADB: window exit=requested\n");
			break;
		}
	}
	klog("FX3ADB: window result=closed\n");
}

/* ---- gadget setup / cleanup ------------------------------------------- */

static void adb_cleanup(void)
{
	if (adb_fd_ep0 >= 0) {
		sc3(SYS_close, adb_fd_ep0, 0, 0);
		adb_fd_ep0 = -1;
	}
	if (adb_fd_in >= 0) {
		sc3(SYS_close, adb_fd_in, 0, 0);
		adb_fd_in = -1;
	}
	if (adb_fd_out >= 0) {
		sc3(SYS_close, adb_fd_out, 0, 0);
		adb_fd_out = -1;
	}
	adb_write_str(ADB_GADGET "/UDC", "\n");
	sc3(SYS_unlinkat, AT_FDCWD, (long)ADB_GADGET "/configs/c.1/ffs.adb", 0);
	sc3(SYS_umount2, (long)ADB_FFS_DIR, 0, 0);
	sc3(SYS_unlinkat, AT_FDCWD, (long)ADB_GADGET "/functions/ffs.adb",
	     ADB_AT_REMOVEDIR);
}

static int adb_setup_gadget(void)
{
	int ok = 1;
	long rc;

	if (!gadget_mount_configfs())
		ok = 0;
	if (!adb_mkdir_step("mkdir_g1", ADB_GADGET))
		ok = 0;
	/* Force HS: the ffs function has no super-speed descriptors and the
	 * USB3/SSPHY link is not part of this milestone. */
	if (!adb_write_step("write_max_speed", ADB_GADGET "/max_speed",
			    "high-speed\n"))
		ok = 0;
	if (!adb_write_step("write_idVendor", ADB_GADGET "/idVendor", "0x18d1\n"))
		ok = 0;
	if (!adb_write_step("write_idProduct", ADB_GADGET "/idProduct", "0x4ee7\n"))
		ok = 0;
	if (!adb_write_step("write_bcdDevice", ADB_GADGET "/bcdDevice", "0x0100\n"))
		ok = 0;
	if (!adb_write_step("write_bcdUSB", ADB_GADGET "/bcdUSB", "0x0200\n"))
		ok = 0;
	if (!adb_mkdir_step("mkdir_strings", ADB_GADGET "/strings/0x409"))
		ok = 0;
	if (!adb_write_step("write_serial", ADB_GADGET "/strings/0x409/serialnumber",
			    "FX3ADB0001\n"))
		ok = 0;
	if (!adb_write_step("write_manufacturer", ADB_GADGET "/strings/0x409/manufacturer",
			    "fx3\n"))
		ok = 0;
	if (!adb_write_step("write_product", ADB_GADGET "/strings/0x409/product",
			    "FX3 Phase2 ADB\n"))
		ok = 0;
	if (!adb_mkdir_step("mkdir_config", ADB_GADGET "/configs/c.1"))
		ok = 0;
	if (!adb_write_step("write_MaxPower", ADB_GADGET "/configs/c.1/MaxPower",
			    "500\n"))
		ok = 0;
	if (!adb_mkdir_step("mkdir_ffs_adb", ADB_GADGET "/functions/ffs.adb"))
		ok = 0;
	if (!ok) {
		adb_log("setup_failed", 1);
		return 0;
	}

	adb_mkdir_step("mkdir_dev_usb_ffs", "/dev/usb-ffs");
	adb_mkdir_step("mkdir_ffs_mount", ADB_FFS_DIR);
	rc = sc5(SYS_mount, (long)"adb", (long)ADB_FFS_DIR, (long)"functionfs", 0, 0);
	adb_step("mount_functionfs", rc);
	if (rc < 0 && rc != -ADB_EBUSY) {
		adb_log("setup_failed", 2);
		return 0;
	}

	adb_fd_ep0 = (int)sc4(SYS_openat, AT_FDCWD, (long)ADB_EP0, 2 | ADB_O_NONBLOCK, 0);
	adb_step("open_ep0", adb_fd_ep0);
	if (adb_fd_ep0 < 0) {
		adb_log("setup_failed", 3);
		return 0;
	}
	rc = sc3(SYS_write, adb_fd_ep0, (long)adb_descs, sizeof(adb_descs));
	adb_step("write_descs", rc);
	if (rc != (long)sizeof(adb_descs)) {
		adb_log("setup_failed", 4);
		return 0;
	}
	rc = sc3(SYS_write, adb_fd_ep0, (long)adb_strs, sizeof(adb_strs));
	adb_step("write_strings", rc);
	if (rc != (long)sizeof(adb_strs)) {
		adb_log("setup_failed", 5);
		return 0;
	}

	adb_fd_in = (int)sc4(SYS_openat, AT_FDCWD, (long)ADB_EP_IN, 2 | ADB_O_NONBLOCK, 0);
	adb_step("open_ep1_in", adb_fd_in);
	adb_fd_out = (int)sc4(SYS_openat, AT_FDCWD, (long)ADB_EP_OUT, 2 | ADB_O_NONBLOCK, 0);
	adb_step("open_ep2_out", adb_fd_out);
	if (adb_fd_in < 0 || adb_fd_out < 0) {
		adb_log("setup_failed", 6);
		return 0;
	}

	rc = sc3(SYS_symlinkat, (long)ADB_GADGET "/functions/ffs.adb", AT_FDCWD,
		 (long)ADB_GADGET "/configs/c.1/ffs.adb");
	adb_step("link_ffs_adb", rc);
	if (rc < 0 && rc != -ADB_EEXIST) {
		adb_log("setup_failed", 7);
		return 0;
	}

	rc = adb_write_str(ADB_GADGET "/UDC", ADB_UDC_NAME "\n");
	adb_step("write_UDC", rc);
	if (rc < 0) {
		adb_log("setup_failed", 8);
		return 0;
	}
	{
		char udc[64];

		if (read_text_value(ADB_GADGET "/UDC", udc, sizeof(udc)) == 1 &&
		    str_eq(udc, ADB_UDC_NAME))
			adb_step("verify_UDC", 0);
		else
			adb_step("verify_UDC", -2);
	}
	return 1;
}

static void phase2_adb_start(void)
{
	if (adb_setup_gadget()) {
		klog("FX3ADB: gadget result=BOUND\n");
		adb_serve(ADB_WINDOW_SECONDS);
	} else {
		klog("FX3ADB: gadget result=FAIL fallback=configfs-acm\n");
		adb_cleanup();
		configure_acm_gadget();
	}
}

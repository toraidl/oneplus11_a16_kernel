/* Phase2 ADB protocol core.
 *
 * No libc, no syscalls, no global state: the same translation unit is
 * compiled into the freestanding aarch64 init and into the x86-64 host
 * protocol test (test_adb_core.c).  All I/O and command execution are
 * supplied through struct adb_io.
 *
 * Wire format (little endian, 24-byte header):
 *   command, arg0, arg1, data_length, data_check(crc32), magic(=~command)
 *
 * Verified against the kernel's FFS endpoint ordering: ep1 is the first
 * endpoint descriptor (0x81 IN), ep2 the second (0x02 OUT).
 */

#define ADB_CNXN 0x4e584e43u
#define ADB_AUTH 0x48545541u
#define ADB_OPEN 0x4e45504fu
#define ADB_OKAY 0x59414b4fu
#define ADB_CLSE 0x45534c43u
#define ADB_WRTE 0x45545257u

#define ADB_VERSION 0x01000000u
#define ADB_MAXDATA 4096
#define ADB_MAX_STREAMS 8
#define ADB_TX_MAX (24 + ADB_MAXDATA)
#define ADB_OUT_MAX 3000
#define ADB_LINE_MAX 192

struct adb_io {
	void *ctx;
	/* Write one complete wire packet; returns 0 on success, <0 on error. */
	int (*write)(void *ctx, const unsigned char *buf, int len);
	/* Free-form diagnostic line; value is printed as an unsigned decimal. */
	void (*log)(void *ctx, const char *msg, unsigned int value);
	/* Run a shell command.  Returns bytes written to out (>=0), or -1 to
	 * request that the ADB window end immediately. */
	int (*exec)(void *ctx, const char *cmd, int clen, char *out, int cap);
};

struct adb_stream {
	unsigned int dev_id;
	unsigned int host_id;
	unsigned char used;
	unsigned char interactive;
};

struct adb_ctx {
	struct adb_io *io;
	unsigned int next_id;
	unsigned int saw_cnxn;
	unsigned int want_exit;
	struct adb_stream streams[ADB_MAX_STREAMS];
	unsigned char tx[ADB_TX_MAX];
	char line[ADB_LINE_MAX];
	int line_len;
	int line_idx;
};

static unsigned int adb_get32(const unsigned char *p)
{
	return (unsigned int)p[0] | ((unsigned int)p[1] << 8) |
	       ((unsigned int)p[2] << 16) | ((unsigned int)p[3] << 24);
}

static void adb_put32(unsigned char *p, unsigned int v)
{
	p[0] = (unsigned char)(v & 0xff);
	p[1] = (unsigned char)((v >> 8) & 0xff);
	p[2] = (unsigned char)((v >> 16) & 0xff);
	p[3] = (unsigned char)((v >> 24) & 0xff);
}

/* Standard IEEE CRC-32 (poly 0xedb88320, init/xorout 0xffffffff), the same
 * checksum adb uses.  Bitwise so no table and no libc are needed. */
static unsigned int adb_crc32(const unsigned char *p, int n)
{
	unsigned int crc = 0xffffffffu;
	int i, k;

	for (i = 0; i < n; i++) {
		crc ^= p[i];
		for (k = 0; k < 8; k++)
			crc = (crc >> 1) ^ (0xedb88320u & (0u - (crc & 1u)));
	}
	return crc ^ 0xffffffffu;
}

static int adb_prefix(const char *s, int n, const char *p)
{
	int i = 0;

	while (p[i]) {
		if (i >= n || s[i] != p[i])
			return 0;
		i++;
	}
	return 1;
}

static void adb_init(struct adb_ctx *c, struct adb_io *io)
{
	int i;

	c->io = io;
	c->next_id = 1;
	c->saw_cnxn = 0;
	c->want_exit = 0;
	c->line_len = 0;
	c->line_idx = -1;
	for (i = 0; i < ADB_MAX_STREAMS; i++) {
		c->streams[i].dev_id = 0;
		c->streams[i].host_id = 0;
		c->streams[i].used = 0;
		c->streams[i].interactive = 0;
	}
}

static int adb_send(struct adb_ctx *c, unsigned int cmd, unsigned int a0,
		    unsigned int a1, const char *data, int len)
{
	unsigned char *b = c->tx;
	int i;

	if (len < 0 || len > ADB_MAXDATA)
		return -1;
	adb_put32(b + 0, cmd);
	adb_put32(b + 4, a0);
	adb_put32(b + 8, a1);
	adb_put32(b + 12, (unsigned int)len);
	adb_put32(b + 16, adb_crc32((const unsigned char *)data, len));
	adb_put32(b + 20, cmd ^ 0xffffffffu);
	for (i = 0; i < len; i++)
		b[24 + i] = (unsigned char)data[i];
	if (c->io->write(c->io->ctx, b, 24) < 0)
		return -1;
	if (len == 0)
		return 0;
	return c->io->write(c->io->ctx, b + 24, len);
}

static int adb_find(struct adb_ctx *c, unsigned int dev_id)
{
	int i;

	for (i = 0; i < ADB_MAX_STREAMS; i++)
		if (c->streams[i].used && c->streams[i].dev_id == dev_id)
			return i;
	return -1;
}

/* A new CNXN means a new transport session (possibly a host reconnect after
 * a USB reset).  Drop any streams left from the previous session. */
static void adb_reset_streams(struct adb_ctx *c)
{
	int i;

	for (i = 0; i < ADB_MAX_STREAMS; i++) {
		c->streams[i].used = 0;
		c->streams[i].interactive = 0;
		c->streams[i].dev_id = 0;
		c->streams[i].host_id = 0;
	}
	c->next_id = 1;
	c->line_len = 0;
	c->line_idx = -1;
}

static int adb_alloc(struct adb_ctx *c, unsigned int host_id)
{
	int i;

	for (i = 0; i < ADB_MAX_STREAMS; i++) {
		if (!c->streams[i].used) {
			c->streams[i].used = 1;
			c->streams[i].interactive = 0;
			c->streams[i].host_id = host_id;
			c->streams[i].dev_id = c->next_id++;
			if (c->next_id == 0)
				c->next_id = 1;
			return i;
		}
	}
	return -1;
}

/* Run one command on stream idx.  close_after=1 sends CLSE and releases the
 * stream (one-shot shell:cmd); close_after=0 keeps an interactive stream. */
static void adb_run(struct adb_ctx *c, int idx, const char *cmd, int clen,
		    int close_after)
{
	static char out[ADB_OUT_MAX];
	struct adb_stream *s = &c->streams[idx];
	int n;

	n = c->io->exec(c->io->ctx, cmd, clen, out, (int)sizeof(out));
	if (n < 0) {
		c->want_exit = 1;
		n = 0;
	}
	if (n > ADB_MAXDATA - 24)
		n = ADB_MAXDATA - 24;
	if (n > 0)
		adb_send(c, ADB_WRTE, s->dev_id, s->host_id, out, n);
	if (close_after) {
		adb_send(c, ADB_CLSE, s->dev_id, s->host_id, 0, 0);
		s->used = 0;
		if (c->line_idx == idx)
			c->line_idx = -1;
	}
}

static void adb_interactive_input(struct adb_ctx *c, int idx,
				  const char *data, int len)
{
	int i;

	for (i = 0; i < len; i++) {
		char ch = data[i];

		if (ch == '\n' || ch == '\r') {
			int n = c->line_len;

			c->line_len = 0;
			if (n > 0) {
				/* "exit" closes the interactive stream. */
				if (n == 4 && c->line[0] == 'e' &&
				    c->line[1] == 'x' && c->line[2] == 'i' &&
				    c->line[3] == 't') {
					struct adb_stream *s = &c->streams[idx];

					adb_send(c, ADB_CLSE, s->dev_id,
						 s->host_id, 0, 0);
					s->used = 0;
					c->line_idx = -1;
					return;
				}
				adb_run(c, idx, c->line, n, 0);
				if (c->want_exit)
					return;
			}
			continue;
		}
		if (ch == 8 || ch == 127) {
			if (c->line_len > 0)
				c->line_len--;
			continue;
		}
		if (ch == '\t')
			ch = ' ';
		if (ch >= 32 && ch < 127 && c->line_len < ADB_LINE_MAX - 1)
			c->line[c->line_len++] = ch;
	}
}

static void adb_open(struct adb_ctx *c, unsigned int host_id,
		     const char *svc, int slen)
{
	int idx;
	int is_shell = adb_prefix(svc, slen, "shell:");
	int is_exec = adb_prefix(svc, slen, "exec:");

	if (!is_shell && !is_exec) {
		/* Refuse with CLSE(0, host-id) per protocol.txt. */
		adb_send(c, ADB_CLSE, 0, host_id, 0, 0);
		c->io->log(c->io->ctx, "refused_service", (unsigned int)slen);
		return;
	}
	idx = adb_alloc(c, host_id);
	if (idx < 0) {
		adb_send(c, ADB_CLSE, 0, host_id, 0, 0);
		c->io->log(c->io->ctx, "no_stream_slot", 0);
		return;
	}
	adb_send(c, ADB_OKAY, c->streams[idx].dev_id, host_id, 0, 0);
	{
		const char *cmd = svc + 6;
		int clen = slen - 6;

		/* The on-wire service is NUL terminated; clamp at the NUL. */
		{
			int k = 0;

			while (k < clen && cmd[k])
				k++;
			clen = k;
		}
		if (clen <= 0) {
			c->streams[idx].interactive = 1;
			c->line_len = 0;
			c->line_idx = idx;
			c->io->log(c->io->ctx, "shell_interactive", host_id);
		} else {
			c->io->log(c->io->ctx, "shell_cmd", (unsigned int)clen);
			adb_run(c, idx, cmd, clen, 1);
		}
	}
}

static void adb_feed(struct adb_ctx *c, const unsigned char *p, int n)
{
	unsigned int cmd, a0, a1, dl, check, magic;
	const char *data = (const char *)(p + 24);

	if (n < 24)
		return;
	cmd = adb_get32(p + 0);
	a0 = adb_get32(p + 4);
	a1 = adb_get32(p + 8);
	dl = adb_get32(p + 12);
	check = adb_get32(p + 16);
	magic = adb_get32(p + 20);
	(void)check;

	if (magic != (cmd ^ 0xffffffffu)) {
		c->io->log(c->io->ctx, "bad_magic", cmd);
		return;
	}
	if (dl > ADB_MAXDATA || (int)dl + 24 != n) {
		c->io->log(c->io->ctx, "bad_length", dl);
		return;
	}

	switch (cmd) {
	case ADB_CNXN:
		c->io->log(c->io->ctx, "cnxn_version", a0);
		c->io->log(c->io->ctx, "cnxn_maxdata", a1);
		c->saw_cnxn = 1;
		adb_reset_streams(c);
		/* No features on purpose: the host then uses the legacy
		 * "shell:<cmd>" service instead of shell protocol v2. */
		adb_send(c, ADB_CNXN, ADB_VERSION, ADB_MAXDATA, "device::", 9);
		break;

	case ADB_OPEN:
		c->io->log(c->io->ctx, "open_host_id", a0);
		adb_open(c, a0, data, (int)dl);
		break;

	case ADB_WRTE: {
		int idx = adb_find(c, a1);

		if (idx < 0) {
			c->io->log(c->io->ctx, "wrte_unknown_id", a1);
			break;
		}
		adb_send(c, ADB_OKAY, c->streams[idx].dev_id,
			 c->streams[idx].host_id, 0, 0);
		if (c->streams[idx].interactive)
			adb_interactive_input(c, idx, data, (int)dl);
		else
			c->io->log(c->io->ctx, "wrte_ignored", dl);
		break;
	}

	case ADB_CLSE: {
		int idx = adb_find(c, a1);

		if (idx >= 0) {
			struct adb_stream *s = &c->streams[idx];

			/* Echo CLSE once so a host-initiated Close() completes. */
			adb_send(c, ADB_CLSE, s->dev_id, s->host_id, 0, 0);
			s->used = 0;
			if (c->line_idx == idx)
				c->line_idx = -1;
		}
		break;
	}

	case ADB_OKAY:
		break;

	case ADB_AUTH:
		c->io->log(c->io->ctx, "auth_ignored", a0);
		break;

	default:
		c->io->log(c->io->ctx, "unknown_command", cmd);
		break;
	}
}

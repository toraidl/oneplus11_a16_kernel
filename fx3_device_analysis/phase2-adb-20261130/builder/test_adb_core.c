/* Host-side protocol test for builder/adb_core.c (x86-64, no device).
 *
 * Replays the exact packet sequence a Linux adb client produces for
 *   adb devices
 *   adb -s FX3ADB0001 shell echo hello
 *   adb -s FX3ADB0001 shell            (interactive: "echo world", then close)
 * and checks every emitted byte: command, ids, payload, magic and CRC-32.
 *
 * Build/run:
 *   cc -O2 -Wall -Wextra -o test_adb_core test_adb_core.c
 *   ./test_adb_core
 */
#include <stdio.h>
#include <string.h>
#include <stdint.h>

#include "adb_core.c"

struct sink {
	unsigned char buf[65536];
	int len;
};

static int sink_write(void *ctx, const unsigned char *buf, int len)
{
	struct sink *s = (struct sink *)ctx;

	if (s->len + len > (int)sizeof(s->buf))
		return -1;
	memcpy(s->buf + s->len, buf, len);
	s->len += len;
	return 0;
}

static void sink_log(void *ctx, const char *msg, unsigned int value)
{
	(void)ctx;
	(void)msg;
	(void)value;
}

static int test_exec(void *ctx, const char *cmd, int clen, char *out, int cap)
{
	(void)ctx;
	if (clen == 11 && memcmp(cmd, "phase2-exit", 11) == 0)
		return -1;
	if (clen >= 5 && memcmp(cmd, "echo ", 5) == 0) {
		int n = clen - 5;
		if (n > cap - 1)
			n = cap - 1;
		memcpy(out, cmd + 5, n);
		out[n++] = '\n';
		return n;
	}
	if (clen == 4 && memcmp(cmd, "help", 4) == 0) {
		const char *h = "help\n";
		memcpy(out, h, 5);
		return 5;
	}
	return 0;
}

static struct adb_ctx *g_ctx;

static void host_packet(unsigned int cmd, unsigned int a0, unsigned int a1,
			const char *data, int len)
{
	unsigned char pkt[24 + 4096];

	adb_put32(pkt + 0, cmd);
	adb_put32(pkt + 4, a0);
	adb_put32(pkt + 8, a1);
	adb_put32(pkt + 12, (unsigned int)len);
	adb_put32(pkt + 16, adb_crc32((const unsigned char *)data, len));
	adb_put32(pkt + 20, cmd ^ 0xffffffffu);
	if (len)
		memcpy(pkt + 24, data, len);
	/* Reuse the packet parser under test. */
	adb_feed(g_ctx, pkt, 24 + len);
}

/* Parse the sink from offset *at and return the next packet, validating the
 * header.  Returns 0 when no complete packet remains. */
static int next_packet(struct sink *s, int *at, unsigned int *cmd,
		       unsigned int *a0, unsigned int *a1,
		       const unsigned char **data, unsigned int *dlen)
{
	int off = *at;

	if (off + 24 > s->len)
		return 0;
	*cmd = adb_get32(s->buf + off + 0);
	*a0 = adb_get32(s->buf + off + 4);
	*a1 = adb_get32(s->buf + off + 8);
	*dlen = adb_get32(s->buf + off + 12);
	{
		unsigned int crc = adb_get32(s->buf + off + 16);
		unsigned int magic = adb_get32(s->buf + off + 20);

		if (magic != (*cmd ^ 0xffffffffu)) {
			printf("FAIL: bad magic at %d\n", off);
			return -1;
		}
		if (*dlen > 4096 || off + 24 + (int)*dlen > s->len) {
			printf("FAIL: bad length at %d\n", off);
			return -1;
		}
		if (crc != adb_crc32(s->buf + off + 24, (int)*dlen)) {
			printf("FAIL: bad crc at %d\n", off);
			return -1;
		}
	}
	*data = s->buf + off + 24;
	*at = off + 24 + (int)*dlen;
	return 1;
}

static int failures;

static void expect_packet(struct sink *s, int *at, unsigned int cmd,
			  unsigned int a0, unsigned int a1,
			  const void *payload, int plen, const char *what)
{
	unsigned int gc, g0, g1, gl;
	const unsigned char *gd;
	int r = next_packet(s, at, &gc, &g0, &g1, &gd, &gl);

	if (r <= 0) {
		printf("FAIL %s: missing packet\n", what);
		failures++;
		return;
	}
	if (gc != cmd || g0 != a0 || g1 != a1 || (int)gl != plen ||
	    (plen && memcmp(gd, payload, plen) != 0)) {
		printf("FAIL %s: got cmd=%08x a0=%u a1=%u len=%u\n",
		       what, gc, g0, g1, gl);
		failures++;
		return;
	}
	printf("PASS %s cmd=%08x a0=%u a1=%u len=%u\n", what, gc, g0, g1, gl);
}

static void expect_end(struct sink *s, int *at, const char *what)
{
	if (*at != s->len) {
		printf("FAIL %s: %d trailing bytes\n", what, s->len - *at);
		failures++;
	} else {
		printf("PASS %s: no trailing bytes\n", what);
	}
}

int main(void)
{
	struct sink sink;
	struct adb_io io;
	struct adb_ctx ctx;
	int at = 0;
	static const char host_cnxn[] = "host::features=cmd,shell_v2,stat_v2";
	static const char dev_banner[] = "device::";

	memset(&sink, 0, sizeof(sink));
	io.ctx = &sink;
	io.write = sink_write;
	io.log = sink_log;
	io.exec = test_exec;
	adb_init(&ctx, &io);
	g_ctx = &ctx;

	/* Independent CRC-32 check value (IEEE 802.3). */
	if (adb_crc32((const unsigned char *)"123456789", 9) != 0xcbf43926u) {
		printf("FAIL crc32 check value\n");
		return 1;
	}
	printf("PASS crc32 check value cbf43926\n");

	/* 1. host CNXN -> device CNXN, no features advertised. */
	host_packet(ADB_CNXN, 0x01000000u, 262144u, host_cnxn,
		    (int)sizeof(host_cnxn));
	expect_packet(&sink, &at, ADB_CNXN, 0x01000000u, 4096u,
		      dev_banner, (int)sizeof(dev_banner), "cnxn");
	expect_end(&sink, &at, "cnxn");

	/* 2. `adb shell echo hello` (legacy shell service). */
	host_packet(ADB_OPEN, 7u, 0u, "shell:echo hello", 17);
	expect_packet(&sink, &at, ADB_OKAY, 1u, 7u, NULL, 0, "open okay");
	expect_packet(&sink, &at, ADB_WRTE, 1u, 7u, "hello\n", 6, "shell out");
	expect_packet(&sink, &at, ADB_CLSE, 1u, 7u, NULL, 0, "shell close");
	expect_end(&sink, &at, "one-shot shell");

	/* 3. interactive `adb shell`: OPEN shell:, WRTE command, close. */
	host_packet(ADB_OPEN, 9u, 0u, "shell:", 7);
	expect_packet(&sink, &at, ADB_OKAY, 2u, 9u, NULL, 0, "interactive okay");
	host_packet(ADB_WRTE, 9u, 2u, "echo world\n", 11);
	expect_packet(&sink, &at, ADB_OKAY, 2u, 9u, NULL, 0, "wrte ack");
	expect_packet(&sink, &at, ADB_WRTE, 2u, 9u, "world\n", 6, "interactive out");
	host_packet(ADB_CLSE, 9u, 2u, "", 0);
	expect_packet(&sink, &at, ADB_CLSE, 2u, 9u, NULL, 0, "interactive close ack");
	expect_end(&sink, &at, "interactive shell");

	/* 4. Unsupported service is refused with CLSE(0, host-id). */
	host_packet(ADB_OPEN, 11u, 0u, "tcp:1234", 9);
	expect_packet(&sink, &at, ADB_CLSE, 0u, 11u, NULL, 0, "service refused");
	expect_end(&sink, &at, "refused service");

	/* 5. A host OKAY must be ignored silently. */
	host_packet(ADB_OKAY, 1u, 7u, "", 0);
	expect_end(&sink, &at, "host okay ignored");

	/* 6. phase2-exit closes the window and the stream. */
	host_packet(ADB_OPEN, 13u, 0u, "shell:phase2-exit", 18);
	expect_packet(&sink, &at, ADB_OKAY, 3u, 13u, NULL, 0, "exit okay");
	expect_packet(&sink, &at, ADB_CLSE, 3u, 13u, NULL, 0, "exit close");
	expect_end(&sink, &at, "exit command");
	if (!ctx.want_exit) {
		printf("FAIL phase2-exit did not request window exit\n");
		failures++;
	} else {
		printf("PASS phase2-exit requested window exit\n");
	}

	/* 7. Bad magic and oversized length are rejected without output. */
	at = 0;
	sink.len = 0;
	{
		unsigned char bad[24 + 4];

		memset(bad, 0, sizeof(bad));
		adb_put32(bad + 0, ADB_OPEN);
		adb_put32(bad + 12, 4);
		adb_put32(bad + 20, 0x12345678u);
		adb_feed(&ctx, bad, sizeof(bad));
		if (sink.len != 0) {
			printf("FAIL bad magic produced a reply\n");
			failures++;
		} else {
			printf("PASS bad magic ignored\n");
		}
	}

	/* 8. A second CNXN (host reconnect after a USB reset) must clear the
	 * previous streams and restart device ids at 1. */
	at = 0;
	sink.len = 0;
	host_packet(ADB_CNXN, 0x01000000u, 262144u, host_cnxn,
		    (int)sizeof(host_cnxn));
	expect_packet(&sink, &at, ADB_CNXN, 0x01000000u, 4096u,
		      dev_banner, (int)sizeof(dev_banner), "reconnect cnxn");
	host_packet(ADB_OPEN, 1u, 0u, "shell:echo a", 12);
	expect_packet(&sink, &at, ADB_OKAY, 1u, 1u, NULL, 0, "reconnect open");
	expect_packet(&sink, &at, ADB_WRTE, 1u, 1u, "a\n", 2, "reconnect out");
	expect_packet(&sink, &at, ADB_CLSE, 1u, 1u, NULL, 0, "reconnect close");
	host_packet(ADB_CNXN, 0x01000000u, 262144u, host_cnxn,
		    (int)sizeof(host_cnxn));
	expect_packet(&sink, &at, ADB_CNXN, 0x01000000u, 4096u,
		      dev_banner, (int)sizeof(dev_banner), "second cnxn");
	host_packet(ADB_OPEN, 1u, 0u, "shell:echo b", 12);
	expect_packet(&sink, &at, ADB_OKAY, 1u, 1u, NULL, 0, "post-reset dev_id");
	expect_packet(&sink, &at, ADB_WRTE, 1u, 1u, "b\n", 2, "post-reset out");
	expect_packet(&sink, &at, ADB_CLSE, 1u, 1u, NULL, 0, "post-reset close");
	expect_end(&sink, &at, "cnxn reset");

	if (failures) {
		printf("RESULT FAIL failures=%d\n", failures);
		return 1;
	}
	printf("RESULT PASS\n");
	return 0;
}

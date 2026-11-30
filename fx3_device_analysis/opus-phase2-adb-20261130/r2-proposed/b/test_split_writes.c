/* R2 check: every adb_send emits a 24-byte header write and, only if
 * data_length>0, a separate payload write (host reads header as its own
 * bulk transfer: AOSP client/usb_libusb_device.cpp Read(), transport_usb.cpp
 * UsbReadMessage()). */
#include <stdio.h>
#include <string.h>
#include <stdint.h>
#include "adb_core.c"
static int lens[64], nw;
static int w(void *ctx, const unsigned char *b, int n) { (void)ctx; (void)b; if (nw < 64) lens[nw++] = n; return 0; }
static void lg(void *c, const char *m, unsigned int v) { (void)c; (void)m; (void)v; }
static int ex(void *c, const char *cmd, int n, char *o, int cap) { (void)c; (void)cap; memcpy(o, cmd + 5, n - 5); o[n-5] = '\n'; return n - 4; }
static struct adb_io io = { 0, w, lg, ex };
static void feed(struct adb_ctx *c, unsigned cmd, unsigned a0, unsigned a1, const char *d, int n) {
	unsigned char p[24 + 256]; adb_put32(p, cmd); adb_put32(p + 4, a0); adb_put32(p + 8, a1);
	adb_put32(p + 12, n); adb_put32(p + 16, 0); adb_put32(p + 20, cmd ^ 0xffffffffu);
	memcpy(p + 24, d, n); adb_feed(c, p, 24 + n);
}
int main(void) {
	static struct adb_ctx c; int i, bad = 0;
	adb_init(&c, &io);
	feed(&c, ADB_CNXN, 0x01000001, 1 << 20, "host::features=shell_v2", 24);
	feed(&c, ADB_OPEN, 7, 0, "shell:echo hello", 17);
	for (i = 0; i < nw; i++) printf("write[%d]=%d\n", i, lens[i]);
	/* expect: CNXN hdr 24, payload 9; OKAY 24; WRTE 24, 6; CLSE 24 */
	int exp[] = { 24, 9, 24, 24, 6, 24 };
	if (nw != 6) bad = 1;
	for (i = 0; i < 6 && !bad; i++) if (lens[i] != exp[i]) bad = 1;
	printf("RESULT %s\n", bad ? "FAIL" : "PASS");
	return bad;
}

// SPDX-License-Identifier: GPL-2.0-only
/*
 * Offline capture-retention validation for the v2.10 ramdisk /init (v2.7 checkpoint channel unchanged).
 *
 * The REAL logger translation unit (tools/init-v210.c) is compiled into this
 * host program with FX3_HOST_TEST.  Only the raw-syscall stubs, the fake
 * 64 MiB reserve5 block device, the simulated monotonic clock and the kmsg
 * reader queue are host-side.  drain_kmsg(), the memory ring, process_disk(),
 * flush_disk_block(), persist_marker(), persist_checkpoint() and
 * persist_heartbeat() are the exact device code paths.
 *
 * Scenario:
 *   1. Replay the recorded sscrpcd storm (run2/logcat-all.txt) plus the run5
 *      dmesg storm pattern until the 445-page main ring freezes
 *      (DISK_FROZEN_FULL).
 *   2. Push a synthetic 520-record stream: the populate trigger/gate, the
 *      populate_enter latch, the q6core nested populate, all 11 effective
 *      children (10 complete enter/exit pairs, child 11 enters and faults),
 *      a non-FX3 WARN/oops/register dump, and 466 sscrpcd dev_open lines
 *      interleaved and appended.  Main-ring writes stay frozen.
 *   3. Interrupt the final checkpoint write (60-byte short pwrite); the
 *      parser must report exactly that page torn and recover every earlier
 *      record with contiguous checkpoint sequence numbers.
 *
 * usage: fx3-logger-host-test-v27 <flood1> [flood2] <out.raw> <expected.txt>
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>

#define FAKE_DISK_SIZE (64u * 1024u * 1024u)
#define SYS_READ 63
#define SYS_WRITE 64
#define SYS_PWRITE64 68
#define SYS_FSYNC 82
#define SYS_NANOSLEEP 101
#define SYS_CLOCK_GETTIME 113
#define SYS_GETPID 172
#define SYS_EXIT 93

static unsigned char *fake_disk;
static unsigned long long host_ms = 1000;
static char **rd_lines;
static size_t rd_count, rd_pos;
static char **expected_lines;
static size_t expected_count;
static unsigned sscrpcd_added;
static long torn_off = -1;
static int torn_done;
static unsigned long fsync_count;
static unsigned long pwrite_count;
static unsigned long short_write_count;

static long host_sc(long n, long a, long b, long c, long d)
{
	(void)c;
	switch (n) {
	case SYS_READ: {
		char *line;
		size_t len;
		if (rd_pos >= rd_count)
			return -11; /* -EAGAIN */
		line = rd_lines[rd_pos++];
		len = strlen(line);
		if ((size_t)c < len)
			len = (size_t)c;
		memcpy((void *)(uintptr_t)b, line, len);
		return (long)len;
	}
	case SYS_WRITE:
		return (long)d; /* not used: kmsg_write_fd is -1 */
	case SYS_PWRITE64: {
		long off = d;
		long len = c;
		pwrite_count++;
		if (torn_off >= 0 && off == torn_off && !torn_done) {
			torn_done = 1;
			short_write_count++;
			memcpy(fake_disk + off, (const void *)(uintptr_t)b, 60);
			return 60;
		}
		memcpy(fake_disk + off, (const void *)(uintptr_t)b, (size_t)len);
		return len;
	}
	case SYS_FSYNC:
		fsync_count++;
		return 0;
	case SYS_NANOSLEEP:
		host_ms += (unsigned long long)a;
		return 0;
	case SYS_CLOCK_GETTIME: {
		long *ts = (long *)(uintptr_t)b;
		ts[0] = (long)(host_ms / 1000ULL);
		ts[1] = (long)((host_ms % 1000ULL) * 1000000ULL);
		return 0;
	}
	case SYS_GETPID:
		return 4242;
	case SYS_EXIT:
		exit((int)a);
	default:
		return -38; /* -ENOSYS */
	}
	(void)a;
	(void)b;
	(void)c;
	(void)d;
}

static inline long sc1(long n, long a) { return host_sc(n, a, 0, 0, 0); }
static inline long sc3(long n, long a, long b, long c)
{
	return host_sc(n, a, b, c, 0);
}
static inline long sc4(long n, long a, long b, long c, long d)
{
	return host_sc(n, a, b, c, d);
}
static inline long sc5(long n, long a, long b, long c, long d, long e)
{
	(void)e;
	return host_sc(n, a, b, c, d);
}

#define FX3_HOST_TEST 1
#define timespec fx3_timespec
#include "init-v210.c"

/* --- test helpers ------------------------------------------------------- */

static void die(const char *msg)
{
	fprintf(stderr, "HOST TEST FAIL: %s\n", msg);
	exit(1);
}

static void add_line(const char *s)
{
	char *copy = strdup(s);
	if (!copy)
		die("strdup");
	rd_lines = realloc(rd_lines, sizeof(*rd_lines) * (rd_count + 1));
	if (!rd_lines)
		die("realloc");
	rd_lines[rd_count++] = copy;
}

/* Add a line that must be recovered from FX3CKP01. */
static void add_ckp(const char *s)
{
	add_line(s);
	expected_lines = realloc(expected_lines,
				 sizeof(*expected_lines) * (expected_count + 1));
	if (!expected_lines)
		die("realloc expected");
	expected_lines[expected_count++] = rd_lines[rd_count - 1];
}

static void load_lines(const char *path)
{
	FILE *f = fopen(path, "rb");
	char buf[8192];
	if (!f) {
		fprintf(stderr, "open %s failed\n", path);
		exit(1);
	}
	while (fgets(buf, sizeof(buf), f))
		add_line(buf);
	fclose(f);
}

static void run_queue(void)
{
	while (rd_pos < rd_count) {
		int got = drain_kmsg(9, 12);
		int d;
		/* Keep the disk writer ahead of the reader so the retained main
		 * ring suffix is contiguous (the device logger drains six
		 * records per pass; the offline replay deliberately keeps up). */
		do {
			d = process_disk(64);
		} while (d > 0);
		persist_heartbeat((const u8 *)0, 0);
		host_ms += 1;
		if (got < 0)
			break;
	}
	process_disk(6);
}

/* --- synthetic populate stream ------------------------------------------ */

#define SYNTH_TOTAL 520
#define SYNTH_BLOCKS 520
#define SSCRPCD_PER_BLOCK 46

static const char *child_path[11] = {
	"/soc/qcom,msm-audio-apr/qcom,q6core-audio/vote_lpass_core_hw",
	"/soc/qcom,msm-audio-apr/qcom,q6core-audio/vote_lpass_audio_hw",
	"/soc/qcom,msm-audio-apr/qcom,q6core-audio/bolero-cdc",
	"/soc/qcom,msm-audio-apr/qcom,q6core-audio/sound",
	"/soc/qcom,msm-audio-apr/qcom,q6core-audio/lpi_pinctrl@33c0000",
	"/soc/qcom,msm-audio-apr/qcom,q6core-audio/cdc_dmic01_pinctrl",
	"/soc/qcom,msm-audio-apr/qcom,q6core-audio/cdc_dmic23_pinctrl",
	"/soc/qcom,msm-audio-apr/qcom,q6core-audio/cdc_dmic45_pinctrl",
	"/soc/qcom,msm-audio-apr/qcom,q6core-audio/wsa_swr_clk_data_pinctrl",
	"/soc/qcom,msm-audio-apr/qcom,q6core-audio/rx_swr_clk_data_pinctrl",
	"/soc/qcom,msm-audio-apr/qcom,q6core-audio/tx_swr_clk_data_pinctrl",
};

static const char *child_info[11] = {
	"[  118.050110] audio-ref-clk vote_lpass_core_hw: clock provider registered\n",
	"[  118.050210] audio-ref-clk vote_lpass_audio_hw: clock provider registered\n",
	"[  118.050310] bolero-cdc: codec version 0x1 registered\n",
	"[  118.050410] kona-asoc-snd: sound card components registered\n",
	"[  118.050510] lpi_pinctrl: LPASS LPI pinctrl registered\n",
	"[  118.050610] msm-cdc-pinctrl: dmic01 function registered\n",
	"[  118.050710] msm-cdc-pinctrl: dmic23 function registered\n",
	"[  118.050810] msm-cdc-pinctrl: dmic45 function registered\n",
	"[  118.050910] msm-cdc-pinctrl: wsa swr function registered\n",
	"[  118.051010] msm-cdc-pinctrl: rx swr function registered\n",
	"[  118.051110] msm-cdc-pinctrl: tx swr function registered\n",
};

static void add_sscrpcd(void)
{
	char b[160];
	snprintf(b, sizeof(b),
		 "[  118.%03llu] FX3E5BQ dev_open comm=sscrpcd pid=554 tgid=554 minor=1\n",
		 (unsigned long long)(rd_count % 1000));
	add_line(b);
	sscrpcd_added++;
}

static void add_synthetic(size_t flood_count)
{
	size_t i;
	char b[400];

	/* Pre-latch, non-FX3; must never reach FX3CKP01. */
	add_line("[  117.939000] random: pre-latch untagged line must not enter the checkpoint ring\n");
	add_sscrpcd();
	add_ckp("FX3SEL E5D9V22 t_ms=117580 populate_trigger_consumed path=/data/local/tmp/fx3_populate_start content=populate\\n\n");
	add_sscrpcd();
	add_ckp("FX3E5D9 populate_gate_open adsp_up=1\n");
	add_sscrpcd();
	add_ckp("FX3E5D9 populate_enter adsp_up=1\n"); /* latch opens here */
	add_sscrpcd();
	add_ckp("FX3E5D9 populate_of_entry node=/soc/qcom,msm-audio-apr\n");
	add_sscrpcd();
	add_ckp("FX3E5D9 child_bind svc_id=3 q6core rc=0\n");
	add_sscrpcd();
	add_ckp("FX3E5D9 q6core_probe avs_up rc=0 state=5\n");
	add_sscrpcd();
	add_ckp("FX3E5D9 q6core_nested_populate_enter node=/soc/qcom,msm-audio-apr/qcom,q6core-audio\n");

	for (i = 0; i < 11; i++) {
		add_sscrpcd();
		snprintf(b, sizeof(b),
			 "FX3E5D9 q6core_child_enter name=%s\n", child_path[i]);
		add_ckp(b);
		add_ckp(child_info[i]);
		if (i < 10) {
			snprintf(b, sizeof(b),
				 "FX3E5D9 q6core_child_exit name=%s dev=1 rc=0\n",
				 child_path[i]);
			add_ckp(b);
		}
	}

	add_sscrpcd();
	add_ckp("[  118.105001] WARNING: CPU: 4 PID: 176 at drivers/pinctrl/qcom/pinctrl-msm.c:1234 msm_pinctrl_irq_handler+0x1a0/0x2c0\n");
	add_ckp("[  118.105002] Modules linked in: q6_dlkm pinctrl_lpi_dlkm pinctrl_wcd_dlkm\n");
	add_ckp("[  118.105003] CPU: 4 PID: 176 Comm: kworker/u16:5 Tainted: G        W  O 5.15.197-o-g5f6c469e916c-dirty #1\n");
	add_ckp("[  118.105004] Hardware name: Qualcomm Technologies, Inc. Kona MTP\n");
	add_ckp("[  118.105005] pc : msm_pinctrl_irq_handler+0x1a0/0x2c0 [pinctrl_msm]\n");
	add_ckp("[  118.105006] lr : msm_pinctrl_irq_handler+0x9c/0x2c0 [pinctrl_msm]\n");
	add_ckp("[  118.105007] sp : ffffffc0123abc40\n");
	add_ckp("[  118.105008] Call trace:\n");
	add_ckp("[  118.105009]  msm_pinctrl_irq_handler+0x1a0/0x2c0\n");
	add_ckp("[  118.105010]  __handle_irq_event_percpu+0x88/0x1c0\n");
	add_ckp("[  118.105011]  handle_irq_event+0x74/0x120\n");
	add_ckp("[  118.105012]  handle_fasteoi_irq+0x110/0x1a0\n");
	add_ckp("[  118.105013] Code: aa1e03e0 f9400001 b4000041 94000000 (d4210000)\n");
	add_ckp("[  118.105014] SError: asynchronous external abort on read\n");
	add_ckp("[  118.105015] CFI: type mismatch at pc ffffffc008123456\n");
	add_ckp("[  118.105016] ---[ end trace 0000000000000000 ]---\n");

	while (rd_count - flood_count < SYNTH_TOTAL)
		add_sscrpcd();

	if (rd_count - flood_count != SYNTH_TOTAL) {
		fprintf(stderr, "synthetic stream is %zu lines, expected %d\n",
			rd_count - flood_count, SYNTH_TOTAL);
		exit(1);
	}

	/* Literal 520-block sscrpcd dev_open flood after the fault sequence:
	 * all of it is filtered, so the 64-slot ring cannot churn the child
	 * and fault evidence recovered above.  46 lines x ~86 B ~= 4 KiB. */
	for (i = 0; i < (size_t)SYNTH_BLOCKS * SSCRPCD_PER_BLOCK; i++)
		add_sscrpcd();
}

int main(int argc, char **argv)
{
	static const char *heartbeats[] = {
		"FX3SEL hb n=201 c=1 dt=102404 ph=c:exit sb=erofs it=0 pr=408 st=192 nD=0 t1stk=__switch_to<do_epoll_wait<...\n",
		"FX3SEL hb n=202 c=1 dt=102908 ph=c:exit sb=erofs it=0 pr=408 st=192 nD=0 t1stk=__switch_to<do_epoll_wait<...\n",
		"FX3SEL hb n=203 c=1 dt=103412 ph=c:exit sb=erofs it=0 pr=408 st=192 nD=0 t1stk=__switch_to<do_epoll_wait<...\n",
	};
	const char *out_raw, *out_expected;
	FILE *f;
	size_t i, flood_count;
	u32 expected_seq;

	if (argc < 4) {
		fprintf(stderr, "usage: %s <flood1> [flood2] <out.raw> <expected.txt>\n",
			argv[0]);
		return 2;
	}
	out_raw = argv[argc - 2];
	out_expected = argv[argc - 1];

	fake_disk = calloc(1, FAKE_DISK_SIZE);
	if (!fake_disk)
		die("calloc fake disk");

	/* 1. Recorded flood. */
	for (i = 1; i < (size_t)argc - 2; i++)
		load_lines(argv[i]);
	/* Replayed START tail (non-heartbeat, non-sscrpcd): the v2.7 filter
	 * must retain these while dropping the recorded sscrpcd dev_open
	 * storm, and they seed the checkpoint ring for the wrap test. */
	add_line("FX3E5D9 audio_pd_up state=536870911 gen=0 origin=indication\n");
	add_line("FX3E5D9 apr_allow reason=remote-up hold=0 gen=0\n");
	add_line("FX3E5D9 pdr_uninit_ignored service=avs/audio state=0x7fffffff\n");
	add_line("FX3E5D9 pdr_state UP ispdup=1 origin=indication\n");
	add_line("FX3E5D9 glink_announce_done lcid=3 rcid=6\n");
	add_line("FX3SEL E5D9V22 t_ms=29160 rproc_start rc=0 state=running\n");
	add_line("FX3E5D9 child_bind svc_id=4 q6afe rc=0\n");
	add_line("FX3E5D9 child_bind svc_id=7 q6asm rc=0\n");
	add_line("FX3E5D9 child_bind svc_id=13 q6lsm rc=0\n");
	add_line("FX3E5D9 audio_pd_up_sender_mismatch gen=0\n");
	flood_count = rd_count;

	disk_fd = 9;
	disk_opened = 1;
	boot_magic = 0x4658334534460001ULL;
	disk_next_seq = oldest_valid_seq();

	run_queue();

	if (!disk_frozen)
		die("main ring did not freeze");
	if (disk_blocks_written != DISK_BLOCK_COUNT)
		die("main ring blocks_written != 445");
	if (disk_next_seq >= mem_next_seq)
		die("main ring unexpectedly drained after freeze");
	printf("FLOOD lines=%zu acks; MAIN blocks_written=%llu frozen=%d lost=%llu ckp_seq=%u\n",
	       flood_count, (unsigned long long)disk_blocks_written, disk_frozen,
	       (unsigned long long)lost_count, ckp_seq);
	if (ckp_seq == 0)
		die("no checkpoint records after the flood");

	/* 2. Synthetic 520-record populate stream, main ring still frozen. */
	host_ms = 117000;
	add_synthetic(flood_count);
	expected_seq = ckp_seq;
	run_queue();

	for (i = 0; i < sizeof(heartbeats) / sizeof(heartbeats[0]); i++) {
		host_ms += 2500;
		add_line(heartbeats[i]);
	}
	run_queue();
	host_ms += 6000;
	persist_heartbeat((const u8 *)0, 0);

	/* 3. Interrupt the final checkpoint write: header-only short pwrite.
	 * The torn slot is the uncommitted tail; all earlier checkpoint
	 * sequence numbers stay contiguous. */
	torn_off = (long)ckp_page_off(ckp_seq);
	persist_checkpoint((const u8 *)"FX3E5D9 capture_tail marker=interrupted_write\n",
			   (u32)strlen("FX3E5D9 capture_tail marker=interrupted_write\n"));
	if (!torn_done)
		die("torn checkpoint write was not injected");
	host_ms += 6000;
	persist_heartbeat((const u8 *)0, 0);
	if (ckp_write_errors != 1)
		die("ckp_write_errors != 1");
	if (hb_last_write_ms == 0 || hb_seq == 0)
		die("independent heartbeat never written");
	if (disk_blocks_written != DISK_BLOCK_COUNT)
		die("main ring moved after freeze");
	printf("SYNTH ckp_seq=%u written=%u errors=%u hb_seq=%u hb_ms=%llu fsync=%lu short_writes=%lu\n",
	       ckp_seq, ckp_written, ckp_write_errors, hb_seq,
	       (unsigned long long)hb_last_write_ms, fsync_count,
	       short_write_count);
	printf("SSCRPCD lines=%u synth_total=%d synth_blocks=%d CKP expected=%zu seq_before_synth=%u\n",
	       sscrpcd_added, SYNTH_TOTAL, SYNTH_BLOCKS, expected_count, expected_seq);
	if (expected_count >= CKP_SLOT_COUNT)
		die("expected checkpoint lines do not fit the 64-slot ring");

	f = fopen(out_raw, "wb");
	if (!f)
		die("open raw output");
	if (fwrite(fake_disk, 1, FAKE_DISK_SIZE, f) != FAKE_DISK_SIZE)
		die("short raw write");
	fclose(f);

	f = fopen(out_expected, "wb");
	if (!f)
		die("open expected output");
	for (i = 0; i < expected_count; i++)
		fprintf(f, "%s", expected_lines[i]);
	for (i = 0; i < sizeof(heartbeats) / sizeof(heartbeats[0]); i++)
		fprintf(f, "HB %s", heartbeats[i]);
	fclose(f);

	{
		char meta_path[4096];
		snprintf(meta_path, sizeof(meta_path), "%s.meta", out_expected);
		f = fopen(meta_path, "w");
		if (!f)
			die("open meta output");
		fprintf(f, "flood_lines=%zu\nsynth_total=%d\nsynth_blocks=%d\n"
			"sscrpcd_lines=%u\ncheckpoint_expected=%zu\n",
			flood_count, SYNTH_TOTAL, SYNTH_BLOCKS,
			sscrpcd_added, expected_count);
		fclose(f);
	}

	printf("HOST TEST PASS: raw=%s expected=%s\n", out_raw, out_expected);
	return 0;
}

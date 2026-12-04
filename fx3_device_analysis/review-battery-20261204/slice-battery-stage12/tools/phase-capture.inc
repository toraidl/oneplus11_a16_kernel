/* FastRPC records are classified before all retention paths. */
struct retry_family {
	const char *name;
	const char *tag;
	u64 total;
	u64 dropped;
	u64 previous_total;
	u64 previous_dropped;
	/* Linux errno space, indexed by magnitude. */
	u64 seen_errno[4096 / 64];
};

static struct retry_family retry_families[] = {
	{ .name = "dev_open", .tag = "FX3E5BQ dev_open " },
	{ .name = "session_alloc", .tag = "FX3E5BQ session_alloc " },
	{ .name = "pg_tx", .tag = "FX3E5BV pg_tx " },
	{ .name = "pg_rx", .tag = "FX3E5BV pg_rx " },
	{ .name = "pg_wait_enter", .tag = "FX3E5BV pg_wait_enter " },
	{ .name = "pg_wait_done", .tag = "FX3E5BV pg_wait_done " },
	{ .name = "init_enter", .tag = "FX3E5BQ init_enter " },
	{ .name = "attach_done", .tag = "FX3E5BQ attach_done " },
	{ .name = "init_done", .tag = "FX3E5BQ init_done " },
	{ .name = "channel_open_enter", .tag = "FX3E5BQ channel_open_enter " },
	{ .name = "channel_open_done", .tag = "FX3E5BQ channel_open_done " },
	{ .name = "fastrpc_get_info", .tag = "fastrpc_get_info:" },
};
#define RETRY_FAMILIES (sizeof(retry_families) / sizeof(retry_families[0]))

static int contains_str(const u8 *buf, u32 len, const char *str)
{
	return contains_tag(buf, len, str, slen(str));
}

static int starts_with(const u8 *buf, u32 len, const char *str)
{
	u32 n = slen(str);
	return len >= n && contains_tag(buf, n, str, n);
}

static int first_line_end(u8 c)
{
	return c == '\n' || c == '\r' || !c;
}

static u32 text_u32(const u8 *buf, u32 len, const char *field)
{
	u32 i, size = slen(field);

	for (i = 0; i + size < len; i++) {
		u32 n = 0, j;

		if (!starts_with(buf + i, len - i, field))
			continue;
		for (j = i + size; j < len && buf[j] >= '0' && buf[j] <= '9'; j++) {
			if (n > 429496728U)
				return 0;
			n = n * 10 + (buf[j] - '0');
		}
		return n;
	}
	return 0;
}

static u8 lower_ascii(u8 c)
{
	return c >= 'A' && c <= 'Z' ? c + ('a' - 'A') : c;
}

static int protected_kmsg(const u8 *buf, u32 len)
{
	static const char *const words[] = {
		"phase_", "ssr", "iommu", "oops", "panic", "call trace",
		"watchdog", "shutdown", "stack:", "backtrace:", "bug:",
		"warning:", "serror", "cfi failure", "unable to handle",
		"internal error:", "blocked for more than", "soft lockup",
		"hard lockup", "pc :", "lr :", "pstate:",
	};
	u32 i, j;

	for (i = 0; i < len && !first_line_end(buf[i]); i++) {
		u8 first = lower_ascii(buf[i]);

		for (j = 0; j < sizeof(words) / sizeof(words[0]); j++) {
			const char *word = words[j];
			u32 k = 1;

			if (first != (u8)word[0])
				continue;
			while (word[k] && i + k < len &&
			       lower_ascii(buf[i + k]) == (u8)word[k])
				k++;
			if (!word[k])
				return 1;
		}
	}
	return 0;
}

static int note_retry_errno(struct retry_family *family, const u8 *buf, u32 len)
{
	static const char *const fields[] = {
		"rc", "ret", "err", "error", "retval", "invoke_rc", "errno", "status",
	};
	u32 i, j;
	int keep = 0;

	for (i = 0; i < len; i++) {
		if (i && buf[i - 1] != ' ' && buf[i - 1] != ':' &&
		    buf[i - 1] != '\t')
			continue;
		for (j = 0; j < sizeof(fields) / sizeof(fields[0]); j++) {
			u32 n = slen(fields[j]), k = i + n, value = 0;
			u64 bit;

			if (k + 1 >= len || buf[k] != '=' ||
			    !starts_with(buf + i, len - i, fields[j]))
				continue;
			k++;
			if (buf[k] == '-')
				k++;
			else if (j == 6 && buf[k] == '+')
				k++;
			else if (j != 6)
				break;
			if (k == len || buf[k] < '0' || buf[k] > '9')
				return 1; /* Keep unfamiliar error encodings. */
			for (; k < len && buf[k] >= '0' && buf[k] <= '9'; k++) {
				value = value * 10 + (buf[k] - '0');
				if (value > 4095)
					return 1;
			}
			if (!value)
				break;
			bit = 1ULL << (value % 64);
			if (!(family->seen_errno[value / 64] & bit))
				keep = 1;
			family->seen_errno[value / 64] |= bit;
			break;
		}
	}
	return keep;
}

/* 0: collapse, 1: ordinary record, 2: keep in all retention paths. */
static int retry_admission(const u8 *buf, u32 len)
{
	u32 i, text = 0, end;
	int protected;

	while (text < len && buf[text] != ';' && !first_line_end(buf[text]))
		text++;
	if (text == len || buf[text++] != ';')
		return protected_kmsg(buf, len) ? 2 : 1;
	end = text;
	while (end < len && !first_line_end(buf[end]))
		end++;
	buf += text;
	len = end - text;
	protected = protected_kmsg(buf, len);
	if (!contains_str(buf, len, "FX3E5B") &&
	    !contains_str(buf, len, "fastrpc_get_info:"))
		return protected ? 2 : 1;
	for (i = 0; i < RETRY_FAMILIES; i++) {
		struct retry_family *family = &retry_families[i];
		int new_errno;

		if (!contains_str(buf, len, family->tag))
			continue;
		family->total++;
		new_errno = note_retry_errno(family, buf, len);
		if (protected || new_errno || family->total == 1)
			return 2;
		family->dropped++;
		return 0;
	}
	return protected ? 2 : 1;
}

static void durable_event_observe(const u8 *buf, u32 len);

static void emit_checkpoint_record(const char *buf, u32 len)
{
	append_mem_record(RECF_CONTROL, buf, len);
	durable_event_observe((const u8 *)buf, len);
	persist_checkpoint((const u8 *)buf, len);
}

static u64 logger_tick_ms;
static int logger_tick_seen;

static void logger_tick(u64 now)
{
	char buf[640];
	u32 pos = 0, i;

	if (logger_tick_seen && now - logger_tick_ms < 10000)
		return;
	logger_tick_seen = 1;
	logger_tick_ms = now;
	sappend(buf, &pos, sizeof(buf), "FX3ST4 retry_counts t_ms=");
	append_u64(buf, &pos, sizeof(buf), now);
	sappend(buf, &pos, sizeof(buf), " window_ms=10000 seen/dropped");
	for (i = 0; i < RETRY_FAMILIES; i++) {
		sappend(buf, &pos, sizeof(buf), " ");
		sappend(buf, &pos, sizeof(buf), retry_families[i].name);
		sappend(buf, &pos, sizeof(buf), "=");
		append_u64(buf, &pos, sizeof(buf),
			   retry_families[i].total - retry_families[i].previous_total);
		sappend(buf, &pos, sizeof(buf), "/");
		append_u64(buf, &pos, sizeof(buf),
			   retry_families[i].dropped - retry_families[i].previous_dropped);
		retry_families[i].previous_total = retry_families[i].total;
		retry_families[i].previous_dropped = retry_families[i].dropped;
	}
	sappend(buf, &pos, sizeof(buf), " kmsg_epipe=");
	append_u64(buf, &pos, sizeof(buf), kmsg_epipe_count);
	sappend(buf, &pos, sizeof(buf), " kmsg_seq_gaps=");
	append_u64(buf, &pos, sizeof(buf), kmsg_seq_gap_events);
	sappend(buf, &pos, sizeof(buf), " kmsg_seq_gap_records=");
	append_u64(buf, &pos, sizeof(buf), kmsg_seq_gap_records);
	sappend(buf, &pos, sizeof(buf), " disk_ring_wraps=");
	append_u64(buf, &pos, sizeof(buf), disk_ring_wrap_count);
	sappend(buf, &pos, sizeof(buf), " ring_lost_records=");
	append_u64(buf, &pos, sizeof(buf), disk_ring_overrun_records);
	sappend(buf, &pos, sizeof(buf), "\n");
	emit_checkpoint_record(buf, pos);
}

struct phase_kind {
	const char *name;
	const char *enter;
	const char *exit;
};

static const struct phase_kind phase_kinds[] = {
	{ "outer_populate", "FX3V211 phase_outer_populate_enter",
			    "FX3V211 phase_outer_populate_return" },
	{ "bolero", "FX3V211 phase_bolero_entry", "FX3V211 phase_bolero_return" },
	{ "swr_clock", "FX3V211 phase_swr_clock_req stage=enter",
		       "FX3V211 phase_swr_clock_req stage=return" },
	{ "swr_first_reg", "FX3V211 phase_swr_first_reg_access stage=enter",
			   "FX3V211 phase_swr_first_reg_access stage=return" },
	{ "child_create", "FX3V211 phase_child_create ",
			  "FX3V211 phase_child_created " },
	{ "q6core_child", "FX3E5D9 q6core_child_enter", "FX3E5D9 q6core_child_exit" },
};
#define PHASE_SLOTS 24U
#define PHASE_LIMIT_MS 8000U
#define PHASE_STACK_LIMIT 4U

struct pending_phase {
	u32 kind;
	u32 tid;
	u64 start_ms;
	int active;
	int reported;
};

static struct pending_phase pending_phases[PHASE_SLOTS];
#ifndef FX3_HOST_TEST
#define FX3_CLONE_PARENT 0x00008000
static unsigned phase_stack_attempts;
#endif

static void phase_observe(const u8 *buf, u32 len)
{
	u32 text = 0, i, slot, tid;

	while (text < len && buf[text] != ';' && !first_line_end(buf[text]))
		text++;
	if (text == len || buf[text] != ';')
		return;
	tid = text_u32(buf, text, "caller=T");
	if (!tid)
		return;

	for (i = 0; i < sizeof(phase_kinds) / sizeof(phase_kinds[0]); i++) {
		const struct phase_kind *kind = &phase_kinds[i];
		int enter = contains_str(buf + text + 1, len - text - 1, kind->enter);
		u32 free_slot = PHASE_SLOTS;

		if (!enter && !contains_str(buf + text + 1, len - text - 1, kind->exit))
			continue;
		for (slot = 0; slot < PHASE_SLOTS; slot++) {
			struct pending_phase *phase = &pending_phases[slot];

			if (phase->active && phase->kind == i && phase->tid == tid) {
				if (!enter)
					phase->active = 0;
				return;
			}
			if (!phase->active && free_slot == PHASE_SLOTS)
				free_slot = slot;
		}
		if (enter && free_slot < PHASE_SLOTS)
			pending_phases[free_slot] = (struct pending_phase) {
				.kind = i, .tid = tid, .start_ms = now_ms(), .active = 1,
			};
		return;
	}
}

#ifndef FX3_HOST_TEST
/* A stuck procfs read must not stall the reserve writer. PID 1 reaps this child. */
static void phase_stack_child(u32 tid)
{
	char path[64], stack[2048], line[288];
	u32 p = 0, start, end, lines = 0;
	long fd, n;

	sappend(path, &p, sizeof(path), "/proc/");
	append_u64(path, &p, sizeof(path), tid);
	sappend(path, &p, sizeof(path), "/stack");
	fd = sc4(SYS_openat, AT_FDCWD, (long)path, O_RDONLY | O_NONBLOCK | O_CLOEXEC, 0);
	n = fd < 0 ? fd : sc3(SYS_read, fd, (long)stack, sizeof(stack));
	if (fd >= 0)
		sys_close(fd);
	if (n <= 0) {
		p = 0;
		sappend(line, &p, sizeof(line), "<6>FX3V211 phase_stack tid=");
		append_u64(line, &p, sizeof(line), tid);
		sappend(line, &p, sizeof(line), " read_rc=");
		append_s64(line, &p, sizeof(line), n);
		sappend(line, &p, sizeof(line), "\n");
		(void)sc3(SYS_write, kmsg_write_fd, (long)line, p);
	}
	for (start = 0; n > 0 && start < (u32)n && lines < 16; start = end + 1, lines++) {
		u32 j;

		p = 0;
		sappend(line, &p, sizeof(line), "<6>FX3V211 phase_stack tid=");
		append_u64(line, &p, sizeof(line), tid);
		sappend(line, &p, sizeof(line), " ");
		for (end = start; end < (u32)n && stack[end] != '\n'; end++)
			;
		for (j = start; j < end && p + 1 < sizeof(line); j++)
			line[p++] = stack[j];
		line[p++] = '\n';
		(void)sc3(SYS_write, kmsg_write_fd, (long)line, p);
	}
	(void)sc1(SYS_exit, 0);
	for (;;)
		;
}
#endif

static void phase_poll(u64 now)
{
	u32 i;

	for (i = 0; i < PHASE_SLOTS; i++) {
		struct pending_phase *phase = &pending_phases[i];
		char line[160];
		u32 pos = 0;

		if (!phase->active || phase->reported || now - phase->start_ms <= PHASE_LIMIT_MS)
			continue;
		phase->reported = 1;
		sappend(line, &pos, sizeof(line), "FX3V211 phase_stall phase=");
		sappend(line, &pos, sizeof(line), phase_kinds[phase->kind].name);
		sappend(line, &pos, sizeof(line), " t_ms=");
		append_u64(line, &pos, sizeof(line), now);
		sappend(line, &pos, sizeof(line), " tid=");
		append_u64(line, &pos, sizeof(line), phase->tid);
		sappend(line, &pos, sizeof(line), "\n");
		emit_checkpoint_record(line, pos);
#ifndef FX3_HOST_TEST
		if (kmsg_write_fd >= 0 && phase_stack_attempts < PHASE_STACK_LIMIT) {
			long pid;

			phase_stack_attempts++;
			pid = sc5(SYS_clone, FX3_CLONE_PARENT | SIGCHLD, 0, 0, 0, 0);
			if (pid == 0)
				phase_stack_child(phase->tid);
			if (pid < 0)
				emit_event("PHASE_STACK_CLONE", pid, 0, phase->tid, RECF_ERROR);
		}
#endif
	}
}

/*
 * Dedicated write-once durable event table (EVN_SLOT_COUNT fixed slots).
 * Each slot records the first matching occurrence per boot directly to its own
 * FX3EVN01 page outside both the main ring and the 64-slot FX3CKP01 ring.
 */
struct durable_event_rule {
	u32 slot;
	const char *pattern;
};

static const struct durable_event_rule durable_event_rules[] = {
	{ 0,  "FX3V211 phase_outer_populate_enter" },
	{ 1,  "FX3V211 phase_outer_populate_return" },
	{ 2,  "FX3E5D9 populate_return" },
	{ 3,  "FX3E5D9 q6core_nested_populate_return" },
	{ 4,  "FX3V211 phase_bolero_held" },
	{ 5,  "FX3V211 phase_gate_armed" },
	{ 6,  "FX3V211 phase_release_deferred" },
	{ 7,  "FX3V211 phase_release_requested" },
	{ 8,  "FX3V211 phase_release_done" },
	{ 9,  "FX3V211 phase_gate_open" },
	{ 10, "FX3V211 phase_bolero_queue" },
	{ 11, "FX3V211 phase_bolero_entry" },
	{ 12, "FX3V211 phase_bolero_return" },
	{ 13, "FX3V211 phase_populate_done" },
	{ 14, "FX3V211 phase_macro_registered id=0" },
	{ 15, "FX3V211 phase_macro_registered id=1" },
	{ 16, "FX3V211 phase_macro_registered id=2" },
	{ 17, "FX3V211 phase_macro_registered id=3" },
	/* Dedicated wsa_swr_ctrl slots checked before generic SWR slots 18..21. */
	{ 60, "FX3V211 phase_swr_clock_req stage=enter dev=wsa_swr_ctrl" },
	{ 61, "FX3V211 phase_swr_clock_req stage=return dev=wsa_swr_ctrl" },
	{ 62, "FX3V211 phase_swr_first_reg_access stage=enter dev=wsa_swr_ctrl" },
	{ 63, "FX3V211 phase_swr_first_reg_access stage=return dev=wsa_swr_ctrl" },
	{ 18, "FX3V211 phase_swr_clock_req stage=enter" },
	{ 19, "FX3V211 phase_swr_clock_req stage=return" },
	{ 20, "FX3V211 phase_swr_first_reg_access stage=enter" },
	{ 21, "FX3V211 phase_swr_first_reg_access stage=return" },
	{ 22, "FX3V211 phase_swr_ahb_status" },
	{ 23, "FX3V211 phase_stall" },
	{ 23, "FX3V211 phase_swr_probe_error" },
	{ 23, "FX3V211 phase_outer_probe_error" },
	{ 24, "FX3V211 phase_bolero_codec_reg_enter" },
	{ 25, "FX3V211 phase_bolero_ver_read_enter" },
	{ 26, "FX3V211 phase_macro_init_enter id=0" },
	{ 27, "FX3V211 phase_macro_init_enter id=1" },
	{ 28, "FX3V211 phase_macro_init_enter id=2" },
	{ 29, "FX3V211 phase_macro_init_enter id=3" },
	{ 30, "FX3V211 phase_bolero_audio_vote_enter" },
	{ 31, "FX3V211 phase_swr_clk_guard" },
	{ 32, "FX3V211 phase_clock_first_request" },
	{ 33, "FX3V211 phase_component_reg_pre" },
	{ 34, "FX3V211 phase_soc_codec_probe_entry" },
	{ 35, "FX3V211 phase_regmap_init_done" },
	{ 36, "FX3V211 phase_component_reg_post" },
	{ 37, "FX3V211 phase_child_work_entry id=tx" },
	{ 38, "FX3V211 phase_child_work_return id=tx" },
	{ 39, "FX3V211 phase_child_work_entry id=rx" },
	{ 40, "FX3V211 phase_child_work_return id=rx" },
	{ 41, "FX3V211 phase_child_work_entry id=wsa" },
	{ 42, "FX3V211 phase_child_work_return id=wsa" },
	{ 43, "FX3V211 phase_child_create name=tx_swr_ctrl" },
	{ 44, "FX3V211 phase_child_created name=tx_swr_ctrl" },
	{ 45, "FX3V211 phase_child_create name=rx_swr_ctrl" },
	{ 46, "FX3V211 phase_child_created name=rx_swr_ctrl" },
	{ 47, "FX3V211 phase_child_create name=wsa_swr_ctrl" },
	{ 48, "FX3V211 phase_child_created name=wsa_swr_ctrl" },
	{ 49, "FX3V211 phase_swrm_probe_enter dev=tx_swr_ctrl" },
	{ 50, "FX3V211 phase_swrm_probe_exit dev=tx_swr_ctrl" },
	{ 51, "FX3V211 phase_swrm_probe_enter dev=rx_swr_ctrl" },
	{ 52, "FX3V211 phase_swrm_probe_exit dev=rx_swr_ctrl" },
	{ 53, "FX3V211 phase_swrm_probe_enter dev=wsa_swr_ctrl" },
	{ 54, "FX3V211 phase_swrm_probe_exit dev=wsa_swr_ctrl" },
	{ 55, "FX3V211 phase_wcd938x_probe_enter" },
	{ 56, "FX3V211 phase_wcd938x_probe_exit" },
	{ 57, "FX3V211 phase_wcd938x_bind_enter" },
	{ 58, "FX3V211 phase_wcd938x_bind_exit" },
	{ 59, "FX3V211 phase_child_work_stall" },
	{ 64, "FX3V211 phase_child_create_skipped name=wsa_swr_ctrl" },
	{ 65, "FX3V211 phase_kona_probe_enter" },
	{ 66, "FX3V211 phase_kona_dailinks_done" },
	{ 67, "FX3V211 phase_kona_skip_link link=ext_disp" },
	{ 68, "FX3V211 phase_kona_skip_link link=wcn_bt" },
	{ 69, "FX3V211 phase_kona_of_parse_done" },
	{ 70, "FX3V211 phase_kona_register_card_defer" },
	{ 71, "FX3V211 phase_kona_register_card_ok" },
	{ 72, "FX3V211 phase_kona_probe_error" },
	{ 73, "FX3V211 phase_kona_probe_ok" },
	{ 74, "FX3V211 phase_kona_defer_missing" },
	{ 75, " watchdog_config deadline_s=" },
};

static void durable_event_observe(const u8 *buf, u32 len)
{
	u32 i;

	for (i = 0; i < sizeof(durable_event_rules) / sizeof(durable_event_rules[0]); i++) {
		if (contains_str(buf, len, durable_event_rules[i].pattern)) {
			record_durable_event(durable_event_rules[i].slot, buf, len);
			return;
		}
	}
}

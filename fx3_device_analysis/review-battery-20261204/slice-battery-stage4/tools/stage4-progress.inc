/* Included by the wrapper's reserve5 logger. PID 1 still execs /init.stock. */
#define PROGRESS_INTERVAL_MS 5000ULL
#define LAST_KNOWN_INTERVAL_MS 2000ULL
#define PROGRESS_TIMEOUT_MS 4000ULL
#define PROGRESS_PROBE_CAP 1700U

static long progress_pid;
static int progress_request = -1;
static int progress_request_guard = -1;
static int progress_fd = -1;
static u64 progress_start_ms;
static u64 progress_next_ms;
static u64 progress_sample;
static char progress_probe[PROGRESS_PROBE_CAP];
static u32 progress_probe_len;
/* Pending tracks one request until its frame terminator arrives. Active
 * tracks whether that result still belongs to the current capture tick. */
static int progress_pending;
static int progress_active;
static long progress_helper_errno;
static char latest_progress[PROGRESS_RECORD_CAP];
static u32 latest_progress_len;

static void emit_progress(u64 now, const char *status)
{
	static int first_progress;
	static int completed_progress;
	static const char progress_tag[] = "FX3ST4 boot_progress";
	char record[PROGRESS_RECORD_CAP], marker[121];
	u32 pos = 0, n = 0;

	sappend(record, &pos, sizeof(record), progress_tag);
	sappend(record, &pos, sizeof(record), " sample=");
	append_u64(record, &pos, sizeof(record), progress_sample);
	sappend(record, &pos, sizeof(record), " t_ms=");
	append_u64(record, &pos, sizeof(record), progress_start_ms);
	sappend(record, &pos, sizeof(record), " end_ms=");
	append_u64(record, &pos, sizeof(record), now);
	sappend(record, &pos, sizeof(record), " probe=");
	sappend(record, &pos, sizeof(record), status);
	if (progress_helper_errno < 0) {
		sappend(record, &pos, sizeof(record), " helper_errno=");
		append_s64(record, &pos, sizeof(record), -progress_helper_errno);
	}
	/* Accept complete fields from a timed-out probe and trim a partial field. */
	if (progress_probe_len) {
		u32 end = progress_probe_len;

		if (status[0] != 'o' || status[1] != 'k')
			while (end && progress_probe[end - 1] != ' ')
				end--;
		for (u32 i = 0; i < end && pos < sizeof(record) - 1; i++)
			record[pos++] = progress_probe[i];
	}
	while (last_audio_marker[n] && n + 1 < sizeof(marker)) {
		marker[n] = last_audio_marker[n];
		n++;
	}
	marker[n] = 0;
	sappend(record, &pos, sizeof(record), " last_audio_marker=");
	sappend(record, &pos, sizeof(record), marker);
	sappend(record, &pos, sizeof(record), "\n");
	append_mem_record(RECF_CONTROL, record, pos);
	if (!first_progress) {
		first_progress = 1;
		record_durable_event(76, (const u8 *)record, pos);
	}
	if (!completed_progress &&
	    contains_str((const u8 *)record, pos, " boot_completed=1 ")) {
		completed_progress = 1;
		record_durable_event(77, (const u8 *)record, pos);
	}
	write_checkpoint((const u8 *)record, pos, 1);
	latest_progress_len = pos - (sizeof(progress_tag) - 1);
	cmem(latest_progress, record + sizeof(progress_tag) - 1, latest_progress_len);
	progress_sample++;
}

/* Independent of command completion and the five-second checkpoint lane. */
static void last_known_poll(u64 now)
{
	static u64 next_ms;
	u32 pos = 0;
	char record[EVN_CACHE_CAP];

	if (now < next_ms)
		return;
	next_ms = now + LAST_KNOWN_INTERVAL_MS;
	sappend(record, &pos, sizeof(record), "FX3ST4 last_known t_ms=");
	append_u64(record, &pos, sizeof(record), now);
	sappend(record, &pos, sizeof(record), " kmsg_count=");
	append_u64(record, &pos, sizeof(record), kmsg_context_count);
	sappend(record, &pos, sizeof(record), "\n");
	for (u32 i = 0; i < kmsg_context_count; i++) {
		u32 idx = (kmsg_context_next + KMSG_CONTEXT_LINES -
			   kmsg_context_count + i) % KMSG_CONTEXT_LINES;

		sappend(record, &pos, sizeof(record), "kmsg_us=");
		append_u64(record, &pos, sizeof(record), kmsg_context[idx].timestamp_us);
		sappend(record, &pos, sizeof(record), " ");
		sappend(record, &pos, sizeof(record), kmsg_context[idx].message);
		sappend(record, &pos, sizeof(record), "\n");
	}
	sappend(record, &pos, sizeof(record), "last_progress");
	if (latest_progress_len) {
		for (u32 i = 0; i < latest_progress_len && pos < sizeof(record); i++)
			record[pos++] = latest_progress[i];
	} else {
		sappend(record, &pos, sizeof(record), "=none\n");
	}
	persist_last_known((const u8 *)record, pos);
}

static void start_progress_worker(long nsfd)
{
	long fd = sc4(SYS_openat, AT_FDCWD, (long)"/fx3-stage4-probe",
		      O_RDONLY | O_CLOEXEC | O_NOFOLLOW, 0);
	int request[2], response[2];

	progress_helper_errno = fd < 0 ? fd : 0;
	if (fd < 0)
		return;
	progress_helper_errno = sc3(SYS_pipe2, (long)request, O_NONBLOCK | O_CLOEXEC, 0);
	if (progress_helper_errno < 0)
		goto close_exe;
	progress_helper_errno = sc3(SYS_pipe2, (long)response, O_NONBLOCK | O_CLOEXEC, 0);
	if (progress_helper_errno < 0) {
		sys_close(request[0]);
		sys_close(request[1]);
		goto close_exe;
	}
	progress_pid = sc5(SYS_clone, SIGCHLD, 0, 0, 0, 0);
	if (!progress_pid) {
		char ns_arg[24];
		char *argv[] = { (char *)"/fx3-stage4-probe", ns_arg, 0 };
		char *envp[] = { (char *)"PATH=/system/bin", 0 };
		u32 pos = 0;
		long rc;

		sys_close(request[1]);
		sys_close(response[0]);
		if (nsfd >= 0) {
			rc = sc3(SYS_fcntl, nsfd, 2 /* F_SETFD */, 0);
			if (rc < 0)
				nsfd = rc;
		}
		append_s64(ns_arg, &pos, sizeof(ns_arg), nsfd);
		ns_arg[pos] = 0;
		rc = sc3(SYS_dup3, request[0], 0, 0);
		if (rc == 0)
			rc = sc3(SYS_dup3, response[1], 1, 0);
		if (rc == 1)
			rc = sc5(SYS_execveat, fd, (long)"", (long)argv, (long)envp,
				 AT_EMPTY_PATH);
		/* The helper's handshake is one signed errno, followed by samples. */
		(void)sc3(SYS_write, response[1], (long)&rc, sizeof(rc));
		sc1(SYS_exit, 1);
	}
	sys_close(response[1]);
	if (progress_pid > 0) {
		/* Keep a read reference so a failed helper can never send SIGPIPE
		 * to the logger on a racing request write. Both ends close on exit. */
		progress_request = request[1];
		progress_request_guard = request[0];
		progress_fd = response[0];
	} else {
		progress_helper_errno = progress_pid;
		sys_close(request[0]);
		sys_close(request[1]);
		sys_close(response[0]);
	}
close_exe:
	sys_close(fd);
}

static void progress_poll(u64 now)
{
	static int hello_seen;
	if (progress_fd >= 0) {
		char chunk[256];
		long n;

		if (!hello_seen) {
			long hello = 0;
			n = sc3(SYS_read, progress_fd, (long)&hello, sizeof(hello));
			if (n != -EAGAIN && n != -EINTR) {
				hello_seen = 1;
				progress_helper_errno = n == sizeof(hello) ? hello : n < 0 ? n : -EIO;
				if (progress_helper_errno < 0) {
					sys_close(progress_request);
					sys_close(progress_request_guard);
					sys_close(progress_fd);
					progress_fd = progress_request = -1;
				}
			}
		}
		n = progress_fd < 0 || !hello_seen ? -EAGAIN :
			sc3(SYS_read, progress_fd, (long)chunk, sizeof(chunk));
		if (n > 0) {
			for (long i = 0; i < n; i++) {
				if (chunk[i] == '\n') {
					if (progress_active)
						emit_progress(now, "ok");
					progress_active = progress_pending = 0;
					break;
				}
				if (!progress_active)
					continue;
				if (progress_probe_len == sizeof(progress_probe)) {
					emit_progress(now, "output_limit");
					progress_active = 0;
					continue;
				}
				progress_probe[progress_probe_len++] = chunk[i];
			}
		} else if (!n || (n != -EAGAIN && n != -EINTR)) {
			sys_close(progress_fd);
			sys_close(progress_request);
			sys_close(progress_request_guard);
			progress_fd = progress_request = -1;
			progress_helper_errno = n < 0 ? n : -EPIPE;
			if (progress_active)
				emit_progress(now, "probe_exit");
			progress_active = progress_pending = 0;
		}
	}
	if (progress_pid > 0 &&
	    sc4(SYS_wait4, progress_pid, 0, 1 /* WNOHANG */, 0) == progress_pid)
		progress_pid = 0;
	if (progress_active && now - progress_start_ms >= PROGRESS_TIMEOUT_MS) {
		emit_progress(now, "timeout");
		progress_active = 0;
	}
	if (now < progress_next_ms || progress_active)
		return;
	progress_probe_len = 0;
	progress_start_ms = now;
	progress_next_ms = now + PROGRESS_INTERVAL_MS;
	if (progress_request < 0) {
		emit_progress(now, "helper_unavailable");
	} else if (!hello_seen) {
		emit_progress(now, "helper_starting");
	} else if (progress_pending) {
		emit_progress(now, "previous_probe_still_running");
	} else {
		const char request = 'S';
		long n = sc3(SYS_write, progress_request, (long)&request, 1);

		if (n == 1)
			progress_active = progress_pending = 1;
		else {
			progress_helper_errno = n < 0 ? n : -EIO;
			emit_progress(now, "request_error");
			progress_helper_errno = 0;
		}
	}
}

/*
 * Host-only (x86_64) reproduction of the E4f wrapper's PID1 sync-pipe logic
 * (phase2-ufs-e4f-reserve5-20261130/source/init_e4f.c, _start lines 1104-1146).
 *
 * It reproduces the ABI fact, not device behavior: pipe2(2) stores two 32-bit
 * ints, while the wrapper declares "long syncpipe[2]".  close/read take an
 * "unsigned int fd", so the 64-bit value fd0|(fd1<<32) is truncated to fd0.
 * The device's initial stack below sp is zero-filled, so syncpipe[1] is
 * initialized to 0 here before pipe2 to mirror that state.
 *
 * Usage: pipe_ack_repro {A|B} {long|int}
 *   A: fds 0-2 open (kernel opened /dev/console for PID1)
 *   B: fds 0-2 closed, wfd (stand-in for /dev/kmsg writer) becomes fd 0
 *   long: wrapper as built; int: corrected control
 * No device, no block device, no privileged operation is used.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <unistd.h>

static int logfd = -1;

static void say(const char *fmt, ...)
{
	char b[512];
	va_list ap;
	va_start(ap, fmt);
	int n = vsnprintf(b, sizeof(b), fmt, ap);
	va_end(ap);
	if (n > 0)
		(void)!write(logfd, b, (size_t)n);
}

static void list_fds(const char *who)
{
	char line[256] = "", path[64], tgt[128];
	for (int fd = 0; fd < 16; fd++) {
		snprintf(path, sizeof(path), "/proc/self/fd/%d", fd);
		ssize_t n = readlink(path, tgt, sizeof(tgt) - 1);
		if (n < 0 || fd == logfd)
			continue;
		tgt[n] = 0;
		size_t l = strlen(line);
		snprintf(line + l, sizeof(line) - l, " %d=%s", fd, tgt);
	}
	say("%s open fds:%s\n", who, line);
}

static void on_alarm(int s) { (void)s; }

int main(int argc, char **argv)
{
	int mode_b = argc > 1 && argv[1][0] == 'B';
	int use_int = argc > 2 && !strcmp(argv[2], "int");
	long syncpipe_l[2] = {0, 0};
	int syncpipe_i[2] = {-1, -1};
	long sp0, sp1, wfd, pr, pid, rr;
	char c = 0;

	logfd = fcntl(1, F_DUPFD, 100);
	if (logfd < 0)
		logfd = fcntl(2, F_DUPFD, 100);
	if (mode_b) {
		close(0);
		close(1);
		close(2);
	}
	/* Stand-in for wfd = openat("/dev/kmsg", O_WRONLY|O_NONBLOCK). */
	wfd = open("/dev/null", O_WRONLY | O_NONBLOCK);

	if (use_int) {
		pr = syscall(SYS_pipe2, syncpipe_i, 0);
		sp0 = syncpipe_i[0];
		sp1 = syncpipe_i[1];
	} else {
		pr = syscall(SYS_pipe2, syncpipe_l, 0);
		sp0 = syncpipe_l[0];
		sp1 = syncpipe_l[1];
	}
	say("mode=%s array=%s wfd=%ld pipe2=%ld syncpipe[0]=0x%016lx syncpipe[1]=0x%016lx"
	    " (kernel fds: read=%u write=%u)\n",
	    mode_b ? "B(no-console)" : "A(console)", use_int ? "int[2]" : "long[2]",
	    wfd, pr, (unsigned long)sp0, (unsigned long)sp1,
	    (unsigned)(sp0 & 0xffffffffUL),
	    use_int ? (unsigned)sp1 : (unsigned)((unsigned long)sp0 >> 32));

	pid = fork(); /* same semantics as clone(SIGCHLD, 0, 0, 0, 0) */
	if (pid == 0) {
		long r1 = syscall(SYS_close, sp0); /* parent_close(wfd, syncpipe[0]) */
		long kfd = open("/dev/null", O_RDONLY | O_NONBLOCK); /* kmsg reader stand-in */
		int syncfd = (int)sp1;                               /* child_entry(syncpipe[1]) */
		long wr = -1, cr = -1;
		if (syncfd >= 0) {
			wr = syscall(SYS_write, (long)syncfd, "R", 1L);
			cr = syscall(SYS_close, (long)syncfd);
		}
		say("child: close(syncpipe[0])=%ld kfd=%ld syncfd=%d write(syncfd,'R')=%ld"
		    " close(syncfd)=%ld\n", r1, kfd, syncfd, wr < 0 ? -errno : wr, cr);
		list_fds("child (logger)");
		sleep(3); /* real logger never exits; exit here to show EOF still never comes */
		_exit(0);
	}

	long pc = sp1 >= 0 ? syscall(SYS_close, sp1) : 0; /* parent_close(wfd, syncpipe[1]) */
	say("parent: close(syncpipe[1]=%ld)=%ld\n", sp1, pc < 0 ? -errno : pc);
	usleep(200000);
	list_fds("parent (PID1)");

	struct pollfd p = {.fd = (int)(unsigned)sp0, .events = POLLIN};
	int pn = poll(&p, 1, 6000);
	int st = 0;
	waitpid(pid, &st, WNOHANG);
	say("parent: poll(fd=%d, 6000ms)=%d revents=0x%x  (child exited after 3s: %s)\n",
	    p.fd, pn, p.revents, WIFEXITED(st) ? "yes" : "reaped-later");

	struct sigaction sa = {.sa_handler = on_alarm};
	sigaction(SIGALRM, &sa, NULL);
	alarm(2);
	rr = syscall(SYS_read, sp0, &c, 1L); /* exactly the wrapper's read(syncpipe[0],&c,1) */
	say("parent: read(syncpipe[0])=%ld errno=%d c=0x%02x -> %s\n", rr,
	    rr < 0 ? errno : 0, (unsigned char)c,
	    rr == 1 && c == 'R' ? "ACK received; wrapper would exec /init.stock"
	    : rr < 0 && errno == EINTR ? "still blocked after 8s, interrupted only by test alarm;"
	                                 " the wrapper retries on EINTR => PID1 never execs"
	    : "unexpected");
	waitpid(pid, NULL, 0);
	return 0;
}

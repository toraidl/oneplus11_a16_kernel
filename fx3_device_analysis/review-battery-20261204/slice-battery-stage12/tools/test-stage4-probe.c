#define _GNU_SOURCE
#include <assert.h>
#include <sys/prctl.h>
#define main stage4_probe_main
#include "stage4-probe.c"
#undef main

static void check_process_observation(void)
{
	int fd[2];
	int saved_stdout = dup(STDOUT_FILENO);
	char sample[512], expected[64];
	long long before = monotonic_ms();

	assert(saved_stdout >= 0 && pipe(fd) == 0);
	assert(prctl(PR_SET_NAME, "system_server", 0, 0, 0) == 0);
	assert(dup2(fd[1], STDOUT_FILENO) == STDOUT_FILENO);
	close(fd[1]);
	sample_system_server();
	assert(dup2(saved_stdout, STDOUT_FILENO) == STDOUT_FILENO);
	close(saved_stdout);
	ssize_t n = read(fd[0], sample, sizeof(sample) - 1);
	assert(n > 0);
	close(fd[0]);
	sample[n] = 0;
	snprintf(expected, sizeof(expected), " ss_pid=%ld ", (long)getpid());
	assert(strstr(sample, expected));
	const char *start = strstr(sample, " ss_start_ticks=");
	const char *observed = strstr(sample, " ss_main_obs_ms=");
	assert(start && strtoull(start + strlen(" ss_start_ticks="), NULL, 10) > 0);
	assert(observed && atoll(observed + strlen(" ss_main_obs_ms=")) >= before);
}

int main(void)
{
	char instance[112], property[92] = "";
	struct hal_result result = {0};
	char dat[] = "1 (with a ) paren) S 4 5 6 7 8 9 10 11 12 13 444 555 16 17 18 19 20 21 98765";
	unsigned long long start = 0, user = 0, system = 0;
	char state = '?';
	const char *const prop[] = { "/bin/printf", "mtp,adb\n", NULL };
	const char *const sleep[] = { "/bin/sleep", "2", NULL };
	const char *const missing[] = { "/fx3-test-missing-command", NULL };
	const char *const relative[] = { "printf", NULL };
	const char *const rejected[] = { "/dev/null", NULL };
	const char *const exits_127[] = { "/bin/sh", "-c", "exit 127", NULL };

	assert(main_stat(dat, &state, &start, &user, &system));
	assert(state == 'S' && start == 98765 && user == 444 && system == 555);
	assert(soundtrigger_instance("android.hardware.soundtrigger@2.3::ISoundTriggerHw/default",
				     instance, sizeof(instance)));
	assert(!strcmp(instance, "android.hardware.soundtrigger@2.3::ISoundTriggerHw/default"));
	observe_hal_line("3\tandroid.hardware.soundtrigger3.ISoundTriggerHw/default: [descriptor]",
			 &result);
	assert(result.list_seen && !strcmp(result.instance, "android.hardware.soundtrigger3.ISoundTriggerHw/default"));
	assert(!soundtrigger_instance("android.hardware.soundtrigger3.ISoundTriggerHw/other",
				      instance, sizeof(instance)));
	assert(!soundtrigger_instance("minor.android.hardware.soundtrigger3.ISoundTriggerHw/default",
				      instance, sizeof(instance)));
	assert(!run_command(prop, 500, property, NULL) && !strcmp(property, "mtp,adb"));
	assert(run_command(sleep, 35, NULL, NULL) == -ETIMEDOUT && !blocked_command);
	assert(run_command(missing, 500, NULL, NULL) == -ENOENT);
	assert(run_command(relative, 500, NULL, NULL) == -EINVAL);
	assert(run_command(rejected, 500, NULL, NULL) == -EACCES);
	assert(run_command(exits_127, 500, NULL, NULL) == 127);
	puts("PASS missing absolute executable reports ENOENT, rejected executable EACCES, child exit 127 remains distinct");
	check_process_observation();
	puts("PASS observer live /proc PID, start ticks and monotonic time, stat decoding, HIDL/AIDL matching, property output and child timeout");
	return 0;
}

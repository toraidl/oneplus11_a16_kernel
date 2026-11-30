/* Host-side launcher: deny host reboot, kexec, module and mount syscalls. */
#define _GNU_SOURCE
#include <errno.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <linux/audit.h>
#include <linux/filter.h>
#include <linux/seccomp.h>
#include <sys/prctl.h>
#include <sys/syscall.h>

#define DENY_NR(nr) \
	BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, (nr), 0, 1), \
	BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ERRNO | (EPERM & SECCOMP_RET_DATA))

int main(int argc, char **argv)
{
	struct sock_filter filter[] = {
		BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, arch)),
		BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, AUDIT_ARCH_X86_64, 1, 0),
		BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_KILL_PROCESS),
		BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, nr)),
		DENY_NR(__NR_reboot),
		DENY_NR(__NR_kexec_load),
#ifdef __NR_kexec_file_load
		DENY_NR(__NR_kexec_file_load),
#endif
		DENY_NR(__NR_init_module),
		DENY_NR(__NR_finit_module),
		DENY_NR(__NR_delete_module),
		DENY_NR(__NR_mount),
		DENY_NR(__NR_umount2),
		DENY_NR(__NR_pivot_root),
#ifdef __NR_open_tree
		DENY_NR(__NR_open_tree),
#endif
#ifdef __NR_move_mount
		DENY_NR(__NR_move_mount),
#endif
#ifdef __NR_fsopen
		DENY_NR(__NR_fsopen),
#endif
#ifdef __NR_fsmount
		DENY_NR(__NR_fsmount),
#endif
#ifdef __NR_mount_setattr
		DENY_NR(__NR_mount_setattr),
#endif
#ifdef __NR_fspick
		DENY_NR(__NR_fspick),
#endif
		BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW),
	};
	struct sock_fprog program = {
		.len = (unsigned short)(sizeof(filter) / sizeof(filter[0])),
		.filter = filter,
	};
	if (argc < 2) {
		fprintf(stderr, "usage: seccomp_exec PROGRAM [ARG ...]\n");
		return 2;
	}
	if (prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) != 0 ||
	    prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, &program) != 0) {
		perror("install host seccomp filter");
		return 125;
	}
	execv(argv[1], &argv[1]);
	perror("execv");
	return 126;
}

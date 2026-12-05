// SPDX-License-Identifier: GPL-2.0-only
/*
 * Host red/green model for the E5D9 GPU_COMMAND list-size regression.
 *
 * This is not a kernel execution harness. It models the exact relevant
 * copy_struct_from_user(), list-loop stride, validation order, normalization
 * predicate, and kgsl_ioctl_helper() copy-in/copy-out ownership boundary on
 * LP64 userspace. It uses real mmap/mprotect guard pages and signal-catching
 * byte copies so inaccessible user memory produces -EFAULT rather than a
 * process crash.
 */
#define _GNU_SOURCE
#ifndef __user
#define __user
#endif

#include <errno.h>
#include <inttypes.h>
#include <setjmp.h>
#include <signal.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/types.h>
#include <unistd.h>

#include <linux/msm_kgsl.h>

_Static_assert(sizeof(struct kgsl_gpu_command) == 64, "outer layout");
_Static_assert(sizeof(struct kgsl_command_object) == 32, "command object layout");
_Static_assert(sizeof(struct kgsl_command_syncpoint) == 24, "syncpoint layout");
_Static_assert(sizeof(struct kgsl_cmd_syncpoint_fence) == 4, "fence payload layout");
_Static_assert(sizeof(struct kgsl_cmd_syncpoint_timestamp) == 8, "timestamp payload layout");
_Static_assert(sizeof(struct kgsl_cmd_syncpoint_timeline) == 16, "timeline payload layout");
_Static_assert(IOCTL_KGSL_GPU_COMMAND == 0xc040094aUL, "ioctl number");
_Static_assert(offsetof(struct kgsl_gpu_command, flags) == 0, "flags offset");
_Static_assert(offsetof(struct kgsl_gpu_command, cmdlist) == 8, "cmdlist offset");
_Static_assert(offsetof(struct kgsl_gpu_command, cmdsize) == 16, "cmdsize offset");
_Static_assert(offsetof(struct kgsl_gpu_command, numcmds) == 20, "numcmds offset");
_Static_assert(offsetof(struct kgsl_gpu_command, objlist) == 24, "objlist offset");
_Static_assert(offsetof(struct kgsl_gpu_command, objsize) == 32, "objsize offset");
_Static_assert(offsetof(struct kgsl_gpu_command, numobjs) == 36, "numobjs offset");
_Static_assert(offsetof(struct kgsl_gpu_command, synclist) == 40, "synclist offset");
_Static_assert(offsetof(struct kgsl_gpu_command, syncsize) == 48, "syncsize offset");
_Static_assert(offsetof(struct kgsl_gpu_command, numsyncs) == 52, "numsyncs offset");
_Static_assert(offsetof(struct kgsl_gpu_command, context_id) == 56, "context offset");
_Static_assert(offsetof(struct kgsl_gpu_command, timestamp) == 60, "timestamp offset");

#define KGSL_MAX_NUMIBS 2000
#define KGSL_MAX_SYNCPOINTS 32

#define HOST_CMDOBJ_TYPE     (1U << 0)
#define HOST_MARKEROBJ_TYPE  (1U << 1)
#define HOST_SYNCOBJ_TYPE    (1U << 2)

#define HOST_CMDLIST_FLAGS \
	(KGSL_CMDLIST_IB | KGSL_CMDLIST_CTXTSWITCH_PREAMBLE | KGSL_CMDLIST_IB_PREAMBLE)

enum access_area {
	AREA_OUTER,
	AREA_CMDLIST,
	AREA_MEMLIST,
	AREA_SYNCLIST,
	AREA_PAYLOAD,
};

struct access_range {
	uintptr_t start;
	uintptr_t end;
	int area;
	int write;
};

#define MAX_ACCESSES 512
static struct access_range accesses[MAX_ACCESSES];
static size_t access_count;
static int current_area = AREA_OUTER;

static sigjmp_buf copy_env;
static volatile sig_atomic_t copy_active;

static void fault_handler(int sig)
{
	if (copy_active)
		siglongjmp(copy_env, 1);
	_exit(128 + sig);
}

static void install_fault_handlers(void)
{
	struct sigaction sa;

	memset(&sa, 0, sizeof(sa));
	sa.sa_handler = fault_handler;
	sigemptyset(&sa.sa_mask);
	sa.sa_flags = SA_NODEFER;
	if (sigaction(SIGSEGV, &sa, NULL) || sigaction(SIGBUS, &sa, NULL)) {
		perror("sigaction");
		exit(2);
	}
}

static void reset_accesses(void)
{
	access_count = 0;
}

static void record_access(const void *ptr, size_t len, int write)
{
	uintptr_t start = (uintptr_t)ptr;
	uintptr_t end = start + len;

	if (access_count >= MAX_ACCESSES || len == 0)
		return;
	accesses[access_count++] = (struct access_range) {
		.start = start,
		.end = end,
		.area = current_area,
		.write = write,
	};
}

/*
 * Return 0 on success and -EFAULT on a caught user-memory fault. Byte copies
 * deliberately fault at the first inaccessible byte, matching the observable
 * success/failure boundary needed by these vectors rather than optimizing away
 * partial accesses.
 */
static int copy_bytes(void *dst, const void *src, size_t len, int write)
{
	volatile unsigned char *d = (volatile unsigned char *)dst;
	const volatile unsigned char *s = (const volatile unsigned char *)src;
	size_t i;

	if (len == 0)
		return 0;

	if (sigsetjmp(copy_env, 1) == 0) {
		copy_active = 1;
		for (i = 0; i < len; i++)
			d[i] = s[i];
		copy_active = 0;
		record_access(write ? dst : src, len, write);
		return 0;
	}

	copy_active = 0;
	return -EFAULT;
}

static int host_copy_from_user(void *dst, const void *src, size_t len)
{
	return copy_bytes(dst, src, len, 0);
}

static int host_copy_to_user(void *dst, const void *src, size_t len)
{
	return copy_bytes(dst, src, len, 1);
}

static int read_aligned_word(const void *ptr, unsigned char bytes[8])
{
	return host_copy_from_user(bytes, ptr, 8);
}

/* Model mm/usercopy.c::check_zeroed_user() closely enough for these vectors:
 * access is in unsigned-long-sized aligned units, with faulting whole-word
 * loads, while only bytes in the requested trailing range are tested.
 */
static int check_zeroed_user_model(const void *from, size_t size)
{
	uintptr_t start = (uintptr_t)from;
	uintptr_t end;
	uintptr_t pos;

	if (size == 0)
		return 1;
	if (start + size < start)
		return -EFAULT;
	end = start + size;
	pos = start & ~(uintptr_t)7;

	while (pos < end) {
		unsigned char bytes[8];
		unsigned int i;

		if (read_aligned_word((const void *)pos, bytes))
			return -EFAULT;
		for (i = 0; i < 8; i++) {
			uintptr_t at = pos + i;

			if (at >= start && at < end && bytes[i] != 0)
				return 0;
		}
		pos += 8;
	}

	return 1;
}

static int copy_struct_from_user_model(void *dst, size_t ksize,
		const void *src, size_t usize)
{
	size_t size = ksize < usize ? ksize : usize;
	size_t rest = (ksize > usize ? ksize : usize) - size;

	if (usize < ksize) {
		memset((unsigned char *)dst + size, 0, rest);
	} else if (usize > ksize) {
		int ret = check_zeroed_user_model((const unsigned char *)src + size, rest);

		if (ret <= 0)
			return ret ? ret : -E2BIG;
	}

	if (host_copy_from_user(dst, src, size))
		return -EFAULT;
	return 0;
}

static int verify_input_list_model(unsigned int count, const void *ptr,
		unsigned int size)
{
	if (count == 0 && ptr == NULL && size == 0)
		return 0;
	if (count == 0 || ptr == NULL || size == 0)
		return -EINVAL;
	return 1;
}

struct parse_diag {
	int verify;
	int raw;
	unsigned int copies;
	unsigned int copy_sizes[4];
	unsigned int ids[4];
};

static void diag_init(struct parse_diag *diag)
{
	memset(diag, 0, sizeof(*diag));
}

static void diag_record_copy(struct parse_diag *diag, unsigned int size,
		unsigned int id)
{
	if (diag->copies < 4) {
		diag->copy_sizes[diag->copies] = size;
		diag->ids[diag->copies] = id;
	}
	diag->copies++;
}

static int parse_cmdlist_model(const void *ptr, unsigned int size,
		unsigned int count, bool marker, bool memlist, struct parse_diag *diag)
{
	int old_area = current_area;
	unsigned int i;
	int ret;

	diag_init(diag);
	if (marker)
		return 0;

	ret = verify_input_list_model(count, ptr, size);
	diag->verify = ret;
	if (ret <= 0)
		return ret;

	current_area = memlist ? AREA_MEMLIST : AREA_CMDLIST;
	for (i = 0; i < count; i++) {
		struct kgsl_command_object obj;
		int raw;

		memset(&obj, 0, sizeof(obj));
		raw = copy_struct_from_user_model(&obj, sizeof(obj), ptr, size);
		if (raw) {
			diag->raw = raw;
			current_area = old_area;
			return -EFAULT;
		}
		diag_record_copy(diag, sizeof(obj), obj.id);

		if (memlist) {
			if (!(obj.flags & KGSL_OBJLIST_MEMOBJ)) {
				current_area = old_area;
				return -EINVAL;
			}
		} else if (!(obj.flags & HOST_CMDLIST_FLAGS)) {
			current_area = old_area;
			return -EINVAL;
		}

		ptr = (const unsigned char *)ptr + sizeof(obj);
	}

	current_area = old_area;
	return 0;
}

static int copy_sync_payload_model(const struct kgsl_command_syncpoint *syncpoint)
{
	int old_area = current_area;
	int raw = 0;

	current_area = AREA_PAYLOAD;
	if (syncpoint->type == KGSL_CMD_SYNCPOINT_TYPE_FENCE) {
		struct kgsl_cmd_syncpoint_fence payload;

		memset(&payload, 0, sizeof(payload));
		raw = copy_struct_from_user_model(&payload, sizeof(payload),
				(const void *)(uintptr_t)syncpoint->priv,
				(size_t)syncpoint->size);
	} else if (syncpoint->type == KGSL_CMD_SYNCPOINT_TYPE_TIMESTAMP) {
		struct kgsl_cmd_syncpoint_timestamp payload;

		memset(&payload, 0, sizeof(payload));
		raw = copy_struct_from_user_model(&payload, sizeof(payload),
				(const void *)(uintptr_t)syncpoint->priv,
				(size_t)syncpoint->size);
	} else if (syncpoint->type == KGSL_CMD_SYNCPOINT_TYPE_TIMELINE) {
		struct kgsl_cmd_syncpoint_timeline payload;

		memset(&payload, 0, sizeof(payload));
		raw = copy_struct_from_user_model(&payload, sizeof(payload),
				(const void *)(uintptr_t)syncpoint->priv,
				(size_t)syncpoint->size);
	} else {
		current_area = old_area;
		return -EINVAL;
	}

	current_area = old_area;
	return raw ? -EFAULT : 0;
}

static int parse_synclist_model(const void *ptr, unsigned int size,
		unsigned int count, struct parse_diag *diag)
{
	int old_area = current_area;
	unsigned int i;
	int ret;

	diag_init(diag);
	ret = verify_input_list_model(count, ptr, size);
	diag->verify = ret;
	if (ret <= 0)
		return -EINVAL;

	current_area = AREA_SYNCLIST;
	for (i = 0; i < count; i++) {
		struct kgsl_command_syncpoint syncpoint;
		int raw;

		memset(&syncpoint, 0, sizeof(syncpoint));
		raw = copy_struct_from_user_model(&syncpoint, sizeof(syncpoint), ptr, size);
		if (raw) {
			diag->raw = raw;
			current_area = old_area;
			return -EFAULT;
		}
		diag_record_copy(diag, sizeof(syncpoint), syncpoint.type);

		ret = copy_sync_payload_model(&syncpoint);
		if (ret) {
			current_area = old_area;
			return ret;
		}

		ptr = (const unsigned char *)ptr + sizeof(syncpoint);
	}

	current_area = old_area;
	return 0;
}

static unsigned int process_command_input_model(unsigned int flags,
		unsigned int numcmds, unsigned int numobjs, unsigned int numsyncs)
{
	if (numcmds > KGSL_MAX_NUMIBS || numobjs > KGSL_MAX_NUMIBS ||
			numsyncs > KGSL_MAX_SYNCPOINTS)
		return 0;

	if (flags & KGSL_CMDBATCH_MARKER)
		return HOST_MARKEROBJ_TYPE;
	else if (flags & KGSL_CMDBATCH_SYNC)
		return HOST_SYNCOBJ_TYPE;

	if (numsyncs && numcmds)
		return HOST_SYNCOBJ_TYPE | HOST_CMDOBJ_TYPE;
	else if (numsyncs)
		return HOST_SYNCOBJ_TYPE;
	else if (numcmds)
		return HOST_CMDOBJ_TYPE;
	else if (numcmds == 0)
		return HOST_MARKEROBJ_TYPE;

	return 0;
}

static unsigned int effective_size_model(unsigned int size, unsigned int count,
		unsigned int elemsize, bool candidate)
{
	uint64_t aggregate;

	if (!candidate || count <= 1)
		return size;

	aggregate = (uint64_t)count * elemsize;
	if (aggregate == size)
		return elemsize;
	return size;
}

struct run_result {
	long ret;
	const char *stage;
	unsigned int type;
	unsigned int cmd_eff;
	unsigned int obj_eff;
	unsigned int sync_eff;
	int queue_count;
	int copyout_ret;
	unsigned int user_timestamp;
	struct parse_diag sync_diag;
	struct parse_diag cmd_diag;
	struct parse_diag mem_diag;
	int cmd_outside;
	int mem_outside;
	int sync_outside;
};

static int access_outside(int area, const void *base, size_t len)
{
	uintptr_t lo = (uintptr_t)base;
	uintptr_t hi = lo + len;
	size_t i;

	if (base == NULL || len == 0)
		return 0;
	for (i = 0; i < access_count; i++) {
		if (accesses[i].area != area)
			continue;
		if (accesses[i].start < lo || accesses[i].end > hi)
			return 1;
	}
	return 0;
}

static struct run_result run_ioctl_model(const struct kgsl_gpu_command *input,
		bool candidate, bool protect_copyout, void *protect_base, size_t protect_len)
{
	struct run_result r = {
		.ret = 0,
		.stage = "none",
		.copyout_ret = 0,
	};
	struct kgsl_gpu_command local;
	long ret = 0;
	bool protected_page = false;

	reset_accesses();
	current_area = AREA_OUTER;
	memset(&local, 0, sizeof(local));
	if (host_copy_from_user(&local, input, sizeof(local))) {
		r.ret = -EFAULT;
		r.stage = "copyin";
		return r;
	}

	r.type = process_command_input_model((unsigned int)local.flags,
			local.numcmds, local.numobjs, local.numsyncs);
	if (!r.type) {
		r.ret = -EINVAL;
		r.stage = "input";
		return r;
	}

	if (local.context_id != 1) {
		r.ret = -EINVAL;
		r.stage = "owner";
		return r;
	}

	r.cmd_eff = effective_size_model(local.cmdsize, local.numcmds,
			sizeof(struct kgsl_command_object), candidate);
	r.obj_eff = effective_size_model(local.objsize, local.numobjs,
			sizeof(struct kgsl_command_object), candidate);
	r.sync_eff = effective_size_model(local.syncsize, local.numsyncs,
			sizeof(struct kgsl_command_syncpoint), candidate);

	if (r.type & HOST_SYNCOBJ_TYPE) {
		ret = parse_synclist_model((const void *)(uintptr_t)local.synclist,
				r.sync_eff, local.numsyncs, &r.sync_diag);
		if (ret) {
			r.stage = "sync";
			goto out;
		}
	}

	if (r.type & (HOST_CMDOBJ_TYPE | HOST_MARKEROBJ_TYPE)) {
		bool marker = !!(r.type & HOST_MARKEROBJ_TYPE);

		ret = parse_cmdlist_model((const void *)(uintptr_t)local.cmdlist,
				r.cmd_eff, local.numcmds, marker, false, &r.cmd_diag);
		if (ret) {
			r.stage = "cmd";
			goto out;
		}

		ret = parse_cmdlist_model((const void *)(uintptr_t)local.objlist,
				r.obj_eff, local.numobjs, marker, true, &r.mem_diag);
		if (ret) {
			r.stage = "mem";
			goto out;
		}
	}

	r.queue_count = 1;
	local.timestamp = 0x4300;
	r.stage = "queue";

out:
	r.cmd_outside = access_outside(AREA_CMDLIST,
			(const void *)(uintptr_t)local.cmdlist,
			(size_t)local.numcmds * sizeof(struct kgsl_command_object));
	r.mem_outside = access_outside(AREA_MEMLIST,
			(const void *)(uintptr_t)local.objlist,
			(size_t)local.numobjs * sizeof(struct kgsl_command_object));
	r.sync_outside = access_outside(AREA_SYNCLIST,
			(const void *)(uintptr_t)local.synclist,
			(size_t)local.numsyncs * sizeof(struct kgsl_command_syncpoint));

	if (ret == 0) {
		current_area = AREA_OUTER;
		if (protect_copyout) {
			if (mprotect(protect_base, protect_len, PROT_READ) == 0)
				protected_page = true;
		}
		if (host_copy_to_user((void *)input, &local, sizeof(local))) {
			ret = -EFAULT;
			r.copyout_ret = -EFAULT;
			r.stage = "copyout";
		} else {
			r.copyout_ret = 0;
		}
		if (protected_page)
			mprotect(protect_base, protect_len, PROT_READ | PROT_WRITE);
	}

	r.ret = ret;
	r.user_timestamp = input->timestamp;
	return r;
}

static struct kgsl_command_object good_cmds[2];
static struct kgsl_command_object good_objs[2];
static struct kgsl_command_syncpoint good_syncs[2];
static struct kgsl_cmd_syncpoint_fence good_fence_payloads[2];

static void init_good_lists(void)
{
	unsigned int i;

	for (i = 0; i < 2; i++) {
		good_cmds[i] = (struct kgsl_command_object) {
			.offset = 0x1000 + i * 0x40,
			.gpuaddr = 0x200000000ULL + i * 0x1000,
			.size = 0x1000,
			.flags = KGSL_CMDLIST_IB,
			.id = 100 + i,
		};
		good_objs[i] = (struct kgsl_command_object) {
			.offset = 0x2000 + i * 0x40,
			.gpuaddr = 0x300000000ULL + i * 0x1000,
			.size = 0x2000,
			.flags = KGSL_OBJLIST_MEMOBJ,
			.id = 200 + i,
		};
		good_fence_payloads[i] = (struct kgsl_cmd_syncpoint_fence) {
			.fd = 0,
		};
		good_syncs[i] = (struct kgsl_command_syncpoint) {
			.priv = (uint64_t)(uintptr_t)&good_fence_payloads[i],
			.size = sizeof(good_fence_payloads[i]),
			.type = KGSL_CMD_SYNCPOINT_TYPE_FENCE,
		};
	}
}

static struct kgsl_gpu_command template_zero(void)
{
	struct kgsl_gpu_command t;

	memset(&t, 0, sizeof(t));
	t.context_id = 1;
	t.timestamp = 7;
	return t;
}

static struct kgsl_gpu_command template_good(unsigned int cmdsize, unsigned int numcmds,
		unsigned int objsize, unsigned int numobjs,
		unsigned int syncsize, unsigned int numsyncs)
{
	struct kgsl_gpu_command t = template_zero();

	t.flags = KGSL_CMDBATCH_MEMLIST;
	t.cmdlist = (uint64_t)(uintptr_t)good_cmds;
	t.cmdsize = cmdsize;
	t.numcmds = numcmds;
	t.objlist = (uint64_t)(uintptr_t)good_objs;
	t.objsize = objsize;
	t.numobjs = numobjs;
	t.synclist = (uint64_t)(uintptr_t)good_syncs;
	t.syncsize = syncsize;
	t.numsyncs = numsyncs;
	return t;
}

static void print_pair(const char *name, const struct kgsl_gpu_command *t)
{
	struct kgsl_gpu_command outer;
	struct run_result b;
	struct run_result c;

	outer = *t;
	b = run_ioctl_model(&outer, false, false, NULL, 0);
	outer = *t;
	c = run_ioctl_model(&outer, true, false, NULL, 0);

	printf("CASE %s"
		" baseline_ret=%ld candidate_ret=%ld"
		" baseline_queue=%d candidate_queue=%d"
		" baseline_stage=%s candidate_stage=%s"
		" baseline_cmd_eff=%u candidate_cmd_eff=%u"
		" baseline_obj_eff=%u candidate_obj_eff=%u"
		" baseline_sync_eff=%u candidate_sync_eff=%u"
		" candidate_cmd_copy0=%u candidate_cmd_copy1=%u"
		" candidate_mem_copy0=%u candidate_mem_copy1=%u"
		" candidate_sync_copy0=%u candidate_sync_copy1=%u"
		" candidate_cmd_outside=%d candidate_mem_outside=%d candidate_sync_outside=%d"
		" candidate_copyout=%d outer_cmdsize=%u outer_objsize=%u outer_syncsize=%u"
		" user_timestamp=%u baseline_raw_cmd=%d baseline_raw_mem=%d baseline_raw_sync=%d"
		" candidate_raw_cmd=%d candidate_raw_mem=%d candidate_raw_sync=%d\n",
		name, b.ret, c.ret, b.queue_count, c.queue_count,
		b.stage, c.stage,
		b.cmd_eff, c.cmd_eff, b.obj_eff, c.obj_eff, b.sync_eff, c.sync_eff,
		c.cmd_diag.copy_sizes[0], c.cmd_diag.copy_sizes[1],
		c.mem_diag.copy_sizes[0], c.mem_diag.copy_sizes[1],
		c.sync_diag.copy_sizes[0], c.sync_diag.copy_sizes[1],
		c.cmd_outside, c.mem_outside, c.sync_outside,
		c.copyout_ret, outer.cmdsize, outer.objsize, outer.syncsize,
		c.user_timestamp,
		b.cmd_diag.raw, b.mem_diag.raw, b.sync_diag.raw,
		c.cmd_diag.raw, c.mem_diag.raw, c.sync_diag.raw);
}

static void case_layout(void)
{
	printf("CASE layout outer=%zu command_object=%zu syncpoint=%zu fence=%zu timestamp=%zu timeline=%zu ioctl=0x%lx offsets=0,8,16,20,24,32,36,40,48,52,56,60\n",
		sizeof(struct kgsl_gpu_command), sizeof(struct kgsl_command_object),
		sizeof(struct kgsl_command_syncpoint), sizeof(struct kgsl_cmd_syncpoint_fence),
		sizeof(struct kgsl_cmd_syncpoint_timestamp),
		sizeof(struct kgsl_cmd_syncpoint_timeline),
		(unsigned long)IOCTL_KGSL_GPU_COMMAND);
}

struct guard_region {
	void *base;
	size_t map_len;
	void *data;
	size_t data_len;
};

static int make_guard_region(struct guard_region *g, size_t data_len)
{
	long ps = sysconf(_SC_PAGESIZE);
	size_t data_pages = (data_len + (size_t)ps - 1) / (size_t)ps;
	size_t rw_len = data_pages * (size_t)ps;

	memset(g, 0, sizeof(*g));
	g->map_len = rw_len + (size_t)ps;
	g->base = mmap(NULL, g->map_len, PROT_READ | PROT_WRITE,
			MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
	if (g->base == MAP_FAILED)
		return -1;
	if (mprotect((unsigned char *)g->base + rw_len, (size_t)ps, PROT_NONE)) {
		munmap(g->base, g->map_len);
		return -1;
	}
	g->data_len = data_len;
	g->data = (unsigned char *)g->base + rw_len - data_len;
	return 0;
}

static void destroy_guard_region(struct guard_region *g)
{
	if (g->base)
		munmap(g->base, g->map_len);
	memset(g, 0, sizeof(*g));
}

int main(void)
{
	install_fault_handlers();
	init_good_lists();

	case_layout();

	{
		struct kgsl_gpu_command t;

		t = template_good(64, 2, 64, 2, 48, 2);
		print_pair("aggregate_two_all", &t);
		t = template_good(32, 2, 32, 2, 24, 2);
		print_pair("native_two_all", &t);
		t = template_good(64, 2, 32, 1, 48, 2);
		print_pair("mixed_lengths", &t);
		t = template_good(32, 1, 32, 1, 24, 1);
		print_pair("single_entries", &t);
		t = template_zero();
		print_pair("zero_entries", &t);
	}

	{
		struct kgsl_gpu_command t = template_zero();

		t.flags = KGSL_CMDBATCH_MARKER;
		t.cmdlist = 1;
		t.cmdsize = 64;
		t.numcmds = 2;
		t.objlist = 1;
		t.objsize = 64;
		t.numobjs = 2;
		print_pair("marker_bad_lists_ignored", &t);
	}

	{
		struct kgsl_gpu_command t = template_good(63, 2, 0, 0, 0, 0);

		t.objlist = 0;
		t.synclist = 0;
		print_pair("near_miss_minus_one", &t);
	}

	{
		unsigned char *backing = calloc(1, 80);
		struct kgsl_gpu_command t;

		if (!backing)
			return 2;
		memcpy(backing, good_cmds, sizeof(good_cmds));
		t = template_good(65, 2, 0, 0, 0, 0);
		t.cmdlist = (uint64_t)(uintptr_t)backing;
		t.objlist = 0;
		t.synclist = 0;
		print_pair("oversized_plus_one_not_admitted", &t);
		free(backing);
	}

	{
		unsigned char *backing = calloc(1, 40);
		struct kgsl_gpu_command t;

		if (!backing)
			return 2;
		memcpy(backing, &good_cmds[0], sizeof(good_cmds[0]));
		t = template_good(40, 1, 0, 0, 0, 0);
		t.cmdlist = (uint64_t)(uintptr_t)backing;
		t.objlist = 0;
		t.synclist = 0;
		print_pair("ordinary_zero_extended_size", &t);
		free(backing);
	}

	{
		struct kgsl_gpu_command t = template_good(64, 2001, 0, 0, 0, 0);

		t.objlist = 0;
		t.synclist = 0;
		print_pair("count_over_limit", &t);
	}

	{
		unsigned int count = 134217728U;
		unsigned int advertised = 0;
		unsigned int eff = effective_size_model(advertised, count, 32, true);

		printf("CASE overflow_widened_math count=%u advertised=%u effective=%u widened_product=%" PRIu64 " normalized=%d\n",
			count, advertised, eff, (uint64_t)count * 32, eff == 32);
	}

	{
		struct kgsl_gpu_command t = template_good(32, 1, 0, 0, 0, 0);

		t.cmdlist = 1;
		t.objlist = 0;
		t.synclist = 0;
		print_pair("invalid_list_pointer", &t);
	}

	{
		struct kgsl_gpu_command t = template_good(32, 1, 0, 0, 0, 0);

		t.cmdlist = 0;
		t.objlist = 0;
		t.synclist = 0;
		print_pair("null_list_pointer", &t);
	}

	{
		struct kgsl_command_object saved = good_cmds[0];
		struct kgsl_gpu_command t;

		good_cmds[0].flags = 0;
		t = template_good(32, 1, 0, 0, 0, 0);
		t.objlist = 0;
		t.synclist = 0;
		print_pair("invalid_cmd_flags", &t);
		good_cmds[0] = saved;
	}

	{
		struct kgsl_command_object saved = good_objs[0];
		struct kgsl_gpu_command t;

		good_objs[0].flags = 0;
		t = template_good(32, 1, 32, 1, 0, 0);
		t.synclist = 0;
		print_pair("invalid_mem_flags", &t);
		good_objs[0] = saved;
	}

	{
		struct kgsl_command_syncpoint bad_sync = {
			.priv = 0,
			.size = 0,
			.type = 99,
		};
		struct kgsl_command_syncpoint saved = good_syncs[0];
		struct kgsl_gpu_command t;

		good_syncs[0] = bad_sync;
		t = template_good(32, 1, 0, 0, 24, 1);
		t.objlist = 0;
		print_pair("invalid_sync_type", &t);
		good_syncs[0] = saved;
	}

	{
		unsigned char bad_payload[5] = { 0, 0, 0, 0, 1 };
		struct kgsl_command_syncpoint bad_sync = {
			.priv = (uint64_t)(uintptr_t)bad_payload,
			.size = sizeof(bad_payload),
			.type = KGSL_CMD_SYNCPOINT_TYPE_FENCE,
		};
		struct kgsl_command_syncpoint saved = good_syncs[0];
		struct kgsl_gpu_command t;

		good_syncs[0] = bad_sync;
		t = template_good(32, 1, 0, 0, 24, 1);
		t.objlist = 0;
		print_pair("invalid_sync_payload_size", &t);
		good_syncs[0] = saved;
	}

	{
		struct guard_region cg = { 0 }, og = { 0 }, sg = { 0 };
		struct kgsl_gpu_command t;

		if (make_guard_region(&cg, sizeof(good_cmds)) ||
				make_guard_region(&og, sizeof(good_objs)) ||
				make_guard_region(&sg, sizeof(good_syncs)))
			return 2;
		memcpy(cg.data, good_cmds, sizeof(good_cmds));
		memcpy(og.data, good_objs, sizeof(good_objs));
		memcpy(sg.data, good_syncs, sizeof(good_syncs));
		t = template_good(64, 2, 64, 2, 48, 2);
		t.cmdlist = (uint64_t)(uintptr_t)cg.data;
		t.objlist = (uint64_t)(uintptr_t)og.data;
		t.synclist = (uint64_t)(uintptr_t)sg.data;
		print_pair("guard_end_aggregate", &t);
		destroy_guard_region(&cg);
		destroy_guard_region(&og);
		destroy_guard_region(&sg);
	}

	{
		long ps = sysconf(_SC_PAGESIZE);
		void *outer_page = mmap(NULL, (size_t)ps, PROT_READ | PROT_WRITE,
				MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
		struct kgsl_gpu_command t = template_good(64, 2, 64, 2, 48, 2);
		struct run_result c;

		if (outer_page == MAP_FAILED)
			return 2;
		memcpy(outer_page, &t, sizeof(t));
		c = run_ioctl_model((const struct kgsl_gpu_command *)outer_page,
				true, true, outer_page, (size_t)ps);
		printf("CASE copyout_fault candidate_ret=%ld candidate_queue=%d candidate_stage=%s copyout_ret=%d user_timestamp=%u duplicate_submit=%d outer_cmdsize=%u\n",
			c.ret, c.queue_count, c.stage, c.copyout_ret,
			((struct kgsl_gpu_command *)outer_page)->timestamp,
			c.queue_count > 1,
			((struct kgsl_gpu_command *)outer_page)->cmdsize);
		munmap(outer_page, (size_t)ps);
	}

	{
		struct kgsl_gpu_command t = template_good(64, 2, 64, 2, 48, 2);

		print_pair("compat_fixed_width_same_handler", &t);
	}

	return 0;
}

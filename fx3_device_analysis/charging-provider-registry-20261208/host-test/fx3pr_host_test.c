#include <errno.h>
#include <pthread.h>
#include <stdio.h>

#include <linux/module.h>

#include "fx3_provider_registry.h"
#include "host_kernel_shim.h"

static unsigned int checks;
static unsigned int failures;

static void expect_int(int expected, int actual, const char *name)
{
	checks++;
	if (actual == expected) {
		printf("PASS %s: got %d\n", name, actual);
	} else {
		printf("FAIL %s: expected %d got %d\n", name, expected, actual);
		failures++;
	}
}

static void expect_uint(unsigned int expected, unsigned int actual,
			const char *name)
{
	checks++;
	if (actual == expected) {
		printf("PASS %s: got %u\n", name, actual);
	} else {
		printf("FAIL %s: expected %u got %u\n", name, expected, actual);
		failures++;
	}
}

static void expect_bool(bool expected, bool actual, const char *name)
{
	checks++;
	if (actual == expected) {
		printf("PASS %s: got %s\n", name, actual ? "true" : "false");
	} else {
		printf("FAIL %s: expected %s got %s\n", name,
		       expected ? "true" : "false", actual ? "true" : "false");
		failures++;
	}
}

struct callback_state {
	unsigned int magic;
	int result;
	unsigned int calls;
};

static int test_check_ready(void *context)
{
	struct callback_state *state;

	state = context;
	if (!state || state->magic != 0x46583350U)
		return -EFAULT;
	state->calls++;
	return state->result;
}

static void test_absent_unready_and_builtin(void)
{
	struct fx3_provider_desc desc;
	struct fx3_provider_token *token;
	struct fx3_provider_lease *lease;
	struct callback_state state;
	int ret;
	enum fx3_provider_id id;

	puts("TEST absent/unready/builtin-owner");
	for (id = FX3_PROVIDER_ID_SMB5; id < FX3_PROVIDER_ID_COUNT; id++) {
		lease = (struct fx3_provider_lease *)0x1;
		ret = fx3_provider_acquire(id, &lease);
		expect_int(-ENODEV, ret, "initial absent acquire");
	}

	state.magic = 0x46583350U;
	state.result = 0;
	state.calls = 0;
	desc.id = FX3_PROVIDER_ID_SMB5;
	desc.check_ready = test_check_ready;
	desc.context = &state;
	desc.owner = NULL;
	token = NULL;
	ret = fx3_provider_register(&desc, &token);
	expect_int(0, ret, "register built-in owner");

	lease = (struct fx3_provider_lease *)0x1;
	ret = fx3_provider_acquire(FX3_PROVIDER_ID_SMB5, &lease);
	expect_int(-EAGAIN, ret, "unpublished acquire");

	ret = fx3_provider_publish(token);
	expect_int(0, ret, "publish built-in provider");
	lease = NULL;
	ret = fx3_provider_acquire(FX3_PROVIDER_ID_SMB5, &lease);
	expect_int(0, ret, "acquire published built-in provider");
	ret = fx3_provider_check_ready(lease);
	expect_int(0, ret, "check built-in provider");
	fx3_provider_release(lease);
	ret = fx3_provider_unregister(token);
	expect_int(0, ret, "unregister built-in provider");

	lease = (struct fx3_provider_lease *)0x1;
	ret = fx3_provider_acquire(FX3_PROVIDER_ID_SMB5, &lease);
	expect_int(-ENODEV, ret, "post-unregister acquire");
}

static void test_bad_inputs(void)
{
	struct fx3_provider_desc desc;
	struct fx3_provider_token *token;
	struct fx3_provider_lease *lease;
	int ret;

	puts("TEST bad-inputs");
	token = (struct fx3_provider_token *)0x1;
	ret = fx3_provider_register(NULL, &token);
	expect_int(-EINVAL, ret, "register null descriptor");
	ret = fx3_provider_register(&desc, NULL);
	expect_int(-EINVAL, ret, "register null token output");

	desc.id = FX3_PROVIDER_ID_MP2650;
	desc.check_ready = NULL;
	desc.context = NULL;
	desc.owner = NULL;
	token = (struct fx3_provider_token *)0x1;
	ret = fx3_provider_register(&desc, &token);
	expect_int(-EINVAL, ret, "register missing callback");

	desc.check_ready = test_check_ready;
	desc.id = FX3_PROVIDER_ID_COUNT;
	ret = fx3_provider_register(&desc, &token);
	expect_int(-ERANGE, ret, "register count ID");
	desc.id = (enum fx3_provider_id)-1;
	ret = fx3_provider_register(&desc, &token);
	expect_int(-ERANGE, ret, "register negative ID");

	ret = fx3_provider_publish(NULL);
	expect_int(-EINVAL, ret, "publish null token");
	lease = NULL;
	ret = fx3_provider_acquire(FX3_PROVIDER_ID_COUNT, &lease);
	expect_int(-ERANGE, ret, "acquire count ID");
	ret = fx3_provider_acquire((enum fx3_provider_id)-1, &lease);
	expect_int(-ERANGE, ret, "acquire negative ID");
	ret = fx3_provider_acquire(FX3_PROVIDER_ID_MP2650, NULL);
	expect_int(-EINVAL, ret, "acquire null lease output");
	ret = fx3_provider_check_ready(NULL);
	expect_int(-EINVAL, ret, "check null lease");
	ret = fx3_provider_unregister(NULL);
	expect_int(-EINVAL, ret, "unregister null token");
	fx3_provider_release(NULL);
	checks++;
	puts("PASS release null lease no-op");
}

static void test_duplicate_active(void)
{
	struct fx3_provider_desc desc;
	struct fx3_provider_token *token;
	struct fx3_provider_token *duplicate;
	struct callback_state state;
	int ret;

	puts("TEST duplicate-active");
	state.magic = 0x46583350U;
	state.result = 0;
	state.calls = 0;
	desc.id = FX3_PROVIDER_ID_MP2650;
	desc.check_ready = test_check_ready;
	desc.context = &state;
	desc.owner = NULL;
	token = NULL;
	ret = fx3_provider_register(&desc, &token);
	expect_int(0, ret, "register duplicate-test provider");
	duplicate = (struct fx3_provider_token *)0x1;
	ret = fx3_provider_register(&desc, &duplicate);
	expect_int(-EEXIST, ret, "active duplicate register");
	ret = fx3_provider_unregister(token);
	expect_int(0, ret, "unregister duplicate-test provider");
}

static void test_callback_errno(void)
{
	struct fx3_provider_desc desc;
	struct fx3_provider_token *token;
	struct fx3_provider_lease *lease;
	struct callback_state state;
	int ret;

	puts("TEST callback-errno");
	state.magic = 0x46583350U;
	state.result = -ENODATA;
	state.calls = 0;
	desc.id = FX3_PROVIDER_ID_GAUGE;
	desc.check_ready = test_check_ready;
	desc.context = &state;
	desc.owner = NULL;
	token = NULL;
	ret = fx3_provider_register(&desc, &token);
	expect_int(0, ret, "register callback provider");
	ret = fx3_provider_publish(token);
	expect_int(0, ret, "publish callback provider");
	lease = (struct fx3_provider_lease *)0x1;
	ret = fx3_provider_acquire(FX3_PROVIDER_ID_GAUGE, &lease);
	expect_int(-ENODATA, ret, "acquire propagates callback ENODATA");
	expect_bool(true, lease == (struct fx3_provider_lease *)0x1,
		    "failed acquire leaves output untouched");
	state.magic = 0x46583350U;
	state.result = 0;
	lease = NULL;
	ret = fx3_provider_acquire(FX3_PROVIDER_ID_GAUGE, &lease);
	expect_int(0, ret, "acquire callback provider");

	state.result = -ENODATA;
	ret = fx3_provider_check_ready(lease);
	expect_int(-ENODATA, ret, "callback ENODATA propagated");
	state.magic = 0x46583350U;
	state.result = -EAGAIN;
	ret = fx3_provider_check_ready(lease);
	expect_int(-EAGAIN, ret, "callback EAGAIN propagated");
	state.magic = 0x46583350U;
	state.result = 0;
	ret = fx3_provider_check_ready(lease);
	expect_int(0, ret, "callback success propagated");
	expect_uint(5, state.calls, "callback call count");

	fx3_provider_release(lease);
	ret = fx3_provider_unregister(token);
	expect_int(0, ret, "unregister callback provider");
}

static void test_module_pin(void)
{
	struct fx3_provider_desc desc;
	struct fx3_provider_token *token;
	struct fx3_provider_lease *lease;
	struct callback_state state;
	struct module owner;
	int ret;

	puts("TEST module-pin");
	host_module_init(&owner);
	state.magic = 0x46583350U;
	state.result = 0;
	state.calls = 0;
	desc.id = FX3_PROVIDER_ID_USBTEMP;
	desc.check_ready = test_check_ready;
	desc.context = &state;
	desc.owner = &owner;
	token = NULL;
	ret = fx3_provider_register(&desc, &token);
	expect_int(0, ret, "register module-owned provider");
	ret = fx3_provider_publish(token);
	expect_int(0, ret, "publish module-owned provider");
	lease = NULL;
	ret = fx3_provider_acquire(FX3_PROVIDER_ID_USBTEMP, &lease);
	expect_int(0, ret, "acquire module-owned provider");
	expect_uint(1, host_module_refs(&owner), "lease module ref count");
	expect_bool(false, host_module_would_unload(&owner),
		    "lease module pin blocks unload");
	fx3_provider_release(lease);
	expect_uint(0, host_module_refs(&owner), "release drops module ref");
	expect_bool(true, host_module_would_unload(&owner),
		    "released module can unload");

	host_module_mark_going(&owner);
	lease = (struct fx3_provider_lease *)0x1;
	ret = fx3_provider_acquire(FX3_PROVIDER_ID_USBTEMP, &lease);
	expect_int(-EAGAIN, ret, "going owner acquire fails");
	expect_uint(0, host_module_refs(&owner), "failed acquire leaves no ref");
	ret = fx3_provider_unregister(token);
	expect_int(0, ret, "unregister module-owned provider");
}

struct drain_work {
	struct fx3_provider_token *token;
	int result;
};

static void *drain_unregister_worker(void *arg)
{
	struct drain_work *work;

	work = arg;
	work->result = fx3_provider_unregister(work->token);
	return NULL;
}

static void test_drain_and_reregister(void)
{
	struct fx3_provider_desc desc;
	struct fx3_provider_token *token;
	struct fx3_provider_token *retry_token;
	struct fx3_provider_lease *lease;
	struct fx3_provider_lease *blocked_lease;
	struct callback_state state;
	struct drain_work work;
	pthread_t thread;
	int ret;

	puts("TEST acquire-remove-drain-reregister");
	state.magic = 0x46583350U;
	state.result = 0;
	state.calls = 0;
	desc.id = FX3_PROVIDER_ID_BOARD;
	desc.check_ready = test_check_ready;
	desc.context = &state;
	desc.owner = NULL;
	token = NULL;
	ret = fx3_provider_register(&desc, &token);
	expect_int(0, ret, "register drain provider");
	ret = fx3_provider_publish(token);
	expect_int(0, ret, "publish drain provider");
	lease = NULL;
	ret = fx3_provider_acquire(FX3_PROVIDER_ID_BOARD, &lease);
	expect_int(0, ret, "acquire lease before drain");

	work.token = token;
	work.result = 999;
	ret = pthread_create(&thread, NULL, drain_unregister_worker, &work);
	expect_int(0, ret, "create unregister thread");
	ret = host_completion_wait_for_waiters(1, 5000);
	expect_int(0, ret, "unregister waits for active lease");

	blocked_lease = (struct fx3_provider_lease *)0x1;
	ret = fx3_provider_acquire(FX3_PROVIDER_ID_BOARD, &blocked_lease);
	expect_int(-ESHUTDOWN, ret, "draining acquire rejected");
	retry_token = (struct fx3_provider_token *)0x1;
	ret = fx3_provider_register(&desc, &retry_token);
	expect_int(-EEXIST, ret, "draining duplicate register rejected");

	fx3_provider_release(lease);
	ret = pthread_join(thread, NULL);
	expect_int(0, ret, "join unregister thread");
	expect_int(0, work.result, "drain unregister result");
	expect_uint(0, host_completion_waiter_count(), "completion waiter drained");

	blocked_lease = (struct fx3_provider_lease *)0x1;
	ret = fx3_provider_acquire(FX3_PROVIDER_ID_BOARD, &blocked_lease);
	expect_int(-ENODEV, ret, "drained ID absent acquire");

	retry_token = NULL;
	ret = fx3_provider_register(&desc, &retry_token);
	expect_int(0, ret, "re-register drained ID");
	ret = fx3_provider_publish(retry_token);
	expect_int(0, ret, "publish re-registered ID");
	lease = NULL;
	ret = fx3_provider_acquire(FX3_PROVIDER_ID_BOARD, &lease);
	expect_int(0, ret, "acquire re-registered ID");
	fx3_provider_release(lease);
	ret = fx3_provider_unregister(retry_token);
	expect_int(0, ret, "unregister re-registered ID");
}

int main(void)
{
	puts("fx3pr host lifecycle shim test: pthread/model only, not kernel runtime");
	test_absent_unready_and_builtin();
	test_bad_inputs();
	test_duplicate_active();
	test_callback_errno();
	test_module_pin();
	test_drain_and_reregister();

	if (failures) {
		printf("HOST-LIFECHECK FAIL %u/%u checks failed\n", failures, checks);
		return 1;
	}
	printf("HOST-LIFECHECK PASS %u/%u checks\n", checks, checks);
	return 0;
}

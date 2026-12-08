#include <errno.h>
#include <pthread.h>
#include <time.h>

#include <linux/completion.h>
#include <linux/module.h>
#include <linux/mutex.h>

#include "host_kernel_shim.h"

struct module fx3host_this_module;

void mutex_init(struct mutex *lock)
{
	pthread_mutex_init(&lock->inner, NULL);
}

void mutex_lock(struct mutex *lock)
{
	pthread_mutex_lock(&lock->inner);
}

void mutex_unlock(struct mutex *lock)
{
	pthread_mutex_unlock(&lock->inner);
}

void init_completion(struct completion *completion)
{
	pthread_mutex_init(&completion->lock, NULL);
	pthread_cond_init(&completion->cond, NULL);
	completion->done = false;
}

static pthread_mutex_t waiter_observer_lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t waiter_observer_cond = PTHREAD_COND_INITIALIZER;
static unsigned int waiter_observer_count;

static void waiter_observer_enter(void)
{
	pthread_mutex_lock(&waiter_observer_lock);
	waiter_observer_count++;
	pthread_cond_broadcast(&waiter_observer_cond);
	pthread_mutex_unlock(&waiter_observer_lock);
}

static void waiter_observer_exit(void)
{
	pthread_mutex_lock(&waiter_observer_lock);
	if (waiter_observer_count)
		waiter_observer_count--;
	pthread_cond_broadcast(&waiter_observer_cond);
	pthread_mutex_unlock(&waiter_observer_lock);
}

void complete(struct completion *completion)
{
	pthread_mutex_lock(&completion->lock);
	completion->done = true;
	pthread_cond_broadcast(&completion->cond);
	pthread_mutex_unlock(&completion->lock);
}

void wait_for_completion(struct completion *completion)
{
	bool noted;

	noted = false;
	pthread_mutex_lock(&completion->lock);
	while (!completion->done) {
		if (!noted) {
			waiter_observer_enter();
			noted = true;
		}
		pthread_cond_wait(&completion->cond, &completion->lock);
	}
	pthread_mutex_unlock(&completion->lock);
	if (noted)
		waiter_observer_exit();
}

unsigned int host_completion_waiter_count(void)
{
	unsigned int count;

	pthread_mutex_lock(&waiter_observer_lock);
	count = waiter_observer_count;
	pthread_mutex_unlock(&waiter_observer_lock);
	return count;
}

int host_completion_wait_for_waiters(unsigned int target,
				     unsigned int timeout_ms)
{
	struct timespec deadline;
	int ret;
	int status;

	clock_gettime(CLOCK_REALTIME, &deadline);
	deadline.tv_sec += timeout_ms / 1000;
	deadline.tv_nsec += (long)(timeout_ms % 1000) * 1000000L;
	if (deadline.tv_nsec >= 1000000000L) {
		deadline.tv_sec++;
		deadline.tv_nsec -= 1000000000L;
	}

	status = 0;
	pthread_mutex_lock(&waiter_observer_lock);
	while (waiter_observer_count < target) {
		ret = pthread_cond_timedwait(&waiter_observer_cond,
					     &waiter_observer_lock, &deadline);
		if (ret) {
			status = -ETIMEDOUT;
			break;
		}
	}
	pthread_mutex_unlock(&waiter_observer_lock);
	return status;
}

bool try_module_get(struct module *module)
{
	bool ret;

	ret = true;
	if (module) {
		pthread_mutex_lock(&module->lock);
		if (module->live) {
			module->refs++;
			ret = true;
		} else {
			ret = false;
		}
		pthread_mutex_unlock(&module->lock);
	}
	return ret;
}

void module_put(struct module *module)
{
	if (module) {
		pthread_mutex_lock(&module->lock);
		if (module->refs)
			module->refs--;
		pthread_mutex_unlock(&module->lock);
	}
}

void host_module_init(struct module *module)
{
	pthread_mutex_init(&module->lock, NULL);
	module->refs = 0;
	module->live = true;
}

void host_module_mark_going(struct module *module)
{
	pthread_mutex_lock(&module->lock);
	module->live = false;
	pthread_mutex_unlock(&module->lock);
}

void host_module_revive(struct module *module)
{
	pthread_mutex_lock(&module->lock);
	module->live = true;
	pthread_mutex_unlock(&module->lock);
}

unsigned int host_module_refs(struct module *module)
{
	unsigned int refs;

	pthread_mutex_lock(&module->lock);
	refs = module->refs;
	pthread_mutex_unlock(&module->lock);
	return refs;
}

bool host_module_would_unload(struct module *module)
{
	bool would_unload;

	pthread_mutex_lock(&module->lock);
	would_unload = module->refs == 0;
	pthread_mutex_unlock(&module->lock);
	return would_unload;
}

#include <time.h>

u64 get_jiffies_64(void)
{
	struct timespec ts;

	clock_gettime(CLOCK_MONOTONIC, &ts);
	return (u64)ts.tv_sec * 1000ULL + (u64)ts.tv_nsec / 1000000ULL;
}

u64 jiffies_to_msecs(u64 jiffies)
{
	return jiffies;
}

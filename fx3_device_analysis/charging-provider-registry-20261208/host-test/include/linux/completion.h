#ifndef _LINUX_COMPLETION_H
#define _LINUX_COMPLETION_H
#include <pthread.h>
#include <stdbool.h>
struct completion {
	pthread_mutex_t lock;
	pthread_cond_t cond;
	bool done;
};
void init_completion(struct completion *completion);
void complete(struct completion *completion);
void wait_for_completion(struct completion *completion);
#endif

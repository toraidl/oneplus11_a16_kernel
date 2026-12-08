#ifndef _LINUX_MUTEX_H
#define _LINUX_MUTEX_H
#include <pthread.h>
struct mutex {
	pthread_mutex_t inner;
};
#define MUTEX_INITIALIZER { PTHREAD_MUTEX_INITIALIZER }
#define DEFINE_MUTEX(name) struct mutex name = MUTEX_INITIALIZER
void mutex_init(struct mutex *lock);
void mutex_lock(struct mutex *lock);
void mutex_unlock(struct mutex *lock);
#endif

#ifndef _LINUX_MODULE_H
#define _LINUX_MODULE_H
#include <pthread.h>
#include <stdbool.h>
struct module {
	pthread_mutex_t lock;
	unsigned int refs;
	bool live;
};
#define THIS_MODULE ((struct module *)0)
bool try_module_get(struct module *module);
void module_put(struct module *module);
#define __init
#define __exit
#define module_init(initfn) \
	static int (*host_module_init_reference)(void) __attribute__((unused)) = (initfn)
#define module_exit(exitfn) \
	static void (*host_module_exit_reference)(void) __attribute__((unused)) = (exitfn)
#define MODULE_LICENSE(text) \
	static const char host_module_license[] __attribute__((unused)) = (text)
#define MODULE_DESCRIPTION(text) \
	static const char host_module_description[] __attribute__((unused)) = (text)
#endif

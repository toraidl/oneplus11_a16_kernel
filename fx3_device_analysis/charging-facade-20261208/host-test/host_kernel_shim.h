#ifndef FX3PR_HOST_KERNEL_SHIM_H
#define FX3PR_HOST_KERNEL_SHIM_H

#include <stdbool.h>

struct module;

void host_module_init(struct module *module);
void host_module_mark_going(struct module *module);
void host_module_revive(struct module *module);
unsigned int host_module_refs(struct module *module);
bool host_module_would_unload(struct module *module);
unsigned int host_completion_waiter_count(void);
int host_completion_wait_for_waiters(unsigned int target,
				     unsigned int timeout_ms);

#endif

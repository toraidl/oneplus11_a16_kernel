#ifndef HT_MODULE_H
#define HT_MODULE_H
struct module { int unused; };
int try_module_get(struct module *m);
void module_put(struct module *m);
#endif

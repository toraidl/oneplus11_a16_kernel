#ifndef HT_NOTIFIER_H
#define HT_NOTIFIER_H
struct notifier_block { int (*notifier_call)(struct notifier_block *, unsigned long, void *); struct notifier_block *next; int priority; };
#define NOTIFY_OK 0
struct atomic_notifier_head { struct notifier_block *head; };
#define ATOMIC_INIT_NOTIFIER_HEAD(x) do { (x)->head = 0; } while (0)
int atomic_notifier_call_chain(struct atomic_notifier_head *nh, unsigned long val, void *v);
int atomic_notifier_chain_register(struct atomic_notifier_head *nh, struct notifier_block *nb);
int atomic_notifier_chain_unregister(struct atomic_notifier_head *nh, struct notifier_block *nb);
#endif

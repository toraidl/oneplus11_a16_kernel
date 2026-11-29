#ifndef HT_KERNEL_H
#define HT_KERNEL_H
#include <stdio.h>
#include <string.h>
#include <linux/types.h>
#define ARRAY_SIZE(a) (sizeof(a)/sizeof((a)[0]))
#define container_of(ptr, type, member) ((type *)((char *)(ptr) - offsetof(type, member)))
#define BIT(x) (1U << (x))
struct list_head { struct list_head *next, *prev; };
#define LIST_HEAD(name) struct list_head name = { &(name), &(name) }
static inline void INIT_LIST_HEAD(struct list_head *list) { list->next = list; list->prev = list; }
static inline void __list_add(struct list_head *n, struct list_head *prev, struct list_head *next) { next->prev=n; n->next=next; n->prev=prev; prev->next=n; }
static inline void list_add_tail(struct list_head *n, struct list_head *head) { __list_add(n, head->prev, head); }
static inline void list_del(struct list_head *entry) { entry->next->prev=entry->prev; entry->prev->next=entry->next; entry->next=entry; entry->prev=entry; }
#define list_entry(ptr,type,member) container_of(ptr,type,member)
#define list_for_each_entry(pos, head, member) for (pos = list_entry((head)->next, typeof(*pos), member); &pos->member != (head); pos = list_entry(pos->member.next, typeof(*pos), member))
struct spinlock { int unused; };
#define DEFINE_SPINLOCK(x) struct spinlock x = {0}
#define spin_lock_irqsave(lock, flags) do { (void)(lock); (flags)=0; } while (0)
#define spin_unlock_irqrestore(lock, flags) do { (void)(lock); (void)(flags); } while (0)
struct work_struct;
typedef void (*work_func_t)(struct work_struct *work);
struct work_struct { work_func_t func; };
#define INIT_WORK(work, fn) do { (work)->func = (fn); } while (0)
int schedule_work(struct work_struct *work);
#define pr_debug(fmt, ...) do { } while (0)
#define GFP_KERNEL 0
#define ENOMEM 12
#define EINVAL 22
#define ENODEV 19
#define EPROBE_DEFER 517
#define EBUSY 16
#define ENXIO 6
#define EIO 5
#endif

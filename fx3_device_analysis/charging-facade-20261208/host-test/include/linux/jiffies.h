#ifndef _LINUX_JIFFIES_H
#define _LINUX_JIFFIES_H
#include <linux/types.h>
u64 get_jiffies_64(void);
u64 jiffies_to_msecs(u64 jiffies);
#endif

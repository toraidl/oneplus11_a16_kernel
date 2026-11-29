// SPDX-License-Identifier: GPL-2.0
#include <linux/module.h>
#include <linux/io.h>
#include <linux/memremap.h>
#include <linux/string.h>
#include <linux/libnvdimm.h>

#define FX3_LOG_PHYS 0x9fe00000ULL
#define FX3_LOG_SIZE 0x200000ULL
#define FX3_MARK_OFF 0x1fff00ULL

static int __init fx3_memmarker_init(void)
{
	void *base;
	char *p;

	base = memremap(FX3_LOG_PHYS, FX3_LOG_SIZE, MEMREMAP_WB);
	if (!base)
		return -ENOMEM;
	p = base + FX3_MARK_OFF;
	strscpy(p, "FX3_515_MEMMARKER_LOADED\n", 64);
	strscpy(p + 64, "FX3_515_KERNEL_AND_MODULE_OK\n", 64);
	arch_wb_cache_pmem(p, 256);
	memunmap(base);
	pr_info("fx3_memmarker loaded\n");
	return 0;
}

static void __exit fx3_memmarker_exit(void)
{
	pr_info("fx3_memmarker exit\n");
}

module_init(fx3_memmarker_init);
module_exit(fx3_memmarker_exit);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Find X3 5.15 boot memory marker");

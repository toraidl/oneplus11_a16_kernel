// SPDX-License-Identifier: GPL-2.0
/* Read-only probe of the qcom,msm-imem window at 0x146bf000. */
#include <linux/io.h>
#include <linux/kernel.h>
#include <linux/module.h>

#define FX3_IMEM_BASE 0x146bf000UL
#define FX3_IMEM_SIZE 0x1000UL
#define FX3_IMEM_OFF  0x6b0UL

static int __init fx3_imem_read_init(void)
{
	void __iomem *base;
	u32 v0, v1;

	base = ioremap(FX3_IMEM_BASE, FX3_IMEM_SIZE);
	if (!base)
		return -ENOMEM;
	v0 = readl(base + FX3_IMEM_OFF);
	v1 = readl(base + FX3_IMEM_OFF + 4);
	pr_info("FX3IMEM: read_off=%#lx v0=%08x v1=%08x\n",
		(unsigned long)FX3_IMEM_OFF, v0, v1);
	iounmap(base);
	return 0;
}

static void __exit fx3_imem_read_exit(void)
{
}

module_init(fx3_imem_read_init);
module_exit(fx3_imem_read_exit);
MODULE_LICENSE("GPL v2");
MODULE_DESCRIPTION("Find X3 IMEM read-only probe");

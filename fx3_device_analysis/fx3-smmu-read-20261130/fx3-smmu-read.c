// SPDX-License-Identifier: GPL-2.0
/* Raw read-only probe of the apps-SMMU register block at 0x15000000.
 * No driver, no write, no reset: ID0/ID1/ID2 only. */
#include <linux/io.h>
#include <linux/kernel.h>
#include <linux/module.h>

#define FX3_SMMU_BASE 0x15000000UL
#define FX3_SMMU_SIZE 0x1000UL

static int __init fx3_smmu_read_init(void)
{
	void __iomem *base;
	u32 id0, id1, id2;

	base = ioremap(FX3_SMMU_BASE, FX3_SMMU_SIZE);
	if (!base)
		return -ENOMEM;
	id0 = readl(base + 0x00);
	id1 = readl(base + 0x04);
	id2 = readl(base + 0x08);
	pr_info("FX3SMMU: id0=%08x id1=%08x id2=%08x\n", id0, id1, id2);
	iounmap(base);
	return 0;
}

static void __exit fx3_smmu_read_exit(void) {}
module_init(fx3_smmu_read_init);
module_exit(fx3_smmu_read_exit);
MODULE_LICENSE("GPL v2");
MODULE_DESCRIPTION("Find X3 apps-SMMU raw ID read");

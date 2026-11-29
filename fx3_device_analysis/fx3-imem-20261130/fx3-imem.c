// SPDX-License-Identifier: GPL-2.0
/* Persistent IMEM marker for the Find X3 kexec bring-up.
 * Reads the previous marker, prints it, then writes a new one into the
 * documented-free gap of the 4 KiB qcom,msm-imem region at 0x146bf000.
 * No other MMIO is touched.  mode=1 makes it read-only. */
#include <linux/io.h>
#include <linux/kernel.h>
#include <linux/module.h>
#include <linux/moduleparam.h>

#define FX3_IMEM_BASE 0x146bf000UL
#define FX3_IMEM_SIZE 0x1000UL
#define FX3_IMEM_OFF  0x800UL
#define FX3_IMEM_MAGIC 0x46583331U /* "FX31" */
#define FX3_IMEM_TAG   0x494d454dU /* "IMEM" */

static int mode;
module_param(mode, int, 0444);
MODULE_PARM_DESC(mode, "0=read previous then write next, 1=read only");

static int __init fx3_imem_init(void)
{
	void __iomem *base;
	u32 prev_magic, prev_tag, prev_seq, next_seq;

	base = ioremap(FX3_IMEM_BASE, FX3_IMEM_SIZE);
	if (!base)
		return -ENOMEM;

	prev_magic = readl(base + FX3_IMEM_OFF);
	prev_tag = readl(base + FX3_IMEM_OFF + 4);
	prev_seq = readl(base + FX3_IMEM_OFF + 8);
	pr_info("FX3IMEM: prev_magic=%08x prev_tag=%08x prev_seq=%08x\n",
		prev_magic, prev_tag, prev_seq);

	if (mode == 0) {
		next_seq = (prev_magic == FX3_IMEM_MAGIC &&
			    prev_tag == FX3_IMEM_TAG) ? prev_seq + 1 : 1;
		writel(FX3_IMEM_MAGIC, base + FX3_IMEM_OFF);
		writel(FX3_IMEM_TAG, base + FX3_IMEM_OFF + 4);
		writel(next_seq, base + FX3_IMEM_OFF + 8);
		wmb();
		pr_info("FX3IMEM: wrote magic=%08x tag=%08x seq=%08x\n",
			FX3_IMEM_MAGIC, FX3_IMEM_TAG, next_seq);
	}

	iounmap(base);
	return 0;
}

static void __exit fx3_imem_exit(void)
{
}

module_init(fx3_imem_init);
module_exit(fx3_imem_exit);
MODULE_LICENSE("GPL v2");
MODULE_DESCRIPTION("Find X3 IMEM persistent marker");

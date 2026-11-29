// SPDX-License-Identifier: GPL-2.0
/* IMEM stage marker at the documented-free gap 0x6e0.
 * init reads the previous magic/tag/seq/stage, writes a new seq, then
 * exposes /dev/fx3imem where userspace writes a stage number that is
 * stored at 0x6ec.  All accesses are 32-bit MMIO to 0x146bf000. */
#include <linux/fs.h>
#include <linux/io.h>
#include <linux/kernel.h>
#include <linux/kobject.h>
#include <linux/miscdevice.h>
#include <linux/sysfs.h>
#include <linux/module.h>
#include <linux/uaccess.h>

#define FX3_IMEM_BASE 0x146bf000UL
#define FX3_IMEM_SIZE 0x1000UL
#define FX3_OFF_MAGIC 0x6e0UL
#define FX3_OFF_TAG   0x6e4UL
#define FX3_OFF_SEQ   0x6e8UL
#define FX3_OFF_STAGE 0x6ecUL
#define FX3_MAGIC 0x46583331U
#define FX3_TAG   0x494d454dU

static void __iomem *fx3_imem;
static struct kobject *fx3_kobj;

static ssize_t fx3_stage_write(struct file *file, const char __user *ubuf,
			       size_t len, loff_t *off)
{
	char buf[16];
	unsigned long stage;
	u32 seq;

	if (len == 0 || len >= sizeof(buf))
		return -EINVAL;
	if (copy_from_user(buf, ubuf, len))
		return -EFAULT;
	buf[len] = 0;
	if (kstrtoul(buf, 0, &stage))
		return -EINVAL;
	seq = readl(fx3_imem + FX3_OFF_SEQ);
	writel((u32)stage, fx3_imem + FX3_OFF_STAGE);
	wmb();
	pr_info("FX3IMEM: stage=%lu seq=%08x\n", stage, seq);
	return len;
}

static ssize_t fx3_stage_store(struct kobject *kobj,
			       struct kobj_attribute *attr,
			       const char *buf, size_t len)
{
	unsigned long stage;
	u32 seq;

	if (kstrtoul(buf, 0, &stage))
		return -EINVAL;
	seq = readl(fx3_imem + FX3_OFF_SEQ);
	writel((u32)stage, fx3_imem + FX3_OFF_STAGE);
	wmb();
	pr_info("FX3IMEM: stage=%lu seq=%08x\n", stage, seq);
	return len;
}

static struct kobj_attribute fx3_stage_attr =
	__ATTR(stage, 0200, NULL, fx3_stage_store);

static const struct file_operations fx3_fops = {
	.owner = THIS_MODULE,
	.write = fx3_stage_write,
};

static struct miscdevice fx3_misc = {
	.minor = MISC_DYNAMIC_MINOR,
	.name = "fx3imem",
	.fops = &fx3_fops,
	.mode = 0600,
};

static int __init fx3_imem_write_init(void)
{
	u32 prev_magic, prev_tag, prev_seq, prev_stage, next_seq;
	int ret;

	fx3_imem = ioremap(FX3_IMEM_BASE, FX3_IMEM_SIZE);
	if (!fx3_imem)
		return -ENOMEM;

	prev_magic = readl(fx3_imem + FX3_OFF_MAGIC);
	prev_tag = readl(fx3_imem + FX3_OFF_TAG);
	prev_seq = readl(fx3_imem + FX3_OFF_SEQ);
	prev_stage = readl(fx3_imem + FX3_OFF_STAGE);
	pr_info("FX3IMEM: prev magic=%08x tag=%08x seq=%08x stage=%08x\n",
		prev_magic, prev_tag, prev_seq, prev_stage);

	next_seq = (prev_magic == FX3_MAGIC && prev_tag == FX3_TAG) ?
		prev_seq + 1 : 1;
	writel(FX3_MAGIC, fx3_imem + FX3_OFF_MAGIC);
	writel(FX3_TAG, fx3_imem + FX3_OFF_TAG);
	writel(next_seq, fx3_imem + FX3_OFF_SEQ);
	writel(1, fx3_imem + FX3_OFF_STAGE);
	wmb();
	pr_info("FX3IMEM: wrote magic=%08x tag=%08x seq=%08x stage=1\n",
		FX3_MAGIC, FX3_TAG, next_seq);

	ret = misc_register(&fx3_misc);
	if (ret) {
		pr_err("FX3IMEM: misc_register failed rc=%d\n", ret);
		iounmap(fx3_imem);
		return ret;
	}
	fx3_kobj = kobject_create_and_add("fx3imem", kernel_kobj);
	if (!fx3_kobj) {
		pr_err("FX3IMEM: kobject_create failed\n");
		misc_deregister(&fx3_misc);
		iounmap(fx3_imem);
		return -ENOMEM;
	}
	ret = sysfs_create_file(fx3_kobj, &fx3_stage_attr.attr);
	if (ret) {
		pr_err("FX3IMEM: sysfs_create_file failed rc=%d\n", ret);
		kobject_put(fx3_kobj);
		misc_deregister(&fx3_misc);
		iounmap(fx3_imem);
		return ret;
	}
	return 0;
}

static void __exit fx3_imem_write_exit(void)
{
	sysfs_remove_file(fx3_kobj, &fx3_stage_attr.attr);
	kobject_put(fx3_kobj);
	misc_deregister(&fx3_misc);
	iounmap(fx3_imem);
}

module_init(fx3_imem_write_init);
module_exit(fx3_imem_write_exit);
MODULE_LICENSE("GPL v2");
MODULE_DESCRIPTION("Find X3 IMEM stage marker");

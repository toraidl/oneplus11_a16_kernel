// SPDX-License-Identifier: GPL-2.0-only
#include <linux/cred.h>
#include <linux/device.h>
#include <linux/kobject.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/of_platform.h>
#include <linux/platform_device.h>
#include <linux/remoteproc.h>
#include <linux/sysfs.h>
#include <linux/uidgid.h>
#include <linux/workqueue.h>

#define RPROC_BOOT_MAX_RETRIES 90
#define RPROC_BOOT_RETRY_MS 1000

struct dsp_boot_ctx {
	const char *name;
	const char *compat;
	struct delayed_work work;
	struct rproc *rproc;
	bool booted;
	unsigned int retries;
};

static struct dsp_boot_ctx cdsp_ctx = {
	.name = "CDSP",
	.compat = "qcom,kona-cdsp-pas",
};

static struct dsp_boot_ctx adsp_ctx = {
	.name = "ADSP",
	.compat = "qcom,kona-adsp-pas",
};

static struct kobject *boot_cdsp_kobj;

static int match_rproc_child(struct device *dev, void *data)
{
	return dev->class && dev->class->name &&
	       !strcmp(dev->class->name, "remoteproc");
}

static struct rproc *find_rproc_by_compat(const char *compat)
{
	struct device_node *np;
	struct platform_device *pdev;
	struct device *child;
	struct rproc *rproc;

	np = of_find_compatible_node(NULL, NULL, compat);
	if (!np)
		return NULL;
	pdev = of_find_device_by_node(np);
	of_node_put(np);
	if (!pdev)
		return NULL;
	child = device_find_child(&pdev->dev, NULL, match_rproc_child);
	put_device(&pdev->dev);
	if (!child)
		return NULL;
	rproc = container_of(child, struct rproc, dev);
	if (rproc->dev.parent && rproc->dev.parent->driver &&
	    !try_module_get(rproc->dev.parent->driver->owner)) {
		put_device(child);
		return NULL;
	}
	return rproc;
}

/*
 * Stock OnePlus 8T fstab mounts /vendor/firmware_mnt as vfat with
 * uid=1000,gid=1000,dmask=227,fmask=337 (0550/0440). Under Enforcing,
 * u:r:kernel:s0 has full SELinux read permission on firmware_file, but
 * a uid=0 kworker fails DAC without CAP_DAC_READ_SEARCH/CAP_DAC_OVERRIDE.
 * Setting fsuid/fsgid=1000 while retaining u:r:kernel:s0 satisfies DAC
 * cleanly on both Find X3 (0555/0444) and OnePlus 8T (0550/0440).
 */
static int rproc_boot_as_system(struct rproc *rproc)
{
	struct cred *cred;
	const struct cred *old_cred;
	int rc;

	cred = prepare_kernel_cred(NULL);
	if (!cred)
		return rproc_boot(rproc);

	cred->fsuid = KUIDT_INIT(1000);
	cred->fsgid = KGIDT_INIT(1000);
	old_cred = override_creds(cred);
	rc = rproc_boot(rproc);
	revert_creds(old_cred);
	put_cred(cred);
	return rc;
}

static void dsp_boot_work_fn(struct work_struct *work)
{
	struct dsp_boot_ctx *ctx =
		container_of(work, struct dsp_boot_ctx, work.work);
	int rc;

	if (ctx->booted)
		return;

	if (!ctx->rproc)
		ctx->rproc = find_rproc_by_compat(ctx->compat);

	if (!ctx->rproc) {
		if (ctx->retries < RPROC_BOOT_MAX_RETRIES) {
			ctx->retries++;
			schedule_delayed_work(&ctx->work,
					      msecs_to_jiffies(RPROC_BOOT_RETRY_MS));
		} else {
			pr_err("fx3_cdsp_boot: %s remoteproc not found after %u retries\n",
			       ctx->name, ctx->retries);
		}
		return;
	}

	rc = rproc_boot_as_system(ctx->rproc);
	if (rc) {
		if (ctx->retries < RPROC_BOOT_MAX_RETRIES) {
			ctx->retries++;
			pr_info("fx3_cdsp_boot: %s rproc_boot rc=%d retry=%u\n",
				ctx->name, rc, ctx->retries);
			schedule_delayed_work(&ctx->work,
					      msecs_to_jiffies(RPROC_BOOT_RETRY_MS));
		} else {
			pr_err("fx3_cdsp_boot: %s rproc_boot failed rc=%d\n",
			       ctx->name, rc);
		}
		return;
	}

	ctx->booted = true;
	pr_info("fx3_cdsp_boot: %s rproc_boot ok retries=%u\n",
		ctx->name, ctx->retries);
}

static ssize_t cdsp_boot_store(struct kobject *kobj,
			       struct kobj_attribute *attr,
			       const char *buf, size_t count)
{
	unsigned long val = 0;

	if (kstrtoul(buf, 0, &val) == 0 && val == 1)
		schedule_delayed_work(&cdsp_ctx.work, 0);
	return count;
}

static struct kobj_attribute cdsp_boot_attr =
	__ATTR(boot, 0220, NULL, cdsp_boot_store);

static void dsp_ctx_cleanup(struct dsp_boot_ctx *ctx)
{
	cancel_delayed_work_sync(&ctx->work);
	if (ctx->rproc) {
		if (ctx->booted) {
			rproc_shutdown(ctx->rproc);
			ctx->booted = false;
		}
		rproc_put(ctx->rproc);
		ctx->rproc = NULL;
	}
}

static int __init fx3_cdsp_boot_init(void)
{
	INIT_DELAYED_WORK(&cdsp_ctx.work, dsp_boot_work_fn);
	INIT_DELAYED_WORK(&adsp_ctx.work, dsp_boot_work_fn);

	boot_cdsp_kobj = kobject_create_and_add("boot_cdsp", kernel_kobj);
	if (boot_cdsp_kobj) {
		if (sysfs_create_file(boot_cdsp_kobj, &cdsp_boot_attr.attr))
			pr_warn("fx3_cdsp_boot: failed to create /sys/kernel/boot_cdsp/boot\n");
	}

	schedule_delayed_work(&cdsp_ctx.work, msecs_to_jiffies(2000));
	schedule_delayed_work(&adsp_ctx.work, msecs_to_jiffies(3000));
	pr_info("fx3_cdsp_boot: initialized native CDSP+ADSP remoteproc loader (fsuid=1000)\n");
	return 0;
}

static void __exit fx3_cdsp_boot_exit(void)
{
	if (boot_cdsp_kobj) {
		sysfs_remove_file(boot_cdsp_kobj, &cdsp_boot_attr.attr);
		kobject_put(boot_cdsp_kobj);
		boot_cdsp_kobj = NULL;
	}
	dsp_ctx_cleanup(&adsp_ctx);
	dsp_ctx_cleanup(&cdsp_ctx);
}

module_init(fx3_cdsp_boot_init);
module_exit(fx3_cdsp_boot_exit);

MODULE_IMPORT_NS(VFS_internal_I_am_really_a_filesystem_and_am_NOT_a_driver);
MODULE_LICENSE("GPL v2");
MODULE_DESCRIPTION("Native kernel-side CDSP+ADSP remoteproc loader (fsuid=1000 DAC fix) for SM8250 5.15");

// SPDX-License-Identifier: GPL-2.0
/* PM8150 PON SOFT_RB_SPARE marker (base+0x8f).  The PMIC PON block is in
 * the always-on domain; the register is used for the restart reason on a
 * software reboot.  This module reads the previous byte, prints it, and
 * writes 0xa5.  mode=1 makes it read-only. */
#include <linux/device.h>
#include <linux/input.h>
#include <linux/ktime.h>
#include <linux/list.h>
#include <linux/mutex.h>
#include <linux/workqueue.h>
#include <linux/kernel.h>
#include <linux/module.h>
#include <linux/moduleparam.h>
#include <linux/regmap.h>

#define FX3_PON_SPARE 0x8f

struct qpnp_pon_config;
struct pon_regulator;

/* Mirror of the 5.15 msm-kernel struct qpnp_pon layout; only regmap and base
 * are consumed, but the complete prefix is kept so they land at the right
 * offsets. */
struct qpnp_pon {
	struct device		*dev;
	struct regmap		*regmap;
	struct input_dev	*pon_input;
	struct qpnp_pon_config	*pon_cfg;
	struct pon_regulator	*pon_reg_cfg;
	struct list_head	restore_regs;
	struct list_head	list;
	struct mutex		restore_lock;
	struct delayed_work	bark_work;
	struct dentry		*debugfs;
	u16			base;
	u16			pbs_base;
	u8			subtype;
	u8			pon_ver;
	u8			warm_reset_reason1;
	u8			warm_reset_reason2;
	int			num_pon_config;
	int			num_pon_reg;
	int			pon_trigger_reason;
	int			pon_power_off_reason;
	u32			dbc_time_us;
	u32			uvlo;
	int			warm_reset_poff_type;
	int			hard_reset_poff_type;
	int			shutdown_poff_type;
	int			resin_warm_reset_type;
	int			resin_hard_reset_type;
	int			resin_shutdown_type;
	bool			is_spon;
	bool			store_hard_reset_reason;
	bool			resin_hard_reset_disable;
	bool			resin_shutdown_disable;
	bool			ps_hold_hard_reset_disable;
	bool			ps_hold_shutdown_disable;
	bool			kpdpwr_dbc_enable;
	bool			resin_pon_reset;
	ktime_t			kpdpwr_last_release_time;
	bool			legacy_hard_reset_offset;
};

extern struct qpnp_pon *sys_reset_dev;

static struct kobject *fx3_pon_kobj;

static ssize_t fx3_pon_stage_store(struct kobject *kobj,
				   struct kobj_attribute *attr,
				   const char *buf, size_t len)
{
	struct qpnp_pon *pon = sys_reset_dev;
	unsigned long stage;
	int rc;

	if (!pon || !pon->regmap)
		return -ENODEV;
	if (kstrtoul(buf, 0, &stage))
		return -EINVAL;
	rc = regmap_write(pon->regmap, pon->base + FX3_PON_SPARE, stage & 0xff);
	if (rc) {
		pr_err("FX3PON: stage write failed rc=%d\n", rc);
		return rc;
	}
	pr_info("FX3PON: stage=%lu base=0x%x\n", stage, pon->base);
	return len;
}

static struct kobj_attribute fx3_pon_stage_attr =
	__ATTR(stage, 0200, NULL, fx3_pon_stage_store);

static int __init fx3_pon_stage_init(void)
{
	struct qpnp_pon *pon = sys_reset_dev;
	unsigned int prev = 0;
	int rc;

	if (!pon || !pon->regmap) {
		pr_err("FX3PON: sys_reset_dev unavailable\n");
		return -ENODEV;
	}
	rc = regmap_read(pon->regmap, pon->base + FX3_PON_SPARE, &prev);
	pr_info("FX3PON: probe base=0x%x prev=0x%02x rc=%d\n",
		pon->base, prev, rc);
	fx3_pon_kobj = kobject_create_and_add("fx3pon", kernel_kobj);
	if (!fx3_pon_kobj)
		return -ENOMEM;
	rc = sysfs_create_file(fx3_pon_kobj, &fx3_pon_stage_attr.attr);
	if (rc) {
		kobject_put(fx3_pon_kobj);
		return rc;
	}
	return 0;
}

static void __exit fx3_pon_stage_exit(void)
{
	sysfs_remove_file(fx3_pon_kobj, &fx3_pon_stage_attr.attr);
	kobject_put(fx3_pon_kobj);
}

module_init(fx3_pon_stage_init);
module_exit(fx3_pon_stage_exit);
MODULE_LICENSE("GPL v2");
MODULE_DESCRIPTION("Find X3 PM8150 PON spare stage marker");

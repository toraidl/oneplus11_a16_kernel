// SPDX-License-Identifier: GPL-2.0-only
/*
 * Minimal PM8150 PON watchdog pet/control module for the Find X3
 * 5.15 kexec experiment.  This module deliberately depends on the already
 * probed qpnp-power-on driver and uses its exported sys_reset_dev pointer.
 * No platform device, no firmware node, and no device operation is required.
 */
#include <linux/bitops.h>
#include <linux/delay.h>
#include <linux/device.h>
#include <linux/input.h>
#include <linux/jiffies.h>
#include <linux/kthread.h>
#include <linux/ktime.h>
#include <linux/list.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/regmap.h>
#include <linux/sched.h>
#include <linux/slab.h>
#include <linux/types.h>
#include <linux/workqueue.h>

/* Mirror of the 5.15 msm-kernel struct qpnp_pon layout.  Only the regmap,
 * base, subtype and pon_ver fields are consumed here; the complete prefix is
 * retained so those fields land at their real ABI offsets. */
struct qpnp_pon_config;
struct pon_regulator;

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

#define PON_GEN3_PBS		0x08
#define PON_GEN3_HLOS		0x09
#define PMICWD_EN		BIT(7)
#define PMICWD_PET		BIT(0)

#define PMICWD_MODE_PROBE	0
#define PMICWD_MODE_PET		1
#define PMICWD_MODE_DISABLE	2

static int mode = PMICWD_MODE_PET;
module_param(mode, int, 0444);
MODULE_PARM_DESC(mode, "0=probe/read only, 1=periodic pet (default), 2=disable WD_EN");

static unsigned int pet_interval_ms = 10000;
module_param(pet_interval_ms, uint, 0444);
MODULE_PARM_DESC(pet_interval_ms, "pet interval in milliseconds for mode=1 (default 10000)");

static bool force_enable;
module_param(force_enable, bool, 0444);
MODULE_PARM_DESC(force_enable, "set WD_EN before petting even if it was initially clear");

static bool restore_on_exit = true;
module_param(restore_on_exit, bool, 0444);
MODULE_PARM_DESC(restore_on_exit, "restore the initial WD_EN bit at module exit (default true)");

static struct task_struct *pet_task;
static struct regmap *wd_regmap;
static unsigned int wd_s1_addr;
static unsigned int wd_s2_addr;
static unsigned int wd_ctl_addr;
static unsigned int wd_ctl2_addr;
static unsigned int wd_pet_addr;
static unsigned int initial_ctl2;
static bool initial_ctl2_valid;
static bool ctl2_changed;

static bool pmicwd_is_gen3(const struct qpnp_pon *pon)
{
	return pon->subtype == PON_GEN3_PBS || pon->subtype == PON_GEN3_HLOS;
}

static int pmicwd_update_ctl2(bool enable)
{
	return regmap_update_bits(wd_regmap, wd_ctl2_addr, PMICWD_EN,
				  enable ? PMICWD_EN : 0);
}

static int pmicwd_pet_once(void)
{
	return regmap_update_bits(wd_regmap, wd_pet_addr, PMICWD_PET, PMICWD_PET);
}

static int pmicwd_pet_thread(void *data)
{
	int rc;

	while (!kthread_should_stop()) {
		rc = pmicwd_pet_once();
		if (rc)
			pr_err_ratelimited("pmicwd_pet: pet failed addr=0x%x rc=%d\n",
					   wd_pet_addr, rc);
		else
			pr_debug("pmicwd_pet: petted addr=0x%x\n", wd_pet_addr);

		schedule_timeout_interruptible(msecs_to_jiffies(pet_interval_ms));
	}

	return 0;
}

static int pmicwd_dump_state(const char *tag)
{
	unsigned int s1 = 0, s2 = 0, ctl = 0, ctl2 = 0;
	int rc, rc2, rc3, rc4;

	rc = regmap_read(wd_regmap, wd_s1_addr, &s1);
	rc2 = regmap_read(wd_regmap, wd_s2_addr, &s2);
	rc3 = regmap_read(wd_regmap, wd_ctl_addr, &ctl);
	rc4 = regmap_read(wd_regmap, wd_ctl2_addr, &ctl2);
	if (rc || rc2 || rc3 || rc4)
		return rc ?: rc2 ?: rc3 ?: rc4;

	pr_info("pmicwd_pet: %s s1=0x%02x@0x%x s2=0x%02x@0x%x ctl=0x%02x@0x%x ctl2=0x%02x@0x%x wd_en=%u\n",
		tag, s1, wd_s1_addr, s2, wd_s2_addr, ctl, wd_ctl_addr,
		ctl2, wd_ctl2_addr, !!(ctl2 & PMICWD_EN));
	return 0;
}

static int __init pmicwd_pet_init(void)
{
	struct qpnp_pon *pon = sys_reset_dev;
	bool gen3;
	bool initially_enabled;
	int rc;

	if (!pon) {
		pr_err("pmicwd_pet: sys_reset_dev is NULL; load qpnp-power-on.ko first\n");
		return -ENODEV;
	}
	if (!pon->regmap) {
		pr_err("pmicwd_pet: sys_reset_dev has no regmap\n");
		return -ENODEV;
	}
	if (pet_interval_ms < 100 || pet_interval_ms > 120000) {
		pr_err("pmicwd_pet: invalid pet_interval_ms=%u (allowed 100..120000)\n",
		       pet_interval_ms);
		return -EINVAL;
	}
	if (mode < PMICWD_MODE_PROBE || mode > PMICWD_MODE_DISABLE) {
		pr_err("pmicwd_pet: invalid mode=%d\n", mode);
		return -EINVAL;
	}

	gen3 = pmicwd_is_gen3(pon);
	wd_regmap = pon->regmap;
	if (gen3) {
		wd_s1_addr = pon->base + 0x4c;
		wd_s2_addr = pon->base + 0x4d;
		wd_ctl_addr = pon->base + 0x4e;
		wd_ctl2_addr = pon->base + 0x4f;
		wd_pet_addr = pon->base + 0x50;
	} else {
		wd_s1_addr = pon->base + 0x54;
		wd_s2_addr = pon->base + 0x55;
		wd_ctl_addr = pon->base + 0x56;
		wd_ctl2_addr = pon->base + 0x57;
		wd_pet_addr = pon->base + 0x58;
	}

	pr_info("pmicwd_pet: pon base=0x%x subtype=0x%02x pon_ver=0x%02x gen=%u mode=%d interval=%ums\n",
		pon->base, pon->subtype, pon->pon_ver, gen3 ? 3 : 2,
		mode, pet_interval_ms);

	rc = regmap_read(wd_regmap, wd_ctl2_addr, &initial_ctl2);
	if (rc) {
		pr_err("pmicwd_pet: initial ctl2 read failed addr=0x%x rc=%d\n",
		       wd_ctl2_addr, rc);
		return rc;
	}
	initial_ctl2_valid = true;
	initially_enabled = !!(initial_ctl2 & PMICWD_EN);
	pmicwd_dump_state("initial");

	if (mode == PMICWD_MODE_PROBE)
		return 0;

	if (mode == PMICWD_MODE_DISABLE) {
		rc = pmicwd_update_ctl2(false);
		if (!rc) {
			ctl2_changed = initially_enabled;
			pr_info("pmicwd_pet: WD_EN cleared at addr=0x%x\n", wd_ctl2_addr);
			pmicwd_dump_state("after_disable");
		}
		return rc;
	}

	if (force_enable && !initially_enabled) {
		rc = pmicwd_update_ctl2(true);
		if (rc) {
			pr_err("pmicwd_pet: failed to set WD_EN rc=%d\n", rc);
			return rc;
		}
		ctl2_changed = true;
		pr_info("pmicwd_pet: WD_EN force-enabled at addr=0x%x\n", wd_ctl2_addr);
	}

	rc = pmicwd_pet_once();
	if (rc) {
		pr_err("pmicwd_pet: initial pet failed addr=0x%x rc=%d\n", wd_pet_addr, rc);
		goto err_restore;
	}

	pet_task = kthread_run(pmicwd_pet_thread, NULL, "pmicwd_pet");
	if (IS_ERR(pet_task)) {
		rc = PTR_ERR(pet_task);
		pet_task = NULL;
		pr_err("pmicwd_pet: kthread_run failed rc=%d\n", rc);
		goto err_restore;
	}

	pr_info("pmicwd_pet: periodic pet active interval=%ums wd_en_was=%u\n",
		pet_interval_ms, initially_enabled);
	return 0;

err_restore:
	if (ctl2_changed && restore_on_exit && initial_ctl2_valid)
		pmicwd_update_ctl2(initially_enabled);
	return rc;
}

static void __exit pmicwd_pet_exit(void)
{
	bool initially_enabled;

	if (pet_task) {
		kthread_stop(pet_task);
		pet_task = NULL;
	}

	initially_enabled = initial_ctl2_valid && !!(initial_ctl2 & PMICWD_EN);
	if (ctl2_changed && restore_on_exit && initial_ctl2_valid) {
		int rc = pmicwd_update_ctl2(initially_enabled);

		if (rc)
			pr_err("pmicwd_pet: failed to restore WD_EN rc=%d\n", rc);
		else
			pr_info("pmicwd_pet: restored initial WD_EN=%u\n", initially_enabled);
	}
	pmicwd_dump_state("exit");
	pr_info("pmicwd_pet: exit\n");
}

module_init(pmicwd_pet_init);
module_exit(pmicwd_pet_exit);

MODULE_DESCRIPTION("Minimal PM8150 PON watchdog pet/control helper");
MODULE_AUTHOR("offline audit");
MODULE_LICENSE("GPL");

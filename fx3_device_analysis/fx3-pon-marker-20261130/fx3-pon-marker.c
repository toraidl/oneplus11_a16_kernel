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

static int mode;
module_param(mode, int, 0444);
MODULE_PARM_DESC(mode, "0=read then write 0xa5, 1=read only");

static int __init fx3_pon_marker_init(void)
{
	struct qpnp_pon *pon = sys_reset_dev;
	unsigned int prev = 0, rb = 0;
	int rc;

	if (!pon || !pon->regmap) {
		pr_err("FX3PON: sys_reset_dev unavailable\n");
		return -ENODEV;
	}
	rc = regmap_read(pon->regmap, pon->base + FX3_PON_SPARE, &prev);
	if (rc) {
		pr_err("FX3PON: read failed rc=%d\n", rc);
		return rc;
	}
	pr_info("FX3PON: base=0x%x prev=0x%02x\n", pon->base, prev);
	if (mode == 0) {
		rc = regmap_write(pon->regmap, pon->base + FX3_PON_SPARE, 0xa5);
		if (rc) {
			pr_err("FX3PON: write failed rc=%d\n", rc);
			return rc;
		}
		rc = regmap_read(pon->regmap, pon->base + FX3_PON_SPARE, &rb);
		pr_info("FX3PON: wrote=0xa5 readback=0x%02x rc=%d\n", rb, rc);
	}
	return 0;
}

static void __exit fx3_pon_marker_exit(void)
{
}

module_init(fx3_pon_marker_init);
module_exit(fx3_pon_marker_exit);
MODULE_LICENSE("GPL v2");
MODULE_DESCRIPTION("Find X3 PM8150 PON spare marker");

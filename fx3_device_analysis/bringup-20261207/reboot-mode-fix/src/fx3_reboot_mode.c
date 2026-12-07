// SPDX-License-Identifier: GPL-2.0-only
/*
 * fx3_reboot_mode - restore Qualcomm warm-reset reason signalling on the
 * OPPO Find X3 (PEDM00, SM8250 Kona) 5.15 port.
 *
 * The stock 4.19 msm-poweroff driver wrote the Android restart reason both to
 * IMEM (0x146bf65c) and to the PMIC PON SOFT_RB_SPARE register before reset.
 * The 5.15 port has no msm-poweroff/qpnp-power-on symbol chain available to a
 * loadable module, so this driver reproduces the two writes directly:
 *
 *   - IMEM restart_reason magic (ABL reads it on a warm reset)
 *   - PM8150 PON SOFT_RB_SPARE reason (survives a hard PMIC reset)
 *
 * It hooks the reboot notifier only; poweroff and non-restart events are left
 * untouched.  Normal restarts get the stock "normal" reason so a stale
 * bootloader/recovery cookie cannot leak into the next boot.
 */

#include <linux/init.h>
#include <linux/io.h>
#include <linux/kernel.h>
#include <linux/module.h>
#include <linux/notifier.h>
#include <linux/of.h>
#include <linux/of_address.h>
#include <linux/of_platform.h>
#include <linux/platform_device.h>
#include <linux/reboot.h>
#include <linux/regmap.h>
#include <linux/string.h>

#define FX3_IMEM_COMPAT		"qcom,msm-imem-restart_reason"
#define FX3_PON_COMPAT		"qcom,qpnp-power-on"

#define FX3_PON_PERPH_SUBTYPE	0x05
#define FX3_PON_SOFT_RB_SPARE	0x8f

/* PON peripheral subtypes, from include/linux/input/qpnp-power-on.h */
#define FX3_PON_GEN1_PRIMARY	0x01
#define FX3_PON_GEN1_SECONDARY	0x02
#define FX3_PON_1REG		0x03

/* IMEM restart_reason magics, identical to 4.19 msm-poweroff.c */
#define FX3_MAGIC_NORMAL	0x77665501
#define FX3_MAGIC_BOOTLOADER	0x77665500
#define FX3_MAGIC_RECOVERY	0x77665502
#define FX3_MAGIC_RTC		0x77665503
#define FX3_MAGIC_DMVERITY_CORRUPTED	0x77665508
#define FX3_MAGIC_DMVERITY_ENFORCE	0x77665509
#define FX3_MAGIC_KEYS_CLEAR	0x7766550a
#define FX3_MAGIC_OEM_PREFIX	0x6f656d00

/* PON restart reasons, identical to the 4.19/5.15 headers */
#define FX3_REASON_RECOVERY	0x01
#define FX3_REASON_BOOTLOADER	0x02
#define FX3_REASON_RTC		0x03
#define FX3_REASON_DMVERITY_CORRUPTED	0x04
#define FX3_REASON_DMVERITY_ENFORCE	0x05
#define FX3_REASON_KEYS_CLEAR	0x06
#define FX3_REASON_NORMAL	0x3e

static void __iomem *fx3_imem;
static struct regmap *fx3_pon_regmap;
static u32 fx3_pon_base;
static struct notifier_block fx3_reboot_nb;

static void fx3_write_imem(u32 magic)
{
	if (!fx3_imem)
		return;

	wmb();
	__raw_writel(magic, fx3_imem);
	wmb();
}

static int fx3_pon_shift(void)
{
	unsigned int subtype = 0;

	if (!fx3_pon_regmap)
		return 1;
	if (regmap_read(fx3_pon_regmap, fx3_pon_base + FX3_PON_PERPH_SUBTYPE,
			&subtype))
		return 1;

	if (subtype == FX3_PON_GEN1_PRIMARY ||
	    subtype == FX3_PON_GEN1_SECONDARY ||
	    subtype == FX3_PON_1REG)
		return 2;
	return 1;	/* PM8150 is a GEN2 PON: reason in bits 7:1 */
}

static void fx3_write_pon(u8 reason)
{
	int shift, rc;

	if (!fx3_pon_regmap)
		return;

	shift = fx3_pon_shift();
	rc = regmap_update_bits_base(fx3_pon_regmap,
				     fx3_pon_base + FX3_PON_SOFT_RB_SPARE,
				     GENMASK(7, shift),
				     (unsigned int)reason << shift,
				     NULL, false, false);
	if (rc)
		pr_err("fx3_reboot_mode: PON spare write failed: %d\n", rc);
}

static void fx3_apply(const char *mode, u32 magic, u8 reason, bool set_pon)
{
	pr_info("fx3_reboot_mode: %s -> imem 0x%08x%s\n",
		mode, magic, set_pon ? " + pon" : "");
	fx3_write_imem(magic);
	if (set_pon)
		fx3_write_pon(reason);
}

static int fx3_reboot_notify(struct notifier_block *nb, unsigned long event,
			     void *data)
{
	const char *cmd = data;

	if (event != SYS_RESTART)
		return NOTIFY_DONE;

	if (cmd && !strncmp(cmd, "bootloader", 10))
		fx3_apply("bootloader", FX3_MAGIC_BOOTLOADER,
			  FX3_REASON_BOOTLOADER, true);
	else if (cmd && !strncmp(cmd, "recovery", 8))
		fx3_apply("recovery", FX3_MAGIC_RECOVERY,
			  FX3_REASON_RECOVERY, true);
	else if (cmd && !strcmp(cmd, "rtc"))
		fx3_apply("rtc", FX3_MAGIC_RTC, FX3_REASON_RTC, true);
	else if (cmd && !strcmp(cmd, "dm-verity device corrupted"))
		fx3_apply("dm-verity corrupted", FX3_MAGIC_DMVERITY_CORRUPTED,
			  FX3_REASON_DMVERITY_CORRUPTED, true);
	else if (cmd && !strcmp(cmd, "dm-verity enforcing"))
		fx3_apply("dm-verity enforcing", FX3_MAGIC_DMVERITY_ENFORCE,
			  FX3_REASON_DMVERITY_ENFORCE, true);
	else if (cmd && !strcmp(cmd, "keys clear"))
		fx3_apply("keys clear", FX3_MAGIC_KEYS_CLEAR,
			  FX3_REASON_KEYS_CLEAR, true);
	else if (cmd && !strncmp(cmd, "oem-", 4)) {
		unsigned long code;

		if (!kstrtoul(cmd + 4, 16, &code))
			fx3_apply("oem", FX3_MAGIC_OEM_PREFIX |
				  (code & 0xff), 0, false);
	} else if (cmd && !strncmp(cmd, "edl", 3)) {
		/*
		 * The stock kernel used the emergency-download cookie and an
		 * SCM call here, not restart_reason.  Leave EDL to its own
		 * mechanism rather than arming a normal-boot cookie.
		 */
		pr_info("fx3_reboot_mode: edl left untouched\n");
	} else {
		fx3_apply(cmd && cmd[0] ? cmd : "(none)", FX3_MAGIC_NORMAL,
			  FX3_REASON_NORMAL, true);
	}

	return NOTIFY_DONE;
}

static int fx3_arm_set(const char *val, const struct kernel_param *kp)
{
	if (!strcmp(val, "bootloader"))
		fx3_apply("arm bootloader", FX3_MAGIC_BOOTLOADER,
			  FX3_REASON_BOOTLOADER, true);
	else if (!strcmp(val, "recovery"))
		fx3_apply("arm recovery", FX3_MAGIC_RECOVERY,
			  FX3_REASON_RECOVERY, true);
	else if (!strcmp(val, "normal"))
		fx3_apply("arm normal", FX3_MAGIC_NORMAL,
			  FX3_REASON_NORMAL, true);
	else
		return -EINVAL;

	return 0;
}

static int fx3_status_get(char *buffer, const struct kernel_param *kp)
{
	u32 imem = fx3_imem ? __raw_readl(fx3_imem) : 0;
	unsigned int pon = 0;

	if (fx3_pon_regmap)
		regmap_read(fx3_pon_regmap, fx3_pon_base + FX3_PON_SOFT_RB_SPARE,
			    &pon);

	return scnprintf(buffer, PAGE_SIZE,
			 "imem=0x%08x pon_spare=0x%02x\n", imem, pon);
}

static const struct kernel_param_ops fx3_arm_ops = {
	.set = fx3_arm_set,
};

static const struct kernel_param_ops fx3_status_ops = {
	.get = fx3_status_get,
};

module_param_cb(arm, &fx3_arm_ops, NULL, 0200);
MODULE_PARM_DESC(arm, "Arm a restart reason (bootloader|recovery|normal) without rebooting");

module_param_cb(status, &fx3_status_ops, NULL, 0444);
MODULE_PARM_DESC(status, "Read back IMEM restart reason and PON spare");

static int __init fx3_pon_probe(void)
{
	struct device_node *np;
	struct platform_device *pdev;
	const __be32 *addr;

	np = of_find_compatible_node(NULL, NULL, FX3_PON_COMPAT);
	while (np) {
		struct device_node *next;

		if (of_property_read_bool(np, "qcom,system-reset"))
			break;

		next = of_find_compatible_node(np, NULL, FX3_PON_COMPAT);
		of_node_put(np);
		np = next;
	}

	if (!np) {
		pr_warn("fx3_reboot_mode: no system-reset PON node\n");
		return -ENODEV;
	}

	addr = of_get_address(np, 0, NULL, NULL);
	if (addr)
		fx3_pon_base = be32_to_cpu(*addr);

	pdev = of_find_device_by_node(np);
	of_node_put(np);
	if (!pdev) {
		pr_warn("fx3_reboot_mode: PON platform device missing\n");
		return -ENODEV;
	}

	fx3_pon_regmap = dev_get_regmap(pdev->dev.parent, NULL);
	put_device(&pdev->dev);
	if (!fx3_pon_regmap) {
		pr_warn("fx3_reboot_mode: PON parent regmap missing\n");
		return -ENODEV;
	}

	pr_info("fx3_reboot_mode: PON base 0x%x shift %d\n",
		fx3_pon_base, fx3_pon_shift());
	return 0;
}

static int __init fx3_reboot_mode_init(void)
{
	struct device_node *np;
	int ret;

	np = of_find_compatible_node(NULL, NULL, FX3_IMEM_COMPAT);
	if (np) {
		fx3_imem = of_iomap(np, 0);
		of_node_put(np);
	}
	if (!fx3_imem)
		pr_warn("fx3_reboot_mode: IMEM restart reason not mapped\n");

	ret = fx3_pon_probe();
	if (!fx3_imem && ret)
		return -ENODEV;

	fx3_reboot_nb.notifier_call = fx3_reboot_notify;
	fx3_reboot_nb.priority = 255;
	ret = register_reboot_notifier(&fx3_reboot_nb);
	if (ret) {
		if (fx3_imem)
			iounmap(fx3_imem);
		return ret;
	}

	pr_info("fx3_reboot_mode: ready (imem %s, pon %s)\n",
		fx3_imem ? "yes" : "no", fx3_pon_regmap ? "yes" : "no");
	return 0;
}

static void __exit fx3_reboot_mode_exit(void)
{
	unregister_reboot_notifier(&fx3_reboot_nb);
	if (fx3_imem)
		iounmap(fx3_imem);
}

module_init(fx3_reboot_mode_init);
module_exit(fx3_reboot_mode_exit);

MODULE_DESCRIPTION("OPPO Find X3 restart-reason signalling for 5.15");
MODULE_LICENSE("GPL v2");
MODULE_AUTHOR("OpenCode bring-up");

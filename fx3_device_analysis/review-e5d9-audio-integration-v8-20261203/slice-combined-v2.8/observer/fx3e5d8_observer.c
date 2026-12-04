// SPDX-License-Identifier: GPL-2.0-only
/* Read-only kretprobe markers for the cdc_dmic01_pinctrl bind path. */
#include <linux/device.h>
#include <linux/errno.h>
#include <linux/kprobes.h>
#include <linux/module.h>
#include <linux/ptrace.h>
#include <linux/string.h>

#define FX3_TARGET_NAME "cdc_dmic01_pinctrl"
#define FX3_PROBE_MAXACTIVE 64

struct fx3_probe_data {
	struct device *dev;
	const char *tag;
	bool target;
};

static int fx3_bind_entry(struct kretprobe_instance *ri,
			  struct pt_regs *regs, const char *tag)
{
	struct fx3_probe_data *data = (struct fx3_probe_data *)ri->data;
	struct device *dev = (struct device *)regs->regs[0];
	const char *name = dev ? dev_name(dev) : NULL;

	data->dev = dev;
	data->tag = tag;
	data->target = name && strstr(name, FX3_TARGET_NAME);
	if (data->target)
		pr_info("FX3E5D8 %s_enter name=%s\n", data->tag, name);

	return 0;
}

#define FX3_ENTRY_WRAPPER(_function, _tag) \
	static int _function(struct kretprobe_instance *ri, \
			     struct pt_regs *regs) \
	{ \
		return fx3_bind_entry(ri, regs, (_tag)); \
	}

FX3_ENTRY_WRAPPER(fx3_pinctrl_bind_entry, "kprobe_pinctrl_bind_pins")
FX3_ENTRY_WRAPPER(fx3_really_probe_entry, "kprobe_really_probe")
FX3_ENTRY_WRAPPER(fx3_device_add_entry, "kprobe_device_add")

static int fx3_bind_return(struct kretprobe_instance *ri,
			   struct pt_regs *regs)
{
	struct fx3_probe_data *data = (struct fx3_probe_data *)ri->data;

	if (data->target)
		pr_info("FX3E5D8 %s_exit name=%s rc=%ld\n", data->tag,
			dev_name(data->dev), regs_return_value(regs));

	return 0;
}

#define FX3_KRETPROBE(_symbol, _entry) { \
	.kp = { \
		.symbol_name = (_symbol), \
	}, \
	.entry_handler = (_entry), \
	.handler = fx3_bind_return, \
	.data_size = sizeof(struct fx3_probe_data), \
	.maxactive = FX3_PROBE_MAXACTIVE, \
}

static struct kretprobe fx3_probes[] = {
	FX3_KRETPROBE("pinctrl_bind_pins", fx3_pinctrl_bind_entry),
	FX3_KRETPROBE("really_probe", fx3_really_probe_entry),
	FX3_KRETPROBE("device_add", fx3_device_add_entry),
};

static int __init fx3e5d8_observer_init(void)
{
	int i;
	int ret;

	for (i = 0; i < ARRAY_SIZE(fx3_probes); i++) {
		ret = register_kretprobe(&fx3_probes[i]);
		if (ret) {
			pr_err("FX3E5D8 kprobe_register_failed symbol=%s rc=%d\n",
			       fx3_probes[i].kp.symbol_name, ret);
			while (--i >= 0)
				unregister_kretprobe(&fx3_probes[i]);
			return ret;
		}
	}

	pr_info("FX3E5D8 observer_ready probes=3 filter=%s\n",
		FX3_TARGET_NAME);
	return 0;
}

static void __exit fx3e5d8_observer_exit(void)
{
	int i;

	for (i = ARRAY_SIZE(fx3_probes) - 1; i >= 0; i--)
		unregister_kretprobe(&fx3_probes[i]);
}

module_init(fx3e5d8_observer_init);
module_exit(fx3e5d8_observer_exit);

MODULE_DESCRIPTION("FX3E5D8 generic device bind path markers");
MODULE_LICENSE("GPL v2");

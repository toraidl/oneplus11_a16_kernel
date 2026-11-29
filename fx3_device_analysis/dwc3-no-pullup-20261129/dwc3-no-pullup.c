// SPDX-License-Identifier: GPL-2.0
/*
 * Minimal diagnostic kprobe: complete dwc3_gadget_pullup() immediately
 * with success, without executing the pullup body.
 */
#include <linux/atomic.h>
#include <linux/init.h>
#include <linux/kprobes.h>
#include <linux/module.h>
#include <linux/ptrace.h>

static atomic_t hit_count = ATOMIC_INIT(0);

static int dwc3_no_pullup_pre_handler(struct kprobe *p, struct pt_regs *regs)
{
	int hit = atomic_inc_return(&hit_count);

	regs->regs[0] = 0;
	regs->pc = regs->regs[30];

	if (hit == 1)
		pr_info("DWC3-NO-PULLUP hit=1\n");

	/* Non-zero tells arm64 kprobes not to single-step the probed instruction. */
	return 1;
}

static struct kprobe dwc3_no_pullup_kp = {
	.symbol_name = "dwc3_gadget_pullup",
	.pre_handler = dwc3_no_pullup_pre_handler,
};

static int __init dwc3_no_pullup_init(void)
{
	int ret = register_kprobe(&dwc3_no_pullup_kp);

	if (ret)
		pr_err("DWC3-NO-PULLUP register failed ret=%d\n", ret);
	else
		pr_info("DWC3-NO-PULLUP registered\n");

	return ret;
}

static void __exit dwc3_no_pullup_exit(void)
{
	unregister_kprobe(&dwc3_no_pullup_kp);
	pr_info("DWC3-NO-PULLUP unregistered\n");
}

module_init(dwc3_no_pullup_init);
module_exit(dwc3_no_pullup_exit);

MODULE_DESCRIPTION("Skip DWC3 gadget pullup for controlled bind diagnostics");
MODULE_LICENSE("GPL");

#include <linux/module.h>
#define INCLUDE_VERMAGIC
#include <linux/build-salt.h>
#include <linux/elfnote-lto.h>
#include <linux/vermagic.h>
#include <linux/compiler.h>

BUILD_SALT;
BUILD_LTO_INFO;

MODULE_INFO(vermagic, VERMAGIC_STRING);
MODULE_INFO(name, KBUILD_MODNAME);

__visible struct module __this_module
__section(".gnu.linkonce.this_module") = {
	.name = KBUILD_MODNAME,
	.arch = MODULE_ARCH_INIT,
};

#ifdef CONFIG_RETPOLINE
MODULE_INFO(retpoline, "Y");
#endif

static const struct modversion_info ____versions[]
__used __section("__versions") = {
	{ 0x222dd63, "module_layout" },
	{ 0xdcb764ad, "memset" },
	{ 0xc2c193d2, "__stack_chk_fail" },
	{ 0x4829a47e, "memcpy" },
	{ 0x42635d55, "pm_suspend_global_flags" },
	{ 0xd14fef22, "cpu_hwcap_keys" },
	{ 0x14b89635, "arm64_const_caps_ready" },
	{ 0x60a32ea9, "pm_power_off" },
	{ 0x8070288, "param_ops_bool" },
	{ 0x65cafe5c, "param_ops_int" },
	{ 0xdf7a4c69, "__ubsan_handle_cfi_check_fail_abort" },
	{ 0x5465ea57, "irq_create_mapping_affinity" },
	{ 0x3dcb88a0, "irq_set_handler_data" },
	{ 0xde663212, "irq_set_chip_and_handler_name" },
	{ 0x20a789ac, "irq_set_chip_data" },
	{ 0xdc6596fa, "irq_set_parent" },
	{ 0xb88dbfce, "irq_set_irqchip_state" },
	{ 0x7ceaf0d5, "generic_handle_irq" },
	{ 0xa50a3da7, "_find_next_bit" },
	{ 0x8810754a, "_find_first_bit" },
	{ 0x20913765, "generic_handle_domain_irq" },
	{ 0x9b2366d8, "irq_find_matching_fwspec" },
	{ 0x49ee85fd, "irq_chip_set_vcpu_affinity_parent" },
	{ 0x4de31f24, "irq_chip_set_affinity_parent" },
	{ 0xa44972cf, "gpiochip_unlock_as_irq" },
	{ 0x7522f3ba, "irq_modify_status" },
	{ 0xc239ea43, "module_put" },
	{ 0x723b48ef, "gpiochip_lock_as_irq" },
	{ 0x55b19677, "try_module_get" },
	{ 0xce2840e7, "irq_set_irq_wake" },
	{ 0x36fa54be, "irq_chip_set_wake_parent" },
	{ 0x1de67f9b, "qcom_scm_io_writel" },
	{ 0x4e2e74c1, "qcom_scm_io_readl" },
	{ 0xab1d424c, "handle_edge_irq" },
	{ 0x8e90ecbe, "handle_level_irq" },
	{ 0x569f7b5, "handle_fasteoi_irq" },
	{ 0x6dde1f50, "handle_fasteoi_ack_irq" },
	{ 0xf041284c, "irq_chip_set_type_parent" },
	{ 0x39e2643b, "irq_chip_unmask_parent" },
	{ 0x381ddbc2, "irq_chip_mask_parent" },
	{ 0x7eafd69d, "irq_chip_disable_parent" },
	{ 0x3a1cbdae, "irq_chip_enable_parent" },
	{ 0x4411a445, "__cfi_slowpath_diag" },
	{ 0xeb233a45, "__kmalloc" },
	{ 0x37a0cba, "kfree" },
	{ 0xba7e7f78, "of_prop_next_u32" },
	{ 0xf4cff926, "_dev_warn" },
	{ 0xb2fa45de, "device_property_read_u16_array" },
	{ 0x1ff61c30, "of_property_count_elems_of_size" },
	{ 0xf8f66187, "gpiochip_add_pin_range" },
	{ 0x485c381a, "gpiochip_add_data_with_key" },
	{ 0x3edea963, "handle_bad_irq" },
	{ 0x275cc24e, "irq_chip_eoi_parent" },
	{ 0x59c4f9e1, "of_parse_phandle" },
	{ 0x6bf72794, "__irq_resolve_mapping" },
	{ 0xfcec0987, "enable_irq" },
	{ 0xb42d01ff, "irq_chip_set_parent_state" },
	{ 0x3ce4ca6f, "disable_irq" },
	{ 0x2a9b1ac8, "irq_get_irq_data" },
	{ 0x8c99c39b, "pinconf_generic_dt_node_to_map" },
	{ 0x99894c8f, "pinctrl_dev_get_drvdata" },
	{ 0xe8d58dc1, "pinctrl_utils_free_map" },
	{ 0xeae3dfd6, "__const_udelay" },
	{ 0xd9d8fd16, "register_restart_handler" },
	{ 0xe2d5255a, "strcmp" },
	{ 0xba82ac8f, "of_find_property" },
	{ 0x31a7e68c, "of_get_next_available_child" },
	{ 0x82bb0350, "of_get_property" },
	{ 0xf53068cd, "seq_puts" },
	{ 0x1e42c653, "seq_printf" },
	{ 0xa46243f5, "gpiochip_get_data" },
	{ 0x708012a6, "gpiochip_generic_free" },
	{ 0x600a4965, "gpiochip_generic_request" },
	{ 0x8dbcad91, "devm_kmalloc" },
	{ 0x82bdaa44, "log_post_write_mmio" },
	{ 0xb03b751c, "log_write_mmio" },
	{ 0x461806e7, "log_post_read_mmio" },
	{ 0x630c7ed8, "log_read_mmio" },
	{ 0xeac9f01d, "pinctrl_force_default" },
	{ 0x6543a8dd, "pinctrl_force_sleep" },
	{ 0x40d59096, "unregister_restart_handler" },
	{ 0x739955b3, "gpiochip_remove" },
	{ 0x9cc4f70a, "register_pm_notifier" },
	{ 0xb9c425de, "register_syscore_ops" },
	{ 0xbc477a2, "irq_set_irq_type" },
	{ 0x55cde3ef, "__irq_set_handler" },
	{ 0xc9aae45d, "platform_irq_count" },
	{ 0xc89e6b9f, "devm_pinctrl_register" },
	{ 0x26642b9c, "platform_get_irq" },
	{ 0x30516c87, "devm_ioremap_resource" },
	{ 0x6aefebc3, "_dev_info" },
	{ 0xb953c4ef, "of_device_is_compatible" },
	{ 0xfb83a2a6, "_dev_err" },
	{ 0x647bbfd5, "platform_get_resource" },
	{ 0xa3fc462a, "platform_get_resource_byname" },
	{ 0xf217ffba, "gpiochip_line_is_valid" },
	{ 0x92997ed8, "_printk" },
	{ 0xd35cce70, "_raw_spin_unlock_irqrestore" },
	{ 0x34db050b, "_raw_spin_lock_irqsave" },
};

MODULE_INFO(depends, "qcom-scm");


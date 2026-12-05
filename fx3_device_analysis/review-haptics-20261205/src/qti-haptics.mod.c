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
	.init = init_module,
#ifdef CONFIG_MODULE_UNLOAD
	.exit = cleanup_module,
#endif
	.arch = MODULE_ARCH_INIT,
};

#ifdef CONFIG_RETPOLINE
MODULE_INFO(retpoline, "Y");
#endif

static const struct modversion_info ____versions[]
__used __section("__versions") = {
	{ 0x222dd63, "module_layout" },
	{ 0xdcb764ad, "memset" },
	{ 0x4829a47e, "memcpy" },
	{ 0xc2c193d2, "__stack_chk_fail" },
	{ 0xea0fd5fe, "kmalloc_caches" },
	{ 0x4b0a3f52, "gic_nonsecure_priorities" },
	{ 0x77c1b75a, "cpu_hwcaps" },
	{ 0xd14fef22, "cpu_hwcap_keys" },
	{ 0x14b89635, "arm64_const_caps_ready" },
	{ 0xdf7a4c69, "__ubsan_handle_cfi_check_fail_abort" },
	{ 0xb68b66dd, "platform_driver_unregister" },
	{ 0x3b6c41ea, "kstrtouint" },
	{ 0x85df9b6c, "strsep" },
	{ 0x5239aaef, "kmem_cache_alloc_trace" },
	{ 0xeb233a45, "__kmalloc" },
	{ 0x37a0cba, "kfree" },
	{ 0x619cb7dd, "simple_read_from_buffer" },
	{ 0x96848186, "scnprintf" },
	{ 0x7b9dbc42, "simple_open" },
	{ 0x7c8e2db2, "simple_attr_open" },
	{ 0xf289dbc4, "simple_attr_release" },
	{ 0x5a7a30af, "debugfs_attr_write" },
	{ 0x5842a8f5, "debugfs_attr_read" },
	{ 0x528c8b55, "no_llseek" },
	{ 0xd2ca564a, "debugfs_create_file" },
	{ 0x402e076a, "debugfs_remove" },
	{ 0x656e4a6e, "snprintf" },
	{ 0x92997ed8, "_printk" },
	{ 0xeebe12e4, "debugfs_create_dir" },
	{ 0x4eec1779, "regulator_disable" },
	{ 0x939fc2ef, "hrtimer_start_range_ns" },
	{ 0xfcec0987, "enable_irq" },
	{ 0x6cbbfc54, "__arch_copy_to_user" },
	{ 0x12a4e128, "__arch_copy_from_user" },
	{ 0x88db9f48, "__check_object_size" },
	{ 0xc3055d20, "usleep_range_state" },
	{ 0xed269ad2, "__hrtimer_get_remaining" },
	{ 0xa27d944, "regulator_enable" },
	{ 0xecd991f, "hrtimer_active" },
	{ 0xcf01e6f2, "regmap_bulk_read" },
	{ 0x4f6ca275, "_dev_crit" },
	{ 0xb43f9365, "ktime_get" },
	{ 0x27bbf221, "disable_irq_nosync" },
	{ 0x7725a34d, "regmap_update_bits_base" },
	{ 0xd35cce70, "_raw_spin_unlock_irqrestore" },
	{ 0x77a2f325, "regmap_bulk_write" },
	{ 0xd43025f1, "regmap_write" },
	{ 0x34db050b, "_raw_spin_lock_irqsave" },
	{ 0xb5e6c830, "of_property_read_variable_u8_array" },
	{ 0x1ff61c30, "of_property_count_elems_of_size" },
	{ 0xf4cff926, "_dev_warn" },
	{ 0x31a7e68c, "of_get_next_available_child" },
	{ 0xa3a83f8c, "of_property_read_variable_u32_array" },
	{ 0x4adae8ee, "devm_regulator_get" },
	{ 0xba82ac8f, "of_find_property" },
	{ 0xe2d5255a, "strcmp" },
	{ 0x87326190, "of_property_read_string" },
	{ 0xed801dd7, "platform_get_irq_byname" },
	{ 0x8dbcad91, "devm_kmalloc" },
	{ 0x56ae6c9e, "input_ff_destroy" },
	{ 0xeba2a98f, "input_register_device" },
	{ 0xd8da26c5, "input_ff_create" },
	{ 0x344f2409, "input_set_capability" },
	{ 0x3ebd5214, "hrtimer_init" },
	{ 0x3ce4ca6f, "disable_irq" },
	{ 0x694339ce, "devm_request_threaded_irq" },
	{ 0xfb83a2a6, "_dev_err" },
	{ 0xeed7d9a5, "dev_get_regmap" },
	{ 0xd940616d, "devm_input_allocate_device" },
	{ 0xfc45e713, "__platform_driver_register" },
};

MODULE_INFO(depends, "");


MODULE_INFO(scmversion, "g9d97ca84adb3-dirty");

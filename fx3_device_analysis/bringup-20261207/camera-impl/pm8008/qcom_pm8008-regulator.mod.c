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
	{ 0xc2c193d2, "__stack_chk_fail" },
	{ 0xdf7a4c69, "__ubsan_handle_cfi_check_fail_abort" },
	{ 0xb68b66dd, "platform_driver_unregister" },
	{ 0x160c9308, "of_find_node_opts_by_path" },
	{ 0xc3055d20, "usleep_range_state" },
	{ 0xf9a482f9, "msleep" },
	{ 0xb165253c, "regulator_list_voltage_linear" },
	{ 0x77a2f325, "regmap_bulk_write" },
	{ 0xa3a83f8c, "of_property_read_variable_u32_array" },
	{ 0xa1f5c258, "devm_regulator_register_notifier" },
	{ 0x35b93fad, "of_get_regulator_init_data" },
	{ 0x1e6d26a8, "strstr" },
	{ 0xba82ac8f, "of_find_property" },
	{ 0x87326190, "of_property_read_string" },
	{ 0x31a7e68c, "of_get_next_available_child" },
	{ 0xf2c3d29a, "regulator_get_drvdata" },
	{ 0x4adae8ee, "devm_regulator_get" },
	{ 0xfb83a2a6, "_dev_err" },
	{ 0x8896326d, "of_match_node" },
	{ 0x7725a34d, "regmap_update_bits_base" },
	{ 0xf6a23e29, "regulator_notifier_call_chain" },
	{ 0xcf01e6f2, "regmap_bulk_read" },
	{ 0xed55cabd, "mutex_unlock" },
	{ 0xd5977bfb, "mutex_lock" },
	{ 0x3300c65, "rdev_get_drvdata" },
	{ 0xc151236f, "devm_regulator_register" },
	{ 0x8dbcad91, "devm_kmalloc" },
	{ 0x694339ce, "devm_request_threaded_irq" },
	{ 0x497ddc24, "of_irq_get_byname" },
	{ 0xa571f6b0, "__mutex_init" },
	{ 0x92997ed8, "_printk" },
	{ 0xeed7d9a5, "dev_get_regmap" },
	{ 0xfc45e713, "__platform_driver_register" },
};

MODULE_INFO(depends, "");


MODULE_INFO(scmversion, "g1d117f266b0d-dirty");

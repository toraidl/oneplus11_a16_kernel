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
	{ 0x4829a47e, "memcpy" },
	{ 0xdf7a4c69, "__ubsan_handle_cfi_check_fail_abort" },
	{ 0xb68b66dd, "platform_driver_unregister" },
	{ 0xa46243f5, "gpiochip_get_data" },
	{ 0x708012a6, "gpiochip_generic_free" },
	{ 0x600a4965, "gpiochip_generic_request" },
	{ 0xd58b01d7, "regmap_read" },
	{ 0xf53068cd, "seq_puts" },
	{ 0x1e42c653, "seq_printf" },
	{ 0xd43025f1, "regmap_write" },
	{ 0x92997ed8, "_printk" },
	{ 0x99894c8f, "pinctrl_dev_get_drvdata" },
	{ 0x8c99c39b, "pinconf_generic_dt_node_to_map" },
	{ 0xe8d58dc1, "pinctrl_utils_free_map" },
	{ 0x8dbcad91, "devm_kmalloc" },
	{ 0xa3a83f8c, "of_property_read_variable_u32_array" },
	{ 0x6aefebc3, "_dev_info" },
	{ 0x739955b3, "gpiochip_remove" },
	{ 0xf8f66187, "gpiochip_add_pin_range" },
	{ 0x485c381a, "gpiochip_add_data_with_key" },
	{ 0xc89e6b9f, "devm_pinctrl_register" },
	{ 0xeed7d9a5, "dev_get_regmap" },
	{ 0x32068f3, "device_get_match_data" },
	{ 0xfb83a2a6, "_dev_err" },
	{ 0xb953c4ef, "of_device_is_compatible" },
	{ 0xfc45e713, "__platform_driver_register" },
};

MODULE_INFO(depends, "");

MODULE_ALIAS("of:N*T*Cqcom,spmi-gpio");
MODULE_ALIAS("of:N*T*Cqcom,spmi-gpioC*");

MODULE_INFO(scmversion, "g1d117f266b0d-dirty");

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
	{ 0xea0fd5fe, "kmalloc_caches" },
	{ 0xdf7a4c69, "__ubsan_handle_cfi_check_fail_abort" },
	{ 0xb68b66dd, "platform_driver_unregister" },
	{ 0xba82ac8f, "of_find_property" },
	{ 0x5239aaef, "kmem_cache_alloc_trace" },
	{ 0x9b2366d8, "irq_find_matching_fwspec" },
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
	{ 0x739955b3, "gpiochip_remove" },
	{ 0xf8f66187, "gpiochip_add_pin_range" },
	{ 0x485c381a, "gpiochip_add_data_with_key" },
	{ 0x8e90ecbe, "handle_level_irq" },
	{ 0x36fa54be, "irq_chip_set_wake_parent" },
	{ 0xf041284c, "irq_chip_set_type_parent" },
	{ 0x39e2643b, "irq_chip_unmask_parent" },
	{ 0x381ddbc2, "irq_chip_mask_parent" },
	{ 0xf8e1f116, "irq_chip_ack_parent" },
	{ 0x356ede45, "of_irq_find_parent" },
	{ 0xc89e6b9f, "devm_pinctrl_register" },
	{ 0xeed7d9a5, "dev_get_regmap" },
	{ 0x6aefebc3, "_dev_info" },
	{ 0x13b3fcf3, "of_property_read_u32_index" },
	{ 0xb953c4ef, "of_device_is_compatible" },
	{ 0x32068f3, "device_get_match_data" },
	{ 0xfb83a2a6, "_dev_err" },
	{ 0xfc45e713, "__platform_driver_register" },
};

MODULE_INFO(depends, "");

MODULE_ALIAS("of:N*T*Cqcom,pm660-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pm660-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pm660l-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pm660l-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pm6125-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pm6125-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pm6150-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pm6150-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pm6150l-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pm6150l-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pm6350-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pm6350-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pm7250b-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pm7250b-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pm7325-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pm7325-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pm8005-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pm8005-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pm8008-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pm8008-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pm8150-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pm8150-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pmc8180-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pmc8180-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pm8150b-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pm8150b-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pm8150l-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pm8150l-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pmc8180c-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pmc8180c-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pm8350-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pm8350-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pm8350b-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pm8350b-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pm8350c-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pm8350c-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pm8450-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pm8450-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pm8916-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pm8916-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pm8937-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pm8937-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pm8941-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pm8941-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pm8950-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pm8950-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pm8994-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pm8994-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pm8998-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pm8998-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pma8084-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pma8084-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pmi8950-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pmi8950-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pmi8994-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pmi8994-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pmi8998-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pmi8998-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pmk8350-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pmk8350-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pmm8155au-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pmm8155au-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pmr735a-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pmr735a-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pmr735b-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pmr735b-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pms405-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pms405-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pmx55-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pmx55-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pmx65-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pmx65-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pmx75-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pmx75-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pmx35-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pmx35-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pm7550ba-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pm7550ba-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pm8550-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pm8550-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pm8550b-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pm8550b-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pm8550ve-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pm8550ve-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pm8550vs-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pm8550vs-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pmk8550-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pmk8550-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pmr735d-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pmr735d-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pm8775-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pm8775-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pm5100-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pm5100-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pm2250-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pm2250-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pm8009-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pm8009-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pmi632-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pmi632-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,pmxr2230-gpio");
MODULE_ALIAS("of:N*T*Cqcom,pmxr2230-gpioC*");
MODULE_ALIAS("of:N*T*Cqcom,spmi-gpio");
MODULE_ALIAS("of:N*T*Cqcom,spmi-gpioC*");

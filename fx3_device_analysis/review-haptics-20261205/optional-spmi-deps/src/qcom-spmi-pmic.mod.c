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
	{ 0xc281958, "driver_unregister" },
	{ 0xd58b01d7, "regmap_read" },
	{ 0xe74e115b, "devm_of_platform_populate" },
	{ 0x58c7d11a, "__devm_regmap_init_spmi_ext" },
	{ 0xc7b2f1c5, "__spmi_driver_register" },
};

MODULE_INFO(depends, "regmap-spmi");

MODULE_ALIAS("of:N*T*Cqcom,spmi-pmic");
MODULE_ALIAS("of:N*T*Cqcom,spmi-pmicC*");
MODULE_ALIAS("of:N*T*Cqcom,pm8941");
MODULE_ALIAS("of:N*T*Cqcom,pm8941C*");
MODULE_ALIAS("of:N*T*Cqcom,pm8841");
MODULE_ALIAS("of:N*T*Cqcom,pm8841C*");
MODULE_ALIAS("of:N*T*Cqcom,pm8019");
MODULE_ALIAS("of:N*T*Cqcom,pm8019C*");
MODULE_ALIAS("of:N*T*Cqcom,pm8226");
MODULE_ALIAS("of:N*T*Cqcom,pm8226C*");
MODULE_ALIAS("of:N*T*Cqcom,pm8110");
MODULE_ALIAS("of:N*T*Cqcom,pm8110C*");
MODULE_ALIAS("of:N*T*Cqcom,pma8084");
MODULE_ALIAS("of:N*T*Cqcom,pma8084C*");
MODULE_ALIAS("of:N*T*Cqcom,pmi8962");
MODULE_ALIAS("of:N*T*Cqcom,pmi8962C*");
MODULE_ALIAS("of:N*T*Cqcom,pmd9635");
MODULE_ALIAS("of:N*T*Cqcom,pmd9635C*");
MODULE_ALIAS("of:N*T*Cqcom,pm8994");
MODULE_ALIAS("of:N*T*Cqcom,pm8994C*");
MODULE_ALIAS("of:N*T*Cqcom,pmi8994");
MODULE_ALIAS("of:N*T*Cqcom,pmi8994C*");
MODULE_ALIAS("of:N*T*Cqcom,pm8916");
MODULE_ALIAS("of:N*T*Cqcom,pm8916C*");
MODULE_ALIAS("of:N*T*Cqcom,pm8004");
MODULE_ALIAS("of:N*T*Cqcom,pm8004C*");
MODULE_ALIAS("of:N*T*Cqcom,pm8909");
MODULE_ALIAS("of:N*T*Cqcom,pm8909C*");
MODULE_ALIAS("of:N*T*Cqcom,pm8950");
MODULE_ALIAS("of:N*T*Cqcom,pm8950C*");
MODULE_ALIAS("of:N*T*Cqcom,pmi8950");
MODULE_ALIAS("of:N*T*Cqcom,pmi8950C*");
MODULE_ALIAS("of:N*T*Cqcom,pm8998");
MODULE_ALIAS("of:N*T*Cqcom,pm8998C*");
MODULE_ALIAS("of:N*T*Cqcom,pmi8998");
MODULE_ALIAS("of:N*T*Cqcom,pmi8998C*");
MODULE_ALIAS("of:N*T*Cqcom,pm8005");
MODULE_ALIAS("of:N*T*Cqcom,pm8005C*");
MODULE_ALIAS("of:N*T*Cqcom,pm660l");
MODULE_ALIAS("of:N*T*Cqcom,pm660lC*");
MODULE_ALIAS("of:N*T*Cqcom,pm660");
MODULE_ALIAS("of:N*T*Cqcom,pm660C*");

MODULE_INFO(scmversion, "g9d97ca84adb3-dirty");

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
	{ 0xdf7a4c69, "__ubsan_handle_cfi_check_fail_abort" },
	{ 0xff6959f9, "spmi_ext_register_readl" },
	{ 0x9e2bdf0b, "spmi_ext_register_read" },
	{ 0x5c10d497, "spmi_ext_register_writel" },
	{ 0xbef06ef0, "spmi_ext_register_write" },
	{ 0xd2218129, "spmi_register_read" },
	{ 0x18634676, "spmi_register_write" },
	{ 0x857e68f9, "spmi_register_zero_write" },
	{ 0x3289931e, "__devm_regmap_init" },
	{ 0x9e688ddc, "__regmap_init" },
};

MODULE_INFO(depends, "");


MODULE_INFO(scmversion, "g9d97ca84adb3-dirty");

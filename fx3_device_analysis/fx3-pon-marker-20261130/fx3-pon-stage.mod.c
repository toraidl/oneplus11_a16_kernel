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
	{ 0xabd6195b, "kernel_kobj" },
	{ 0xcb2a7a58, "sys_reset_dev" },
	{ 0xdf7a4c69, "__ubsan_handle_cfi_check_fail_abort" },
	{ 0xd1fd9abb, "sysfs_remove_file_ns" },
	{ 0x5c3c7387, "kstrtoull" },
	{ 0xd43025f1, "regmap_write" },
	{ 0xa8f73ef5, "sysfs_create_file_ns" },
	{ 0xfe6b276a, "kobject_put" },
	{ 0xe2f2ac01, "kobject_create_and_add" },
	{ 0xd58b01d7, "regmap_read" },
	{ 0x92997ed8, "_printk" },
};

MODULE_INFO(depends, "qpnp-power-on");


MODULE_INFO(scmversion, "g1e8965df0bf1-dirty");

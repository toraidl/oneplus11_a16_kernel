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
	{ 0x37a0cba, "kfree" },
	{ 0x4f2c996d, "kmsg_dump_get_line" },
	{ 0x480305ca, "kmsg_dump_rewind" },
	{ 0xdcb764ad, "memset" },
	{ 0xf77555cd, "__memcpy_toio" },
	{ 0x92997ed8, "_printk" },
	{ 0x9e9fdd9d, "memunmap" },
	{ 0xb8b9f817, "kmalloc_order_trace" },
	{ 0x4d924f20, "memremap" },
};

MODULE_INFO(depends, "");


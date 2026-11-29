#include <linux/module.h>
#include <linux/build-salt.h>
#include <linux/vermagic.h>
#include <linux/compiler.h>

BUILD_SALT;

MODULE_INFO(vermagic, VERMAGIC_STRING);
MODULE_INFO(name, KBUILD_MODNAME);

__visible struct module __this_module
__attribute__((section(".gnu.linkonce.this_module"))) = {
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
__used
__attribute__((section("__versions"))) = {
	{ 0xbefa7b4a, "module_layout" },
	{ 0xf0fdf6cb, "__stack_chk_fail" },
	{ 0x9e9fdd9d, "memunmap" },
	{ 0x98cf60b3, "strlen" },
	{ 0x3c3ff9fd, "sprintf" },
	{ 0xd2b09ce5, "__kmalloc" },
	{ 0x4d924f20, "memremap" },
	{ 0xbcab6ee6, "sscanf" },
	{ 0xaf507de1, "__arch_copy_from_user" },
	{ 0xdcb764ad, "memset" },
	{ 0x8f678b07, "__stack_chk_guard" },
	{ 0x986c7038, "mutex_unlock" },
	{ 0x6b2941b2, "__arch_copy_to_user" },
	{ 0x88db9f48, "__check_object_size" },
	{ 0xe6099417, "mutex_lock" },
	{ 0x37a0cba, "kfree" },
	{ 0x5f9c6093, "proc_remove" },
	{ 0xc5850110, "printk" },
	{ 0xbc4fd97c, "proc_create" },
};

static const char __module_depends[]
__used
__attribute__((section(".modinfo"))) =
"depends=";


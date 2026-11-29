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
	{ 0xcb2a7a58, "sys_reset_dev" },
	{ 0x8070288, "param_ops_bool" },
	{ 0x7c75e4a8, "param_ops_uint" },
	{ 0x65cafe5c, "param_ops_int" },
	{ 0xdf7a4c69, "__ubsan_handle_cfi_check_fail_abort" },
	{ 0xb8c2d95d, "kthread_stop" },
	{ 0x7f02188f, "__msecs_to_jiffies" },
	{ 0x54496b4, "schedule_timeout_interruptible" },
	{ 0x1d24c881, "___ratelimit" },
	{ 0xb3f7646e, "kthread_should_stop" },
	{ 0x7725a34d, "regmap_update_bits_base" },
	{ 0x4addd462, "wake_up_process" },
	{ 0x15f9ecee, "kthread_create_on_node" },
	{ 0xd58b01d7, "regmap_read" },
	{ 0x92997ed8, "_printk" },
};

MODULE_INFO(depends, "qpnp-power-on");


MODULE_INFO(scmversion, "g1e8965df0bf1-dirty");

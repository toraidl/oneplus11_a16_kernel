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
	{ 0x4829a47e, "memcpy" },
	{ 0xdcb764ad, "memset" },
	{ 0xc2c193d2, "__stack_chk_fail" },
	{ 0xea0fd5fe, "kmalloc_caches" },
	{ 0xd14fef22, "cpu_hwcap_keys" },
	{ 0x14b89635, "arm64_const_caps_ready" },
	{ 0x7ceeac9, "panic_notifier_list" },
	{ 0x8070288, "param_ops_bool" },
	{ 0xdf7a4c69, "__ubsan_handle_cfi_check_fail_abort" },
	{ 0x8ddd8aad, "schedule_timeout" },
	{ 0x4f2c996d, "kmsg_dump_get_line" },
	{ 0x480305ca, "kmsg_dump_rewind" },
	{ 0x1d24c881, "___ratelimit" },
	{ 0x6aa047aa, "file_write_and_wait_range" },
	{ 0x5e682b81, "generic_perform_write" },
	{ 0xa39b6b44, "generic_write_checks" },
	{ 0xe835fd6c, "generic_file_read_iter" },
	{ 0x9678b9ab, "iov_iter_kvec" },
	{ 0x5239aaef, "kmem_cache_alloc_trace" },
	{ 0xcc5005fe, "msleep_interruptible" },
	{ 0x2f9a403c, "blkdev_get_by_dev" },
	{ 0xc10fddb8, "name_to_dev_t" },
	{ 0x67a7f125, "blkdev_put" },
	{ 0x37a0cba, "kfree" },
	{ 0x7e807449, "blkdev_issue_flush" },
	{ 0x92540fbf, "finish_wait" },
	{ 0x1000e51, "schedule" },
	{ 0x8c26d495, "prepare_to_wait_event" },
	{ 0xfe487975, "init_wait_entry" },
	{ 0xb3f7646e, "kthread_should_stop" },
	{ 0xeae3dfd6, "__const_udelay" },
	{ 0x3eeb2322, "__wake_up" },
	{ 0x7181db30, "atomic_notifier_chain_unregister" },
	{ 0xb8c2d95d, "kthread_stop" },
	{ 0x4addd462, "wake_up_process" },
	{ 0x15f9ecee, "kthread_create_on_node" },
	{ 0x92997ed8, "_printk" },
	{ 0x2b9997fb, "atomic_notifier_chain_register" },
};

MODULE_INFO(depends, "");


MODULE_INFO(scmversion, "gc2ceb32c0830-dirty");

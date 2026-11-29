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
	{ 0xdcb764ad, "memset" },
	{ 0xea0fd5fe, "kmalloc_caches" },
	{ 0x263c3152, "bcmp" },
	{ 0xdf7a4c69, "__ubsan_handle_cfi_check_fail_abort" },
	{ 0x5239aaef, "kmem_cache_alloc_trace" },
	{ 0x67a7f125, "blkdev_put" },
	{ 0x37a0cba, "kfree" },
	{ 0x54496b4, "schedule_timeout_interruptible" },
	{ 0x4addd462, "wake_up_process" },
	{ 0x15f9ecee, "kthread_create_on_node" },
	{ 0x539dcc01, "vfs_fsync_range" },
	{ 0x7e807449, "blkdev_issue_flush" },
	{ 0x6aa047aa, "file_write_and_wait_range" },
	{ 0xb8163ad5, "I_BDEV" },
	{ 0x98cf60b3, "strlen" },
	{ 0x2f9a403c, "blkdev_get_by_dev" },
	{ 0xc10fddb8, "name_to_dev_t" },
	{ 0xe835fd6c, "generic_file_read_iter" },
	{ 0xcc5005fe, "msleep_interruptible" },
	{ 0x5e682b81, "generic_perform_write" },
	{ 0xa39b6b44, "generic_write_checks" },
	{ 0x9678b9ab, "iov_iter_kvec" },
	{ 0x4f2c996d, "kmsg_dump_get_line" },
	{ 0x92997ed8, "_printk" },
};

MODULE_INFO(depends, "");


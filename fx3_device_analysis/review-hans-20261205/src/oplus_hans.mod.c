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
	{ 0xdcb764ad, "memset" },
	{ 0xc2c193d2, "__stack_chk_fail" },
	{ 0xea0fd5fe, "kmalloc_caches" },
	{ 0x15ba50a6, "jiffies" },
	{ 0x6d2fc5a6, "net_namespace_list" },
	{ 0x51dd5d3e, "ipv6_find_hdr" },
	{ 0x5239aaef, "kmem_cache_alloc_trace" },
	{ 0xd35cce70, "_raw_spin_unlock_irqrestore" },
	{ 0x37a0cba, "kfree" },
	{ 0x34db050b, "_raw_spin_lock_irqsave" },
	{ 0xbba1eb75, "nf_register_net_hooks" },
	{ 0x6e720ff2, "rtnl_unlock" },
	{ 0xaf88a58e, "nf_unregister_net_hooks" },
	{ 0xc7a4fbed, "rtnl_lock" },
	{ 0x6db82691, "__tracepoint_android_vh_do_send_sig_info" },
	{ 0x2c7faf0, "__tracepoint_android_vh_binder_alloc_new_buf_locked" },
	{ 0x39132f3d, "__tracepoint_android_vh_binder_reply" },
	{ 0x2bda2355, "__tracepoint_android_vh_binder_trans" },
	{ 0xf03cd6d3, "__tracepoint_android_vh_binder_preset" },
	{ 0x49f4e661, "init_net" },
	{ 0x8bb69f5e, "genl_unregister_family" },
	{ 0xfb04aaa3, "genl_register_family" },
	{ 0xdbeeece6, "tracepoint_probe_unregister" },
	{ 0x95e102ab, "tracepoint_probe_register" },
	{ 0x6bf34f33, "netlink_unicast" },
	{ 0x21844262, "nla_put" },
	{ 0x7cc4a5d, "printk_timed_ratelimit" },
	{ 0xb9b1f28d, "__alloc_skb" },
	{ 0xc958e49d, "genlmsg_put" },
	{ 0x3387eaf7, "kfree_skb" },
	{ 0x5792f848, "strlcpy" },
	{ 0x4b0a3f52, "gic_nonsecure_priorities" },
	{ 0x77c1b75a, "cpu_hwcaps" },
	{ 0xd14fef22, "cpu_hwcap_keys" },
	{ 0x14b89635, "arm64_const_caps_ready" },
	{ 0x7ab88a45, "system_freezing_cnt" },
	{ 0xdf7a4c69, "__ubsan_handle_cfi_check_fail_abort" },
	{ 0xb5b54b34, "_raw_spin_unlock" },
	{ 0xba8fbd64, "_raw_spin_lock" },
	{ 0x12a4e128, "__arch_copy_from_user" },
	{ 0x88db9f48, "__check_object_size" },
	{ 0x42a3708, "freezing_slow_path" },
	{ 0x2469810f, "__rcu_read_unlock" },
	{ 0x8d522714, "__rcu_read_lock" },
	{ 0xed55cabd, "mutex_unlock" },
	{ 0xd5977bfb, "mutex_lock" },
	{ 0xca9360b5, "rb_next" },
	{ 0xece784c2, "rb_first" },
	{ 0x92997ed8, "_printk" },
	{ 0xa6e07172, "find_task_by_vpid" },
};

MODULE_INFO(depends, "");


MODULE_INFO(scmversion, "geea28ac8b4ea-dirty");

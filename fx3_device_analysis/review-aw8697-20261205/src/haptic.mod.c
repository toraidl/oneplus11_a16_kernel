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
	{ 0xe4bbc1dd, "kimage_voffset" },
	{ 0x9688de8b, "memstart_addr" },
	{ 0xf0cce7e1, "shmem_aops" },
	{ 0x4b0a3f52, "gic_nonsecure_priorities" },
	{ 0x77c1b75a, "cpu_hwcaps" },
	{ 0x2d3385d3, "system_wq" },
	{ 0xd4c14632, "system_unbound_wq" },
	{ 0xcd91b127, "system_highpri_wq" },
	{ 0xd14fef22, "cpu_hwcap_keys" },
	{ 0x14b89635, "arm64_const_caps_ready" },
	{ 0xea0fd5fe, "kmalloc_caches" },
	{ 0x2cc98f97, "i2c_del_driver" },
	{ 0xab26e14f, "devm_free_irq" },
	{ 0x4302d0eb, "free_pages" },
	{ 0x7fac5fcb, "remove_proc_entry" },
	{ 0x3d51e1b1, "misc_deregister" },
	{ 0xf8beca97, "cancel_delayed_work_sync" },
	{ 0x1fbf690e, "request_firmware_nowait" },
	{ 0xbf57e89e, "queue_delayed_work_on" },
	{ 0x253af43d, "delayed_work_timer_fn" },
	{ 0x79cf5987, "init_timer_key" },
	{ 0x8c8569cb, "kstrtoint" },
	{ 0x619cb7dd, "simple_read_from_buffer" },
	{ 0x3c3ff9fd, "sprintf" },
	{ 0x60480c78, "proc_create_data" },
	{ 0xaa04709b, "proc_mkdir" },
	{ 0xc239ea43, "module_put" },
	{ 0x55b19677, "try_module_get" },
	{ 0x8fecce95, "remap_pfn_range" },
	{ 0x2c91e17c, "vm_get_page_prot" },
	{ 0x12a4e128, "__arch_copy_from_user" },
	{ 0x6cbbfc54, "__arch_copy_to_user" },
	{ 0x88db9f48, "__check_object_size" },
	{ 0x9f842df6, "misc_register" },
	{ 0xeae3dfd6, "__const_udelay" },
	{ 0x98cf60b3, "strlen" },
	{ 0x939fc2ef, "hrtimer_start_range_ns" },
	{ 0xe1537255, "__list_del_entry_valid" },
	{ 0x68f31cbd, "__list_add_valid" },
	{ 0xfcec0987, "enable_irq" },
	{ 0xb43f9365, "ktime_get" },
	{ 0x3ce4ca6f, "disable_irq" },
	{ 0xc6d09aa9, "release_firmware" },
	{ 0x2e2682d1, "request_firmware" },
	{ 0x732ac580, "queue_work_on" },
	{ 0xd969d6f4, "cancel_work_sync" },
	{ 0xcc69bd8c, "hrtimer_cancel" },
	{ 0x3b6c41ea, "kstrtouint" },
	{ 0xed269ad2, "__hrtimer_get_remaining" },
	{ 0xecd991f, "hrtimer_active" },
	{ 0x69a8d917, "devm_led_classdev_register_ext" },
	{ 0xa571f6b0, "__mutex_init" },
	{ 0x3ebd5214, "hrtimer_init" },
	{ 0xdf93b9d8, "timespec64_to_jiffies" },
	{ 0x37befc70, "jiffies_to_msecs" },
	{ 0x484f6edf, "ktime_get_coarse_real_ts64" },
	{ 0xf9a482f9, "msleep" },
	{ 0x6a5cb5ee, "__get_free_pages" },
	{ 0x3aaa15b2, "cpu_latency_qos_remove_request" },
	{ 0x589e1a22, "cpu_latency_qos_add_request" },
	{ 0x5344c6e4, "gpiod_to_irq" },
	{ 0x6aefebc3, "_dev_info" },
	{ 0x694339ce, "devm_request_threaded_irq" },
	{ 0x3e4d056c, "oplus_haptic_track_mem_alloc_err" },
	{ 0xd6ee688f, "vmalloc" },
	{ 0x999e8297, "vfree" },
	{ 0xb5e6c830, "of_property_read_variable_u8_array" },
	{ 0xba82ac8f, "of_find_property" },
	{ 0xb01f1abd, "gpio_to_desc" },
	{ 0x882a9510, "gpiod_set_raw_value_cansleep" },
	{ 0xa3a83f8c, "of_property_read_variable_u32_array" },
	{ 0xf17c4a7d, "of_get_named_gpio_flags" },
	{ 0x8dbcad91, "devm_kmalloc" },
	{ 0x53cc1237, "devm_kfree" },
	{ 0x72cad94c, "devm_gpio_free" },
	{ 0x4411a445, "__cfi_slowpath_diag" },
	{ 0x32e96165, "devm_gpio_request_one" },
	{ 0xf2194178, "i2c_register_driver" },
	{ 0x4f3b2249, "i2c_transfer_buffer_flags" },
	{ 0xb8b9f817, "kmalloc_order_trace" },
	{ 0xeb233a45, "__kmalloc" },
	{ 0x5239aaef, "kmem_cache_alloc_trace" },
	{ 0xa117ecc7, "oplus_haptic_track_fre_cail" },
	{ 0x37a0cba, "kfree" },
	{ 0xd5c3843a, "oplus_haptic_track_dev_err" },
	{ 0x3dff1f08, "i2c_transfer" },
	{ 0xdf7a4c69, "__ubsan_handle_cfi_check_fail_abort" },
	{ 0xc3055d20, "usleep_range_state" },
	{ 0xed55cabd, "mutex_unlock" },
	{ 0xd5977bfb, "mutex_lock" },
	{ 0x6a6e05bf, "kstrtou8" },
	{ 0xbcab6ee6, "sscanf" },
	{ 0x656e4a6e, "snprintf" },
	{ 0x92997ed8, "_printk" },
	{ 0x1da5bdd1, "sysfs_create_group" },
};

MODULE_INFO(depends, "haptic_feedback");

MODULE_ALIAS("i2c:haptic_hv");

MODULE_INFO(scmversion, "gccb03cdb631f-dirty");

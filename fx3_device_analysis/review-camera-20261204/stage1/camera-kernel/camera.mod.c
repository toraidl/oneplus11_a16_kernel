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
	{ 0xb01f1abd, "gpio_to_desc" },
	{ 0x882a9510, "gpiod_set_raw_value_cansleep" },
	{ 0xfe990052, "gpio_free" },
	{ 0x7cfe9992, "led_trigger_event" },
	{ 0xebaf4668, "led_trigger_unregister_simple" },
	{ 0xf3d2a91a, "led_trigger_register_simple" },
	{ 0x75fb9062, "arch_timer_read_counter" },
	{ 0x47c4cbb4, "spi_sync" },
	{ 0x8dd2d9c, "i3c_device_do_priv_xfers" },
	{ 0x3dff1f08, "i2c_transfer" },
	{ 0xd6ee688f, "vmalloc" },
	{ 0x2e2682d1, "request_firmware" },
	{ 0x1e6d26a8, "strstr" },
	{ 0xe220ecdd, "devm_clk_get" },
	{ 0xc281958, "driver_unregister" },
	{ 0xa7b14d70, "spi_setup" },
	{ 0xbf00fa59, "devm_clk_put" },
	{ 0x9ba73443, "__spi_register_driver" },
	{ 0x42541bac, "param_array_ops" },
	{ 0x92997ed8, "_printk" },
	{ 0x203392c6, "mutex_trylock" },
	{ 0x6626afca, "down" },
	{ 0xcf2a6966, "up" },
	{ 0x4adae8ee, "devm_regulator_get" },
	{ 0x59e8c429, "of_get_parent" },
	{ 0x161bba48, "i3c_driver_unregister" },
	{ 0x2cc98f97, "i2c_del_driver" },
	{ 0x7ad03da6, "i3c_driver_register_with_owner" },
	{ 0xf2194178, "i2c_register_driver" },
	{ 0xf77555cd, "__memcpy_toio" },
	{ 0x9b128a66, "qcom_scm_set_remote_state" },
	{ 0xfc52abc7, "qcom_scm_pas_shutdown" },
	{ 0x5d112304, "__memcpy_fromio" },
	{ 0xc6d09aa9, "release_firmware" },
	{ 0x71952555, "firmware_request_nowarn" },
	{ 0x3648026e, "regulator_set_mode" },
	{ 0xc5776c2, "of_find_device_by_node" },
	{ 0xeb7b070e, "debugfs_create_u8" },
	{ 0x4841bdee, "strnchr" },
	{ 0x7b9dbc42, "simple_open" },
	{ 0x74c134b9, "__sw_hweight32" },
	{ 0x160c9308, "of_find_node_opts_by_path" },
	{ 0xc4f0da12, "ktime_get_with_offset" },
	{ 0x4f8f8ffe, "of_match_device" },
	{ 0x350f6ce5, "tasklet_unlock_wait" },
	{ 0x3e3bad0a, "__tasklet_hi_schedule" },
	{ 0xea3c74e, "tasklet_kill" },
	{ 0x2364c85a, "tasklet_init" },
	{ 0x6906f34d, "icc_put" },
	{ 0x5ff6019d, "icc_set_tag" },
	{ 0x8cd820ea, "icc_get" },
	{ 0xba911ac2, "icc_set_bw" },
	{ 0x82bdaa44, "log_post_write_mmio" },
	{ 0xb03b751c, "log_write_mmio" },
	{ 0xb5e6c830, "of_property_read_variable_u8_array" },
	{ 0x8896326d, "of_match_node" },
	{ 0x74fcfb5a, "kobj_sysfs_ops" },
	{ 0xabd6195b, "kernel_kobj" },
	{ 0xfe6b276a, "kobject_put" },
	{ 0x77c15e3a, "kobject_add" },
	{ 0x6d584011, "kobject_init" },
	{ 0x92540fbf, "finish_wait" },
	{ 0x8ddd8aad, "schedule_timeout" },
	{ 0x8c26d495, "prepare_to_wait_event" },
	{ 0xfe487975, "init_wait_entry" },
	{ 0xd699302a, "dev_pm_opp_get_voltage" },
	{ 0x1ec508c9, "dev_pm_opp_find_freq_ceil" },
	{ 0xd9a5ea54, "__init_waitqueue_head" },
	{ 0x51ae23ec, "of_find_node_by_name" },
	{ 0x3eeb2322, "__wake_up" },
	{ 0x97f4d63b, "fd_install" },
	{ 0x3f4547a7, "put_unused_fd" },
	{ 0x45f84c42, "sync_file_create" },
	{ 0xa843805a, "get_unused_fd_flags" },
	{ 0x16dee44d, "dma_fence_init" },
	{ 0x4dca08ee, "sync_file_get_fence" },
	{ 0xe123f3d9, "dma_fence_release" },
	{ 0x3d02cd70, "dma_fence_signal_locked" },
	{ 0x14605535, "dma_fence_context_alloc" },
	{ 0x3b20fb95, "dma_fence_remove_callback" },
	{ 0x8e21c9a1, "dma_fence_add_callback" },
	{ 0x93d6dd8c, "complete_all" },
	{ 0x9291cd3b, "memdup_user" },
	{ 0x42160169, "flush_workqueue" },
	{ 0xf5b8e9b4, "video_devdata" },
	{ 0x999e8297, "vfree" },
	{ 0x40a9b349, "vzalloc" },
	{ 0x9688de8b, "memstart_addr" },
	{ 0x65cafe5c, "param_ops_int" },
	{ 0xa473dcef, "component_del" },
	{ 0x54f4396b, "dma_set_coherent_mask" },
	{ 0x9347eaf8, "dma_set_mask" },
	{ 0xf1e046cc, "panic" },
	{ 0xbefa51a3, "gen_pool_add_owner" },
	{ 0x1a07760b, "iommu_get_domain_for_dev" },
	{ 0xced0f4d4, "gen_pool_create" },
	{ 0xad348830, "of_property_read_u64" },
	{ 0xc343c521, "of_get_child_by_name" },
	{ 0x8c0de726, "iommu_set_fault_handler" },
	{ 0x6c224cda, "gen_pool_destroy" },
	{ 0x53cc1237, "devm_kfree" },
	{ 0x5a7a30af, "debugfs_attr_write" },
	{ 0x5842a8f5, "debugfs_attr_read" },
	{ 0x528c8b55, "no_llseek" },
	{ 0x8dbcad91, "devm_kmalloc" },
	{ 0x31a7e68c, "of_get_next_available_child" },
	{ 0x51024b02, "component_add" },
	{ 0xb953c4ef, "of_device_is_compatible" },
	{ 0x60ba97c, "gen_pool_free_owner" },
	{ 0x2b593aa8, "gen_pool_alloc_algo_owner" },
	{ 0x922f45a6, "__bitmap_clear" },
	{ 0x615911d7, "__bitmap_set" },
	{ 0x64127b67, "bitmap_find_next_zero_area_off" },
	{ 0x58b04525, "__alloc_pages" },
	{ 0x7f5b4fe4, "sg_free_table" },
	{ 0x5157c749, "__free_pages" },
	{ 0x87b8798d, "sg_next" },
	{ 0x3a2f6702, "sg_alloc_table" },
	{ 0x66959bde, "iommu_detach_device" },
	{ 0x5939a898, "iommu_attach_device" },
	{ 0xfbecc63d, "dma_buf_detach" },
	{ 0xc117172c, "dma_buf_unmap_attachment" },
	{ 0x627732dd, "iommu_map_sg" },
	{ 0x89be51a8, "dma_buf_map_attachment" },
	{ 0xef238a57, "dma_buf_attach" },
	{ 0x1d06987f, "iommu_unmap" },
	{ 0x25984b2e, "iommu_map" },
	{ 0x88db9f48, "__check_object_size" },
	{ 0xb5b54b34, "_raw_spin_unlock" },
	{ 0xba8fbd64, "_raw_spin_lock" },
	{ 0x56470118, "__warn_printk" },
	{ 0xfc005cfe, "i2c_bus_type" },
	{ 0x648ffea5, "platform_bus_type" },
	{ 0x38780dd9, "component_match_add_release" },
	{ 0x71b77660, "dma_buf_set_name" },
	{ 0x51abb3d7, "dma_buf_vunmap" },
	{ 0xa6bf2aa3, "dma_buf_vmap" },
	{ 0x57918a66, "qcom_iommu_get_fault_ids" },
	{ 0x313a6dce, "put_device" },
	{ 0x467a1371, "bus_find_device" },
	{ 0xd0760fc0, "kfree_sensitive" },
	{ 0x1de67f9b, "qcom_scm_io_writel" },
	{ 0x4e2e74c1, "qcom_scm_io_readl" },
	{ 0x170fe239, "qcom_scm_camera_protect_phy_lanes" },
	{ 0xfae85203, "qcom_scm_smmu_notify_secure_lut" },
	{ 0x18b48e28, "__memset_io" },
	{ 0x761b06be, "of_address_to_resource" },
	{ 0x59c4f9e1, "of_parse_phandle" },
	{ 0x3b6c41ea, "kstrtouint" },
	{ 0x7f02188f, "__msecs_to_jiffies" },
	{ 0x461806e7, "log_post_read_mmio" },
	{ 0x630c7ed8, "log_read_mmio" },
	{ 0x1e1e140e, "ns_to_timespec64" },
	{ 0x72cd0f7f, "mod_timer" },
	{ 0x4a3ad70e, "wait_for_completion_timeout" },
	{ 0xc56a41e6, "vabits_actual" },
	{ 0xd4f2fe5, "bpf_trace_run7" },
	{ 0x6cd7cede, "bpf_trace_run5" },
	{ 0xbd3f1d89, "bpf_trace_run3" },
	{ 0x4efc6489, "bpf_trace_run4" },
	{ 0x5b75e521, "bpf_trace_run2" },
	{ 0x7ff5b9fd, "perf_trace_run_bpf_submit" },
	{ 0x2d2c902f, "perf_trace_buf_alloc" },
	{ 0x148653, "vsnprintf" },
	{ 0x7381287f, "trace_handle_return" },
	{ 0x9df162b8, "trace_event_printf" },
	{ 0xa408db3a, "trace_raw_output_prep" },
	{ 0x6a2762f5, "trace_event_ignore_this_pid" },
	{ 0xfd5a8a18, "event_triggers_call" },
	{ 0xa19d380, "trace_event_buffer_commit" },
	{ 0xe914e41e, "strcpy" },
	{ 0xb464157f, "trace_event_buffer_reserve" },
	{ 0xd0d03b9a, "trace_event_raw_init" },
	{ 0xa35d7098, "trace_event_reg" },
	{ 0x46a31125, "param_ops_ullong" },
	{ 0x715a5ed0, "vprintk" },
	{ 0x5c3c7387, "kstrtoull" },
	{ 0xaa0c318b, "vscnprintf" },
	{ 0x85df9b6c, "strsep" },
	{ 0x66b4cc41, "kmemdup" },
	{ 0xde909ad0, "debugfs_lookup" },
	{ 0x402e076a, "debugfs_remove" },
	{ 0xaf56600a, "arm64_use_ng_mappings" },
	{ 0xc7da062f, "iomem_resource" },
	{ 0x7c75e4a8, "param_ops_uint" },
	{ 0x5f9785d0, "devm_pinctrl_put" },
	{ 0x96848186, "scnprintf" },
	{ 0xeebe12e4, "debugfs_create_dir" },
	{ 0xb0d1656c, "gpio_free_array" },
	{ 0x403f9529, "gpio_request_one" },
	{ 0x6312796c, "pinctrl_lookup_state" },
	{ 0x9d7c6324, "devm_pinctrl_get" },
	{ 0x7e5ef82f, "regulator_get" },
	{ 0x694339ce, "devm_request_threaded_irq" },
	{ 0xc3055d20, "usleep_range_state" },
	{ 0x82bb0350, "of_get_property" },
	{ 0xf17c4a7d, "of_get_named_gpio_flags" },
	{ 0xbce318c2, "of_count_phandle_with_args" },
	{ 0x1ff61c30, "of_property_count_elems_of_size" },
	{ 0xc310b981, "strnstr" },
	{ 0xa3a83f8c, "of_property_read_variable_u32_array" },
	{ 0xb6e6d99d, "clk_disable" },
	{ 0xb077e70a, "clk_unprepare" },
	{ 0x815588a6, "clk_enable" },
	{ 0x7c9a7371, "clk_prepare" },
	{ 0x7eb4612e, "of_clk_get_from_provider" },
	{ 0x765c77f7, "of_parse_phandle_with_args" },
	{ 0xb97233e8, "of_property_read_string_helper" },
	{ 0x76d9b876, "clk_set_rate" },
	{ 0x261e7f14, "regulator_is_enabled" },
	{ 0xedc03953, "iounmap" },
	{ 0x1848221d, "__release_region" },
	{ 0x9a45b209, "regulator_put" },
	{ 0xab26e14f, "devm_free_irq" },
	{ 0x1140fc73, "clk_get" },
	{ 0x6b4b2933, "__ioremap" },
	{ 0xca39ba0, "__request_region" },
	{ 0x66cabad1, "pinctrl_select_state" },
	{ 0xa27d944, "regulator_enable" },
	{ 0x3095dd01, "regulator_set_voltage" },
	{ 0x694a3645, "regulator_set_load" },
	{ 0x6a40ac26, "regulator_count_voltages" },
	{ 0xf9a482f9, "msleep" },
	{ 0x4eec1779, "regulator_disable" },
	{ 0xba82ac8f, "of_find_property" },
	{ 0x87326190, "of_property_read_string" },
	{ 0xa3fc462a, "platform_get_resource_byname" },
	{ 0xa9a939b7, "qcom_clk_dump" },
	{ 0x13b3fcf3, "of_property_read_u32_index" },
	{ 0x986124cd, "of_property_match_string" },
	{ 0x2e1ca751, "clk_put" },
	{ 0x3ce4ca6f, "disable_irq" },
	{ 0xfcec0987, "enable_irq" },
	{ 0x556e4390, "clk_get_rate" },
	{ 0x43f81957, "clk_round_rate" },
	{ 0x7c8e2db2, "simple_attr_open" },
	{ 0xf289dbc4, "simple_attr_release" },
	{ 0x881b4364, "simple_attr_write" },
	{ 0x730c85fe, "simple_attr_read" },
	{ 0xfd05de2b, "generic_file_llseek" },
	{ 0x98cf60b3, "strlen" },
	{ 0x619cb7dd, "simple_read_from_buffer" },
	{ 0xc4c3eec2, "debugfs_create_u32" },
	{ 0xd2ca564a, "debugfs_create_file" },
	{ 0x4d011cb1, "kmem_cache_free" },
	{ 0xf15e728e, "del_timer_sync" },
	{ 0x79cf5987, "init_timer_key" },
	{ 0xa092972e, "kmem_cache_alloc" },
	{ 0x732ac580, "queue_work_on" },
	{ 0xd35cce70, "_raw_spin_unlock_irqrestore" },
	{ 0x8c03d20c, "destroy_workqueue" },
	{ 0x49cd25ed, "alloc_workqueue" },
	{ 0xf9c0b663, "strlcat" },
	{ 0xb43f9365, "ktime_get" },
	{ 0xd969d6f4, "cancel_work_sync" },
	{ 0x34db050b, "_raw_spin_lock_irqsave" },
	{ 0x6ef0f169, "mem_buf_lend" },
	{ 0x328c4610, "dma_heap_buffer_alloc" },
	{ 0xa50a3da7, "_find_next_bit" },
	{ 0x8810754a, "_find_first_bit" },
	{ 0xea5123f5, "dma_buf_fd" },
	{ 0xeff75c0b, "dma_heap_find" },
	{ 0x296695f, "refcount_warn_saturate" },
	{ 0x1e803989, "debugfs_create_bool" },
	{ 0x9ec6ca96, "ktime_get_real_ts64" },
	{ 0xea788350, "dma_buf_get" },
	{ 0x6d21b42e, "dma_buf_put" },
	{ 0xdda3c484, "dma_buf_end_cpu_access" },
	{ 0xac6a1de, "dma_buf_begin_cpu_access" },
	{ 0x7541b7cf, "dma_buf_get_flags" },
	{ 0x7b37d4a7, "_find_first_zero_bit" },
	{ 0x79aa04a2, "get_random_bytes" },
	{ 0x4b0a3f52, "gic_nonsecure_priorities" },
	{ 0x77c1b75a, "cpu_hwcaps" },
	{ 0x5968a6d1, "v4l2_subdev_call_wrappers" },
	{ 0x3c2d9c21, "component_master_del" },
	{ 0xc0061170, "component_unbind_all" },
	{ 0xdfccd4a7, "v4l2_device_unregister" },
	{ 0x3bf0d4ec, "media_device_cleanup" },
	{ 0xb86cca5c, "media_device_unregister" },
	{ 0xe348b38a, "kmem_cache_destroy" },
	{ 0xd1fd9abb, "sysfs_remove_file_ns" },
	{ 0xa8f73ef5, "sysfs_create_file_ns" },
	{ 0x81874570, "__video_register_device" },
	{ 0x6cbbfc54, "__arch_copy_to_user" },
	{ 0x12a4e128, "__arch_copy_from_user" },
	{ 0xdd64e639, "strscpy" },
	{ 0x9b8a8100, "v4l2_event_unsubscribe" },
	{ 0x8493e123, "v4l2_event_subscribe" },
	{ 0x20d81059, "up_write" },
	{ 0x28ed2847, "down_write" },
	{ 0x1d10ec54, "v4l2_fh_release" },
	{ 0x1f9aea3a, "v4l2_fh_open" },
	{ 0x41fd06d6, "v4l2_event_pending" },
	{ 0x8f44ad68, "video_ioctl2" },
	{ 0xb7b294d2, "media_entity_pads_init" },
	{ 0xa3f050fc, "video_device_release_empty" },
	{ 0x1a55b97c, "video_device_alloc" },
	{ 0x93da7b57, "__media_device_register" },
	{ 0x5792f848, "strlcpy" },
	{ 0xde5cf34c, "media_device_init" },
	{ 0xfcb065f8, "v4l2_device_register" },
	{ 0x28a279b5, "component_bind_all" },
	{ 0x3116c014, "kmem_cache_create" },
	{ 0x834c91a3, "component_master_add_with_match" },
	{ 0x34498f47, "of_platform_populate" },
	{ 0x5d9fe012, "of_find_i2c_device_by_node" },
	{ 0x695f563a, "of_device_is_available" },
	{ 0x3ab39c72, "of_find_compatible_node" },
	{ 0xacba8781, "__v4l2_device_register_subdev_nodes" },
	{ 0xb68b66dd, "platform_driver_unregister" },
	{ 0xfc45e713, "__platform_driver_register" },
	{ 0xb3aeb041, "v4l2_device_unregister_subdev" },
	{ 0x32907b2d, "v4l2_device_register_subdev" },
	{ 0xe091c977, "list_sort" },
	{ 0x1203a42f, "v4l2_subdev_init" },
	{ 0x8f781a31, "video_device_release" },
	{ 0x1f61040d, "video_unregister_device" },
	{ 0x7f8a7d44, "v4l2_event_queue" },
	{ 0x6b50e951, "up_read" },
	{ 0x3355da1c, "down_read" },
	{ 0xea0fd5fe, "kmalloc_caches" },
	{ 0xd14fef22, "cpu_hwcap_keys" },
	{ 0x14b89635, "arm64_const_caps_ready" },
	{ 0xac594e02, "__cpu_online_mask" },
	{ 0x7a2af7b4, "cpu_number" },
	{ 0x15ba50a6, "jiffies" },
	{ 0xdf7a4c69, "__ubsan_handle_cfi_check_fail_abort" },
	{ 0x608741b5, "__init_swait_queue_head" },
	{ 0xe1537255, "__list_del_entry_valid" },
	{ 0x68f31cbd, "__list_add_valid" },
	{ 0xb8b9f817, "kmalloc_order_trace" },
	{ 0xeb233a45, "__kmalloc" },
	{ 0x5239aaef, "kmem_cache_alloc_trace" },
	{ 0xe2d5255a, "strcmp" },
	{ 0xf70e4a4d, "preempt_schedule_notrace" },
	{ 0xe46021ca, "_raw_spin_unlock_bh" },
	{ 0xc3690fc, "_raw_spin_lock_bh" },
	{ 0x4411a445, "__cfi_slowpath_diag" },
	{ 0x656e4a6e, "snprintf" },
	{ 0xa571f6b0, "__mutex_init" },
	{ 0x37a0cba, "kfree" },
	{ 0x37befc70, "jiffies_to_msecs" },
	{ 0x1d24c881, "___ratelimit" },
	{ 0xa6257a2f, "complete" },
	{ 0xed55cabd, "mutex_unlock" },
	{ 0xd5977bfb, "mutex_lock" },
};

MODULE_INFO(depends, "qcom-scm,qcom_iommu_util,clk-qcom,mem_buf_dev");

MODULE_ALIAS("of:N*T*Cqcom,cam-req-mgr");
MODULE_ALIAS("of:N*T*Cqcom,cam-req-mgrC*");
MODULE_ALIAS("of:N*T*Cqcom,cam-sync");
MODULE_ALIAS("of:N*T*Cqcom,cam-syncC*");
MODULE_ALIAS("of:N*T*Cqcom,csid170");
MODULE_ALIAS("of:N*T*Cqcom,csid170C*");
MODULE_ALIAS("of:N*T*Cqcom,csid170_200");
MODULE_ALIAS("of:N*T*Cqcom,csid170_200C*");
MODULE_ALIAS("of:N*T*Cqcom,csid175");
MODULE_ALIAS("of:N*T*Cqcom,csid175C*");
MODULE_ALIAS("of:N*T*Cqcom,csid175_200");
MODULE_ALIAS("of:N*T*Cqcom,csid175_200C*");
MODULE_ALIAS("of:N*T*Cqcom,csid165_204");
MODULE_ALIAS("of:N*T*Cqcom,csid165_204C*");
MODULE_ALIAS("of:N*T*Cqcom,csid480");
MODULE_ALIAS("of:N*T*Cqcom,csid480C*");
MODULE_ALIAS("of:N*T*Cqcom,csid570");
MODULE_ALIAS("of:N*T*Cqcom,csid570C*");
MODULE_ALIAS("of:N*T*Cqcom,csid580");
MODULE_ALIAS("of:N*T*Cqcom,csid580C*");
MODULE_ALIAS("of:N*T*Cqcom,csid680");
MODULE_ALIAS("of:N*T*Cqcom,csid680C*");
MODULE_ALIAS("of:N*T*Cqcom,csid680_110");
MODULE_ALIAS("of:N*T*Cqcom,csid680_110C*");
MODULE_ALIAS("of:N*T*Cqcom,csid780");
MODULE_ALIAS("of:N*T*Cqcom,csid780C*");
MODULE_ALIAS("of:N*T*Cqcom,csid880");
MODULE_ALIAS("of:N*T*Cqcom,csid880C*");
MODULE_ALIAS("of:N*T*Cqcom,csid-lite170");
MODULE_ALIAS("of:N*T*Cqcom,csid-lite170C*");
MODULE_ALIAS("of:N*T*Cqcom,csid-lite175");
MODULE_ALIAS("of:N*T*Cqcom,csid-lite175C*");
MODULE_ALIAS("of:N*T*Cqcom,csid-lite165");
MODULE_ALIAS("of:N*T*Cqcom,csid-lite165C*");
MODULE_ALIAS("of:N*T*Cqcom,csid-lite480");
MODULE_ALIAS("of:N*T*Cqcom,csid-lite480C*");
MODULE_ALIAS("of:N*T*Cqcom,csid-lite570");
MODULE_ALIAS("of:N*T*Cqcom,csid-lite570C*");
MODULE_ALIAS("of:N*T*Cqcom,csid-lite580");
MODULE_ALIAS("of:N*T*Cqcom,csid-lite580C*");
MODULE_ALIAS("of:N*T*Cqcom,csid-lite680");
MODULE_ALIAS("of:N*T*Cqcom,csid-lite680C*");
MODULE_ALIAS("of:N*T*Cqcom,csid-lite680_110");
MODULE_ALIAS("of:N*T*Cqcom,csid-lite680_110C*");
MODULE_ALIAS("of:N*T*Cqcom,csid-lite780");
MODULE_ALIAS("of:N*T*Cqcom,csid-lite780C*");
MODULE_ALIAS("of:N*T*Cqcom,csid-lite880");
MODULE_ALIAS("of:N*T*Cqcom,csid-lite880C*");
MODULE_ALIAS("of:N*T*Cqcom,sfe680");
MODULE_ALIAS("of:N*T*Cqcom,sfe680C*");
MODULE_ALIAS("of:N*T*Cqcom,sfe780");
MODULE_ALIAS("of:N*T*Cqcom,sfe780C*");
MODULE_ALIAS("of:N*T*Cqcom,sfe880");
MODULE_ALIAS("of:N*T*Cqcom,sfe880C*");
MODULE_ALIAS("of:N*T*Cqcom,vfe170");
MODULE_ALIAS("of:N*T*Cqcom,vfe170C*");
MODULE_ALIAS("of:N*T*Cqcom,vfe170_150");
MODULE_ALIAS("of:N*T*Cqcom,vfe170_150C*");
MODULE_ALIAS("of:N*T*Cqcom,vfe175");
MODULE_ALIAS("of:N*T*Cqcom,vfe175C*");
MODULE_ALIAS("of:N*T*Cqcom,vfe175_130");
MODULE_ALIAS("of:N*T*Cqcom,vfe175_130C*");
MODULE_ALIAS("of:N*T*Cqcom,vfe480");
MODULE_ALIAS("of:N*T*Cqcom,vfe480C*");
MODULE_ALIAS("of:N*T*Cqcom,vfe570");
MODULE_ALIAS("of:N*T*Cqcom,vfe570C*");
MODULE_ALIAS("of:N*T*Cqcom,vfe580");
MODULE_ALIAS("of:N*T*Cqcom,vfe580C*");
MODULE_ALIAS("of:N*T*Cqcom,vfe680");
MODULE_ALIAS("of:N*T*Cqcom,vfe680C*");
MODULE_ALIAS("of:N*T*Cqcom,vfe680_110");
MODULE_ALIAS("of:N*T*Cqcom,vfe680_110C*");
MODULE_ALIAS("of:N*T*Cqcom,vfe780");
MODULE_ALIAS("of:N*T*Cqcom,vfe780C*");
MODULE_ALIAS("of:N*T*Cqcom,vfe880");
MODULE_ALIAS("of:N*T*Cqcom,vfe880C*");
MODULE_ALIAS("of:N*T*Cqcom,vfe-lite170");
MODULE_ALIAS("of:N*T*Cqcom,vfe-lite170C*");
MODULE_ALIAS("of:N*T*Cqcom,vfe-lite175");
MODULE_ALIAS("of:N*T*Cqcom,vfe-lite175C*");
MODULE_ALIAS("of:N*T*Cqcom,vfe-lite480");
MODULE_ALIAS("of:N*T*Cqcom,vfe-lite480C*");
MODULE_ALIAS("of:N*T*Cqcom,vfe-lite570");
MODULE_ALIAS("of:N*T*Cqcom,vfe-lite570C*");
MODULE_ALIAS("of:N*T*Cqcom,vfe-lite580");
MODULE_ALIAS("of:N*T*Cqcom,vfe-lite580C*");
MODULE_ALIAS("of:N*T*Cqcom,vfe-lite680");
MODULE_ALIAS("of:N*T*Cqcom,vfe-lite680C*");
MODULE_ALIAS("of:N*T*Cqcom,vfe-lite680_110");
MODULE_ALIAS("of:N*T*Cqcom,vfe-lite680_110C*");
MODULE_ALIAS("of:N*T*Cqcom,vfe-lite780");
MODULE_ALIAS("of:N*T*Cqcom,vfe-lite780C*");
MODULE_ALIAS("of:N*T*Cqcom,vfe-lite880");
MODULE_ALIAS("of:N*T*Cqcom,vfe-lite880C*");
MODULE_ALIAS("of:N*T*Cqcom,cam-ipe");
MODULE_ALIAS("of:N*T*Cqcom,cam-ipeC*");
MODULE_ALIAS("of:N*T*Cqcom,cam-ipe680");
MODULE_ALIAS("of:N*T*Cqcom,cam-ipe680C*");
MODULE_ALIAS("of:N*T*Cqcom,cam-icp_v1");
MODULE_ALIAS("of:N*T*Cqcom,cam-icp_v1C*");
MODULE_ALIAS("of:N*T*Cqcom,cam-icp_v2");
MODULE_ALIAS("of:N*T*Cqcom,cam-icp_v2C*");
MODULE_ALIAS("of:N*T*Cqcom,cam-icp_v2_1");
MODULE_ALIAS("of:N*T*Cqcom,cam-icp_v2_1C*");
MODULE_ALIAS("of:N*T*Cqcom,cam-bps");
MODULE_ALIAS("of:N*T*Cqcom,cam-bpsC*");
MODULE_ALIAS("of:N*T*Cqcom,cam-bps680");
MODULE_ALIAS("of:N*T*Cqcom,cam-bps680C*");
MODULE_ALIAS("of:N*T*Cqcom,cam-bps880");
MODULE_ALIAS("of:N*T*Cqcom,cam-bps880C*");
MODULE_ALIAS("of:N*T*Cqcom,cam_jpeg_enc");
MODULE_ALIAS("of:N*T*Cqcom,cam_jpeg_encC*");
MODULE_ALIAS("of:N*T*Cqcom,cam_jpeg_enc_165");
MODULE_ALIAS("of:N*T*Cqcom,cam_jpeg_enc_165C*");
MODULE_ALIAS("of:N*T*Cqcom,cam_jpeg_enc_580");
MODULE_ALIAS("of:N*T*Cqcom,cam_jpeg_enc_580C*");
MODULE_ALIAS("of:N*T*Cqcom,cam_jpeg_enc_680");
MODULE_ALIAS("of:N*T*Cqcom,cam_jpeg_enc_680C*");
MODULE_ALIAS("of:N*T*Cqcom,cam_jpeg_enc_780");
MODULE_ALIAS("of:N*T*Cqcom,cam_jpeg_enc_780C*");
MODULE_ALIAS("of:N*T*Cqcom,cam_jpeg_enc_770");
MODULE_ALIAS("of:N*T*Cqcom,cam_jpeg_enc_770C*");
MODULE_ALIAS("of:N*T*Cqcom,cam_jpeg_dma");
MODULE_ALIAS("of:N*T*Cqcom,cam_jpeg_dmaC*");
MODULE_ALIAS("of:N*T*Cqcom,cam_jpeg_dma_165");
MODULE_ALIAS("of:N*T*Cqcom,cam_jpeg_dma_165C*");
MODULE_ALIAS("of:N*T*Cqcom,cam_jpeg_dma_580");
MODULE_ALIAS("of:N*T*Cqcom,cam_jpeg_dma_580C*");
MODULE_ALIAS("of:N*T*Cqcom,cam_jpeg_dma_680");
MODULE_ALIAS("of:N*T*Cqcom,cam_jpeg_dma_680C*");
MODULE_ALIAS("of:N*T*Cqcom,cam_jpeg_dma_780");
MODULE_ALIAS("of:N*T*Cqcom,cam_jpeg_dma_780C*");
MODULE_ALIAS("of:N*T*Cqcom,cam_jpeg_dma_770");
MODULE_ALIAS("of:N*T*Cqcom,cam_jpeg_dma_770C*");
MODULE_ALIAS("of:N*T*Cqcom,fd41");
MODULE_ALIAS("of:N*T*Cqcom,fd41C*");
MODULE_ALIAS("of:N*T*Cqcom,fd501");
MODULE_ALIAS("of:N*T*Cqcom,fd501C*");
MODULE_ALIAS("of:N*T*Cqcom,fd600");
MODULE_ALIAS("of:N*T*Cqcom,fd600C*");
MODULE_ALIAS("of:N*T*Cqcom,actuator");
MODULE_ALIAS("of:N*T*Cqcom,actuatorC*");
MODULE_ALIAS("of:N*T*Cqcom,cam-i2c-actuator");
MODULE_ALIAS("of:N*T*Cqcom,cam-i2c-actuatorC*");
MODULE_ALIAS("of:N*T*Cqcom,cci");
MODULE_ALIAS("of:N*T*Cqcom,cciC*");
MODULE_ALIAS("of:N*T*Cqcom,cam-tpg101");
MODULE_ALIAS("of:N*T*Cqcom,cam-tpg101C*");
MODULE_ALIAS("of:N*T*Cqcom,cam-tpg102");
MODULE_ALIAS("of:N*T*Cqcom,cam-tpg102C*");
MODULE_ALIAS("of:N*T*Cqcom,cam-tpg103");
MODULE_ALIAS("of:N*T*Cqcom,cam-tpg103C*");
MODULE_ALIAS("of:N*T*Cqcom,cam-tpg1031");
MODULE_ALIAS("of:N*T*Cqcom,cam-tpg1031C*");
MODULE_ALIAS("of:N*T*Cqcom,csiphy");
MODULE_ALIAS("of:N*T*Cqcom,csiphyC*");
MODULE_ALIAS("of:N*T*Cqcom,eeprom");
MODULE_ALIAS("of:N*T*Cqcom,eepromC*");
MODULE_ALIAS("of:N*T*Cqcom,cam-i2c-eeprom");
MODULE_ALIAS("of:N*T*Cqcom,cam-i2c-eepromC*");
MODULE_ALIAS("of:N*T*Cqcom,ois");
MODULE_ALIAS("of:N*T*Cqcom,oisC*");
MODULE_ALIAS("of:N*T*Cqcom,cam-i2c-ois");
MODULE_ALIAS("of:N*T*Cqcom,cam-i2c-oisC*");
MODULE_ALIAS("of:N*T*Cqcom,cam-sensor");
MODULE_ALIAS("of:N*T*Cqcom,cam-sensorC*");
MODULE_ALIAS("of:N*T*Cqcom,cam-i2c-sensor");
MODULE_ALIAS("of:N*T*Cqcom,cam-i2c-sensorC*");
MODULE_ALIAS("of:N*T*Cqcom,cam-res-mgr");
MODULE_ALIAS("of:N*T*Cqcom,cam-res-mgrC*");

MODULE_INFO(scmversion, "ge8b8ae0b8345");

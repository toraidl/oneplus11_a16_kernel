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
	{ 0x4829a47e, "memcpy" },
	{ 0xc2c193d2, "__stack_chk_fail" },
	{ 0xbefa51a3, "gen_pool_add_owner" },
	{ 0xa3a83f8c, "of_property_read_variable_u32_array" },
	{ 0xba82ac8f, "of_find_property" },
	{ 0x4302d0eb, "free_pages" },
	{ 0x6c224cda, "gen_pool_destroy" },
	{ 0xa571f6b0, "__mutex_init" },
	{ 0xb737b185, "gen_pool_best_fit" },
	{ 0x96e5d30f, "gen_pool_set_algo" },
	{ 0xced0f4d4, "gen_pool_create" },
	{ 0x6a5cb5ee, "__get_free_pages" },
	{ 0x60ba97c, "gen_pool_free_owner" },
	{ 0x2b593aa8, "gen_pool_alloc_algo_owner" },
	{ 0xe1537255, "__list_del_entry_valid" },
	{ 0x68f31cbd, "__list_add_valid" },
	{ 0x9ae1eec5, "dma_sync_single_for_device" },
	{ 0x7d0ba682, "gen_pool_virt_to_phys" },
	{ 0xc9787376, "dma_sync_single_for_cpu" },
	{ 0xea0fd5fe, "kmalloc_caches" },
	{ 0xa8ac9ba6, "dma_unmap_page_attrs" },
	{ 0x25974000, "wait_for_completion" },
	{ 0xed55cabd, "mutex_unlock" },
	{ 0xd5977bfb, "mutex_lock" },
	{ 0x5979ed16, "dma_map_page_attrs" },
	{ 0x273a8095, "dev_driver_string" },
	{ 0x56470118, "__warn_printk" },
	{ 0xc31db0ce, "is_vmalloc_addr" },
	{ 0x5239aaef, "kmem_cache_alloc_trace" },
	{ 0xf93aae46, "__arm_smccc_smc" },
	{ 0x37a0cba, "kfree" },
	{ 0x429c3f9c, "reboot_mode" },
	{ 0x2d3385d3, "system_wq" },
	{ 0xd14fef22, "cpu_hwcap_keys" },
	{ 0x14b89635, "arm64_const_caps_ready" },
	{ 0xb3055449, "__cpu_present_mask" },
	{ 0xe4bbc1dd, "kimage_voffset" },
	{ 0x9688de8b, "memstart_addr" },
	{ 0x17de3d5, "nr_cpu_ids" },
	{ 0x7c75e4a8, "param_ops_uint" },
	{ 0x8070288, "param_ops_bool" },
	{ 0xdf7a4c69, "__ubsan_handle_cfi_check_fail_abort" },
	{ 0x6aefebc3, "_dev_info" },
	{ 0xd969d6f4, "cancel_work_sync" },
	{ 0xab26e14f, "devm_free_irq" },
	{ 0xc57c48a3, "idr_get_next" },
	{ 0x40d59096, "unregister_restart_handler" },
	{ 0xac1a55be, "unregister_reboot_notifier" },
	{ 0x8e17b3ae, "idr_destroy" },
	{ 0x20d81059, "up_write" },
	{ 0x28ed2847, "down_write" },
	{ 0x94b1590f, "reset_controller_unregister" },
	{ 0xe2d5255a, "strcmp" },
	{ 0x54f4396b, "dma_set_coherent_mask" },
	{ 0x9347eaf8, "dma_set_mask" },
	{ 0x13b3fcf3, "of_property_read_u32_index" },
	{ 0x761b06be, "of_address_to_resource" },
	{ 0x59c4f9e1, "of_parse_phandle" },
	{ 0x732ac580, "queue_work_on" },
	{ 0xb97233e8, "of_property_read_string_helper" },
	{ 0xc40f67d7, "reset_controller_register" },
	{ 0x3517383e, "register_reboot_notifier" },
	{ 0xd9d8fd16, "register_restart_handler" },
	{ 0x76d9b876, "clk_set_rate" },
	{ 0xe220ecdd, "devm_clk_get" },
	{ 0x14d7a873, "of_device_get_match_data" },
	{ 0x694339ce, "devm_request_threaded_irq" },
	{ 0x26642b9c, "platform_get_irq" },
	{ 0xf5a94b83, "__init_rwsem" },
	{ 0xb68b66dd, "platform_driver_unregister" },
	{ 0xfc45e713, "__platform_driver_register" },
	{ 0xd35cce70, "_raw_spin_unlock_irqrestore" },
	{ 0x608741b5, "__init_swait_queue_head" },
	{ 0x8dbcad91, "devm_kmalloc" },
	{ 0xc0b30a2e, "dma_free_attrs" },
	{ 0xc9fcc6d5, "dma_alloc_attrs" },
	{ 0x9f46ced8, "__sw_hweight64" },
	{ 0xb6e6d99d, "clk_disable" },
	{ 0xb077e70a, "clk_unprepare" },
	{ 0x815588a6, "clk_enable" },
	{ 0x7c9a7371, "clk_prepare" },
	{ 0xb953c4ef, "of_device_is_compatible" },
	{ 0x6b50e951, "up_read" },
	{ 0x3355da1c, "down_read" },
	{ 0x93d6dd8c, "complete_all" },
	{ 0xa6257a2f, "complete" },
	{ 0x53cc1237, "devm_kfree" },
	{ 0xd9916c3a, "idr_alloc_u32" },
	{ 0x20978fb9, "idr_find" },
	{ 0x34db050b, "_raw_spin_lock_irqsave" },
	{ 0xf9a482f9, "msleep" },
	{ 0xfb83a2a6, "_dev_err" },
	{ 0x92997ed8, "_printk" },
	{ 0x3de09123, "cpumask_next" },
};

MODULE_INFO(depends, "");

MODULE_ALIAS("of:N*T*Cqcom,scm-apq8064");
MODULE_ALIAS("of:N*T*Cqcom,scm-apq8064C*");
MODULE_ALIAS("of:N*T*Cqcom,scm-apq8084");
MODULE_ALIAS("of:N*T*Cqcom,scm-apq8084C*");
MODULE_ALIAS("of:N*T*Cqcom,scm-ipq4019");
MODULE_ALIAS("of:N*T*Cqcom,scm-ipq4019C*");
MODULE_ALIAS("of:N*T*Cqcom,scm-mdm9607");
MODULE_ALIAS("of:N*T*Cqcom,scm-mdm9607C*");
MODULE_ALIAS("of:N*T*Cqcom,scm-msm8660");
MODULE_ALIAS("of:N*T*Cqcom,scm-msm8660C*");
MODULE_ALIAS("of:N*T*Cqcom,scm-msm8960");
MODULE_ALIAS("of:N*T*Cqcom,scm-msm8960C*");
MODULE_ALIAS("of:N*T*Cqcom,scm-msm8916");
MODULE_ALIAS("of:N*T*Cqcom,scm-msm8916C*");
MODULE_ALIAS("of:N*T*Cqcom,scm-msm8974");
MODULE_ALIAS("of:N*T*Cqcom,scm-msm8974C*");
MODULE_ALIAS("of:N*T*Cqcom,scm-msm8994");
MODULE_ALIAS("of:N*T*Cqcom,scm-msm8994C*");
MODULE_ALIAS("of:N*T*Cqcom,scm-msm8996");
MODULE_ALIAS("of:N*T*Cqcom,scm-msm8996C*");
MODULE_ALIAS("of:N*T*Cqcom,scm");
MODULE_ALIAS("of:N*T*Cqcom,scmC*");
MODULE_ALIAS("of:N*T*Cqcom,scm-v1.1");
MODULE_ALIAS("of:N*T*Cqcom,scm-v1.1C*");
MODULE_ALIAS("of:N*T*Cqcom,tee-shared-memory-bridge");
MODULE_ALIAS("of:N*T*Cqcom,tee-shared-memory-bridgeC*");

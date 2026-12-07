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
	{ 0xea0fd5fe, "kmalloc_caches" },
	{ 0xdf7a4c69, "__ubsan_handle_cfi_check_fail_abort" },
	{ 0xe182eaef, "class_unregister" },
	{ 0x8e212945, "__class_register" },
	{ 0x608741b5, "__init_swait_queue_head" },
	{ 0xfde7f61e, "typec_unregister_partner" },
	{ 0x349d7031, "pm_relax" },
	{ 0xcc69bd8c, "hrtimer_cancel" },
	{ 0xf4d555ce, "typec_get_drvdata" },
	{ 0x9c6febfc, "add_uevent_var" },
	{ 0x9003ee04, "kobject_uevent" },
	{ 0xd35cce70, "_raw_spin_unlock_irqrestore" },
	{ 0xc8dcc62a, "krealloc" },
	{ 0x4eec1779, "regulator_disable" },
	{ 0x6aefebc3, "_dev_info" },
	{ 0xa6257a2f, "complete" },
	{ 0xddf6ad7a, "completion_done" },
	{ 0x86ab091d, "work_busy" },
	{ 0x34db050b, "_raw_spin_lock_irqsave" },
	{ 0xb43f9365, "ktime_get" },
	{ 0xc734b488, "typec_register_partner" },
	{ 0xb3e23c17, "typec_set_pwr_opmode" },
	{ 0xdc42cbea, "typec_set_pwr_role" },
	{ 0x280c9244, "typec_set_data_role" },
	{ 0xc3055d20, "usleep_range_state" },
	{ 0xf9a482f9, "msleep" },
	{ 0xa27d944, "regulator_enable" },
	{ 0x4adae8ee, "devm_regulator_get" },
	{ 0x3b6c41ea, "kstrtouint" },
	{ 0x7f02188f, "__msecs_to_jiffies" },
	{ 0x4a3ad70e, "wait_for_completion_timeout" },
	{ 0xbcab6ee6, "sscanf" },
	{ 0x96848186, "scnprintf" },
	{ 0x732ac580, "queue_work_on" },
	{ 0x939fc2ef, "hrtimer_start_range_ns" },
	{ 0x56cddc9d, "pm_stay_awake" },
	{ 0xeb233a45, "__kmalloc" },
	{ 0x5239aaef, "kmem_cache_alloc_trace" },
	{ 0xe1537255, "__list_del_entry_valid" },
	{ 0xf004c76e, "extcon_set_state_sync" },
	{ 0xc6a03612, "extcon_set_property" },
	{ 0xaf9c6104, "extcon_set_state" },
	{ 0x68f31cbd, "__list_add_valid" },
	{ 0xff2c916f, "device_unregister" },
	{ 0x6b81c38b, "power_supply_unreg_notifier" },
	{ 0xc4482556, "device_del" },
	{ 0x8c03d20c, "destroy_workqueue" },
	{ 0x9c330032, "power_supply_put" },
	{ 0x136209db, "power_supply_reg_notifier" },
	{ 0xe1db87f5, "typec_register_port" },
	{ 0xa15d2592, "device_property_read_u32_array" },
	{ 0xa8a72470, "extcon_set_property_capability" },
	{ 0x2cca347f, "devm_extcon_dev_register" },
	{ 0x5f6196f6, "devm_extcon_dev_allocate" },
	{ 0x4a80079, "devm_iio_channel_get" },
	{ 0x91406f94, "power_supply_get_property" },
	{ 0xa571f6b0, "__mutex_init" },
	{ 0x3ebd5214, "hrtimer_init" },
	{ 0x49cd25ed, "alloc_workqueue" },
	{ 0xf8c05891, "device_add" },
	{ 0xfafc9995, "power_supply_get_by_name" },
	{ 0xf5e731f5, "device_init_wakeup" },
	{ 0xd75566fd, "dev_set_name" },
	{ 0x88150c45, "device_initialize" },
	{ 0xee792c9c, "devres_add" },
	{ 0x313a6dce, "put_device" },
	{ 0x8bf931e9, "__devres_alloc_node" },
	{ 0x2cffad1f, "platform_device_put" },
	{ 0x94f212bd, "class_find_device" },
	{ 0xc5776c2, "of_find_device_by_node" },
	{ 0x59c4f9e1, "of_parse_phandle" },
	{ 0x37a0cba, "kfree" },
	{ 0xf4cff926, "_dev_warn" },
	{ 0x4411a445, "__cfi_slowpath_diag" },
	{ 0xed55cabd, "mutex_unlock" },
	{ 0xd5977bfb, "mutex_lock" },
	{ 0x9c01fbfc, "iio_write_channel_raw" },
	{ 0xfb83a2a6, "_dev_err" },
	{ 0x2435705d, "iio_read_channel_processed" },
};

MODULE_INFO(depends, "");


MODULE_INFO(scmversion, "g1d117f266b0d-dirty");

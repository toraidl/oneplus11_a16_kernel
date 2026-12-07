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
	{ 0x15ba50a6, "jiffies" },
	{ 0x2baef3ed, "wakeup_source_unregister" },
	{ 0xd969d6f4, "cancel_work_sync" },
	{ 0xf15e728e, "del_timer_sync" },
	{ 0x5344c6e4, "gpiod_to_irq" },
	{ 0xa3a83f8c, "of_property_read_variable_u32_array" },
	{ 0x6312796c, "pinctrl_lookup_state" },
	{ 0x9d7c6324, "devm_pinctrl_get" },
	{ 0xc1514a3b, "free_irq" },
	{ 0xf9a482f9, "msleep" },
	{ 0x72cd0f7f, "mod_timer" },
	{ 0xfea1e7b4, "__pm_stay_awake" },
	{ 0x51bd64fa, "wakeup_source_register" },
	{ 0x732ac580, "queue_work_on" },
	{ 0x92d5838e, "request_threaded_irq" },
	{ 0xb1a37bd4, "gpiod_direction_input" },
	{ 0xd4da82c0, "gpiod_set_raw_value" },
	{ 0x73bca09f, "gpiod_direction_output_raw" },
	{ 0x66cabad1, "pinctrl_select_state" },
	{ 0x3b6fa98a, "__pm_relax" },
	{ 0xaa4008af, "del_timer" },
	{ 0x4b0a3f52, "gic_nonsecure_priorities" },
	{ 0x77c1b75a, "cpu_hwcaps" },
	{ 0xd14fef22, "cpu_hwcap_keys" },
	{ 0x14b89635, "arm64_const_caps_ready" },
	{ 0xe5aaaab6, "proc_remove" },
	{ 0x12a4e128, "__arch_copy_from_user" },
	{ 0x88db9f48, "__check_object_size" },
	{ 0x619cb7dd, "simple_read_from_buffer" },
	{ 0xdffb3cab, "default_llseek" },
	{ 0x60480c78, "proc_create_data" },
	{ 0xaa04709b, "proc_mkdir" },
	{ 0xf17c4a7d, "of_get_named_gpio_flags" },
	{ 0x8dbcad91, "devm_kmalloc" },
	{ 0xb78ed138, "devm_gpio_request" },
	{ 0xfb83a2a6, "_dev_err" },
	{ 0xb01f1abd, "gpio_to_desc" },
	{ 0x90a8bed2, "gpiod_get_raw_value" },
	{ 0xa1d780f3, "i2c_smbus_read_byte_data" },
	{ 0xc3055d20, "usleep_range_state" },
	{ 0xafc088af, "i2c_smbus_write_byte_data" },
	{ 0x2cc98f97, "i2c_del_driver" },
	{ 0xf2194178, "i2c_register_driver" },
	{ 0x6aefebc3, "_dev_info" },
	{ 0x2d3385d3, "system_wq" },
	{ 0x65cafe5c, "param_ops_int" },
	{ 0x8070288, "param_ops_bool" },
	{ 0xdf7a4c69, "__ubsan_handle_cfi_check_fail_abort" },
	{ 0xf8beca97, "cancel_delayed_work_sync" },
	{ 0xbf57e89e, "queue_delayed_work_on" },
	{ 0x96848186, "scnprintf" },
	{ 0x8c8569cb, "kstrtoint" },
	{ 0xe783e261, "sysfs_emit" },
	{ 0x7fe2eb19, "class_destroy" },
	{ 0xff2c916f, "device_unregister" },
	{ 0xaf65f1f4, "device_create_with_groups" },
	{ 0x5c4cffba, "__class_create" },
	{ 0xed55cabd, "mutex_unlock" },
	{ 0xd5977bfb, "mutex_lock" },
	{ 0x92997ed8, "_printk" },
	{ 0x253af43d, "delayed_work_timer_fn" },
	{ 0x79cf5987, "init_timer_key" },
	{ 0xa571f6b0, "__mutex_init" },
	{ 0xc4f47221, "mod_delayed_work_on" },
	{ 0x91406f94, "power_supply_get_property" },
	{ 0x9003ee04, "kobject_uevent" },
	{ 0x9c330032, "power_supply_put" },
	{ 0xfafc9995, "power_supply_get_by_name" },
};

MODULE_INFO(depends, "");

MODULE_ALIAS("of:N*T*Coplus,mp2650-charger");
MODULE_ALIAS("of:N*T*Coplus,mp2650-chargerC*");
MODULE_ALIAS("i2c:mp2650-charger");
MODULE_ALIAS("of:N*T*Coplus,da9313-divider");
MODULE_ALIAS("of:N*T*Coplus,da9313-dividerC*");
MODULE_ALIAS("i2c:da9313-divider");
MODULE_ALIAS("of:N*T*Coplus,rk826-fastcg");
MODULE_ALIAS("of:N*T*Coplus,rk826-fastcgC*");
MODULE_ALIAS("i2c:rk826-fastcg");

MODULE_INFO(scmversion, "g1d117f266b0d-dirty");

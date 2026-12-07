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
	{ 0x2d3385d3, "system_wq" },
	{ 0xabd6195b, "kernel_kobj" },
	{ 0x4b0a3f52, "gic_nonsecure_priorities" },
	{ 0x77c1b75a, "cpu_hwcaps" },
	{ 0xd14fef22, "cpu_hwcap_keys" },
	{ 0x14b89635, "arm64_const_caps_ready" },
	{ 0xdf7a4c69, "__ubsan_handle_cfi_check_fail_abort" },
	{ 0xb68b66dd, "platform_driver_unregister" },
	{ 0xb13f0d72, "cdev_del" },
	{ 0x261e7f14, "regulator_is_enabled" },
	{ 0xa3a83f8c, "of_property_read_variable_u32_array" },
	{ 0x6aefebc3, "_dev_info" },
	{ 0xe4a5b329, "rproc_boot" },
	{ 0x87326190, "of_property_read_string" },
	{ 0x92997ed8, "_printk" },
	{ 0x4eec1779, "regulator_disable" },
	{ 0xf9a482f9, "msleep" },
	{ 0xa27d944, "regulator_enable" },
	{ 0x694a3645, "regulator_set_load" },
	{ 0x3095dd01, "regulator_set_voltage" },
	{ 0x6a40ac26, "regulator_count_voltages" },
	{ 0x4adae8ee, "devm_regulator_get" },
	{ 0x1231e951, "rproc_shutdown" },
	{ 0x732ac580, "queue_work_on" },
	{ 0x8c8569cb, "kstrtoint" },
	{ 0x8dbcad91, "devm_kmalloc" },
	{ 0x1da5bdd1, "sysfs_create_group" },
	{ 0xe2f2ac01, "kobject_create_and_add" },
	{ 0xdcd7f2d3, "kobject_del" },
	{ 0x8c05688, "sysfs_remove_group" },
	{ 0x7fe2eb19, "class_destroy" },
	{ 0x6091b333, "unregister_chrdev_region" },
	{ 0x40af62cf, "device_destroy" },
	{ 0x37a0cba, "kfree" },
	{ 0xf9ff6a03, "cdev_add" },
	{ 0x88a509d5, "cdev_init" },
	{ 0x508124fc, "cdev_alloc" },
	{ 0x4f34d4f1, "device_create" },
	{ 0xe3ec2f2b, "alloc_chrdev_region" },
	{ 0x5c4cffba, "__class_create" },
	{ 0xf4cff926, "_dev_warn" },
	{ 0x6c23696b, "rproc_put" },
	{ 0xfb83a2a6, "_dev_err" },
	{ 0xf668cd44, "rproc_get_by_phandle" },
	{ 0xba82ac8f, "of_find_property" },
	{ 0xfc45e713, "__platform_driver_register" },
};

MODULE_INFO(depends, "");

MODULE_ALIAS("of:N*T*Cqcom,msm-ssc-sensors");
MODULE_ALIAS("of:N*T*Cqcom,msm-ssc-sensorsC*");

MODULE_INFO(scmversion, "gc2ceb32c0830-dirty");

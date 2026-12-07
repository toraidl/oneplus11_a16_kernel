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
	.arch = MODULE_ARCH_INIT,
};

#ifdef CONFIG_RETPOLINE
MODULE_INFO(retpoline, "Y");
#endif

static const struct modversion_info ____versions[]
__used __section("__versions") = {
	{ 0x222dd63, "module_layout" },
	{ 0xc2c193d2, "__stack_chk_fail" },
	{ 0xdcb764ad, "memset" },
	{ 0xf4db35bc, "stpcpy" },
	{ 0x9166fada, "strncpy" },
	{ 0x4b0a3f52, "gic_nonsecure_priorities" },
	{ 0x77c1b75a, "cpu_hwcaps" },
	{ 0xd14fef22, "cpu_hwcap_keys" },
	{ 0x14b89635, "arm64_const_caps_ready" },
	{ 0xea0fd5fe, "kmalloc_caches" },
	{ 0x304dd2d6, "param_ops_string" },
	{ 0xdf7a4c69, "__ubsan_handle_cfi_check_fail_abort" },
	{ 0xb01f1abd, "gpio_to_desc" },
	{ 0x73bca09f, "gpiod_direction_output_raw" },
	{ 0x66cabad1, "pinctrl_select_state" },
	{ 0x6312796c, "pinctrl_lookup_state" },
	{ 0x9d7c6324, "devm_pinctrl_get" },
	{ 0xfb83a2a6, "_dev_err" },
	{ 0x12a4e128, "__arch_copy_from_user" },
	{ 0xbcab6ee6, "sscanf" },
	{ 0x6cbbfc54, "__arch_copy_to_user" },
	{ 0x88db9f48, "__check_object_size" },
	{ 0x3c3ff9fd, "sprintf" },
	{ 0xdffb3cab, "default_llseek" },
	{ 0x1453ea4b, "proc_create" },
	{ 0x87326190, "of_property_read_string" },
	{ 0x1e6d26a8, "strstr" },
	{ 0x1ff61c30, "of_property_count_elems_of_size" },
	{ 0x5a921311, "strncmp" },
	{ 0xa3a83f8c, "of_property_read_variable_u32_array" },
	{ 0xba82ac8f, "of_find_property" },
	{ 0x311c9ba7, "of_get_next_child" },
	{ 0xeb233a45, "__kmalloc" },
	{ 0x5239aaef, "kmem_cache_alloc_trace" },
	{ 0xe5aaaab6, "proc_remove" },
	{ 0x37a0cba, "kfree" },
	{ 0xaa04709b, "proc_mkdir" },
	{ 0x5899664c, "qcom_smem_get" },
	{ 0x34b57571, "qcom_smem_alloc" },
	{ 0xfc45e713, "__platform_driver_register" },
	{ 0x92997ed8, "_printk" },
};

MODULE_INFO(depends, "smem");

MODULE_ALIAS("of:N*T*Coplus,sensor-devinfo");
MODULE_ALIAS("of:N*T*Coplus,sensor-devinfoC*");

MODULE_INFO(scmversion, "gc2ceb32c0830-dirty");

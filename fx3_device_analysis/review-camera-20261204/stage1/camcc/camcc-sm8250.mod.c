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
	{ 0xe07ca082, "clk_alpha_pll_zonda_ops" },
	{ 0x593d7c60, "clk_alpha_pll_lucid_ops" },
	{ 0x65e813ce, "clk_regmap_div_ro_ops" },
	{ 0x8c6ea024, "clk_alpha_pll_postdiv_fabia_ops" },
	{ 0xf607b2bd, "clk_alpha_pll_postdiv_lucid_ops" },
	{ 0x5f907b96, "clk_alpha_pll_regs" },
	{ 0x22e4af2d, "clk_rcg2_ops" },
	{ 0xf1e3d803, "clk_rcg2_shared_ops" },
	{ 0x42aa850e, "clk_branch2_ops" },
	{ 0xdf7a4c69, "__ubsan_handle_cfi_check_fail_abort" },
	{ 0xb68b66dd, "platform_driver_unregister" },
	{ 0x5ed4f8f6, "qcom_cc_runtime_resume" },
	{ 0x8216c1b6, "qcom_cc_runtime_suspend" },
	{ 0xbe9c518f, "pm_runtime_force_resume" },
	{ 0x1d74a94, "pm_runtime_force_suspend" },
	{ 0x494ef5bf, "qcom_cc_sync_state" },
	{ 0xfaeb4169, "__pm_runtime_idle" },
	{ 0x7725a34d, "regmap_update_bits_base" },
	{ 0x61dd786a, "__pm_runtime_resume" },
	{ 0xb953c4ef, "of_device_is_compatible" },
	{ 0x6aefebc3, "_dev_info" },
	{ 0xfb83a2a6, "_dev_err" },
	{ 0x541a5353, "qcom_cc_really_probe" },
	{ 0x7f985eb5, "clk_zonda_pll_configure" },
	{ 0x1e4e42bd, "clk_trion_pll_configure" },
	{ 0x12b19c00, "qcom_cc_runtime_init" },
	{ 0x44d942e1, "qcom_cc_map" },
	{ 0xfc45e713, "__platform_driver_register" },
};

MODULE_INFO(depends, "clk-qcom");

MODULE_ALIAS("of:N*T*Cqcom,sm8250-camcc");
MODULE_ALIAS("of:N*T*Cqcom,sm8250-camccC*");
MODULE_ALIAS("of:N*T*Cqcom,camcc-kona-v2");
MODULE_ALIAS("of:N*T*Cqcom,camcc-kona-v2C*");

MODULE_INFO(scmversion, "ge8b8ae0b8345");

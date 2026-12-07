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
	{ 0xbed0f51f, "serial_no" },
	{ 0x7b592b8d, "build_variant" },
	{ 0xaf56600a, "arm64_use_ng_mappings" },
	{ 0xdf7a4c69, "__ubsan_handle_cfi_check_fail_abort" },
	{ 0xf8beca97, "cancel_delayed_work_sync" },
	{ 0x1e42c653, "seq_printf" },
	{ 0x5927f85f, "PDE_DATA" },
	{ 0x739706ab, "single_open" },
	{ 0x5dc6186, "single_release" },
	{ 0x9efacf32, "seq_lseek" },
	{ 0x8d452a34, "seq_read" },
	{ 0xe5aaaab6, "proc_remove" },
	{ 0x60480c78, "proc_create_data" },
	{ 0x253af43d, "delayed_work_timer_fn" },
	{ 0xbf57e89e, "queue_delayed_work_on" },
	{ 0x92997ed8, "_printk" },
	{ 0x5899664c, "qcom_smem_get" },
	{ 0xbcab6ee6, "sscanf" },
	{ 0x1e6d26a8, "strstr" },
	{ 0xedc03953, "iounmap" },
	{ 0x6b4b2933, "__ioremap" },
};

MODULE_INFO(depends, "oplusboot,buildvariant,smem");


MODULE_INFO(scmversion, "g1d117f266b0d-dirty");

/* fx3dtb - embed stock dtb and register it as kexec fdt override.
 * Built for 5.15 kernel. On load: fx3_kexec_fdt_override = embedded blob.
 */
#include <linux/module.h>
#include <linux/kernel.h>

/* fx3_kexec_fdt_override address in vmlinux (System.map, kaslr off) */
#define FX3_OVERRIDE_ADDR 0xffffffc00b29dbe0UL

asm(".section .rodata,\"a\",@progbits\n"
    ".balign 8\n"
    "fx3dtb_blob:\n"
    ".incbin \"/home/bruce/kernel_build/fx3_device_analysis/fx3dtb/stockdtb.bin\"\n"
    "fx3dtb_blob_end:\n"
    ".balign 8\n");

extern const char fx3dtb_blob[];
extern const char fx3dtb_blob_end[];

static int __init fx3dtb_init(void)
{
	if (fx3dtb_blob_end - fx3dtb_blob < 1024) {
		pr_err("fx3dtb: blob too small\n");
		return -EINVAL;
	}
	*(const void **)FX3_OVERRIDE_ADDR = fx3dtb_blob;
	pr_info("fx3dtb: override set, blob size %ld\n",
		(long)(fx3dtb_blob_end - fx3dtb_blob));
	return 0;
}

static void __exit fx3dtb_exit(void)
{
	*(const void **)FX3_OVERRIDE_ADDR = NULL;
	pr_info("fx3dtb: unloaded\n");
}

module_init(fx3dtb_init);
module_exit(fx3dtb_exit);
MODULE_LICENSE("GPL");

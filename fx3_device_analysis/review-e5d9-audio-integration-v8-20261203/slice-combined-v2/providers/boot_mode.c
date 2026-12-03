// SPDX-License-Identifier: GPL-2.0-only
/*
 * FX3 stub provider for get_boot_mode() imported by tfa98xx-v6_dlkm.
 *
 * Stock returns the OPLUS boot mode enum (0 = MSM_BOOT_MODE__NORMAL,
 * 1 = FACTORY). tfa98xx only consults it for BOOT_MODE_FACTORY special
 * cases; this bring-up always boots the normal Android path.
 */
#include <linux/module.h>

int get_boot_mode(void)
{
	return 0;
}
EXPORT_SYMBOL(get_boot_mode);

MODULE_DESCRIPTION("FX3 get_boot_mode stub (always normal boot)");
MODULE_LICENSE("GPL v2");

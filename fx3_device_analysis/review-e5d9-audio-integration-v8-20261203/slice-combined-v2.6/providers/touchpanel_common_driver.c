// SPDX-License-Identifier: GPL-2.0-only
/*
 * FX3 stub provider for switch_headset_state() imported by mbhc_dlkm.
 *
 * Stock lives in the OPLUS touchpanel driver and only tells the touch
 * controller about headset insertion (noise-mode hint). No touchpanel driver
 * is present in this build, so the notification has no consumer: no-op.
 * The module keeps the stock provider name so that mbhc_dlkm's modinfo
 * "depends" resolves.
 */
#include <linux/module.h>

void switch_headset_state(int headset_state)
{
}
EXPORT_SYMBOL(switch_headset_state);

MODULE_DESCRIPTION("FX3 switch_headset_state no-op stub (no touchpanel driver)");
MODULE_LICENSE("GPL v2");

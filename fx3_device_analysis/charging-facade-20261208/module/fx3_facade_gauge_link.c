// SPDX-License-Identifier: GPL-2.0
/*
 * Gauge-link lifetime owner for the Find X3 charging facade.  Keeping this
 * activation in a separate module prevents the registry lease acquired by
 * fx3_gauge_api_bind() from becoming an unload-blocking self-pin in the
 * facade core.
 */
#include <linux/module.h>

#include "fx3_charging_facade_internal.h"

int __init fx3_charging_facade_gauge_link_init(void)
{
	return fx3_charging_facade_activate();
}

void __exit fx3_charging_facade_gauge_link_exit(void)
{
	fx3_charging_facade_deactivate();
}

module_init(fx3_charging_facade_gauge_link_init);
module_exit(fx3_charging_facade_gauge_link_exit);

MODULE_DESCRIPTION("Find X3 charging-facade gauge API lifetime link");
MODULE_LICENSE("GPL v2");

// SPDX-License-Identifier: GPL-2.0
/* Find X3 Phase 4.2 gauge provider lifecycle declaration; no hardware access. */
#include <linux/errno.h>
#include <linux/module.h>

#include "fx3_provider_registry.h"

static struct fx3_provider_token *gauge_provider_token;

static int fx3_gauge_check_ready(void *context)
{
	return -EAGAIN;
}

static int __init fx3_gauge_provider_init(void)
{
	const struct fx3_provider_desc desc = {
		.id = FX3_PROVIDER_ID_GAUGE,
		.check_ready = fx3_gauge_check_ready,
		.context = NULL,
		.owner = THIS_MODULE,
	};
	int ret;

	ret = fx3_provider_register(&desc, &gauge_provider_token);
	if (ret)
		return ret;

	ret = fx3_provider_publish(gauge_provider_token);
	if (ret) {
		fx3_provider_unregister(gauge_provider_token);
		gauge_provider_token = NULL;
	}
	return ret;
}

static void __exit fx3_gauge_provider_exit(void)
{
	if (gauge_provider_token) {
		fx3_provider_unregister(gauge_provider_token);
		gauge_provider_token = NULL;
	}
}

module_init(fx3_gauge_provider_init);
module_exit(fx3_gauge_provider_exit);
MODULE_DESCRIPTION("Offline-only OPLUS gauge source and not-ready provider declaration");
MODULE_LICENSE("GPL v2");

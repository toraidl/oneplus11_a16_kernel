/* SPDX-License-Identifier: GPL-2.0 */
/* Module-local lifecycle/query entry points shared with the host test. */
#ifndef FX3_CHARGING_FACADE_INTERNAL_H
#define FX3_CHARGING_FACADE_INTERNAL_H

#include "fx3_charging_facade.h"

int fx3_charging_facade_init(void);
void fx3_charging_facade_exit(void);
int fx3_charging_facade_gauge_link_init(void);
void fx3_charging_facade_gauge_link_exit(void);

/* Typed query helpers used by the real callbacks; not exported to modules. */
int fx3_charging_facade_query_auth_readiness(
	struct fx3_gauge_auth_readiness *out);
int fx3_charging_facade_query_platform_state(
	struct fx3_gauge_platform_state *out);
int fx3_charging_facade_query_charge_state(
	struct fx3_gauge_charge_state *out);
int fx3_charging_facade_query_fastcharge_state(
	struct fx3_fastchg_state *out);

#endif /* FX3_CHARGING_FACADE_INTERNAL_H */

/* SPDX-License-Identifier: GPL-2.0 */
/*
 * Find X3 board/charging facade public typed API.
 *
 * The facade is an aggregation boundary only.  Provisioning callers must be
 * the real owner of the typed fact they supply and must use the monotonic
 * millisecond timestamp of that source sample.  The facade validates type
 * shape, range, validity bits and nondecreasing per-fact freshness; it cannot
 * independently prove hardware provenance.  With no provisioning caller this
 * module reports every fact unavailable instead of substituting a constant.
 */
#ifndef FX3_CHARGING_FACADE_H
#define FX3_CHARGING_FACADE_H

#include <linux/types.h>

#include "fx3_gauge_api.h"

#define FX3_FACADE_TRACK_CAPACITY	16u

#define FX3_FACADE_FACT_AUTH_READINESS	BIT(0)
#define FX3_FACADE_FACT_PLATFORM	BIT(1)
#define FX3_FACADE_FACT_CHARGE		BIT(2)
#define FX3_FACADE_FACT_FASTCHARGE	BIT(3)
#define FX3_FACADE_FACT_TELEMETRY	BIT(4)
#define FX3_FACADE_FACT_ALL	(FX3_FACADE_FACT_AUTH_READINESS | \
				 FX3_FACADE_FACT_PLATFORM | \
				 FX3_FACADE_FACT_CHARGE | \
				 FX3_FACADE_FACT_FASTCHARGE | \
				 FX3_FACADE_FACT_TELEMETRY)

struct fx3_facade_track_stats {
	u64 accepted;
	u64 overwritten;
	u64 invalid_rejected;
	u64 seal_faults;
	u64 unseal_faults;
	u32 capacity;
	u32 stored;
	u64 oldest_sequence;
	u64 newest_sequence;
};

/*
 * Provision one source snapshot.  Outputs of these functions are errno only;
 * snapshots are copied on success and never partially updated.  A nonzero
 * sample_mono_ms is required, and a newer sample may not carry an older
 * timestamp than the sample it replaces (-ESTALE).  The valid bit in
 * platform/charge/fastcharge must be set; invalidation is represented by
 * fx3_charging_facade_clear_facts(), not by storing a plausible shell.
 */
int fx3_charging_facade_provision_auth_readiness(
	const struct fx3_gauge_auth_readiness *sample);
int fx3_charging_facade_provision_platform_state(
	const struct fx3_gauge_platform_state *sample);
int fx3_charging_facade_provision_charge_state(
	const struct fx3_gauge_charge_state *sample);
int fx3_charging_facade_provision_fastcharge_state(
	const struct fx3_fastchg_state *sample);
int fx3_charging_facade_provision_telemetry(
	const struct fx3_gauge_pack_telemetry *sample);

/* Invalidate complete fact groups; tracking history is not a fact group. */
int fx3_charging_facade_clear_facts(unsigned int fact_mask);

/*
 * Read the facade telemetry cache.  This is source-provisioned board/charging
 * input only; it is not gauge-owned hardware telemetry and does not alter
 * fx3_gauge_api_get_telemetry().  The output is written only on success.
 */
int fx3_charging_facade_get_telemetry(struct fx3_gauge_pack_telemetry *out);

/* Bounded diagnostic ring inspection.  Outputs are written only on success. */
int fx3_charging_facade_track_stats(struct fx3_facade_track_stats *out);
int fx3_charging_facade_read_track_event(u64 sequence,
	struct fx3_gauge_track_event *event_out, u64 *received_mono_ms);

/*
 * Consumer lifetime operations exported for the separate gauge-link module.
 * The split is deliberate: the registry lease acquired by fx3_gauge_api_bind()
 * pins the facade owner module, so the facade must not create that lease from
 * its own module init/exit path.  The link module owns activation and drops
 * the lease in its exit path before the facade can be unloaded.
 */
int fx3_charging_facade_activate(void);
void fx3_charging_facade_deactivate(void);

#endif /* FX3_CHARGING_FACADE_H */

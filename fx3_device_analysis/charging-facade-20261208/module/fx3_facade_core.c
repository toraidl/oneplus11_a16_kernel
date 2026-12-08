// SPDX-License-Identifier: GPL-2.0
/*
 * Find X3 board/charging facade core.
 *
 * This module owns no hardware and registers no I2C/OF/platform driver.  It
 * is the typed BOARD lifecycle provider plus a validated fact store for real
 * source owners.  Absence of a provisioned source sample is always reported
 * as unavailable; no telemetry, authentication result, platform mode or
 * fast-charge session is synthesized here.
 */
#include <linux/errno.h>
#include <linux/export.h>
#include <linux/jiffies.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/string.h>
#include <linux/types.h>

#include "fx3_charging_facade_internal.h"

#define FX3_FACADE_TELEM_VALID_KNOWN \
	(FX3_GAUGE_TELEM_VALID_PACK | FX3_GAUGE_TELEM_VALID_CELL1 | \
	 FX3_GAUGE_TELEM_VALID_CELL2 | FX3_GAUGE_TELEM_VALID_SOC | \
	 FX3_GAUGE_TELEM_VALID_CAPACITY)

enum fx3facade_phase {
	FX3FACADE_PHASE_OFF = 0,
	FX3FACADE_PHASE_REGISTERING,
	FX3FACADE_PHASE_REGISTERED,
	FX3FACADE_PHASE_ACTIVE,
	FX3FACADE_PHASE_STOPPING,
};

struct fx3facade_track_record {
	bool valid;
	u64 sequence;
	u64 received_mono_ms;
	struct fx3_gauge_track_event event;
};

struct fx3facade_state {
	enum fx3facade_phase phase;
	struct fx3_provider_token *provider_token;
	struct fx3_gauge_api_binding *binding;

	bool auth_valid;
	bool platform_valid;
	bool charge_valid;
	bool fastcharge_valid;
	bool telemetry_valid;
	bool auth_seen;
	bool platform_seen;
	bool charge_seen;
	bool fastcharge_seen;
	bool telemetry_seen;
	u64 auth_last_mono_ms;
	u64 platform_last_mono_ms;
	u64 charge_last_mono_ms;
	u64 fastcharge_last_mono_ms;
	u64 telemetry_last_mono_ms;
	struct fx3_gauge_auth_readiness auth;
	struct fx3_gauge_platform_state platform;
	struct fx3_gauge_charge_state charge;
	struct fx3_fastchg_state fastcharge;
	struct fx3_gauge_pack_telemetry telemetry;

	struct fx3facade_track_record track[FX3_FACADE_TRACK_CAPACITY];
	unsigned int track_head;
	unsigned int track_count;
	u64 track_next_sequence;
	u64 track_accepted;
	u64 track_overwritten;
	u64 invalid_rejected;
	u64 seal_faults;
	u64 unseal_faults;
};

static struct fx3facade_state fx3facade;
/* Serializes module/link lifecycle transitions only. */
static DEFINE_MUTEX(fx3facade_lifecycle_lock);
/* Serializes readiness, snapshots and the bounded tracking ring. */
static DEFINE_MUTEX(fx3facade_lock);

static u64 fx3facade_now_ms(void)
{
	return jiffies_to_msecs(get_jiffies_64());
}

static bool fx3facade_proto_valid(enum fx3_fastchg_protocol proto)
{
	switch (proto) {
	case FX3_FASTCHG_PROTOCOL_NONE:
	case FX3_FASTCHG_PROTOCOL_VOOC:
	case FX3_FASTCHG_PROTOCOL_VOOCPHY:
	case FX3_FASTCHG_PROTOCOL_PPS:
	case FX3_FASTCHG_PROTOCOL_UFCS:
	case FX3_FASTCHG_PROTOCOL_OTHER:
	case FX3_FASTCHG_PROTOCOL_UNKNOWN:
		return true;
	default:
		return false;
	}
}

static bool fx3facade_parallel_valid(enum fx3_parallel_control_type type)
{
	switch (type) {
	case FX3_PARALLEL_CONTROL_UNKNOWN:
	case FX3_PARALLEL_CONTROL_NONE:
	case FX3_PARALLEL_CONTROL_SWITCH_IC:
	case FX3_PARALLEL_CONTROL_MOS:
	case FX3_PARALLEL_CONTROL_INVALID:
		return true;
	default:
		return false;
	}
}

static int fx3facade_check_sample_time(bool have_old, u64 old_mono_ms,
				       u64 new_mono_ms)
{
	if (!new_mono_ms)
		return -EINVAL;
	if (have_old && new_mono_ms < old_mono_ms)
		return -ESTALE;
	return 0;
}

static int fx3facade_validate_auth(const struct fx3_gauge_auth_readiness *sample)
{
	if (!sample || !sample->sample_mono_ms)
		return -EINVAL;
	switch (sample->state) {
	case FX3_GAUGE_AUTH_UNKNOWN:
	case FX3_GAUGE_AUTH_UNAUTHENTICATED:
	case FX3_GAUGE_AUTH_AUTHENTICATED:
		return 0;
	default:
		return -EINVAL;
	}
}

static int fx3facade_validate_platform(
	const struct fx3_gauge_platform_state *sample)
{
	if (!sample || !sample->valid || !sample->sample_mono_ms)
		return -EINVAL;
	return 0;
}

static int fx3facade_validate_charge(const struct fx3_gauge_charge_state *sample)
{
	if (!sample || !sample->valid || !sample->sample_mono_ms)
		return -EINVAL;
	if (!fx3facade_parallel_valid(sample->parallel_control))
		return -EINVAL;
	if (sample->ui_soc_percent > 100)
		return -EINVAL;
	if (!sample->design_capacity_mah)
		return -EINVAL;
	return 0;
}

static int fx3facade_validate_fastcharge(const struct fx3_fastchg_state *sample)
{
	if (!sample || !sample->valid || !sample->sample_mono_ms)
		return -EINVAL;
	if (!fx3facade_proto_valid(sample->active_protocol) ||
	    !fx3facade_proto_valid(sample->reported_type))
		return -EINVAL;
	return 0;
}

static int fx3facade_validate_telemetry_cell(
	const struct fx3_gauge_cell_telemetry *cell)
{
	if (!cell->valid || !cell->sample_mono_ms)
		return -EINVAL;
	return 0;
}

static int fx3facade_validate_telemetry(
	const struct fx3_gauge_pack_telemetry *sample)
{
	u32 mask;

	if (!sample || !sample->sample_mono_ms)
		return -EINVAL;
	mask = sample->valid_mask;
	if (!mask || (mask & ~FX3_FACADE_TELEM_VALID_KNOWN))
		return -EINVAL;
	if (!!(mask & FX3_GAUGE_TELEM_VALID_PACK) != sample->pack.valid ||
	    !!(mask & FX3_GAUGE_TELEM_VALID_CELL1) != sample->cell1.valid ||
	    !!(mask & FX3_GAUGE_TELEM_VALID_CELL2) != sample->cell2.valid)
		return -EINVAL;
	if ((mask & FX3_GAUGE_TELEM_VALID_PACK) &&
	    fx3facade_validate_telemetry_cell(&sample->pack))
		return -EINVAL;
	if ((mask & FX3_GAUGE_TELEM_VALID_CELL1) &&
	    fx3facade_validate_telemetry_cell(&sample->cell1))
		return -EINVAL;
	if ((mask & FX3_GAUGE_TELEM_VALID_CELL2) &&
	    fx3facade_validate_telemetry_cell(&sample->cell2))
		return -EINVAL;
	if ((mask & FX3_GAUGE_TELEM_VALID_SOC) && sample->soc_percent > 100)
		return -EINVAL;
	if ((mask & FX3_GAUGE_TELEM_VALID_CAPACITY) &&
	    (!sample->full_charge_capacity_mah || !sample->design_capacity_mah))
		return -EINVAL;
	return 0;
}

static int fx3facade_provision_allowed_locked(void)
{
	switch (fx3facade.phase) {
	case FX3FACADE_PHASE_REGISTERED:
	case FX3FACADE_PHASE_ACTIVE:
		return 0;
	case FX3FACADE_PHASE_STOPPING:
		return -ESHUTDOWN;
	default:
		return -ENODEV;
	}
}

int fx3_charging_facade_provision_auth_readiness(
	const struct fx3_gauge_auth_readiness *sample)
{
	int ret;

	ret = fx3facade_validate_auth(sample);
	if (ret)
		return ret;
	mutex_lock(&fx3facade_lock);
	ret = fx3facade_provision_allowed_locked();
	if (!ret)
		ret = fx3facade_check_sample_time(fx3facade.auth_seen,
			fx3facade.auth_last_mono_ms, sample->sample_mono_ms);
	if (!ret) {
		fx3facade.auth = *sample;
		fx3facade.auth_valid = true;
		fx3facade.auth_seen = true;
		fx3facade.auth_last_mono_ms = sample->sample_mono_ms;
	}
	mutex_unlock(&fx3facade_lock);
	return ret;
}
EXPORT_SYMBOL_GPL(fx3_charging_facade_provision_auth_readiness);

int fx3_charging_facade_provision_platform_state(
	const struct fx3_gauge_platform_state *sample)
{
	int ret;

	ret = fx3facade_validate_platform(sample);
	if (ret)
		return ret;
	mutex_lock(&fx3facade_lock);
	ret = fx3facade_provision_allowed_locked();
	if (!ret)
		ret = fx3facade_check_sample_time(fx3facade.platform_seen,
			fx3facade.platform_last_mono_ms, sample->sample_mono_ms);
	if (!ret) {
		fx3facade.platform = *sample;
		fx3facade.platform_valid = true;
		fx3facade.platform_seen = true;
		fx3facade.platform_last_mono_ms = sample->sample_mono_ms;
	}
	mutex_unlock(&fx3facade_lock);
	return ret;
}
EXPORT_SYMBOL_GPL(fx3_charging_facade_provision_platform_state);

int fx3_charging_facade_provision_charge_state(
	const struct fx3_gauge_charge_state *sample)
{
	int ret;

	ret = fx3facade_validate_charge(sample);
	if (ret)
		return ret;
	mutex_lock(&fx3facade_lock);
	ret = fx3facade_provision_allowed_locked();
	if (!ret)
		ret = fx3facade_check_sample_time(fx3facade.charge_seen,
			fx3facade.charge_last_mono_ms, sample->sample_mono_ms);
	if (!ret) {
		fx3facade.charge = *sample;
		fx3facade.charge_valid = true;
		fx3facade.charge_seen = true;
		fx3facade.charge_last_mono_ms = sample->sample_mono_ms;
	}
	mutex_unlock(&fx3facade_lock);
	return ret;
}
EXPORT_SYMBOL_GPL(fx3_charging_facade_provision_charge_state);

int fx3_charging_facade_provision_fastcharge_state(
	const struct fx3_fastchg_state *sample)
{
	int ret;

	ret = fx3facade_validate_fastcharge(sample);
	if (ret)
		return ret;
	mutex_lock(&fx3facade_lock);
	ret = fx3facade_provision_allowed_locked();
	if (!ret)
		ret = fx3facade_check_sample_time(fx3facade.fastcharge_seen,
			fx3facade.fastcharge_last_mono_ms, sample->sample_mono_ms);
	if (!ret) {
		fx3facade.fastcharge = *sample;
		fx3facade.fastcharge_valid = true;
		fx3facade.fastcharge_seen = true;
		fx3facade.fastcharge_last_mono_ms = sample->sample_mono_ms;
	}
	mutex_unlock(&fx3facade_lock);
	return ret;
}
EXPORT_SYMBOL_GPL(fx3_charging_facade_provision_fastcharge_state);

int fx3_charging_facade_provision_telemetry(
	const struct fx3_gauge_pack_telemetry *sample)
{
	int ret;

	ret = fx3facade_validate_telemetry(sample);
	if (ret)
		return ret;
	mutex_lock(&fx3facade_lock);
	ret = fx3facade_provision_allowed_locked();
	if (!ret)
		ret = fx3facade_check_sample_time(fx3facade.telemetry_seen,
			fx3facade.telemetry_last_mono_ms, sample->sample_mono_ms);
	if (!ret) {
		fx3facade.telemetry = *sample;
		fx3facade.telemetry_valid = true;
		fx3facade.telemetry_seen = true;
		fx3facade.telemetry_last_mono_ms = sample->sample_mono_ms;
	}
	mutex_unlock(&fx3facade_lock);
	return ret;
}
EXPORT_SYMBOL_GPL(fx3_charging_facade_provision_telemetry);

int fx3_charging_facade_clear_facts(unsigned int fact_mask)
{
	int ret;

	if (!fact_mask || (fact_mask & ~FX3_FACADE_FACT_ALL))
		return -EINVAL;

	mutex_lock(&fx3facade_lock);
	ret = fx3facade_provision_allowed_locked();
	if (!ret) {
		if (fact_mask & FX3_FACADE_FACT_AUTH_READINESS) {
			memset(&fx3facade.auth, 0, sizeof(fx3facade.auth));
			fx3facade.auth_valid = false;
		}
		if (fact_mask & FX3_FACADE_FACT_PLATFORM) {
			memset(&fx3facade.platform, 0, sizeof(fx3facade.platform));
			fx3facade.platform_valid = false;
		}
		if (fact_mask & FX3_FACADE_FACT_CHARGE) {
			memset(&fx3facade.charge, 0, sizeof(fx3facade.charge));
			fx3facade.charge_valid = false;
		}
		if (fact_mask & FX3_FACADE_FACT_FASTCHARGE) {
			memset(&fx3facade.fastcharge, 0, sizeof(fx3facade.fastcharge));
			fx3facade.fastcharge_valid = false;
		}
		if (fact_mask & FX3_FACADE_FACT_TELEMETRY) {
			memset(&fx3facade.telemetry, 0, sizeof(fx3facade.telemetry));
			fx3facade.telemetry_valid = false;
		}
	}
	mutex_unlock(&fx3facade_lock);
	return ret;
}
EXPORT_SYMBOL_GPL(fx3_charging_facade_clear_facts);

static int fx3facade_query_common_locked(bool valid)
{
	if (fx3facade.phase == FX3FACADE_PHASE_STOPPING)
		return -ESHUTDOWN;
	if (fx3facade.phase == FX3FACADE_PHASE_OFF)
		return -ENODEV;
	if (!valid)
		return -ENODATA;
	return 0;
}

int fx3_charging_facade_query_auth_readiness(
	struct fx3_gauge_auth_readiness *out)
{
	int ret;

	if (!out)
		return -EINVAL;
	mutex_lock(&fx3facade_lock);
	ret = fx3facade_query_common_locked(fx3facade.auth_valid);
	if (!ret)
		*out = fx3facade.auth;
	mutex_unlock(&fx3facade_lock);
	return ret;
}

int fx3_charging_facade_query_platform_state(
	struct fx3_gauge_platform_state *out)
{
	int ret;

	if (!out)
		return -EINVAL;
	mutex_lock(&fx3facade_lock);
	ret = fx3facade_query_common_locked(fx3facade.platform_valid);
	if (!ret)
		*out = fx3facade.platform;
	mutex_unlock(&fx3facade_lock);
	return ret;
}

int fx3_charging_facade_query_charge_state(
	struct fx3_gauge_charge_state *out)
{
	int ret;

	if (!out)
		return -EINVAL;
	mutex_lock(&fx3facade_lock);
	ret = fx3facade_query_common_locked(fx3facade.charge_valid);
	if (!ret)
		*out = fx3facade.charge;
	mutex_unlock(&fx3facade_lock);
	return ret;
}

int fx3_charging_facade_query_fastcharge_state(
	struct fx3_fastchg_state *out)
{
	int ret;

	if (!out)
		return -EINVAL;
	mutex_lock(&fx3facade_lock);
	ret = fx3facade_query_common_locked(fx3facade.fastcharge_valid);
	if (!ret)
		*out = fx3facade.fastcharge;
	mutex_unlock(&fx3facade_lock);
	return ret;
}

int fx3_charging_facade_get_telemetry(struct fx3_gauge_pack_telemetry *out)
{
	int ret;

	if (!out)
		return -EINVAL;
	mutex_lock(&fx3facade_lock);
	ret = fx3facade_query_common_locked(fx3facade.telemetry_valid);
	if (!ret)
		*out = fx3facade.telemetry;
	mutex_unlock(&fx3facade_lock);
	return ret;
}
EXPORT_SYMBOL_GPL(fx3_charging_facade_get_telemetry);

static int fx3facade_op_get_auth(void *context,
				 struct fx3_gauge_auth_readiness *out)
{
	if (context != &fx3facade)
		return -EINVAL;
	return fx3_charging_facade_query_auth_readiness(out);
}

static int fx3facade_op_get_platform(void *context,
				     struct fx3_gauge_platform_state *out)
{
	if (context != &fx3facade)
		return -EINVAL;
	return fx3_charging_facade_query_platform_state(out);
}

static int fx3facade_op_get_charge(void *context,
				   struct fx3_gauge_charge_state *out)
{
	if (context != &fx3facade)
		return -EINVAL;
	return fx3_charging_facade_query_charge_state(out);
}

static int fx3facade_op_get_fastcharge(void *context,
				       struct fx3_fastchg_state *out)
{
	if (context != &fx3facade)
		return -EINVAL;
	return fx3_charging_facade_query_fastcharge_state(out);
}

static int fx3facade_submit_track_event(void *context,
					const struct fx3_gauge_track_event *event)
{
	struct fx3facade_track_record *record;
	unsigned int index;
	int ret = 0;

	if (context != &fx3facade || !event)
		return -EINVAL;

	mutex_lock(&fx3facade_lock);
	if (fx3facade.phase == FX3FACADE_PHASE_STOPPING) {
		ret = -ESHUTDOWN;
	} else if (fx3facade.phase == FX3FACADE_PHASE_OFF) {
		ret = -ENODEV;
	} else {
		fx3facade.track_next_sequence++;
		if (fx3facade.track_count < FX3_FACADE_TRACK_CAPACITY) {
			index = (fx3facade.track_head + fx3facade.track_count) %
				FX3_FACADE_TRACK_CAPACITY;
			fx3facade.track_count++;
		} else {
			index = fx3facade.track_head;
			fx3facade.track_head = (fx3facade.track_head + 1) %
				FX3_FACADE_TRACK_CAPACITY;
			fx3facade.track_overwritten++;
		}
		record = &fx3facade.track[index];
		record->valid = true;
		record->sequence = fx3facade.track_next_sequence;
		record->received_mono_ms = fx3facade_now_ms();
		record->event = *event;
		record->event.crux_info[FX3_GAUGE_TRACK_INFO_LEN - 1] = '\0';
		fx3facade.track_accepted++;
	}
	mutex_unlock(&fx3facade_lock);
	return ret;
}

static int fx3facade_report_seal_fault(void *context,
				       enum fx3_gauge_seal_fault fault)
{
	int ret = 0;

	if (context != &fx3facade)
		return -EINVAL;
	mutex_lock(&fx3facade_lock);
	if (fx3facade.phase == FX3FACADE_PHASE_STOPPING) {
		ret = -ESHUTDOWN;
	} else if (fx3facade.phase == FX3FACADE_PHASE_OFF) {
		ret = -ENODEV;
	} else if (fault == FX3_GAUGE_SEAL_FAULT_SEAL) {
		fx3facade.seal_faults++;
	} else if (fault == FX3_GAUGE_SEAL_FAULT_UNSEAL) {
		fx3facade.unseal_faults++;
	} else {
		fx3facade.invalid_rejected++;
		ret = -EINVAL;
	}
	mutex_unlock(&fx3facade_lock);
	return ret;
}

static const struct fx3_gauge_input_ops fx3facade_input_ops = {
	.get_auth_readiness = fx3facade_op_get_auth,
	.get_platform_state = fx3facade_op_get_platform,
	.get_charge_state = fx3facade_op_get_charge,
	.get_fastcharge_state = fx3facade_op_get_fastcharge,
	/*
	 * No bus owner exists in this hardware-free facade.  Leaving the write
	 * operation absent keeps the gauge API's documented provider-absent
	 * compatibility fallback; provisioned fastcharge snapshots still carry
	 * the observed bus_reading_allowed state.
	 */
	.submit_track_event = fx3facade_submit_track_event,
	.report_seal_fault = fx3facade_report_seal_fault,
};

int fx3_charging_facade_track_stats(struct fx3_facade_track_stats *out)
{
	int ret = 0;

	if (!out)
		return -EINVAL;
	mutex_lock(&fx3facade_lock);
	if (fx3facade.phase == FX3FACADE_PHASE_STOPPING) {
		ret = -ESHUTDOWN;
	} else if (fx3facade.phase == FX3FACADE_PHASE_OFF) {
		ret = -ENODEV;
	} else {
		out->accepted = fx3facade.track_accepted;
		out->overwritten = fx3facade.track_overwritten;
		out->invalid_rejected = fx3facade.invalid_rejected;
		out->seal_faults = fx3facade.seal_faults;
		out->unseal_faults = fx3facade.unseal_faults;
		out->capacity = FX3_FACADE_TRACK_CAPACITY;
		out->stored = fx3facade.track_count;
		if (fx3facade.track_count) {
			out->newest_sequence = fx3facade.track_next_sequence;
			out->oldest_sequence = fx3facade.track_next_sequence -
				fx3facade.track_count + 1;
		} else {
			out->oldest_sequence = 0;
			out->newest_sequence = 0;
		}
	}
	mutex_unlock(&fx3facade_lock);
	return ret;
}
EXPORT_SYMBOL_GPL(fx3_charging_facade_track_stats);

int fx3_charging_facade_read_track_event(u64 sequence,
	struct fx3_gauge_track_event *event_out, u64 *received_mono_ms)
{
	int ret = -ENODATA;
	unsigned int i;

	if (!event_out || !sequence)
		return -EINVAL;
	mutex_lock(&fx3facade_lock);
	if (fx3facade.phase == FX3FACADE_PHASE_STOPPING) {
		ret = -ESHUTDOWN;
	} else if (fx3facade.phase == FX3FACADE_PHASE_OFF) {
		ret = -ENODEV;
	} else {
		for (i = 0; i < FX3_FACADE_TRACK_CAPACITY; i++) {
			struct fx3facade_track_record *record = &fx3facade.track[i];

			if (!record->valid || record->sequence != sequence)
				continue;
			*event_out = record->event;
			if (received_mono_ms)
				*received_mono_ms = record->received_mono_ms;
			ret = 0;
			break;
		}
	}
	mutex_unlock(&fx3facade_lock);
	return ret;
}
EXPORT_SYMBOL_GPL(fx3_charging_facade_read_track_event);

static int fx3facade_check_ready(void *context)
{
	int ret;

	if (context != &fx3facade)
		return -EINVAL;
	mutex_lock(&fx3facade_lock);
	if (fx3facade.phase == FX3FACADE_PHASE_ACTIVE)
		ret = 0;
	else if (fx3facade.phase == FX3FACADE_PHASE_STOPPING)
		ret = -ESHUTDOWN;
	else
		ret = -EAGAIN;
	mutex_unlock(&fx3facade_lock);
	return ret;
}

int fx3_charging_facade_activate(void)
{
	struct fx3_gauge_api_binding *binding = NULL;
	int ret;

	mutex_lock(&fx3facade_lifecycle_lock);
	mutex_lock(&fx3facade_lock);
	if (fx3facade.phase == FX3FACADE_PHASE_ACTIVE) {
		ret = -EALREADY;
	} else if (fx3facade.phase == FX3FACADE_PHASE_STOPPING) {
		ret = -ESHUTDOWN;
	} else if (fx3facade.phase != FX3FACADE_PHASE_REGISTERED) {
		ret = -ENODEV;
	} else {
		fx3facade.phase = FX3FACADE_PHASE_ACTIVE;
		ret = 0;
	}
	mutex_unlock(&fx3facade_lock);
	if (ret)
		goto out;

	ret = fx3_gauge_api_bind(FX3_PROVIDER_ID_BOARD, &fx3facade_input_ops,
				  &fx3facade, &binding);

	mutex_lock(&fx3facade_lock);
	if (!ret) {
		fx3facade.binding = binding;
	} else if (fx3facade.phase == FX3FACADE_PHASE_ACTIVE) {
		fx3facade.phase = FX3FACADE_PHASE_REGISTERED;
	}
	mutex_unlock(&fx3facade_lock);
out:
	mutex_unlock(&fx3facade_lifecycle_lock);
	return ret;
}
EXPORT_SYMBOL_GPL(fx3_charging_facade_activate);

void fx3_charging_facade_deactivate(void)
{
	struct fx3_gauge_api_binding *binding = NULL;

	mutex_lock(&fx3facade_lifecycle_lock);
	mutex_lock(&fx3facade_lock);
	binding = fx3facade.binding;
	fx3facade.binding = NULL;
	if (fx3facade.phase == FX3FACADE_PHASE_ACTIVE)
		fx3facade.phase = FX3FACADE_PHASE_REGISTERED;
	mutex_unlock(&fx3facade_lock);
	if (binding)
		fx3_gauge_api_unbind(binding);
	mutex_unlock(&fx3facade_lifecycle_lock);
}
EXPORT_SYMBOL_GPL(fx3_charging_facade_deactivate);

int __init fx3_charging_facade_init(void)
{
	struct fx3_provider_token *token = NULL;
	struct fx3_provider_desc desc = {
		.id = FX3_PROVIDER_ID_BOARD,
		.check_ready = fx3facade_check_ready,
		.context = &fx3facade,
		.owner = THIS_MODULE,
	};
	int ret;

	mutex_lock(&fx3facade_lifecycle_lock);
	mutex_lock(&fx3facade_lock);
	if (fx3facade.phase != FX3FACADE_PHASE_OFF) {
		ret = -EEXIST;
	} else {
		memset(&fx3facade, 0, sizeof(fx3facade));
		fx3facade.phase = FX3FACADE_PHASE_REGISTERING;
		ret = 0;
	}
	mutex_unlock(&fx3facade_lock);
	if (ret)
		goto out;

	ret = fx3_provider_register(&desc, &token);
	if (!ret)
		ret = fx3_provider_publish(token);
	if (ret && token)
		fx3_provider_unregister(token);

	mutex_lock(&fx3facade_lock);
	if (!ret) {
		fx3facade.provider_token = token;
		fx3facade.phase = FX3FACADE_PHASE_REGISTERED;
	} else {
		memset(&fx3facade, 0, sizeof(fx3facade));
	}
	mutex_unlock(&fx3facade_lock);
out:
	mutex_unlock(&fx3facade_lifecycle_lock);
	return ret;
}

void __exit fx3_charging_facade_exit(void)
{
	struct fx3_gauge_api_binding *binding;
	struct fx3_provider_token *token;

	mutex_lock(&fx3facade_lifecycle_lock);
	mutex_lock(&fx3facade_lock);
	binding = fx3facade.binding;
	token = fx3facade.provider_token;
	fx3facade.binding = NULL;
	fx3facade.provider_token = NULL;
	if (fx3facade.phase != FX3FACADE_PHASE_OFF)
		fx3facade.phase = FX3FACADE_PHASE_STOPPING;
	mutex_unlock(&fx3facade_lock);

	if (binding)
		fx3_gauge_api_unbind(binding);
	if (token)
		fx3_provider_unregister(token);

	mutex_lock(&fx3facade_lock);
	memset(&fx3facade, 0, sizeof(fx3facade));
	mutex_unlock(&fx3facade_lock);
	mutex_unlock(&fx3facade_lifecycle_lock);
}

module_init(fx3_charging_facade_init);
module_exit(fx3_charging_facade_exit);

MODULE_DESCRIPTION("Find X3 hardware-free typed board/charging facade core");
MODULE_LICENSE("GPL v2");

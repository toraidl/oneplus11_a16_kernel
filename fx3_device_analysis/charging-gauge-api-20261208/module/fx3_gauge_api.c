// SPDX-License-Identifier: GPL-2.0
/* Typed gauge/provider boundary implementation.  Unbound means unavailable,
 * never a fabricated measurement.  Legacy defaults are used only where the
 * 4.19 implementation explicitly defined that provider-absent behavior.
 */
#include <linux/errno.h>
#include <linux/export.h>
#include <linux/jiffies.h>
#include <linux/mutex.h>
#include <linux/slab.h>
#include <linux/string.h>

#include "fx3_gauge_api.h"

struct fx3_gauge_api_binding {
	enum fx3_provider_id id;
	struct fx3_gauge_input_ops ops;
	void *context;
	struct fx3_provider_lease *lease;
	bool active;
};

static DEFINE_MUTEX(fx3g_api_lock);
static struct fx3_gauge_api_binding *fx3g_bindings[FX3_PROVIDER_ID_COUNT];
/* 4.19 oplus_vooc.c initializes force_allow_reading=true before a VOOC chip
 * exists.  Preserve that explicit provider-absent bus gate default locally.
 */
static bool fx3g_unbound_allow_reading = true;

static u64 fx3g_now_ms(void)
{
	return jiffies_to_msecs(get_jiffies_64());
}

static bool fx3g_id_valid(enum fx3_provider_id id)
{
	return id >= 0 && id < FX3_PROVIDER_ID_COUNT;
}

int fx3_gauge_api_bind(enum fx3_provider_id id,
		       const struct fx3_gauge_input_ops *ops, void *context,
		       struct fx3_gauge_api_binding **binding_out)
{
	struct fx3_gauge_api_binding *binding;
	int ret;

	if (!ops || !binding_out)
		return -EINVAL;
	if (!fx3g_id_valid(id))
		return -ERANGE;
	if (!ops->get_auth_readiness && !ops->get_platform_state &&
	    !ops->get_charge_state && !ops->get_fastcharge_state &&
	    !ops->set_bus_reading_allowed && !ops->submit_track_event &&
	    !ops->report_seal_fault)
		return -EINVAL;

	binding = kzalloc(sizeof(*binding), GFP_KERNEL);
	if (!binding)
		return -ENOMEM;

	ret = fx3_provider_acquire(id, &binding->lease);
	if (ret) {
		kfree(binding);
		return ret;
	}

	binding->id = id;
	binding->ops = *ops;
	binding->context = context;
	binding->active = true;

	mutex_lock(&fx3g_api_lock);
	if (fx3g_bindings[id]) {
		mutex_unlock(&fx3g_api_lock);
		fx3_provider_release(binding->lease);
		kfree(binding);
		return -EEXIST;
	}
	fx3g_bindings[id] = binding;
	mutex_unlock(&fx3g_api_lock);

	*binding_out = binding;
	return 0;
}
EXPORT_SYMBOL_GPL(fx3_gauge_api_bind);

void fx3_gauge_api_unbind(struct fx3_gauge_api_binding *binding)
{
	struct fx3_provider_lease *lease;

	if (!binding)
		return;

	mutex_lock(&fx3g_api_lock);
	if (fx3g_id_valid(binding->id) && fx3g_bindings[binding->id] == binding)
		fx3g_bindings[binding->id] = NULL;
	binding->active = false;
	lease = binding->lease;
	mutex_unlock(&fx3g_api_lock);

	fx3_provider_release(lease);
	kfree(binding);
}
EXPORT_SYMBOL_GPL(fx3_gauge_api_unbind);

/*
 * Typed per-member getters. The previous implementation took the address of
 * the ops slot and called it through an erased int (*)(void *, void *) cast,
 * which is exactly what cross-DSO CFI rejects at runtime (a same-generation
 * probe shows the typed call returning 0 and the erased call trapping with
 * rc=132). Each getter below calls the member with its declared type, so the
 * compiler emits a call with the right signature and CFI has nothing to
 * rewrite.
 */
#define FX3G_GETTER(fn, member, type)					\
static int fn(type *out)						\
{									\
	struct fx3_gauge_api_binding *binding;				\
	int ret = -ENODATA;						\
	int i;								\
									\
	memset(out, 0, sizeof(*out));					\
	mutex_lock(&fx3g_api_lock);					\
	for (i = 0; i < FX3_PROVIDER_ID_COUNT; i++) {			\
		binding = fx3g_bindings[i];				\
		if (!binding || !binding->active || !binding->ops.member)	\
			continue;					\
		ret = binding->ops.member(binding->context, out);	\
		break;							\
	}								\
	mutex_unlock(&fx3g_api_lock);					\
	return ret;							\
}

FX3G_GETTER(fx3g_get_auth, get_auth_readiness, struct fx3_gauge_auth_readiness)
FX3G_GETTER(fx3g_get_platform, get_platform_state, struct fx3_gauge_platform_state)
FX3G_GETTER(fx3g_get_charge, get_charge_state, struct fx3_gauge_charge_state)
FX3G_GETTER(fx3g_get_fastcharge, get_fastcharge_state, struct fx3_fastchg_state)


bool fx3g_legacy_rf_ftm_mode(void)
{
	struct fx3_gauge_platform_state st;

	if (fx3g_get_platform(&st) || !st.valid)
		return false;
	return st.rf_ftm_mode;
}

int fx3g_legacy_shipmode_value(void)
{
	struct fx3_gauge_platform_state st;

	if (fx3g_get_platform(&st) || !st.valid)
		return 0;
	return st.ship_mode ? 1 : 0;
}

bool fx3g_legacy_high_temp_exception(void)
{
	struct fx3_gauge_platform_state st;

	if (fx3g_get_platform(&st) || !st.valid)
		return false;
	return st.high_temp_aging || st.ptcrb_mode;
}

int fx3g_legacy_parallel_control(void)
{
	struct fx3_gauge_charge_state st;

	if (fx3g_get_charge(&st) || !st.valid)
		return FX3_PARALLEL_CONTROL_NONE;
	return st.parallel_control;
}

bool fx3g_legacy_parallel_mos_unauthenticated(void)
{
	struct fx3_gauge_charge_state charge;
	struct fx3_gauge_auth_readiness auth;
	bool parallel_mos = false;

	if (!fx3g_get_charge(&charge) && charge.valid)
		parallel_mos = charge.parallel_control == FX3_PARALLEL_CONTROL_MOS;
	if (!parallel_mos)
		return false;
	if (fx3g_get_auth(&auth))
		return false;
	return auth.state == FX3_GAUGE_AUTH_UNAUTHENTICATED;
}

int fx3g_legacy_design_capacity_mah(void)
{
	struct fx3_gauge_charge_state st;

	if (fx3g_get_charge(&st) || !st.valid)
		return 0;
	return st.design_capacity_mah;
}

int fx3g_legacy_ui_soc_percent(void)
{
	struct fx3_gauge_charge_state st;

	if (fx3g_get_charge(&st) || !st.valid)
		return 0;
	return st.ui_soc_percent;
}

int fx3g_legacy_charging_temp_decidegc(void)
{
	struct fx3_gauge_charge_state st;

	if (fx3g_get_charge(&st) || !st.valid)
		return 0;
	return st.charging_temp_decidegc;
}

int fx3g_legacy_bcc_curr_done_status(void)
{
	struct fx3_gauge_charge_state st;

	if (fx3g_get_charge(&st) || !st.valid)
		return 0;
	return st.bcc_curr_done_status;
}

static int fx3g_fastcharge(struct fx3_fastchg_state *st)
{
	return fx3g_get_fastcharge(st);
}

bool fx3g_legacy_bus_reading_allowed(void)
{
	struct fx3_fastchg_state st;

	if (fx3g_fastcharge(&st) || !st.valid)
		return fx3g_unbound_allow_reading;
	return st.bus_reading_allowed;
}

void fx3g_legacy_set_bus_reading_allowed(bool allowed)
{
	struct fx3_gauge_api_binding *binding;
	bool done = false;
	int i;

	mutex_lock(&fx3g_api_lock);
	for (i = 0; i < FX3_PROVIDER_ID_COUNT; i++) {
		binding = fx3g_bindings[i];
		if (binding && binding->active && binding->ops.set_bus_reading_allowed) {
			done = !binding->ops.set_bus_reading_allowed(binding->context, allowed);
			break;
		}
	}
	mutex_unlock(&fx3g_api_lock);
	if (!done)
		fx3g_unbound_allow_reading = allowed;
}

static const struct fx3_fastchg_protocol_state *fx3g_proto(
	const struct fx3_fastchg_state *st, enum fx3_fastchg_protocol proto)
{
	switch (proto) {
	case FX3_FASTCHG_PROTOCOL_VOOC: return &st->vooc;
	case FX3_FASTCHG_PROTOCOL_VOOCPHY: return &st->voocphy;
	case FX3_FASTCHG_PROTOCOL_PPS: return &st->pps;
	case FX3_FASTCHG_PROTOCOL_UFCS: return &st->ufcs;
	default: return NULL;
	}
}

static bool fx3g_proto_bool(enum fx3_fastchg_protocol proto,
			    bool (*test)(const struct fx3_fastchg_protocol_state *))
{
	struct fx3_fastchg_state st;
	const struct fx3_fastchg_protocol_state *p;

	if (fx3g_fastcharge(&st) || !st.valid)
		return false;
	p = fx3g_proto(&st, proto);
	return p && p->present && test(p);
}

static bool fx3g_started(const struct fx3_fastchg_protocol_state *p) { return p->started; }
static bool fx3g_ing(const struct fx3_fastchg_protocol_state *p) { return p->in_progress; }
static bool fx3g_temp_range(const struct fx3_fastchg_protocol_state *p) { return p->bcc_temp_range_valid; }

static int fx3g_proto_current(enum fx3_fastchg_protocol proto, int which)
{
	struct fx3_fastchg_state st;
	const struct fx3_fastchg_protocol_state *p;

	if (fx3g_fastcharge(&st) || !st.valid)
		return 0;
	p = fx3g_proto(&st, proto);
	if (!p || !p->present)
		return 0;
	switch (which) {
	case 0: return p->bcc_max_current_ma;
	case 1: return p->bcc_min_current_ma;
	default: return p->bcc_exit_current_ma;
	}
}

bool fx3g_legacy_fastchg_started(void)
{
	struct fx3_fastchg_state st;

	if (fx3g_fastcharge(&st) || !st.valid)
		return false;
	return (st.vooc.present && st.vooc.started) ||
	       (st.voocphy.present && st.voocphy.started);
}

bool fx3g_legacy_fastchg_ing(void)
{
	struct fx3_fastchg_state st;

	if (fx3g_fastcharge(&st) || !st.valid)
		return false;
	return (st.vooc.present && st.vooc.in_progress) ||
	       (st.voocphy.present && st.voocphy.in_progress);
}

bool fx3g_legacy_fastchg_dummy_started(void)
{
	struct fx3_fastchg_state st;

	if (fx3g_fastcharge(&st) || !st.valid)
		return false;
	return (st.vooc.present && st.vooc.dummy_started) ||
	       (st.voocphy.present && st.voocphy.dummy_started);
}

bool fx3g_legacy_vooc_by_normal_path(void)
{
	struct fx3_fastchg_state st;

	if (fx3g_fastcharge(&st) || !st.valid)
		return false;
	return st.vooc_by_normal_path;
}

bool fx3g_legacy_fastchg_type_is_vooc(void)
{
	struct fx3_fastchg_state st;

	if (fx3g_fastcharge(&st) || !st.valid)
		return false;
	return st.reported_type == FX3_FASTCHG_PROTOCOL_VOOC;
}

bool fx3g_legacy_pps_charging(void)
{
	struct fx3_fastchg_state st;

	if (fx3g_fastcharge(&st) || !st.valid)
		return false;
	return st.active_protocol == FX3_FASTCHG_PROTOCOL_PPS;
}

bool fx3g_legacy_ufcs_charging(void)
{
	struct fx3_fastchg_state st;

	if (fx3g_fastcharge(&st) || !st.valid)
		return false;
	return st.active_protocol == FX3_FASTCHG_PROTOCOL_UFCS;
}

bool fx3g_legacy_voocphy_charging(void)
{
	struct fx3_fastchg_state st;

	if (fx3g_fastcharge(&st) || !st.valid)
		return false;
	return st.active_protocol == FX3_FASTCHG_PROTOCOL_VOOCPHY;
}

bool fx3g_legacy_pps_fastchg_started(void)
{
	return fx3g_proto_bool(FX3_FASTCHG_PROTOCOL_PPS, fx3g_started);
}

bool fx3g_legacy_ufcs_fastchg_started(void)
{
	return fx3g_proto_bool(FX3_FASTCHG_PROTOCOL_UFCS, fx3g_started);
}

bool fx3g_legacy_voocphy_fastchg_ing(void)
{
	return fx3g_proto_bool(FX3_FASTCHG_PROTOCOL_VOOCPHY, fx3g_ing);
}

int fx3g_legacy_vooc_bcc_max_ma(void) { return fx3g_proto_current(FX3_FASTCHG_PROTOCOL_VOOC, 0); }
int fx3g_legacy_vooc_bcc_min_ma(void) { return fx3g_proto_current(FX3_FASTCHG_PROTOCOL_VOOC, 1); }
int fx3g_legacy_vooc_bcc_exit_ma(void) { return fx3g_proto_current(FX3_FASTCHG_PROTOCOL_VOOC, 2); }
bool fx3g_legacy_vooc_bcc_temp_range(void) { return fx3g_proto_bool(FX3_FASTCHG_PROTOCOL_VOOC, fx3g_temp_range); }
int fx3g_legacy_voocphy_bcc_max_ma(void) { return fx3g_proto_current(FX3_FASTCHG_PROTOCOL_VOOCPHY, 0); }
int fx3g_legacy_voocphy_bcc_min_ma(void) { return fx3g_proto_current(FX3_FASTCHG_PROTOCOL_VOOCPHY, 1); }
int fx3g_legacy_voocphy_bcc_exit_ma(void) { return fx3g_proto_current(FX3_FASTCHG_PROTOCOL_VOOCPHY, 2); }
bool fx3g_legacy_voocphy_bcc_temp_range(void) { return fx3g_proto_bool(FX3_FASTCHG_PROTOCOL_VOOCPHY, fx3g_temp_range); }
int fx3g_legacy_pps_bcc_max_ma(void) { return fx3g_proto_current(FX3_FASTCHG_PROTOCOL_PPS, 0); }
int fx3g_legacy_pps_bcc_min_ma(void) { return fx3g_proto_current(FX3_FASTCHG_PROTOCOL_PPS, 1); }
int fx3g_legacy_pps_bcc_exit_ma(void) { return fx3g_proto_current(FX3_FASTCHG_PROTOCOL_PPS, 2); }
bool fx3g_legacy_pps_bcc_temp_range(void) { return fx3g_proto_bool(FX3_FASTCHG_PROTOCOL_PPS, fx3g_temp_range); }
int fx3g_legacy_ufcs_bcc_max_ma(void) { return fx3g_proto_current(FX3_FASTCHG_PROTOCOL_UFCS, 0); }
int fx3g_legacy_ufcs_bcc_min_ma(void) { return fx3g_proto_current(FX3_FASTCHG_PROTOCOL_UFCS, 1); }
int fx3g_legacy_ufcs_bcc_exit_ma(void) { return fx3g_proto_current(FX3_FASTCHG_PROTOCOL_UFCS, 2); }
bool fx3g_legacy_ufcs_bcc_temp_range(void) { return fx3g_proto_bool(FX3_FASTCHG_PROTOCOL_UFCS, fx3g_temp_range); }

void fx3g_legacy_report_seal_fault(enum fx3_gauge_seal_fault fault)
{
	struct fx3_gauge_api_binding *binding;
	int i;

	mutex_lock(&fx3g_api_lock);
	for (i = 0; i < FX3_PROVIDER_ID_COUNT; i++) {
		binding = fx3g_bindings[i];
		if (binding && binding->active && binding->ops.report_seal_fault) {
			binding->ops.report_seal_fault(binding->context, fault);
			break;
		}
	}
	mutex_unlock(&fx3g_api_lock);
}

int fx3g_legacy_track_submit(u32 type_reason, u32 flag_reason,
			     const char *crux_info)
{
	struct fx3_gauge_track_event event;
	struct fx3_gauge_api_binding *binding;
	int ret = -ENODEV;
	int i;

	memset(&event, 0, sizeof(event));
	event.type_reason = type_reason;
	event.flag_reason = flag_reason;
	if (crux_info)
		strscpy(event.crux_info, crux_info, sizeof(event.crux_info));

	mutex_lock(&fx3g_api_lock);
	for (i = 0; i < FX3_PROVIDER_ID_COUNT; i++) {
		binding = fx3g_bindings[i];
		if (binding && binding->active && binding->ops.submit_track_event) {
			ret = binding->ops.submit_track_event(binding->context, &event);
			break;
		}
	}
	mutex_unlock(&fx3g_api_lock);
	return ret;
}

int fx3_gauge_api_get_telemetry(struct fx3_gauge_pack_telemetry *out)
{
	if (!out)
		return -EINVAL;
	memset(out, 0, sizeof(*out));
	out->sample_mono_ms = fx3g_now_ms();
	return -ENODATA;
}
EXPORT_SYMBOL_GPL(fx3_gauge_api_get_telemetry);

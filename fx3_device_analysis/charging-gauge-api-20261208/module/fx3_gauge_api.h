/* SPDX-License-Identifier: GPL-2.0 */
/*
 * Narrow typed boundary between the Find X3 OPLUS gauge consumer slice and
 * the charging provider layer.  No type here is, or contains, the private
 * 4.19 charger structure.  All producer data is returned in these typed
 * structs; unknown/unavailable state is explicit.
 */
#ifndef FX3_GAUGE_API_H
#define FX3_GAUGE_API_H

#include <linux/types.h>
#include "fx3_provider_registry.h"

enum fx3_gauge_auth_state {
	FX3_GAUGE_AUTH_UNKNOWN = 0,
	FX3_GAUGE_AUTH_UNAUTHENTICATED,
	FX3_GAUGE_AUTH_AUTHENTICATED,
};

enum fx3_parallel_control_type {
	FX3_PARALLEL_CONTROL_UNKNOWN = -1,
	FX3_PARALLEL_CONTROL_NONE = 0,
	FX3_PARALLEL_CONTROL_SWITCH_IC = 1,
	FX3_PARALLEL_CONTROL_MOS = 2,
	FX3_PARALLEL_CONTROL_INVALID = 3,
};

struct fx3_gauge_auth_readiness {
	enum fx3_gauge_auth_state state;
	bool provider_ready;
	u64 sample_mono_ms;
};

struct fx3_gauge_platform_state {
	bool valid;
	bool high_temp_aging;
	bool ptcrb_mode;
	bool rf_ftm_mode;
	bool ship_mode;
	u64 sample_mono_ms;
};

struct fx3_gauge_charge_state {
	bool valid;
	enum fx3_parallel_control_type parallel_control;
	u32 design_capacity_mah;
	u32 ui_soc_percent;
	s32 charging_temp_decidegc;
	u32 bcc_curr_done_status;
	u64 sample_mono_ms;
};

enum fx3_fastchg_protocol {
	FX3_FASTCHG_PROTOCOL_NONE = 0,
	FX3_FASTCHG_PROTOCOL_VOOC,
	FX3_FASTCHG_PROTOCOL_VOOCPHY,
	FX3_FASTCHG_PROTOCOL_PPS,
	FX3_FASTCHG_PROTOCOL_UFCS,
	FX3_FASTCHG_PROTOCOL_OTHER,
	FX3_FASTCHG_PROTOCOL_UNKNOWN,
};

struct fx3_fastchg_protocol_state {
	bool present;
	bool started;
	bool in_progress;
	bool dummy_started;
	bool bcc_temp_range_valid;
	s32 bcc_max_current_ma;
	s32 bcc_min_current_ma;
	s32 bcc_exit_current_ma;
};

struct fx3_fastchg_state {
	bool valid;
	bool bus_reading_allowed;
	bool vooc_by_normal_path;
	enum fx3_fastchg_protocol active_protocol;
	enum fx3_fastchg_protocol reported_type;
	struct fx3_fastchg_protocol_state vooc;
	struct fx3_fastchg_protocol_state voocphy;
	struct fx3_fastchg_protocol_state pps;
	struct fx3_fastchg_protocol_state ufcs;
	u64 sample_mono_ms;
};

enum fx3_gauge_seal_fault {
	FX3_GAUGE_SEAL_FAULT_SEAL = 1,
	FX3_GAUGE_SEAL_FAULT_UNSEAL = 2,
};

#define FX3_GAUGE_TRACK_INFO_LEN 1024
struct fx3_gauge_track_event {
	u32 type_reason;
	u32 flag_reason;
	char crux_info[FX3_GAUGE_TRACK_INFO_LEN];
};

/* Canonical telemetry units.  Current is positive into the pack/cell. */
#define FX3_GAUGE_TELEM_VALID_PACK		BIT(0)
#define FX3_GAUGE_TELEM_VALID_CELL1		BIT(1)
#define FX3_GAUGE_TELEM_VALID_CELL2		BIT(2)
#define FX3_GAUGE_TELEM_VALID_SOC		BIT(3)
#define FX3_GAUGE_TELEM_VALID_CAPACITY	BIT(4)

struct fx3_gauge_cell_telemetry {
	s32 voltage_uv;
	s32 current_ua_positive_into_cell;
	s32 temperature_decidegc;
	u64 sample_mono_ms;
	bool valid;
};

struct fx3_gauge_pack_telemetry {
	u32 valid_mask;
	struct fx3_gauge_cell_telemetry pack;
	struct fx3_gauge_cell_telemetry cell1;
	struct fx3_gauge_cell_telemetry cell2;
	u32 soc_percent;
	u32 remaining_capacity_mah;
	u32 full_charge_capacity_mah;
	u32 design_capacity_mah;
	u64 sample_mono_ms;
};

struct fx3_gauge_input_ops {
	int (*get_auth_readiness)(void *context,
				  struct fx3_gauge_auth_readiness *out);
	int (*get_platform_state)(void *context,
				  struct fx3_gauge_platform_state *out);
	int (*get_charge_state)(void *context,
				struct fx3_gauge_charge_state *out);
	int (*get_fastcharge_state)(void *context,
				    struct fx3_fastchg_state *out);
	int (*set_bus_reading_allowed)(void *context, bool allowed);
	int (*submit_track_event)(void *context,
				  const struct fx3_gauge_track_event *event);
	int (*report_seal_fault)(void *context,
				 enum fx3_gauge_seal_fault fault);
};

struct fx3_gauge_api_binding;

/*
 * Bind typed inputs for a provider ID.  The bind operation itself acquires
 * the Phase 4.1 registry lease for that ID, so a producer must register and
 * publish its lifecycle entry before binding typed operations.  The producer
 * must unbind before unregistering the provider.  Callbacks are sleepable and
 * must write outputs only on success.
 */
int fx3_gauge_api_bind(enum fx3_provider_id id,
		       const struct fx3_gauge_input_ops *ops, void *context,
		       struct fx3_gauge_api_binding **binding_out);
void fx3_gauge_api_unbind(struct fx3_gauge_api_binding *binding);

/* Gauge-produced telemetry snapshot; -ENODATA while no hardware is owned. */
int fx3_gauge_api_get_telemetry(struct fx3_gauge_pack_telemetry *out);

/* Internal legacy adapters used only by the ported consumer slice. */
bool fx3g_legacy_rf_ftm_mode(void);
int fx3g_legacy_shipmode_value(void);
bool fx3g_legacy_high_temp_exception(void);
int fx3g_legacy_parallel_control(void);
bool fx3g_legacy_parallel_mos_unauthenticated(void);
int fx3g_legacy_design_capacity_mah(void);
int fx3g_legacy_ui_soc_percent(void);
int fx3g_legacy_charging_temp_decidegc(void);
int fx3g_legacy_bcc_curr_done_status(void);
bool fx3g_legacy_bus_reading_allowed(void);
void fx3g_legacy_set_bus_reading_allowed(bool allowed);
bool fx3g_legacy_fastchg_started(void);
bool fx3g_legacy_fastchg_ing(void);
bool fx3g_legacy_fastchg_dummy_started(void);
bool fx3g_legacy_vooc_by_normal_path(void);
bool fx3g_legacy_fastchg_type_is_vooc(void);
bool fx3g_legacy_pps_charging(void);
bool fx3g_legacy_ufcs_charging(void);
bool fx3g_legacy_voocphy_charging(void);
bool fx3g_legacy_pps_fastchg_started(void);
bool fx3g_legacy_ufcs_fastchg_started(void);
bool fx3g_legacy_voocphy_fastchg_ing(void);
int fx3g_legacy_vooc_bcc_max_ma(void);
int fx3g_legacy_vooc_bcc_min_ma(void);
int fx3g_legacy_vooc_bcc_exit_ma(void);
bool fx3g_legacy_vooc_bcc_temp_range(void);
int fx3g_legacy_voocphy_bcc_max_ma(void);
int fx3g_legacy_voocphy_bcc_min_ma(void);
int fx3g_legacy_voocphy_bcc_exit_ma(void);
bool fx3g_legacy_voocphy_bcc_temp_range(void);
int fx3g_legacy_pps_bcc_max_ma(void);
int fx3g_legacy_pps_bcc_min_ma(void);
int fx3g_legacy_pps_bcc_exit_ma(void);
bool fx3g_legacy_pps_bcc_temp_range(void);
int fx3g_legacy_ufcs_bcc_max_ma(void);
int fx3g_legacy_ufcs_bcc_min_ma(void);
int fx3g_legacy_ufcs_bcc_exit_ma(void);
bool fx3g_legacy_ufcs_bcc_temp_range(void);
void fx3g_legacy_report_seal_fault(enum fx3_gauge_seal_fault fault);
int fx3g_legacy_track_submit(u32 type_reason, u32 flag_reason,
			     const char *crux_info);

#endif /* FX3_GAUGE_API_H */

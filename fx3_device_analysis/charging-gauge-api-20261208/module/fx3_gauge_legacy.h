/* SPDX-License-Identifier: GPL-2.0 */
/* Legacy-name adaptation edge for the ported gauge slice.  Every name below
 * resolves to the typed fx3_gauge_api boundary; no private charger struct or
 * broad charger header is included here.
 */
#ifndef FX3_GAUGE_LEGACY_H
#define FX3_GAUGE_LEGACY_H

#include <linux/errno.h>
#include <linux/kernel.h>
#include <linux/types.h>
#include "fx3_gauge_api.h"

#define chg_err(fmt, ...) pr_err("[OPLUS_CHG] " fmt, ##__VA_ARGS__)
#define chg_debug(fmt, ...) pr_debug("[OPLUS_CHG] " fmt, ##__VA_ARGS__)
#define charger_xlog_printk(level, fmt, ...) pr_err("[OPLUS_CHG] " fmt, ##__VA_ARGS__)
#ifndef CHG_LOG_CRTI
#define CHG_LOG_CRTI 0
#endif

#define HIGH_TEMP_AGING 2
#define PARALLEL_MOS_CTRL FX3_PARALLEL_CONTROL_MOS
#define CHARGER_SUBTYPE_FASTCHG_VOOC 1

#define OPLUS_GAUGE_SEAL_FAIL FX3_GAUGE_SEAL_FAULT_SEAL
#define OPLUS_GAUGE_UNSEAL_FAIL FX3_GAUGE_SEAL_FAULT_UNSEAL

#define oplus_is_rf_ftm_mode fx3g_legacy_rf_ftm_mode
#define opchg_get_shipmode_value fx3g_legacy_shipmode_value
#define oplus_is_ptcrb_version fx3g_legacy_high_temp_exception
#define get_eng_version fx3g_legacy_eng_version
static inline int fx3g_legacy_eng_version(void)
{
	return fx3g_legacy_high_temp_exception() ? HIGH_TEMP_AGING : 0;
}
#define oplus_switching_support_parallel_chg fx3g_legacy_parallel_control
#define oplus_chg_get_design_capacity fx3g_legacy_design_capacity_mah
#define oplus_chg_get_ui_soc fx3g_legacy_ui_soc_percent
#define oplus_chg_match_temp_for_chging fx3g_legacy_charging_temp_decidegc
#define oplus_chg_get_bcc_curr_done_status fx3g_legacy_bcc_curr_done_status
#define oplus_chg_gauge_seal_unseal_fail fx3g_legacy_report_seal_fault

#define oplus_vooc_get_allow_reading fx3g_legacy_bus_reading_allowed
#define oplus_vooc_set_allow_reading fx3g_legacy_set_bus_reading_allowed
#define oplus_vooc_get_fastchg_started fx3g_legacy_fastchg_started
#define oplus_vooc_get_fastchg_ing fx3g_legacy_fastchg_ing
#define oplus_vooc_get_fastchg_dummy_started fx3g_legacy_fastchg_dummy_started
#define oplus_vooc_get_vooc_by_normal_path fx3g_legacy_vooc_by_normal_path
#define oplus_is_pps_charging fx3g_legacy_pps_charging
#define oplus_is_ufcs_charging fx3g_legacy_ufcs_charging
#define oplus_is_voocphy_charging fx3g_legacy_voocphy_charging
#define oplus_pps_get_pps_fastchg_started fx3g_legacy_pps_fastchg_started
#define oplus_ufcs_get_ufcs_fastchg_started fx3g_legacy_ufcs_fastchg_started
#define oplus_voocphy_get_fastchg_ing fx3g_legacy_voocphy_fastchg_ing

#define oplus_vooc_check_bcc_max_curr fx3g_legacy_vooc_bcc_max_ma
#define oplus_vooc_check_bcc_min_curr fx3g_legacy_vooc_bcc_min_ma
#define oplus_vooc_get_bcc_exit_curr fx3g_legacy_vooc_bcc_exit_ma
#define oplus_vooc_bcc_get_temp_range fx3g_legacy_vooc_bcc_temp_range
#define oplus_voocphy_get_bcc_max_curr fx3g_legacy_voocphy_bcc_max_ma
#define oplus_voocphy_get_bcc_min_curr fx3g_legacy_voocphy_bcc_min_ma
#define oplus_voocphy_get_bcc_exit_curr fx3g_legacy_voocphy_bcc_exit_ma
#define oplus_voocphy_bcc_get_temp_range fx3g_legacy_voocphy_bcc_temp_range
#define oplus_pps_get_bcc_max_curr fx3g_legacy_pps_bcc_max_ma
#define oplus_pps_get_bcc_min_curr fx3g_legacy_pps_bcc_min_ma
#define oplus_pps_get_bcc_exit_curr fx3g_legacy_pps_bcc_exit_ma
#define oplus_pps_bcc_get_temp_range fx3g_legacy_pps_bcc_temp_range
#define oplus_ufcs_get_bcc_max_curr fx3g_legacy_ufcs_bcc_max_ma
#define oplus_ufcs_get_bcc_min_curr fx3g_legacy_ufcs_bcc_min_ma
#define oplus_ufcs_get_bcc_exit_curr fx3g_legacy_ufcs_bcc_exit_ma
#define oplus_ufcs_bcc_get_temp_range fx3g_legacy_ufcs_bcc_temp_range

/* Minimal typed tracking layout used inside the gauge.  It is not the global
 * OPLUS tracking object; submission copies type/flag/info into the boundary
 * event and drops the event when no typed sink is bound.
 */
#define OPLUS_CHG_TRACK_CURX_INFO_LEN FX3_GAUGE_TRACK_INFO_LEN
#define TRACK_NOTIFY_TYPE_GENERAL_RECORD 1
#define TRACK_NOTIFY_FLAG_GAUGE_MODE 1
typedef struct fx3_gauge_track_event oplus_chg_track_trigger;

static inline int oplus_chg_track_upload_trigger_data(oplus_chg_track_trigger trigger)
{
	return fx3g_legacy_track_submit(trigger.type_reason, trigger.flag_reason,
					    trigger.crux_info);
}

#endif /* FX3_GAUGE_LEGACY_H */

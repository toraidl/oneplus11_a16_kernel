/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef _FX3_FASTCHG_H_
#define _FX3_FASTCHG_H_

#include <linux/atomic.h>
#include <linux/i2c.h>
#include <linux/mutex.h>
#include <linux/types.h>
#include <linux/workqueue.h>

/* OPLUS charger subtype enum (matches ColorOS 17 charger-V6 HAL) */
enum fx3_charger_subtype {
	FX3_SUBTYPE_DEFAULT = 0,
	FX3_SUBTYPE_VOOC = 1,
	FX3_SUBTYPE_SVOOC = 2,
	FX3_SUBTYPE_PD = 3,
	FX3_SUBTYPE_QC = 4,
	FX3_SUBTYPE_PPS = 5,
};

/* OPLUS VOOC project type (Find X3 DT: qcom,vooc_project = <3>) */
#define FX3_VOOC_PROJECT_65W_2S		3
#define FX3_DEVICE_POWER_MW		65000
#define FX3_UI_POWER_SHOW_LIMIT_MW	33000

/* Find X3 2S pack hard safety limits (from PEDM00/20061 effective DT) */
#define FX3_CELL_COUNT			2
#define FX3_VFLOAT_NORMAL_MV		4435	/* 8870 mV pack */
#define FX3_VFLOAT_WARM_MV		4130	/* 8260 mV pack */
#define FX3_VFLOAT_COLD_MV		3980	/* 7960 mV pack */
#define FX3_VPACK_HARD_OVP_MV		8950	/* 4475 mV/cell hard stop */
#define FX3_VPACK_MIN_PLAUSIBLE_MV	5000
#define FX3_VPACK_MAX_PLAUSIBLE_MV	9500

#define FX3_TEMP_MIN_CHARGE_DECI	(-20)	/* -2.0 C hard cutoff */
#define FX3_TEMP_COLD_DECI		0	/*  0.0 C */
#define FX3_TEMP_COOL_DECI		120	/* 12.0 C */
#define FX3_TEMP_WARM_DECI		450	/* 45.0 C */
#define FX3_TEMP_MAX_CHARGE_DECI	530	/* 53.0 C hard cutoff */
#define FX3_TEMP_MIN_PLAUSIBLE_DECI	(-300)
#define FX3_TEMP_MAX_PLAUSIBLE_DECI	800

#define FX3_FCC_COLD_MA			300
#define FX3_FCC_WARM_MA			600
#define FX3_FCC_NORMAL_5V_MA		1100
#define FX3_FCC_PD_COOL_MA		1450
#define FX3_FCC_PD_NORMAL_MA		2000
#define FX3_ICL_SDP_MA			500
#define FX3_ICL_CDP_MA			1500
#define FX3_ICL_DCP_MA			2000
#define FX3_ICL_PD_9V_MA		2000
#define FX3_ICL_VOOC_5V_MA		3000

#define FX3_VOOC_ALLOW_TEMP_MIN_DECI	0	/*  0.0 C */
#define FX3_VOOC_ALLOW_TEMP_MAX_DECI	500	/* 50.0 C */
#define FX3_VOOC_NORMAL_HIGH_TEMP_DECI	430	/* 43.0 C */
#define FX3_VOOC_ALLOW_SOC_MIN		1
#define FX3_VOOC_ALLOW_SOC_MAX		90

/* BQ28Z610 / BQ27541 VOOC device_type bit (stock oplus_bq27541.h: 0) */
#define FX3_DEVICE_TYPE_FOR_VOOC_BQ27541	0

/* RK826 D+/D- switch modes */
#define FX3_SWITCH_NORMAL_MODE		0
#define FX3_SWITCH_VOOC_MODE		1

/* DA9313 work modes */
#define FX3_DA9313_MODE_FIXED		0
#define FX3_DA9313_MODE_AUTO		1

struct fx3_telemetry {
	bool valid;
	int soc;		/* 0..100 % */
	int vpack_mv;		/* mV (2S pack) */
	int vcell_mv;		/* mV (pack / 2) */
	int ibatt_ma;		/* mA (positive = charging) */
	int temp_deci;		/* 0.1 degC */
	int fcc_uah;
	int rm_uah;
	int cycle_count;
	int batt_status;	/* POWER_SUPPLY_STATUS_* */
	int usb_online;
	int usb_present;
	int usb_type;		/* POWER_SUPPLY_TYPE_* */
	int usb_vbus_mv;
	int usb_ibus_ma;
	int pc_port_online;
};

struct fx3_fastchg_state {
	struct mutex lock;

	/* Module parameters / user controls */
	bool mmi_charging_enable;
	int cool_down;
	int normal_cool_down;
	int chg_up_limit;
	int boot_completed;
	int otg_switch;

	/* Hardware readiness */
	bool mp2650_ready;
	bool da9313_ready;
	bool rk826_ready;

	/* Active charging state */
	bool sv_active;		/* SuperVOOC/VOOC handshake active */
	bool sv_ing;		/* SuperVOOC/VOOC high-power charging */
	bool sv_to_normal;	/* Exited SVOOC to normal taper */
	bool sv_to_warm;	/* Exited SVOOC due to warm temp */
	bool allow_i2c_reading;	/* False during RK826 private window */
	int fast_chg_type;	/* Adapter ID or subtype */
	int protocol_type;	/* enum fx3_charger_subtype */
	int adapter_power_mw;	/* 0, 10000, 18000, 30000, 50000, 65000 */
	int ui_power_mw;	/* Displayed wattage in mW */
	int notify_code;	/* OPLUS battery_notify_code bitmask */
	int last_vfloat_mv;
	int last_fcc_ma;
	int last_icl_ma;
	bool mp2650_suspended;
	bool mp2650_chg_enabled;

	struct fx3_telemetry telem;
};

extern struct fx3_fastchg_state g_fx3_chg;
extern bool fx3_enable_mp2650_ctrl;
extern bool fx3_enable_svooc;
extern int fx3_svooc_max_lvl;

/* Core telemetry & uevent helpers */
int fx3_read_telemetry(struct fx3_telemetry *t);
void fx3_notify_hal_uevent(void);
void fx3_kick_monitor_now(void);

/* MP2650 API */
int fx3_mp2650_init(void);
void fx3_mp2650_exit(void);
int fx3_mp2650_hw_init(void);
int fx3_mp2650_set_icl_ma(int ma);
int fx3_mp2650_set_fcc_ma(int ma);
int fx3_mp2650_set_vfloat_mv(int mv_per_cell);
int fx3_mp2650_set_vindpm_mv(int mv);
int fx3_mp2650_enable_charging(bool enable);
int fx3_mp2650_suspend_charger(bool suspend);
int fx3_mp2650_kick_wdt(void);
int fx3_mp2650_set_vsys_threshold(u8 val);
int fx3_mp2650_burst_mode_enable(bool enable);
int fx3_mp2650_get_vbus_mv(void);
int fx3_mp2650_get_ibus_ma(void);
int fx3_mp2650_dump_summary(char *buf, size_t len);

/* DA9313 API */
int fx3_da9313_init(void);
void fx3_da9313_exit(void);
int fx3_da9313_set_work_mode(int mode);
int fx3_da9313_dump_summary(char *buf, size_t len);

/* RK826 SuperVOOC/VOOC API */
int fx3_rk826_init(void);
void fx3_rk826_exit(void);
void fx3_rk826_evaluate_switch(const struct fx3_telemetry *t);
void fx3_rk826_abort_fastchg(const char *reason);
int fx3_rk826_dump_summary(char *buf, size_t len);

#endif /* _FX3_FASTCHG_H_ */

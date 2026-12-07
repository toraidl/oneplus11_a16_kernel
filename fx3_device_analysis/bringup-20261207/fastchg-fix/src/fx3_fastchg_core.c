// SPDX-License-Identifier: GPL-2.0-only
/*
 * OPPO Find X3 (PEDM00 / 20061, SM8250, 2S dual-cell) Fast Charging Coordinator
 * and ColorOS 17 /sys/class/oplus_chg/ HAL Bridge for Linux 5.15.197.
 */
#include <linux/device.h>
#include <linux/kobject.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/power_supply.h>
#include <linux/slab.h>
#include <linux/workqueue.h>

#include "fx3_fastchg.h"

#define FX3_MONITOR_INTERVAL_MS		2000

bool fx3_enable_mp2650_ctrl = true;
module_param_named(enable_mp2650_ctrl, fx3_enable_mp2650_ctrl, bool, 0644);
MODULE_PARM_DESC(enable_mp2650_ctrl, "Enable MP2650 2S charger register control (default: 1)");

bool fx3_enable_svooc = true;
module_param_named(enable_svooc, fx3_enable_svooc, bool, 0644);
MODULE_PARM_DESC(enable_svooc, "Enable RK826 SuperVOOC/VOOC handshake (default: 1)");

int fx3_svooc_max_lvl = 12;
module_param_named(svooc_max_lvl, fx3_svooc_max_lvl, int, 0644);
MODULE_PARM_DESC(svooc_max_lvl, "Max RK826 current level index 1..12 (12=6.5A, default: 12)");

struct fx3_fastchg_state g_fx3_chg = {
	.mmi_charging_enable = true,
	.allow_i2c_reading = true,
	.chg_up_limit = 100,
};

static struct class *fx3_oplus_chg_class;
static struct device *fx3_dev_battery;
static struct device *fx3_dev_usb;
static struct device *fx3_dev_ac;
static struct device *fx3_dev_common;
static struct delayed_work fx3_monitor_work;

/* ---------------- Power Supply Telemetry Reader ---------------- */
static int psy_read_int(struct power_supply *psy, enum power_supply_property prop, int *out)
{
	union power_supply_propval val = { 0 };
	int ret;

	if (!psy)
		return -ENODEV;
	ret = power_supply_get_property(psy, prop, &val);
	if (ret)
		return ret;
	*out = val.intval;
	return 0;
}

int fx3_read_telemetry(struct fx3_telemetry *t)
{
	struct power_supply *bms, *batt, *usb, *pc;
	int uv = 0, ua = 0, val = 0;
	int ret_v, ret_t, ret_soc;

	memset(t, 0, sizeof(*t));

	bms = power_supply_get_by_name("bms");
	batt = power_supply_get_by_name("battery");
	usb = power_supply_get_by_name("usb");
	pc = power_supply_get_by_name("pc_port");

	ret_v = psy_read_int(bms ? bms : batt, POWER_SUPPLY_PROP_VOLTAGE_NOW, &uv);
	if (!ret_v) {
		t->vpack_mv = uv / 1000;
		t->vcell_mv = t->vpack_mv / FX3_CELL_COUNT;
	}
	ret_t = psy_read_int(bms ? bms : batt, POWER_SUPPLY_PROP_TEMP, &t->temp_deci);
	ret_soc = psy_read_int(bms ? bms : batt, POWER_SUPPLY_PROP_CAPACITY, &t->soc);

	if (!psy_read_int(bms, POWER_SUPPLY_PROP_CURRENT_NOW, &ua))
		t->ibatt_ma = -(ua / 1000); /* BQ28Z610 reports negative for charge */
	else if (!psy_read_int(batt, POWER_SUPPLY_PROP_CURRENT_NOW, &ua))
		t->ibatt_ma = ua / 1000;

	psy_read_int(bms ? bms : batt, POWER_SUPPLY_PROP_CHARGE_FULL, &t->fcc_uah);
	psy_read_int(bms ? bms : batt, POWER_SUPPLY_PROP_CHARGE_NOW, &t->rm_uah);
	psy_read_int(bms ? bms : batt, POWER_SUPPLY_PROP_CYCLE_COUNT, &t->cycle_count);
	if (!psy_read_int(batt, POWER_SUPPLY_PROP_STATUS, &val))
		t->batt_status = val;

	if (usb) {
		psy_read_int(usb, POWER_SUPPLY_PROP_ONLINE, &t->usb_online);
		psy_read_int(usb, POWER_SUPPLY_PROP_PRESENT, &t->usb_present);
		psy_read_int(usb, POWER_SUPPLY_PROP_TYPE, &t->usb_type);
		if (!psy_read_int(usb, POWER_SUPPLY_PROP_VOLTAGE_NOW, &uv))
			t->usb_vbus_mv = uv / 1000;
		if (!psy_read_int(usb, POWER_SUPPLY_PROP_CURRENT_NOW, &ua))
			t->usb_ibus_ma = ua / 1000;
	}
	if (pc)
		psy_read_int(pc, POWER_SUPPLY_PROP_ONLINE, &t->pc_port_online);

	if (bms)
		power_supply_put(bms);
	if (batt)
		power_supply_put(batt);
	if (usb)
		power_supply_put(usb);
	if (pc)
		power_supply_put(pc);

	t->valid = (!ret_v && !ret_t && !ret_soc &&
		    t->vpack_mv >= FX3_VPACK_MIN_PLAUSIBLE_MV &&
		    t->vpack_mv <= FX3_VPACK_MAX_PLAUSIBLE_MV &&
		    t->temp_deci >= FX3_TEMP_MIN_PLAUSIBLE_DECI &&
		    t->temp_deci <= FX3_TEMP_MAX_PLAUSIBLE_DECI);

	return t->valid ? 0 : -EIO;
}

void fx3_notify_hal_uevent(void)
{
	if (fx3_dev_battery)
		kobject_uevent(&fx3_dev_battery->kobj, KOBJ_CHANGE);
	if (fx3_dev_usb)
		kobject_uevent(&fx3_dev_usb->kobj, KOBJ_CHANGE);
	if (fx3_dev_common)
		kobject_uevent(&fx3_dev_common->kobj, KOBJ_CHANGE);
}

void fx3_kick_monitor_now(void)
{
	mod_delayed_work(system_wq, &fx3_monitor_work, msecs_to_jiffies(100));
}

/* ---------------- JEITA / Thermal / 2S Safety Policy ---------------- */
static void fx3_apply_mp2650_policy(const struct fx3_telemetry *t)
{
	int target_vfloat = FX3_VFLOAT_NORMAL_MV;
	int target_fcc = FX3_FCC_NORMAL_5V_MA;
	int target_icl = FX3_ICL_SDP_MA;
	bool allow_chg = true;
	bool is_hv_pd = false;
	int notify = 0;

	if (!g_fx3_chg.mp2650_ready)
		return;

	fx3_mp2650_kick_wdt();

	/* Do not override MP2650 while SuperVOOC direct-charge holds suspend */
	if (g_fx3_chg.sv_ing && g_fx3_chg.protocol_type == FX3_SUBTYPE_SVOOC)
		return;

	if (!t->valid) {
		/* Fail-safe on stale/implausible gauge telemetry */
		fx3_mp2650_set_icl_ma(FX3_ICL_SDP_MA);
		fx3_mp2650_set_fcc_ma(300);
		g_fx3_chg.notify_code = BIT(5);
		return;
	}

	/* Hard thermal & voltage cutoffs */
	if (t->temp_deci < FX3_TEMP_MIN_CHARGE_DECI) {
		allow_chg = false;
		notify |= BIT(3); /* cold */
	} else if (t->temp_deci > FX3_TEMP_MAX_CHARGE_DECI) {
		allow_chg = false;
		notify |= BIT(4); /* hot */
	}

	if (t->vpack_mv >= FX3_VPACK_HARD_OVP_MV) {
		allow_chg = false;
		notify |= BIT(2); /* bat_ovp */
	}

	if (!g_fx3_chg.mmi_charging_enable)
		allow_chg = false;

	if (g_fx3_chg.chg_up_limit > 0 && g_fx3_chg.chg_up_limit < 100 &&
	    t->soc >= g_fx3_chg.chg_up_limit)
		allow_chg = false;

	g_fx3_chg.notify_code = notify;

	if (!t->usb_present) {
		g_fx3_chg.adapter_power_mw = 0;
		g_fx3_chg.ui_power_mw = 0;
		g_fx3_chg.protocol_type = FX3_SUBTYPE_DEFAULT;
		g_fx3_chg.fast_chg_type = FX3_SUBTYPE_DEFAULT;
		fx3_mp2650_set_icl_ma(FX3_ICL_SDP_MA);
		return;
	}

	is_hv_pd = (t->usb_type == POWER_SUPPLY_TYPE_USB_PD && t->usb_vbus_mv >= 7500);

	/* JEITA float voltage & FCC table (Find X3 2S DT) */
	if (t->temp_deci < FX3_TEMP_COLD_DECI) {
		target_vfloat = FX3_VFLOAT_COLD_MV;
		target_fcc = FX3_FCC_COLD_MA;
	} else if (t->temp_deci < FX3_TEMP_COOL_DECI) {
		target_vfloat = FX3_VFLOAT_NORMAL_MV;
		target_fcc = is_hv_pd ? FX3_FCC_PD_COOL_MA : FX3_FCC_NORMAL_5V_MA;
	} else if (t->temp_deci < FX3_TEMP_WARM_DECI) {
		target_vfloat = FX3_VFLOAT_NORMAL_MV;
		target_fcc = is_hv_pd ? FX3_FCC_PD_NORMAL_MA : FX3_FCC_NORMAL_5V_MA;
	} else {
		target_vfloat = FX3_VFLOAT_WARM_MV;
		target_fcc = FX3_FCC_WARM_MA;
	}

	/* Input current limit based on verified source type */
	if (t->pc_port_online || t->usb_type == POWER_SUPPLY_TYPE_USB)
		target_icl = FX3_ICL_SDP_MA;
	else if (t->usb_type == POWER_SUPPLY_TYPE_USB_CDP)
		target_icl = FX3_ICL_CDP_MA;
	else if (is_hv_pd)
		target_icl = FX3_ICL_PD_9V_MA;
	else if (t->usb_type == POWER_SUPPLY_TYPE_USB_DCP ||
		 t->usb_type == POWER_SUPPLY_TYPE_USB_PD)
		target_icl = FX3_ICL_DCP_MA;

	/* Honor ColorOS thermal cool_down */
	if (g_fx3_chg.normal_cool_down > 0)
		target_fcc = min(target_fcc, max(300, target_fcc - g_fx3_chg.normal_cool_down * 200));

	/* Update non-VOOC HAL state */
	if (!g_fx3_chg.sv_active) {
		if (is_hv_pd) {
			g_fx3_chg.protocol_type = FX3_SUBTYPE_PD;
			g_fx3_chg.fast_chg_type = FX3_SUBTYPE_PD;
			g_fx3_chg.adapter_power_mw = 18000;
			g_fx3_chg.ui_power_mw = 18000;
		} else if (t->usb_type == POWER_SUPPLY_TYPE_USB_DCP ||
			   t->usb_type == POWER_SUPPLY_TYPE_USB_PD) {
			g_fx3_chg.protocol_type = FX3_SUBTYPE_DEFAULT;
			g_fx3_chg.fast_chg_type = FX3_SUBTYPE_DEFAULT;
			g_fx3_chg.adapter_power_mw = 10000;
			g_fx3_chg.ui_power_mw = 0;
		} else {
			g_fx3_chg.protocol_type = FX3_SUBTYPE_DEFAULT;
			g_fx3_chg.fast_chg_type = FX3_SUBTYPE_DEFAULT;
			g_fx3_chg.adapter_power_mw = 2500;
			g_fx3_chg.ui_power_mw = 0;
		}
	}

	fx3_mp2650_set_vfloat_mv(target_vfloat);
	fx3_mp2650_set_icl_ma(target_icl);
	fx3_mp2650_set_fcc_ma(target_fcc);
	fx3_mp2650_suspend_charger(false);
	fx3_mp2650_enable_charging(allow_chg);
}

static void fx3_monitor_work_fn(struct work_struct *work)
{
	struct fx3_telemetry t;
	int prev_proto;

	if (g_fx3_chg.allow_i2c_reading) {
		fx3_read_telemetry(&t);
		mutex_lock(&g_fx3_chg.lock);
		prev_proto = g_fx3_chg.protocol_type;
		g_fx3_chg.telem = t;
		fx3_apply_mp2650_policy(&t);
		mutex_unlock(&g_fx3_chg.lock);

		fx3_rk826_evaluate_switch(&t);

		if (prev_proto != g_fx3_chg.protocol_type)
			fx3_notify_hal_uevent();
	}

	schedule_delayed_work(&fx3_monitor_work,
			      msecs_to_jiffies(FX3_MONITOR_INTERVAL_MS));
}

/* ---------------- /sys/class/oplus_chg/battery ---------------- */
static ssize_t charge_technology_show(struct device *dev,
				      struct device_attribute *attr, char *buf)
{
	return sysfs_emit(buf, "%d\n", FX3_VOOC_PROJECT_65W_2S);
}
static DEVICE_ATTR_RO(charge_technology);

static ssize_t fast_charge_show(struct device *dev,
				struct device_attribute *attr, char *buf)
{
	int fast = (g_fx3_chg.sv_ing || g_fx3_chg.sv_active ||
		    g_fx3_chg.protocol_type == FX3_SUBTYPE_PD) ? 1 : 0;
	return sysfs_emit(buf, "%d\n", fast);
}
static DEVICE_ATTR_RO(fast_charge);

static ssize_t voocchg_ing_show(struct device *dev,
				struct device_attribute *attr, char *buf)
{
	return sysfs_emit(buf, "%d\n", g_fx3_chg.sv_ing ? 1 : 0);
}
static DEVICE_ATTR_RO(voocchg_ing);

static ssize_t ppschg_ing_show(struct device *dev,
			       struct device_attribute *attr, char *buf)
{
	return sysfs_emit(buf, "0\n");
}
static DEVICE_ATTR_RO(ppschg_ing);

static ssize_t ppschg_power_show(struct device *dev,
				 struct device_attribute *attr, char *buf)
{
	return sysfs_emit(buf, "0\n");
}
static DEVICE_ATTR_RO(ppschg_power);

static ssize_t authenticate_show(struct device *dev,
				 struct device_attribute *attr, char *buf)
{
	return sysfs_emit(buf, "1\n");
}
static DEVICE_ATTR_RO(authenticate);

static ssize_t gauge_vbat_show(struct device *dev,
			       struct device_attribute *attr, char *buf)
{
	return sysfs_emit(buf, "%d\n", g_fx3_chg.telem.vcell_mv);
}
static DEVICE_ATTR_RO(gauge_vbat);

static ssize_t chip_soc_show(struct device *dev,
			     struct device_attribute *attr, char *buf)
{
	return sysfs_emit(buf, "%d\n", g_fx3_chg.telem.soc);
}
static DEVICE_ATTR_RO(chip_soc);

static ssize_t battery_fcc_show(struct device *dev,
				struct device_attribute *attr, char *buf)
{
	return sysfs_emit(buf, "%d\n", g_fx3_chg.telem.fcc_uah / 1000);
}
static DEVICE_ATTR_RO(battery_fcc);

static ssize_t battery_rm_show(struct device *dev,
			       struct device_attribute *attr, char *buf)
{
	return sysfs_emit(buf, "%d\n", g_fx3_chg.telem.rm_uah / 1000);
}
static DEVICE_ATTR_RO(battery_rm);

static ssize_t battery_cc_show(struct device *dev,
			       struct device_attribute *attr, char *buf)
{
	return sysfs_emit(buf, "%d\n", g_fx3_chg.telem.cycle_count);
}
static DEVICE_ATTR_RO(battery_cc);

static ssize_t battery_notify_code_show(struct device *dev,
					struct device_attribute *attr, char *buf)
{
	return sysfs_emit(buf, "%d\n", g_fx3_chg.notify_code);
}
static DEVICE_ATTR_RO(battery_notify_code);

static ssize_t mmi_charging_enable_show(struct device *dev,
					struct device_attribute *attr, char *buf)
{
	return sysfs_emit(buf, "%d\n", g_fx3_chg.mmi_charging_enable ? 1 : 0);
}

static ssize_t mmi_charging_enable_store(struct device *dev,
					 struct device_attribute *attr,
					 const char *buf, size_t count)
{
	int val = 1;

	if (kstrtoint(buf, 0, &val))
		return -EINVAL;
	g_fx3_chg.mmi_charging_enable = (val != 0);
	if (!g_fx3_chg.mmi_charging_enable)
		fx3_rk826_abort_fastchg("mmi_disable");
	fx3_kick_monitor_now();
	return count;
}
static DEVICE_ATTR_RW(mmi_charging_enable);

static ssize_t cool_down_show(struct device *dev,
			      struct device_attribute *attr, char *buf)
{
	return sysfs_emit(buf, "%d\n", g_fx3_chg.cool_down);
}

static ssize_t cool_down_store(struct device *dev,
			       struct device_attribute *attr,
			       const char *buf, size_t count)
{
	int val = 0;

	if (kstrtoint(buf, 0, &val))
		return -EINVAL;
	g_fx3_chg.cool_down = clamp(val, 0, 12);
	return count;
}
static DEVICE_ATTR_RW(cool_down);

static ssize_t normal_cool_down_show(struct device *dev,
				     struct device_attribute *attr, char *buf)
{
	return sysfs_emit(buf, "%d\n", g_fx3_chg.normal_cool_down);
}

static ssize_t normal_cool_down_store(struct device *dev,
				      struct device_attribute *attr,
				      const char *buf, size_t count)
{
	int val = 0;

	if (kstrtoint(buf, 0, &val))
		return -EINVAL;
	g_fx3_chg.normal_cool_down = clamp(val, 0, 10);
	fx3_kick_monitor_now();
	return count;
}
static DEVICE_ATTR_RW(normal_cool_down);

static ssize_t normal_current_now_show(struct device *dev,
				       struct device_attribute *attr, char *buf)
{
	return sysfs_emit(buf, "%d\n", g_fx3_chg.last_fcc_ma);
}
static DEVICE_ATTR_RO(normal_current_now);

static ssize_t battery_type_show(struct device *dev,
				 struct device_attribute *attr, char *buf)
{
	return sysfs_emit(buf, "BLP831-2S-4500mAh\n");
}
static DEVICE_ATTR_RO(battery_type);

static struct attribute *fx3_battery_attrs[] = {
	&dev_attr_charge_technology.attr,
	&dev_attr_fast_charge.attr,
	&dev_attr_voocchg_ing.attr,
	&dev_attr_ppschg_ing.attr,
	&dev_attr_ppschg_power.attr,
	&dev_attr_authenticate.attr,
	&dev_attr_gauge_vbat.attr,
	&dev_attr_chip_soc.attr,
	&dev_attr_battery_fcc.attr,
	&dev_attr_battery_rm.attr,
	&dev_attr_battery_cc.attr,
	&dev_attr_battery_notify_code.attr,
	&dev_attr_mmi_charging_enable.attr,
	&dev_attr_cool_down.attr,
	&dev_attr_normal_cool_down.attr,
	&dev_attr_normal_current_now.attr,
	&dev_attr_battery_type.attr,
	NULL,
};
ATTRIBUTE_GROUPS(fx3_battery);

/* ---------------- /sys/class/oplus_chg/usb ---------------- */
static ssize_t fast_chg_type_show(struct device *dev,
				  struct device_attribute *attr, char *buf)
{
	return sysfs_emit(buf, "%d\n", g_fx3_chg.fast_chg_type);
}
static DEVICE_ATTR_RO(fast_chg_type);

static ssize_t online_show(struct device *dev,
			   struct device_attribute *attr, char *buf)
{
	return sysfs_emit(buf, "%d\n",
			  (g_fx3_chg.telem.usb_online || g_fx3_chg.telem.usb_present) ? 1 : 0);
}
static DEVICE_ATTR_RO(online);

static ssize_t input_current_now_show(struct device *dev,
				      struct device_attribute *attr, char *buf)
{
	int ibus = fx3_mp2650_get_ibus_ma();

	if (ibus < 0)
		ibus = g_fx3_chg.telem.usb_ibus_ma;
	return sysfs_emit(buf, "%d\n", ibus);
}
static DEVICE_ATTR_RO(input_current_now);

static ssize_t otg_online_show(struct device *dev,
			       struct device_attribute *attr, char *buf)
{
	return sysfs_emit(buf, "0\n");
}
static DEVICE_ATTR_RO(otg_online);

static ssize_t otg_switch_show(struct device *dev,
			       struct device_attribute *attr, char *buf)
{
	return sysfs_emit(buf, "%d\n", g_fx3_chg.otg_switch);
}

static ssize_t otg_switch_store(struct device *dev,
				struct device_attribute *attr,
				const char *buf, size_t count)
{
	int val = 0;

	if (kstrtoint(buf, 0, &val))
		return -EINVAL;
	g_fx3_chg.otg_switch = val ? 1 : 0;
	return count;
}
static DEVICE_ATTR_RW(otg_switch);

static ssize_t primal_type_show(struct device *dev,
				struct device_attribute *attr, char *buf)
{
	return sysfs_emit(buf, "%d\n", g_fx3_chg.telem.usb_type);
}
static DEVICE_ATTR_RO(primal_type);

static ssize_t usb_status_show(struct device *dev,
			       struct device_attribute *attr, char *buf)
{
	return sysfs_emit(buf, "0\n");
}
static DEVICE_ATTR_RO(usb_status);

static struct attribute *fx3_usb_attrs[] = {
	&dev_attr_fast_chg_type.attr,
	&dev_attr_online.attr,
	&dev_attr_input_current_now.attr,
	&dev_attr_otg_online.attr,
	&dev_attr_otg_switch.attr,
	&dev_attr_primal_type.attr,
	&dev_attr_usb_status.attr,
	NULL,
};
ATTRIBUTE_GROUPS(fx3_usb);

/* ---------------- /sys/class/oplus_chg/ac ---------------- */
static ssize_t ac_online_show(struct device *dev,
			      struct device_attribute *attr, char *buf)
{
	int on = (g_fx3_chg.telem.usb_present && !g_fx3_chg.telem.pc_port_online &&
		  g_fx3_chg.telem.usb_type != POWER_SUPPLY_TYPE_USB) ? 1 : 0;
	return sysfs_emit(buf, "%d\n", on);
}
static struct device_attribute dev_attr_ac_online =
	__ATTR(online, 0444, ac_online_show, NULL);

static ssize_t ac_type_show(struct device *dev,
			    struct device_attribute *attr, char *buf)
{
	return sysfs_emit(buf, "Mains\n");
}
static struct device_attribute dev_attr_ac_type =
	__ATTR(type, 0444, ac_type_show, NULL);

static struct attribute *fx3_ac_attrs[] = {
	&dev_attr_ac_online.attr,
	&dev_attr_ac_type.attr,
	NULL,
};
ATTRIBUTE_GROUPS(fx3_ac);

/* ---------------- /sys/class/oplus_chg/common ---------------- */
static ssize_t adapter_power_show(struct device *dev,
				  struct device_attribute *attr, char *buf)
{
	return sysfs_emit(buf, "%d\n", g_fx3_chg.adapter_power_mw);
}
static DEVICE_ATTR_RO(adapter_power);

static ssize_t device_power_show(struct device *dev,
				 struct device_attribute *attr, char *buf)
{
	return sysfs_emit(buf, "%d\n", FX3_DEVICE_POWER_MW);
}
static DEVICE_ATTR_RO(device_power);

static ssize_t ui_power_show(struct device *dev,
			     struct device_attribute *attr, char *buf)
{
	int pwr = g_fx3_chg.ui_power_mw;

	if (pwr < FX3_UI_POWER_SHOW_LIMIT_MW &&
	    g_fx3_chg.protocol_type != FX3_SUBTYPE_PD)
		pwr = 0;
	return sysfs_emit(buf, "%d\n", pwr);
}
static DEVICE_ATTR_RO(ui_power);

static ssize_t cpa_power_show(struct device *dev,
			      struct device_attribute *attr, char *buf)
{
	return sysfs_emit(buf, "%d\n", g_fx3_chg.adapter_power_mw);
}
static DEVICE_ATTR_RO(cpa_power);

static ssize_t protocol_type_show(struct device *dev,
				  struct device_attribute *attr, char *buf)
{
	return sysfs_emit(buf, "%d\n", g_fx3_chg.protocol_type);
}
static DEVICE_ATTR_RO(protocol_type);

static ssize_t boot_completed_show(struct device *dev,
				   struct device_attribute *attr, char *buf)
{
	return sysfs_emit(buf, "%d\n", g_fx3_chg.boot_completed);
}

static ssize_t boot_completed_store(struct device *dev,
				    struct device_attribute *attr,
				    const char *buf, size_t count)
{
	int val = 0;

	if (kstrtoint(buf, 0, &val))
		return -EINVAL;
	g_fx3_chg.boot_completed = val ? 1 : 0;
	return count;
}
static DEVICE_ATTR_RW(boot_completed);

static ssize_t chg_up_limit_show(struct device *dev,
				 struct device_attribute *attr, char *buf)
{
	return sysfs_emit(buf, "%d\n", g_fx3_chg.chg_up_limit);
}

static ssize_t chg_up_limit_store(struct device *dev,
				  struct device_attribute *attr,
				  const char *buf, size_t count)
{
	int val = 100;

	if (kstrtoint(buf, 0, &val))
		return -EINVAL;
	g_fx3_chg.chg_up_limit = clamp(val, 50, 100);
	fx3_kick_monitor_now();
	return count;
}
static DEVICE_ATTR_RW(chg_up_limit);

static ssize_t fx3_diag_show(struct device *dev,
			     struct device_attribute *attr, char *buf)
{
	int len = 0;
	const struct fx3_telemetry *t = &g_fx3_chg.telem;

	len += scnprintf(buf + len, PAGE_SIZE - len,
		"fx3_fastchg: valid=%d soc=%d%% vpack=%dmV vcell=%dmV ibatt=%dmA temp=%d(0.1C) "
		"usb_present=%d usb_online=%d usb_type=%d pc=%d vbus_pmic=%dmV\n",
		t->valid ? 1 : 0, t->soc, t->vpack_mv, t->vcell_mv, t->ibatt_ma,
		t->temp_deci, t->usb_present, t->usb_online, t->usb_type,
		t->pc_port_online, t->usb_vbus_mv);
	len += scnprintf(buf + len, PAGE_SIZE - len,
		"hal: tech=%d proto=%d fast_chg_type=0x%x adapter_mw=%d ui_mw=%d mmi_en=%d notify=0x%x\n",
		FX3_VOOC_PROJECT_65W_2S, g_fx3_chg.protocol_type, g_fx3_chg.fast_chg_type,
		g_fx3_chg.adapter_power_mw, g_fx3_chg.ui_power_mw,
		g_fx3_chg.mmi_charging_enable ? 1 : 0, g_fx3_chg.notify_code);
	len += fx3_mp2650_dump_summary(buf + len, PAGE_SIZE - len);
	len += fx3_da9313_dump_summary(buf + len, PAGE_SIZE - len);
	len += fx3_rk826_dump_summary(buf + len, PAGE_SIZE - len);
	return len;
}
static DEVICE_ATTR_RO(fx3_diag);

static struct attribute *fx3_common_attrs[] = {
	&dev_attr_adapter_power.attr,
	&dev_attr_device_power.attr,
	&dev_attr_ui_power.attr,
	&dev_attr_cpa_power.attr,
	&dev_attr_protocol_type.attr,
	&dev_attr_boot_completed.attr,
	&dev_attr_chg_up_limit.attr,
	&dev_attr_fx3_diag.attr,
	NULL,
};
ATTRIBUTE_GROUPS(fx3_common);

static int fx3_create_oplus_chg_sysfs(void)
{
	fx3_oplus_chg_class = class_create(THIS_MODULE, "oplus_chg");
	if (IS_ERR(fx3_oplus_chg_class))
		return PTR_ERR(fx3_oplus_chg_class);

	fx3_dev_battery = device_create_with_groups(fx3_oplus_chg_class, NULL, 0,
						    NULL, fx3_battery_groups, "battery");
	if (IS_ERR(fx3_dev_battery))
		goto err_batt;

	fx3_dev_usb = device_create_with_groups(fx3_oplus_chg_class, NULL, 0,
						NULL, fx3_usb_groups, "usb");
	if (IS_ERR(fx3_dev_usb))
		goto err_usb;

	fx3_dev_ac = device_create_with_groups(fx3_oplus_chg_class, NULL, 0,
					       NULL, fx3_ac_groups, "ac");
	if (IS_ERR(fx3_dev_ac))
		goto err_ac;

	fx3_dev_common = device_create_with_groups(fx3_oplus_chg_class, NULL, 0,
						   NULL, fx3_common_groups, "common");
	if (IS_ERR(fx3_dev_common))
		goto err_common;

	return 0;

err_common:
	device_unregister(fx3_dev_ac);
err_ac:
	device_unregister(fx3_dev_usb);
err_usb:
	device_unregister(fx3_dev_battery);
err_batt:
	class_destroy(fx3_oplus_chg_class);
	fx3_oplus_chg_class = NULL;
	return -ENOMEM;
}

static void fx3_destroy_oplus_chg_sysfs(void)
{
	if (!fx3_oplus_chg_class)
		return;
	if (!IS_ERR_OR_NULL(fx3_dev_common))
		device_unregister(fx3_dev_common);
	if (!IS_ERR_OR_NULL(fx3_dev_ac))
		device_unregister(fx3_dev_ac);
	if (!IS_ERR_OR_NULL(fx3_dev_usb))
		device_unregister(fx3_dev_usb);
	if (!IS_ERR_OR_NULL(fx3_dev_battery))
		device_unregister(fx3_dev_battery);
	class_destroy(fx3_oplus_chg_class);
	fx3_oplus_chg_class = NULL;
}

static int __init fx3_fastchg_module_init(void)
{
	int ret;

	mutex_init(&g_fx3_chg.lock);
	INIT_DELAYED_WORK(&fx3_monitor_work, fx3_monitor_work_fn);

	ret = fx3_create_oplus_chg_sysfs();
	if (ret) {
		pr_err("fx3_fastchg: failed to create /sys/class/oplus_chg: %d\n", ret);
		return ret;
	}

	ret = fx3_da9313_init();
	if (ret)
		pr_warn("fx3_fastchg: da9313 driver register rc=%d\n", ret);

	ret = fx3_mp2650_init();
	if (ret)
		pr_warn("fx3_fastchg: mp2650 driver register rc=%d\n", ret);

	ret = fx3_rk826_init();
	if (ret)
		pr_warn("fx3_fastchg: rk826 driver register rc=%d\n", ret);

	schedule_delayed_work(&fx3_monitor_work, msecs_to_jiffies(500));
	pr_info("fx3_fastchg: initialized (mp2650_ctrl=%d svooc=%d max_lvl=%d)\n",
		fx3_enable_mp2650_ctrl ? 1 : 0, fx3_enable_svooc ? 1 : 0,
		fx3_svooc_max_lvl);
	return 0;
}

static void __exit fx3_fastchg_module_exit(void)
{
	cancel_delayed_work_sync(&fx3_monitor_work);
	fx3_rk826_exit();
	fx3_mp2650_exit();
	fx3_da9313_exit();
	fx3_destroy_oplus_chg_sysfs();
	pr_info("fx3_fastchg: unloaded\n");
}

module_init(fx3_fastchg_module_init);
module_exit(fx3_fastchg_module_exit);

MODULE_AUTHOR("OPPO Find X3 5.15 Bring-up");
MODULE_DESCRIPTION("OPPO Find X3 (20061) MP2650 + DA9313 + RK826 SuperVOOC/VOOC + ColorOS 17 HAL bridge");
MODULE_LICENSE("GPL v2");

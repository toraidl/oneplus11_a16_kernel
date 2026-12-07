// SPDX-License-Identifier: GPL-2.0-only
/*
 * RK826 wired SuperVOOC (65W) / VOOC (30W) MCU sub-driver for OPPO Find X3
 * (PEDM00 / 20061, SM8250, Linux 5.15.197).
 *
 * Uses the factory-flashed Find X3 RK826 firmware (firmware flashing is
 * intentionally disabled).  Implements the exact 7-bit GPIO clock/data
 * protocol, thermal/SOC/voltage current-step negotiation, 25s watchdog,
 * and MP2650 suspend/unsuspend coordination.
 */
#include <linux/delay.h>
#include <linux/gpio.h>
#include <linux/i2c.h>
#include <linux/interrupt.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/of.h>
#include <linux/of_gpio.h>
#include <linux/pinctrl/consumer.h>
#include <linux/pm_wakeup.h>
#include <linux/power_supply.h>
#include <linux/slab.h>
#include <linux/timer.h>
#include <linux/workqueue.h>

#include "fx3_fastchg.h"

/* RK826 -> AP 7-bit protocol command codes */
#define VOOC_NOTIFY_FAST_PRESENT		0x52
#define VOOC_NOTIFY_LOW_TEMP_FULL		0x53
#define VOOC_NOTIFY_FAST_ABSENT			0x54
#define VOOC_NOTIFY_DATA_UNKNOWN		0x55
#define VOOC_NOTIFY_ALLOW_READING_IIC		0x58
#define VOOC_NOTIFY_BAD_CONNECTED		0x59
#define VOOC_NOTIFY_NORMAL_TEMP_FULL		0x5a
#define VOOC_NOTIFY_ADAPTER_FW_UPDATE		0x5b
#define VOOC_NOTIFY_TEMP_OVER			0x5c
#define VOOC_NOTIFY_BTB_TEMP_OVER		0x5d
#define VOOC_NOTIFY_ADAPTER_MODEL_FACTORY	0x5e

#define RK826_WATCHDOG_MS			25000

struct fx3_adapter_info {
	u8 id_min;
	u8 id_max;
	int power_mw;
	int subtype;
};

static const struct fx3_adapter_info fx3_adapter_table[] = {
	{ 0x00, 0x01, 20000, FX3_SUBTYPE_VOOC },
	{ 0x11, 0x12, 50000, FX3_SUBTYPE_SVOOC },
	{ 0x13, 0x13, 30000, FX3_SUBTYPE_VOOC },
	{ 0x14, 0x14, 65000, FX3_SUBTYPE_SVOOC },
	{ 0x15, 0x16, 20000, FX3_SUBTYPE_VOOC },
	{ 0x17, 0x19, 30000, FX3_SUBTYPE_VOOC },
	{ 0x1a, 0x1b, 33000, FX3_SUBTYPE_SVOOC },
	{ 0x1c, 0x1e, 45000, FX3_SUBTYPE_SVOOC },
	{ 0x21, 0x21, 50000, FX3_SUBTYPE_SVOOC },
	{ 0x22, 0x22, 44000, FX3_SUBTYPE_SVOOC },
	{ 0x23, 0x23, 50000, FX3_SUBTYPE_SVOOC },
	{ 0x24, 0x27, 55000, FX3_SUBTYPE_SVOOC },
	{ 0x28, 0x28, 65000, FX3_SUBTYPE_SVOOC },
	{ 0x29, 0x29, 30000, FX3_SUBTYPE_VOOC },
	{ 0x2a, 0x2e, 65000, FX3_SUBTYPE_SVOOC },
	{ 0x31, 0x31, 50000, FX3_SUBTYPE_SVOOC },
	{ 0x32, 0x32, 65000, FX3_SUBTYPE_SVOOC },
	{ 0x33, 0x33, 50000, FX3_SUBTYPE_SVOOC },
	{ 0x34, 0x34, 20000, FX3_SUBTYPE_VOOC },
	{ 0x35, 0x3e, 65000, FX3_SUBTYPE_SVOOC },
	{ 0x41, 0x44, 30000, FX3_SUBTYPE_VOOC },
};

struct fx3_rk826_dev {
	struct i2c_client *client;
	struct device *dev;
	struct mutex pinctrl_lock;
	struct mutex proto_lock;

	/* GPIOs from Find X3 DT */
	int switch1_gpio;
	int switch1_ctr1_gpio;
	int reset_gpio;
	int clock_gpio;
	int data_gpio;
	int asic_id_gpio;
	int data_irq;
	bool irq_registered;

	/* Pinctrl states */
	struct pinctrl *pinctrl;
	struct pinctrl_state *sw_act;
	struct pinctrl_state *sw_sleep;
	struct pinctrl_state *clk_act;
	struct pinctrl_state *clk_sleep;
	struct pinctrl_state *data_act;
	struct pinctrl_state *data_sleep;
	struct pinctrl_state *rst_act;
	struct pinctrl_state *rst_sleep;

	/* DT parameters (Find X3 defaults) */
	u32 vooc_version;
	u32 reply_bits;
	int low_temp;
	int high_temp;
	int normal_high_temp;
	int low_soc;
	int high_soc;
	int strategy_normal_cur;
	int strategy_ht0;
	int strategy_ht1;
	int strategy_ht2;
	int strategy_hc0;
	int strategy_hc1;
	int strategy_hc2;

	/* Runtime protocol state */
	int switch_mode;
	bool is_power_on;
	bool adapter_model_pending;
	bool normalchg_disabled;
	bool w_soc_temp_to_mcu;
	int pre_ret_info;
	u8 last_rx_data;
	u8 last_adapter_id;
	int last_ret_info;
	u32 irq_count;
	u32 wdt_expire_count;

	struct work_struct fastchg_work;
	struct work_struct wdt_work;
	struct timer_list wdt_timer;
	struct wakeup_source *ws;
};

static struct fx3_rk826_dev *g_rk826;

/* ---------------- GPIO & Pinctrl Helpers ---------------- */
static void rk826_set_clock_active(struct fx3_rk826_dev *rk)
{
	mutex_lock(&rk->pinctrl_lock);
	if (!IS_ERR_OR_NULL(rk->clk_sleep))
		pinctrl_select_state(rk->pinctrl, rk->clk_sleep);
	gpio_direction_output(rk->clock_gpio, 0);
	mutex_unlock(&rk->pinctrl_lock);
}

static void rk826_set_clock_sleep(struct fx3_rk826_dev *rk)
{
	mutex_lock(&rk->pinctrl_lock);
	if (!IS_ERR_OR_NULL(rk->clk_act))
		pinctrl_select_state(rk->pinctrl, rk->clk_act);
	gpio_direction_output(rk->clock_gpio, 1);
	mutex_unlock(&rk->pinctrl_lock);
}

static void rk826_set_data_active(struct fx3_rk826_dev *rk)
{
	mutex_lock(&rk->pinctrl_lock);
	gpio_direction_input(rk->data_gpio);
	if (!IS_ERR_OR_NULL(rk->data_act))
		pinctrl_select_state(rk->pinctrl, rk->data_act);
	mutex_unlock(&rk->pinctrl_lock);
}

static void rk826_set_data_sleep(struct fx3_rk826_dev *rk)
{
	mutex_lock(&rk->pinctrl_lock);
	if (!IS_ERR_OR_NULL(rk->data_sleep))
		pinctrl_select_state(rk->pinctrl, rk->data_sleep);
	gpio_direction_output(rk->data_gpio, 0);
	mutex_unlock(&rk->pinctrl_lock);
}

static void rk826_set_switch_mode(struct fx3_rk826_dev *rk, int mode)
{
	mutex_lock(&rk->pinctrl_lock);
	if (mode == FX3_SWITCH_VOOC_MODE) {
		if (!IS_ERR_OR_NULL(rk->sw_act))
			pinctrl_select_state(rk->pinctrl, rk->sw_act);
		gpio_direction_output(rk->switch1_gpio, 1);
		if (gpio_is_valid(rk->switch1_ctr1_gpio))
			gpio_direction_output(rk->switch1_ctr1_gpio, 0);
	} else {
		if (!IS_ERR_OR_NULL(rk->sw_sleep))
			pinctrl_select_state(rk->pinctrl, rk->sw_sleep);
		gpio_direction_output(rk->switch1_gpio, 0);
		if (gpio_is_valid(rk->switch1_ctr1_gpio))
			gpio_direction_output(rk->switch1_ctr1_gpio, 0);
	}
	rk->switch_mode = mode;
	mutex_unlock(&rk->pinctrl_lock);
}

static void rk826_reset_mcu(struct fx3_rk826_dev *rk)
{
	/* RK826 active_level = 1, sleep_level = 0 (stock oplus_vooc_fw.c) */
	mutex_lock(&rk->pinctrl_lock);
	gpio_direction_output(rk->switch1_gpio, 0);
	gpio_direction_output(rk->reset_gpio, 1);
	if (!IS_ERR_OR_NULL(rk->rst_act))
		pinctrl_select_state(rk->pinctrl, rk->rst_act);
	gpio_set_value(rk->reset_gpio, 1);
	usleep_range(10000, 11000);
	gpio_set_value(rk->reset_gpio, 0);
	usleep_range(10000, 11000);
	gpio_set_value(rk->reset_gpio, 1);
	usleep_range(5000, 6000);
	if (rk->switch_mode == FX3_SWITCH_VOOC_MODE)
		gpio_direction_output(rk->switch1_gpio, 1);
	mutex_unlock(&rk->pinctrl_lock);
}

static void rk826_sleep_mcu(struct fx3_rk826_dev *rk)
{
	mutex_lock(&rk->pinctrl_lock);
	gpio_direction_output(rk->switch1_gpio, 0);
	gpio_direction_output(rk->reset_gpio, 0);
	usleep_range(10000, 11000);
	if (!IS_ERR_OR_NULL(rk->rst_act))
		pinctrl_select_state(rk->pinctrl, rk->rst_act);
	gpio_set_value(rk->reset_gpio, 1);
	usleep_range(10000, 11000);
	gpio_direction_output(rk->reset_gpio, 0);
	usleep_range(1000, 1500);
	mutex_unlock(&rk->pinctrl_lock);
}

static irqreturn_t rk826_data_irq_handler(int irq, void *dev_id)
{
	struct fx3_rk826_dev *rk = dev_id;

	rk->irq_count++;
	schedule_work(&rk->fastchg_work);
	return IRQ_HANDLED;
}

static void rk826_eint_register(struct fx3_rk826_dev *rk)
{
	int ret;

	if (rk->irq_registered || rk->data_irq <= 0)
		return;
	rk826_set_data_active(rk);
	ret = request_irq(rk->data_irq, rk826_data_irq_handler,
			  IRQF_TRIGGER_RISING, "fx3_rk826_data", rk);
	if (ret < 0)
		dev_err(rk->dev, "rk826 request_irq(%d) failed: %d\n",
			rk->data_irq, ret);
	else
		rk->irq_registered = true;
}

static void rk826_eint_unregister(struct fx3_rk826_dev *rk)
{
	if (!rk->irq_registered || rk->data_irq <= 0)
		return;
	free_irq(rk->data_irq, rk);
	rk->irq_registered = false;
}

/* ---------------- 7-Bit Bit-Bang Wire Protocol ---------------- */
static int rk826_read_ap_bit(struct fx3_rk826_dev *rk)
{
	rk826_set_clock_active(rk);
	usleep_range(1000, 1100);
	rk826_set_clock_sleep(rk);
	usleep_range(19000, 19500);
	return gpio_get_value(rk->data_gpio) ? 1 : 0;
}

static void rk826_reply_mcu(struct fx3_rk826_dev *rk, int ret_info, int dev_type)
{
	int i;
	int bits = (rk->reply_bits == 7) ? 7 : 4;

	if (!rk->w_soc_temp_to_mcu) {
		for (i = 1; i < bits; i++) {
			gpio_set_value(rk->data_gpio,
				       (ret_info >> (bits - i - 1)) & 0x01);
			rk826_set_clock_active(rk);
			usleep_range(1000, 1100);
			rk826_set_clock_sleep(rk);
			usleep_range(19000, 19500);
		}
		gpio_set_value(rk->data_gpio, dev_type & 0x01);
		rk826_set_clock_active(rk);
		usleep_range(1000, 1100);
		rk826_set_clock_sleep(rk);
		usleep_range(19000, 19500);
	} else {
		rk->w_soc_temp_to_mcu = false;
		for (i = 0; i < bits; i++) {
			gpio_set_value(rk->data_gpio,
				       (ret_info >> (bits - i - 1)) & 0x01);
			rk826_set_clock_active(rk);
			usleep_range(1000, 1100);
			rk826_set_clock_sleep(rk);
			usleep_range(19000, 19500);
		}
	}
}

static void rk826_decode_adapter(u8 id, int *power_mw, int *subtype)
{
	size_t i;

	for (i = 0; i < ARRAY_SIZE(fx3_adapter_table); i++) {
		if (id >= fx3_adapter_table[i].id_min &&
		    id <= fx3_adapter_table[i].id_max) {
			*power_mw = fx3_adapter_table[i].power_mw;
			*subtype = fx3_adapter_table[i].subtype;
			return;
		}
	}
	*power_mw = 30000;
	*subtype = FX3_SUBTYPE_VOOC;
}

static int rk826_compute_current_level(struct fx3_rk826_dev *rk,
				       const struct fx3_telemetry *t)
{
	int lvl = rk->strategy_normal_cur; /* default 0x0c = 6500mA */
	int cap_lvl = clamp(fx3_svooc_max_lvl, 1, 12);

	/* Thermal taper per Find X3 DT vooc_strategy1_* */
	if (t->temp_deci >= rk->strategy_ht2)
		lvl = min(lvl, rk->strategy_hc2);
	else if (t->temp_deci >= rk->strategy_ht1)
		lvl = min(lvl, rk->strategy_hc1);
	else if (t->temp_deci >= rk->strategy_ht0)
		lvl = min(lvl, rk->strategy_hc0);

	/* SOC taper (stock oplus_vooc.c lines 1717-1735) */
	if (t->soc > 85)
		lvl = min(lvl, 3);
	else if (t->soc > 75)
		lvl = min(lvl, 5);

	/* ColorOS cool_down throttling */
	if (g_fx3_chg.cool_down > 0) {
		int cd_lvl = max(1, 12 - g_fx3_chg.cool_down);

		lvl = min(lvl, cd_lvl);
	}

	/* Voltage taper near 8870 mV pack */
	if (t->vpack_mv >= 8800)
		lvl = min(lvl, 3);
	else if (t->vpack_mv >= 8700)
		lvl = min(lvl, 6);

	lvl = min(lvl, cap_lvl);
	if (rk->pre_ret_info > 0 && t->soc > 75)
		lvl = min(lvl, rk->pre_ret_info);
	rk->pre_ret_info = lvl;
	return clamp(lvl, 1, 12);
}

static int rk826_encode_soc_temp(const struct fx3_telemetry *t)
{
	int soc_range, temp_range;

	if (t->soc <= 50)
		soc_range = 0;
	else if (t->soc <= 75)
		soc_range = 1;
	else if (t->soc <= 85)
		soc_range = 2;
	else
		soc_range = 3;

	if (t->temp_deci < 50)
		temp_range = 0;
	else if (t->temp_deci < 120)
		temp_range = 1;
	else if (t->temp_deci < 160)
		temp_range = 2;
	else if (t->temp_deci < 250)
		temp_range = 3;
	else if (t->temp_deci < 430)
		temp_range = 4;
	else
		temp_range = 5;

	return (soc_range << 4) | temp_range;
}

static void rk826_exit_fastchg_locked(struct fx3_rk826_dev *rk, const char *reason,
				      bool to_normal, bool to_warm)
{
	dev_info(rk->dev, "rk826: exit fastchg (%s)\n", reason);
	del_timer(&rk->wdt_timer);
	rk826_set_switch_mode(rk, FX3_SWITCH_NORMAL_MODE);
	rk826_sleep_mcu(rk);

	rk->adapter_model_pending = false;
	rk->normalchg_disabled = false;
	rk->w_soc_temp_to_mcu = false;

	g_fx3_chg.allow_i2c_reading = true;
	g_fx3_chg.sv_active = false;
	g_fx3_chg.sv_ing = false;
	g_fx3_chg.sv_to_normal = to_normal;
	g_fx3_chg.sv_to_warm = to_warm;
	g_fx3_chg.fast_chg_type = FX3_SUBTYPE_DEFAULT;
	g_fx3_chg.protocol_type = FX3_SUBTYPE_DEFAULT;
	g_fx3_chg.adapter_power_mw = 0;
	g_fx3_chg.ui_power_mw = 0;

	/* Restore normal 2S charger path on MP2650 */
	fx3_mp2650_suspend_charger(false);
	if (g_fx3_chg.mmi_charging_enable)
		fx3_mp2650_enable_charging(true);

	if (rk->ws)
		__pm_relax(rk->ws);

	fx3_notify_hal_uevent();
	fx3_kick_monitor_now();
}

static void rk826_wdt_work_fn(struct work_struct *work)
{
	struct fx3_rk826_dev *rk = container_of(work, struct fx3_rk826_dev, wdt_work);

	mutex_lock(&rk->proto_lock);
	rk->wdt_expire_count++;
	rk826_exit_fastchg_locked(rk, "watchdog_timeout", false, false);
	rk826_eint_register(rk);
	mutex_unlock(&rk->proto_lock);
}

static void rk826_wdt_timer_cb(struct timer_list *t)
{
	struct fx3_rk826_dev *rk = from_timer(rk, t, wdt_timer);

	schedule_work(&rk->wdt_work);
}

static void rk826_fastchg_work_fn(struct work_struct *work)
{
	struct fx3_rk826_dev *rk = container_of(work, struct fx3_rk826_dev, fastchg_work);
	struct fx3_telemetry t;
	int i, bit, ret_info = 0x02;
	u8 data = 0, data_head = 0;
	bool skip_reply = false;

	mutex_lock(&rk->proto_lock);

	usleep_range(2000, 2200);
	if (gpio_get_value(rk->data_gpio) != 1) {
		mutex_unlock(&rk->proto_lock);
		return;
	}

	rk826_eint_unregister(rk);

	for (i = 0; i < 7; i++) {
		bit = rk826_read_ap_bit(rk);
		data |= (u8)(bit << (6 - i));
		if (i == 2)
			data_head = data;
	}
	rk->last_rx_data = data;
	dev_info(rk->dev, "rk826: rx=0x%02x (head=0x%02x pending_id=%d)\n",
		 data, data_head, rk->adapter_model_pending ? 1 : 0);

	if ((data_head != 0x50) && !rk->adapter_model_pending) {
		rk826_exit_fastchg_locked(rk, "bad_header", false, false);
		skip_reply = true;
		goto out;
	}

	if (data == VOOC_NOTIFY_FAST_PRESENT) {
		if (rk->ws)
			__pm_stay_awake(rk->ws);
		rk->pre_ret_info = rk->strategy_normal_cur;
		rk->normalchg_disabled = false;
		rk->adapter_model_pending = (rk->vooc_version >= 5);
		g_fx3_chg.allow_i2c_reading = false;
		g_fx3_chg.sv_active = true;
		g_fx3_chg.sv_ing = false;
		g_fx3_chg.sv_to_normal = false;
		g_fx3_chg.sv_to_warm = false;

		/* Limit MP2650 input during handshake before full suspend */
		fx3_mp2650_set_icl_ma(1200);
		mod_timer(&rk->wdt_timer, jiffies + msecs_to_jiffies(RK826_WATCHDOG_MS));

		if (!rk->is_power_on) {
			rk->is_power_on = true;
			ret_info = 0x01;
		} else {
			ret_info = 0x02;
		}
	} else if (data == VOOC_NOTIFY_ADAPTER_MODEL_FACTORY) {
		rk->adapter_model_pending = true;
		ret_info = 0x02;
	} else if (rk->adapter_model_pending) {
		int pwr = 0, stype = FX3_SUBTYPE_VOOC;

		rk->adapter_model_pending = false;
		rk->last_adapter_id = data;
		if (data == 0x0f || data == 0x1f || data == 0x3f || data == 0x7f) {
			rk826_exit_fastchg_locked(rk, "invalid_adapter_id", false, false);
			skip_reply = true;
			goto out;
		}
		rk826_decode_adapter(data, &pwr, &stype);
		g_fx3_chg.fast_chg_type = data ? data : FX3_SUBTYPE_VOOC;
		g_fx3_chg.protocol_type = stype;
		g_fx3_chg.adapter_power_mw = pwr;
		g_fx3_chg.ui_power_mw = min(pwr, FX3_DEVICE_POWER_MW);
		dev_info(rk->dev, "rk826: adapter_id=0x%02x subtype=%d power=%dmW\n",
			 data, stype, pwr);
		fx3_notify_hal_uevent();
		ret_info = 0x02;
	} else if (data == VOOC_NOTIFY_ALLOW_READING_IIC) {
		g_fx3_chg.sv_ing = true;
		g_fx3_chg.allow_i2c_reading = true;
		memset(&t, 0, sizeof(t));
		fx3_read_telemetry(&t);
		fx3_mp2650_kick_wdt();

		/*
		 * Find X3 DT sets qcom,support_vooc_by_normal_charger_path:
		 * for SuperVOOC (10V direct charge), disable & suspend MP2650;
		 * for 5V VOOC, keep normal charger path with higher ICL.
		 */
		if (!rk->normalchg_disabled &&
		    g_fx3_chg.protocol_type == FX3_SUBTYPE_SVOOC) {
			fx3_mp2650_enable_charging(false);
			fx3_mp2650_suspend_charger(true);
			rk->normalchg_disabled = true;
		} else if (g_fx3_chg.protocol_type == FX3_SUBTYPE_VOOC) {
			fx3_mp2650_set_icl_ma(FX3_ICL_VOOC_5V_MA);
		}
		g_fx3_chg.allow_i2c_reading = false;

		mod_timer(&rk->wdt_timer, jiffies + msecs_to_jiffies(RK826_WATCHDOG_MS));

		/* Hard safety guardrails during active SuperVOOC */
		if (!t.valid || !g_fx3_chg.mmi_charging_enable ||
		    t.temp_deci < rk->low_temp || t.temp_deci >= rk->high_temp ||
		    t.vpack_mv >= FX3_VPACK_HARD_OVP_MV) {
			rk826_exit_fastchg_locked(rk, "safety_limit", false,
						  t.temp_deci >= rk->high_temp);
			ret_info = 0x03;
		} else {
			ret_info = rk826_compute_current_level(rk, &t);
		}
		fx3_notify_hal_uevent();
	} else if (data == VOOC_NOTIFY_LOW_TEMP_FULL) {
		g_fx3_chg.allow_i2c_reading = true;
		memset(&t, 0, sizeof(t));
		fx3_read_telemetry(&t);
		g_fx3_chg.allow_i2c_reading = false;
		rk->w_soc_temp_to_mcu = true;
		ret_info = rk826_encode_soc_temp(&t);
	} else if (data == VOOC_NOTIFY_NORMAL_TEMP_FULL) {
		rk826_exit_fastchg_locked(rk, "normal_temp_full", true, false);
		ret_info = 0x02;
	} else if (data == VOOC_NOTIFY_FAST_ABSENT) {
		rk826_exit_fastchg_locked(rk, "fast_absent", false, false);
		ret_info = 0x02;
	} else if (data == VOOC_NOTIFY_TEMP_OVER || data == VOOC_NOTIFY_BTB_TEMP_OVER) {
		rk826_exit_fastchg_locked(rk, "temp_over", false, true);
		ret_info = 0x02;
	} else if (data == VOOC_NOTIFY_BAD_CONNECTED || data == VOOC_NOTIFY_DATA_UNKNOWN ||
		   data == VOOC_NOTIFY_ADAPTER_FW_UPDATE) {
		/* Never perform adapter firmware update; cleanly fall back */
		rk826_exit_fastchg_locked(rk, "bad_conn_or_fw_skip", false, false);
		ret_info = 0x02;
	} else {
		rk826_exit_fastchg_locked(rk, "unknown_cmd", false, false);
		skip_reply = true;
		goto out;
	}

	rk->last_ret_info = ret_info;
	if (!skip_reply) {
		msleep(2);
		rk826_set_data_sleep(rk);
		rk826_reply_mcu(rk, ret_info, FX3_DEVICE_TYPE_FOR_VOOC_BQ27541);
	}

out:
	rk826_set_data_active(rk);
	rk826_set_clock_active(rk);
	usleep_range(10000, 11000);
	rk826_set_clock_sleep(rk);
	usleep_range(25000, 26000);
	rk826_eint_register(rk);

	mutex_unlock(&rk->proto_lock);
}

void fx3_rk826_evaluate_switch(const struct fx3_telemetry *t)
{
	struct fx3_rk826_dev *rk = g_rk826;
	bool eligible;

	if (!rk || !fx3_enable_svooc)
		return;

	mutex_lock(&rk->proto_lock);

	/* If unplugged, always return D+/D- to NORMAL_CHARGER_MODE */
	if (!t->usb_present) {
		if (g_fx3_chg.sv_active || rk->switch_mode == FX3_SWITCH_VOOC_MODE)
			rk826_exit_fastchg_locked(rk, "usb_unplug", false, false);
		g_fx3_chg.sv_to_normal = false;
		g_fx3_chg.sv_to_warm = false;
		mutex_unlock(&rk->proto_lock);
		return;
	}

	/* Never disrupt PC USB (SDP) data connection */
	if (t->pc_port_online || t->usb_type == POWER_SUPPLY_TYPE_USB) {
		if (rk->switch_mode == FX3_SWITCH_VOOC_MODE)
			rk826_exit_fastchg_locked(rk, "pc_usb_sdp", false, false);
		mutex_unlock(&rk->proto_lock);
		return;
	}

	/* Already in VOOC/SuperVOOC mode */
	if (rk->switch_mode == FX3_SWITCH_VOOC_MODE) {
		mutex_unlock(&rk->proto_lock);
		return;
	}

	eligible = t->valid &&
		   g_fx3_chg.mmi_charging_enable &&
		   !g_fx3_chg.sv_to_normal &&
		   !g_fx3_chg.sv_to_warm &&
		   (t->usb_type == POWER_SUPPLY_TYPE_USB_DCP ||
		    t->usb_type == POWER_SUPPLY_TYPE_USB_PD) &&
		   t->temp_deci >= rk->low_temp &&
		   t->temp_deci < rk->high_temp &&
		   t->soc >= rk->low_soc &&
		   t->soc <= rk->high_soc &&
		   t->vpack_mv < (FX3_VFLOAT_NORMAL_MV * FX3_CELL_COUNT);

	if (eligible) {
		dev_info(rk->dev,
			 "rk826: switching D+/D- to VOOC mode (type=%d soc=%d temp=%d vpack=%dmV)\n",
			 t->usb_type, t->soc, t->temp_deci, t->vpack_mv);
		rk826_set_switch_mode(rk, FX3_SWITCH_VOOC_MODE);
		rk826_reset_mcu(rk);
		rk826_eint_register(rk);
	}

	mutex_unlock(&rk->proto_lock);
}

void fx3_rk826_abort_fastchg(const char *reason)
{
	struct fx3_rk826_dev *rk = g_rk826;

	if (!rk)
		return;
	mutex_lock(&rk->proto_lock);
	if (g_fx3_chg.sv_active || rk->switch_mode == FX3_SWITCH_VOOC_MODE)
		rk826_exit_fastchg_locked(rk, reason, false, false);
	mutex_unlock(&rk->proto_lock);
}

int fx3_rk826_dump_summary(char *buf, size_t len)
{
	struct fx3_rk826_dev *rk = g_rk826;

	if (!rk)
		return scnprintf(buf, len, "rk826: not bound\n");

	return scnprintf(buf, len,
		"rk826: bound=1 enable=%d max_lvl=%d sw_mode=%d sv_active=%d sv_ing=%d "
		"adapter_id=0x%02x last_rx=0x%02x last_ret=%d irqs=%u wdt=%u\n",
		fx3_enable_svooc ? 1 : 0, fx3_svooc_max_lvl, rk->switch_mode,
		g_fx3_chg.sv_active ? 1 : 0, g_fx3_chg.sv_ing ? 1 : 0,
		rk->last_adapter_id, rk->last_rx_data, rk->last_ret_info,
		rk->irq_count, rk->wdt_expire_count);
}

static int fx3_rk826_parse_dt(struct fx3_rk826_dev *rk)
{
	struct device_node *np = rk->dev->of_node;

	rk->switch1_gpio = of_get_named_gpio(np, "qcom,charging_switch1-gpio", 0);
	rk->switch1_ctr1_gpio = of_get_named_gpio(np, "qcom,charging_switch1_ctr1-gpio", 0);
	rk->reset_gpio = of_get_named_gpio(np, "qcom,charging_reset-gpio", 0);
	rk->clock_gpio = of_get_named_gpio(np, "qcom,charging_clock-gpio", 0);
	rk->data_gpio = of_get_named_gpio(np, "qcom,charging_data-gpio", 0);
	rk->asic_id_gpio = of_get_named_gpio(np, "qcom,vooc_asic_id-gpio", 0);

	if (!gpio_is_valid(rk->switch1_gpio) || !gpio_is_valid(rk->reset_gpio) ||
	    !gpio_is_valid(rk->clock_gpio) || !gpio_is_valid(rk->data_gpio)) {
		dev_err(rk->dev, "rk826: missing required DT GPIOs\n");
		return -EINVAL;
	}

	if (devm_gpio_request(rk->dev, rk->switch1_gpio, "fx3-vooc-sw1") ||
	    devm_gpio_request(rk->dev, rk->reset_gpio, "fx3-vooc-rst") ||
	    devm_gpio_request(rk->dev, rk->clock_gpio, "fx3-vooc-clk") ||
	    devm_gpio_request(rk->dev, rk->data_gpio, "fx3-vooc-data")) {
		dev_err(rk->dev, "rk826: failed to request required GPIOs\n");
		return -EBUSY;
	}

	if (gpio_is_valid(rk->switch1_ctr1_gpio)) {
		if (devm_gpio_request(rk->dev, rk->switch1_ctr1_gpio, "fx3-vooc-sw1-ctr1"))
			rk->switch1_ctr1_gpio = -EINVAL;
		else
			gpio_direction_output(rk->switch1_ctr1_gpio, 0);
	}

	rk->pinctrl = devm_pinctrl_get(rk->dev);
	if (!IS_ERR_OR_NULL(rk->pinctrl)) {
		rk->sw_act = pinctrl_lookup_state(rk->pinctrl, "switch1_act_switch3_act");
		rk->sw_sleep = pinctrl_lookup_state(rk->pinctrl, "switch1_sleep_switch3_sleep");
		rk->clk_act = pinctrl_lookup_state(rk->pinctrl, "clock_active");
		rk->clk_sleep = pinctrl_lookup_state(rk->pinctrl, "clock_sleep");
		rk->data_act = pinctrl_lookup_state(rk->pinctrl, "data_active");
		rk->data_sleep = pinctrl_lookup_state(rk->pinctrl, "data_sleep");
		rk->rst_act = pinctrl_lookup_state(rk->pinctrl, "reset_active");
		rk->rst_sleep = pinctrl_lookup_state(rk->pinctrl, "reset_sleep");
	}

	if (of_property_read_u32(np, "qcom,vooc-version", &rk->vooc_version))
		rk->vooc_version = 5;
	if (of_property_read_u32(np, "qcom,vooc_reply_mcu_bits", &rk->reply_bits))
		rk->reply_bits = 7;
	if (of_property_read_u32(np, "qcom,vooc-low-temp", &rk->low_temp))
		rk->low_temp = FX3_VOOC_ALLOW_TEMP_MIN_DECI;
	if (of_property_read_u32(np, "qcom,vooc-high-temp", &rk->high_temp))
		rk->high_temp = FX3_VOOC_ALLOW_TEMP_MAX_DECI;
	if (of_property_read_u32(np, "qcom,vooc-normal-high-temp", &rk->normal_high_temp))
		rk->normal_high_temp = FX3_VOOC_NORMAL_HIGH_TEMP_DECI;
	if (of_property_read_u32(np, "qcom,vooc-low-soc", &rk->low_soc))
		rk->low_soc = FX3_VOOC_ALLOW_SOC_MIN;
	if (of_property_read_u32(np, "qcom,vooc-high-soc", &rk->high_soc))
		rk->high_soc = FX3_VOOC_ALLOW_SOC_MAX;
	if (of_property_read_u32(np, "qcom,vooc_strategy_normal_current", &rk->strategy_normal_cur))
		rk->strategy_normal_cur = 12;
	if (of_property_read_u32(np, "qcom,vooc_strategy1_batt_high_temp0", &rk->strategy_ht0))
		rk->strategy_ht0 = 400;
	if (of_property_read_u32(np, "qcom,vooc_strategy1_batt_high_temp1", &rk->strategy_ht1))
		rk->strategy_ht1 = 420;
	if (of_property_read_u32(np, "qcom,vooc_strategy1_batt_high_temp2", &rk->strategy_ht2))
		rk->strategy_ht2 = 430;
	if (of_property_read_u32(np, "qcom,vooc_strategy1_high_current0", &rk->strategy_hc0))
		rk->strategy_hc0 = 9;
	if (of_property_read_u32(np, "qcom,vooc_strategy1_high_current1", &rk->strategy_hc1))
		rk->strategy_hc1 = 7;
	if (of_property_read_u32(np, "qcom,vooc_strategy1_high_current2", &rk->strategy_hc2))
		rk->strategy_hc2 = 5;

	rk->data_irq = gpio_to_irq(rk->data_gpio);
	return 0;
}

static int fx3_rk826_probe(struct i2c_client *client,
			   const struct i2c_device_id *id)
{
	struct fx3_rk826_dev *rk;
	int ret;

	rk = devm_kzalloc(&client->dev, sizeof(*rk), GFP_KERNEL);
	if (!rk)
		return -ENOMEM;

	rk->client = client;
	rk->dev = &client->dev;
	mutex_init(&rk->pinctrl_lock);
	mutex_init(&rk->proto_lock);
	INIT_WORK(&rk->fastchg_work, rk826_fastchg_work_fn);
	INIT_WORK(&rk->wdt_work, rk826_wdt_work_fn);
	timer_setup(&rk->wdt_timer, rk826_wdt_timer_cb, 0);
	i2c_set_clientdata(client, rk);

	ret = fx3_rk826_parse_dt(rk);
	if (ret)
		return ret;

	rk->ws = wakeup_source_register(rk->dev, "fx3_rk826_ws");

	/* Safe idle state: D+/D- on AP, clock high, data input */
	rk826_set_switch_mode(rk, FX3_SWITCH_NORMAL_MODE);
	rk826_set_clock_sleep(rk);
	rk826_set_data_active(rk);

	g_rk826 = rk;
	g_fx3_chg.rk826_ready = true;

	dev_info(&client->dev,
		 "rk826 probed cleanly (ver=%u bits=%u irq=%d fw_update=disabled)\n",
		 rk->vooc_version, rk->reply_bits, rk->data_irq);
	fx3_kick_monitor_now();
	return 0;
}

static int fx3_rk826_remove(struct i2c_client *client)
{
	struct fx3_rk826_dev *rk = i2c_get_clientdata(client);

	if (rk) {
		fx3_rk826_abort_fastchg("module_remove");
		rk826_eint_unregister(rk);
		del_timer_sync(&rk->wdt_timer);
		cancel_work_sync(&rk->fastchg_work);
		cancel_work_sync(&rk->wdt_work);
		if (rk->ws)
			wakeup_source_unregister(rk->ws);
	}
	g_fx3_chg.rk826_ready = false;
	g_rk826 = NULL;
	return 0;
}

static void fx3_rk826_shutdown(struct i2c_client *client)
{
	fx3_rk826_abort_fastchg("system_shutdown");
}

static const struct of_device_id fx3_rk826_of_match[] = {
	{ .compatible = "oplus,rk826-fastcg" },
	{ }
};
MODULE_DEVICE_TABLE(of, fx3_rk826_of_match);

static const struct i2c_device_id fx3_rk826_id[] = {
	{ "rk826-fastcg", 0 },
	{ }
};
MODULE_DEVICE_TABLE(i2c, fx3_rk826_id);

static struct i2c_driver fx3_rk826_driver = {
	.driver = {
		.name = "fx3-rk826-fastcg",
		.of_match_table = fx3_rk826_of_match,
	},
	.probe = fx3_rk826_probe,
	.remove = fx3_rk826_remove,
	.shutdown = fx3_rk826_shutdown,
	.id_table = fx3_rk826_id,
};

int fx3_rk826_init(void)
{
	return i2c_add_driver(&fx3_rk826_driver);
}

void fx3_rk826_exit(void)
{
	i2c_del_driver(&fx3_rk826_driver);
}

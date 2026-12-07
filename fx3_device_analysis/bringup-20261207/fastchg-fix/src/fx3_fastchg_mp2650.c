// SPDX-License-Identifier: GPL-2.0-only
/*
 * MP2650 2S buck-boost charger & DA9313 2S-to-1S switched-cap divider
 * sub-drivers for OPPO Find X3 (PEDM00 / 20061, SM8250, Linux 5.15.197).
 */
#include <linux/bitops.h>
#include <linux/delay.h>
#include <linux/gpio.h>
#include <linux/i2c.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/of.h>
#include <linux/of_gpio.h>
#include <linux/pinctrl/consumer.h>
#include <linux/proc_fs.h>
#include <linux/slab.h>
#include <linux/uaccess.h>

#include "fx3_fastchg.h"

/* ---------------- MP2650 Register Map ---------------- */
#define MP2650_REG_ICL1			0x00
#define MP2650_REG_ICL1_MASK		0x7f
#define MP2650_REG_VINDPM		0x01
#define MP2650_REG_FCC			0x02
#define MP2650_REG_PRE_TERM		0x03
#define MP2650_REG_VFLOAT		0x04
#define MP2650_REG_VFLOAT_MASK		0x7e
#define MP2650_REG_VFLOAT_SHIFT		1
#define MP2650_REG_VFLOAT_OFFSET_0P1MV	37125
#define MP2650_REG_VFLOAT_STEP_0P1MV	125
#define MP2650_REG_RECHG_MASK		BIT(0)
#define MP2650_REG_THERM_IR		0x05
#define MP2650_REG_OTG_VOLT		0x06
#define MP2650_REG_OTG_CURR_CELL	0x07
#define MP2650_REG_CTRL0		0x08
#define MP2650_REG_CTRL0_LEARN_EN	BIT(3)
#define MP2650_REG_CTRL0_CHG_EN		BIT(4)
#define MP2650_REG_CTRL0_OTG_EN		BIT(5)
#define MP2650_REG_CTRL0_WTD_RST	BIT(6)
#define MP2650_REG_CTRL0_REG_RST	BIT(7)
#define MP2650_REG_TIMER		0x09
#define MP2650_REG_TIMER_CHG_EN		BIT(3)
#define MP2650_REG_TIMER_WTD_MASK	(BIT(5) | BIT(4))
#define MP2650_REG_TIMER_WTD_40S	BIT(4)
#define MP2650_REG_TIMER_TERM_EN	BIT(6)
#define MP2650_REG_MISC			0x0b
#define MP2650_REG_MISC_PROCHOT_MASK	(BIT(1) | BIT(0))
#define MP2650_REG_MISC_FREQ_MASK	(BIT(4) | BIT(3))
#define MP2650_REG_MISC_FREQ_800K	BIT(3)
#define MP2650_REG_ICL2			0x0f
#define MP2650_REG_ILIM2_DUR1		0x10
#define MP2650_REG_ILIM2_DUR2		0x11
#define MP2650_REG_STATUS		0x13
#define MP2650_REG_FAULT		0x14
#define MP2650_REG_VBUS_L		0x1c
#define MP2650_REG_VBUS_H		0x1d
#define MP2650_REG_IBUS_L		0x1e
#define MP2650_REG_IBUS_H		0x1f
#define MP2650_REG_VSYS_SKIP		0x31
#define MP2650_REG_BURST_MODE		0x3e
#define MP2650_REG_UNLOCK		0x53

struct fx3_mp2650_dev {
	struct i2c_client *client;
	struct device *dev;
	struct mutex i2c_lock;
	int otg_en_gpio;
	atomic_t suspended;
};

static struct fx3_mp2650_dev *g_mp2650;

static int mp2650_read_byte(struct fx3_mp2650_dev *mp, u8 reg, u8 *val)
{
	int ret, retry;

	if (!mp || !mp->client)
		return -ENODEV;

	for (retry = 0; retry < 3; retry++) {
		ret = i2c_smbus_read_byte_data(mp->client, reg);
		if (ret >= 0) {
			*val = (u8)ret;
			return 0;
		}
		usleep_range(5000, 6000);
	}
	return ret;
}

static int mp2650_write_byte(struct fx3_mp2650_dev *mp, u8 reg, u8 val)
{
	int ret, retry;

	if (!mp || !mp->client)
		return -ENODEV;

	for (retry = 0; retry < 3; retry++) {
		ret = i2c_smbus_write_byte_data(mp->client, reg, val);
		if (ret >= 0)
			return 0;
		usleep_range(5000, 6000);
	}
	return ret;
}

static int mp2650_update_bits_locked(struct fx3_mp2650_dev *mp, u8 reg,
				     u8 mask, u8 val)
{
	u8 cur = 0;
	int ret;

	ret = mp2650_read_byte(mp, reg, &cur);
	if (ret)
		return ret;
	cur = (cur & ~mask) | (val & mask);
	return mp2650_write_byte(mp, reg, cur);
}

static int mp2650_update_bits(u8 reg, u8 mask, u8 val)
{
	struct fx3_mp2650_dev *mp = g_mp2650;
	int ret;

	if (!mp || atomic_read(&mp->suspended))
		return -ENODEV;

	mutex_lock(&mp->i2c_lock);
	ret = mp2650_update_bits_locked(mp, reg, mask, val);
	mutex_unlock(&mp->i2c_lock);
	return ret;
}

int fx3_mp2650_set_icl_ma(int ma)
{
	u8 code;
	int ret;

	if (!g_mp2650 || !fx3_enable_mp2650_ctrl)
		return 0;

	ma = clamp(ma, 100, 3000);
	code = (u8)(ma / 50);

	mutex_lock(&g_mp2650->i2c_lock);
	ret = mp2650_update_bits_locked(g_mp2650, MP2650_REG_ICL1,
					MP2650_REG_ICL1_MASK, code);
	if (!ret)
		ret = mp2650_update_bits_locked(g_mp2650, MP2650_REG_ICL2,
						MP2650_REG_ICL1_MASK, code);
	mutex_unlock(&g_mp2650->i2c_lock);
	if (!ret)
		g_fx3_chg.last_icl_ma = ma;
	return ret;
}

int fx3_mp2650_set_fcc_ma(int ma)
{
	u8 code;
	int ret;

	if (!g_mp2650 || !fx3_enable_mp2650_ctrl)
		return 0;

	ma = clamp(ma, 100, FX3_FCC_PD_NORMAL_MA);
	code = (u8)(ma / 50);

	ret = mp2650_update_bits(MP2650_REG_FCC, 0xff, code);
	if (!ret)
		g_fx3_chg.last_fcc_ma = ma;
	return ret;
}

int fx3_mp2650_set_vfloat_mv(int mv_per_cell)
{
	int tmp;
	int ret;

	if (!g_mp2650 || !fx3_enable_mp2650_ctrl)
		return 0;

	/* Hard 2S cell float clamp: never exceed 4435 mV/cell (8870 mV pack) */
	if (mv_per_cell > 5000)
		mv_per_cell /= 2;
	mv_per_cell = clamp(mv_per_cell, 3900, FX3_VFLOAT_NORMAL_MV);

	tmp = (mv_per_cell * 10 - MP2650_REG_VFLOAT_OFFSET_0P1MV) /
	      MP2650_REG_VFLOAT_STEP_0P1MV;
	if (tmp < 0)
		tmp = 0;
	if (tmp > 0x3f)
		tmp = 0x3f;

	ret = mp2650_update_bits(MP2650_REG_VFLOAT, MP2650_REG_VFLOAT_MASK,
				 (u8)(tmp << MP2650_REG_VFLOAT_SHIFT));
	if (!ret)
		g_fx3_chg.last_vfloat_mv = mv_per_cell;
	return ret;
}

int fx3_mp2650_set_vindpm_mv(int mv)
{
	u8 code;

	if (!g_mp2650 || !fx3_enable_mp2650_ctrl)
		return 0;

	mv = clamp(mv, 3800, 14000);
	code = (u8)(mv / 100);
	return mp2650_update_bits(MP2650_REG_VINDPM, 0xff, code);
}

int fx3_mp2650_enable_charging(bool enable)
{
	int ret;

	if (!g_mp2650 || !fx3_enable_mp2650_ctrl)
		return 0;

	ret = mp2650_update_bits(MP2650_REG_CTRL0, MP2650_REG_CTRL0_CHG_EN,
				 enable ? MP2650_REG_CTRL0_CHG_EN : 0);
	if (!ret)
		g_fx3_chg.mp2650_chg_enabled = enable;
	return ret;
}

int fx3_mp2650_suspend_charger(bool suspend)
{
	int ret;

	if (!g_mp2650 || !fx3_enable_mp2650_ctrl)
		return 0;

	ret = mp2650_update_bits(MP2650_REG_CTRL0, MP2650_REG_CTRL0_LEARN_EN,
				 suspend ? MP2650_REG_CTRL0_LEARN_EN : 0);
	if (!ret)
		g_fx3_chg.mp2650_suspended = suspend;
	return ret;
}

int fx3_mp2650_kick_wdt(void)
{
	if (!g_mp2650 || !fx3_enable_mp2650_ctrl)
		return 0;

	return mp2650_update_bits(MP2650_REG_CTRL0, MP2650_REG_CTRL0_WTD_RST,
				  MP2650_REG_CTRL0_WTD_RST);
}

int fx3_mp2650_set_vsys_threshold(u8 val)
{
	if (!g_mp2650 || !fx3_enable_mp2650_ctrl)
		return 0;

	return mp2650_update_bits(MP2650_REG_VSYS_SKIP, 0xff, val);
}

int fx3_mp2650_burst_mode_enable(bool enable)
{
	struct fx3_mp2650_dev *mp = g_mp2650;
	int ret;

	if (!mp || !fx3_enable_mp2650_ctrl || atomic_read(&mp->suspended))
		return 0;

	mutex_lock(&mp->i2c_lock);
	ret = mp2650_write_byte(mp, MP2650_REG_UNLOCK, 0x95);
	if (!ret)
		ret = mp2650_write_byte(mp, MP2650_REG_BURST_MODE,
					enable ? 0x00 : 0x80);
	if (!ret)
		ret = mp2650_write_byte(mp, MP2650_REG_UNLOCK, 0x00);
	mutex_unlock(&mp->i2c_lock);
	return ret;
}

int fx3_mp2650_get_vbus_mv(void)
{
	struct fx3_mp2650_dev *mp = g_mp2650;
	u8 lo = 0, hi = 0;
	int ret;

	if (!mp || atomic_read(&mp->suspended))
		return -ENODEV;

	mutex_lock(&mp->i2c_lock);
	ret = mp2650_read_byte(mp, MP2650_REG_VBUS_L, &lo);
	if (!ret)
		ret = mp2650_read_byte(mp, MP2650_REG_VBUS_H, &hi);
	mutex_unlock(&mp->i2c_lock);
	if (ret)
		return ret;

	return (hi * 100) + ((lo >> 6) * 25);
}

int fx3_mp2650_get_ibus_ma(void)
{
	struct fx3_mp2650_dev *mp = g_mp2650;
	u8 lo = 0, hi = 0;
	int ret;

	if (!mp || atomic_read(&mp->suspended))
		return -ENODEV;

	mutex_lock(&mp->i2c_lock);
	ret = mp2650_read_byte(mp, MP2650_REG_IBUS_L, &lo);
	if (!ret)
		ret = mp2650_read_byte(mp, MP2650_REG_IBUS_H, &hi);
	mutex_unlock(&mp->i2c_lock);
	if (ret)
		return ret;

	/* 25 mA/LSB in high byte + 6.25 mA/step in low[7:6] */
	return (hi * 25) + (((lo >> 6) * 625) / 100);
}

int fx3_mp2650_hw_init(void)
{
	struct fx3_mp2650_dev *mp = g_mp2650;
	int ret;

	if (!mp || !fx3_enable_mp2650_ctrl)
		return 0;

	if (gpio_is_valid(mp->otg_en_gpio) && gpio_get_value(mp->otg_en_gpio) == 1) {
		dev_info(mp->dev, "mp2650: OTG active, skipping hardware init\n");
		return 0;
	}

	/* Conservative, stock-aligned 2S initialization */
	ret = fx3_mp2650_set_vfloat_mv(FX3_VFLOAT_NORMAL_MV);
	if (ret)
		return ret;

	/* 2-cell mode (bits 7:6 = 00), prechg threshold 7.2V (bits 5:4 = 11), OTG 1.25A */
	mp2650_update_bits(MP2650_REG_OTG_CURR_CELL, 0xff, 0x35);
	/* Precharge 480mA (0x08 << 4), termination 200mA (0x02) */
	mp2650_update_bits(MP2650_REG_PRE_TERM, 0xff, 0x82);
	/* Recharge offset 100mV */
	mp2650_update_bits(MP2650_REG_VFLOAT, MP2650_REG_RECHG_MASK, 0);
	/* 800 kHz switching frequency + ADC/PSYS enabled */
	mp2650_update_bits(MP2650_REG_MISC,
			   MP2650_REG_MISC_FREQ_MASK | MP2650_REG_MISC_PROCHOT_MASK,
			   MP2650_REG_MISC_FREQ_800K | 0x03);
	/* Keep Ilimi2 duration shortest (stock MP2762/MP2650 errata) */
	mp2650_update_bits(MP2650_REG_ILIM2_DUR1, 0xff, 0x01);
	mp2650_update_bits(MP2650_REG_ILIM2_DUR2, 0xff, 0xff);
	/* VINDPM 4.4V */
	fx3_mp2650_set_vindpm_mv(4400);
	/* 40s hardware WDT + termination enabled + 12h safety timer */
	mp2650_update_bits(MP2650_REG_TIMER,
			   MP2650_REG_TIMER_WTD_MASK | MP2650_REG_TIMER_TERM_EN |
			   MP2650_REG_TIMER_CHG_EN,
			   MP2650_REG_TIMER_WTD_40S | MP2650_REG_TIMER_TERM_EN |
			   MP2650_REG_TIMER_CHG_EN);

	/* Start conservatively at 500mA ICL / 500mA FCC until monitor evaluates */
	fx3_mp2650_set_icl_ma(FX3_ICL_SDP_MA);
	fx3_mp2650_set_fcc_ma(500);
	fx3_mp2650_suspend_charger(false);
	fx3_mp2650_enable_charging(true);
	fx3_mp2650_kick_wdt();

	dev_info(mp->dev, "mp2650: 2S hardware init complete (vfloat=%dmV, wdt=40s)\n",
		 FX3_VFLOAT_NORMAL_MV);
	return 0;
}

int fx3_mp2650_dump_summary(char *buf, size_t len)
{
	struct fx3_mp2650_dev *mp = g_mp2650;
	u8 r00 = 0, r01 = 0, r02 = 0, r04 = 0, r08 = 0, r09 = 0, r13 = 0, r14 = 0;

	if (!mp)
		return scnprintf(buf, len, "mp2650: not bound\n");

	mutex_lock(&mp->i2c_lock);
	mp2650_read_byte(mp, MP2650_REG_ICL1, &r00);
	mp2650_read_byte(mp, MP2650_REG_VINDPM, &r01);
	mp2650_read_byte(mp, MP2650_REG_FCC, &r02);
	mp2650_read_byte(mp, MP2650_REG_VFLOAT, &r04);
	mp2650_read_byte(mp, MP2650_REG_CTRL0, &r08);
	mp2650_read_byte(mp, MP2650_REG_TIMER, &r09);
	mp2650_read_byte(mp, MP2650_REG_STATUS, &r13);
	mp2650_read_byte(mp, MP2650_REG_FAULT, &r14);
	mutex_unlock(&mp->i2c_lock);

	return scnprintf(buf, len,
		"mp2650: bound=1 ctrl=%d vbus=%dmV ibus=%dmA icl=%dmA fcc=%dmA vfloat=%dmV "
		"susp=%d en=%d regs[00=%02x 01=%02x 02=%02x 04=%02x 08=%02x 09=%02x 13=%02x 14=%02x]\n",
		fx3_enable_mp2650_ctrl ? 1 : 0,
		fx3_mp2650_get_vbus_mv(), fx3_mp2650_get_ibus_ma(),
		g_fx3_chg.last_icl_ma, g_fx3_chg.last_fcc_ma, g_fx3_chg.last_vfloat_mv,
		g_fx3_chg.mp2650_suspended ? 1 : 0, g_fx3_chg.mp2650_chg_enabled ? 1 : 0,
		r00, r01, r02, r04, r08, r09, r13, r14);
}

static int fx3_mp2650_probe(struct i2c_client *client,
			    const struct i2c_device_id *id)
{
	struct fx3_mp2650_dev *mp;
	u8 status_reg = 0;
	int ret;

	mp = devm_kzalloc(&client->dev, sizeof(*mp), GFP_KERNEL);
	if (!mp)
		return -ENOMEM;

	mp->client = client;
	mp->dev = &client->dev;
	mp->otg_en_gpio = -EINVAL;
	mutex_init(&mp->i2c_lock);
	atomic_set(&mp->suspended, 0);
	i2c_set_clientdata(client, mp);

	/* Verify I2C communication before claiming ready */
	ret = mp2650_read_byte(mp, MP2650_REG_STATUS, &status_reg);
	if (ret) {
		dev_err(&client->dev, "mp2650 I2C probe read failed: %d\n", ret);
		return ret;
	}

	mp->otg_en_gpio = of_get_named_gpio(client->dev.of_node,
					    "qcom,mps_otg_en-gpio", 0);
	if (gpio_is_valid(mp->otg_en_gpio)) {
		if (devm_gpio_request(&client->dev, mp->otg_en_gpio,
				      "fx3-mps-otg-en"))
			mp->otg_en_gpio = -EINVAL;
	}

	g_mp2650 = mp;
	g_fx3_chg.mp2650_ready = true;

	if (fx3_enable_mp2650_ctrl)
		fx3_mp2650_hw_init();

	dev_info(&client->dev, "mp2650 probed cleanly (status=0x%02x, ctrl=%d)\n",
		 status_reg, fx3_enable_mp2650_ctrl ? 1 : 0);
	fx3_kick_monitor_now();
	return 0;
}

static int fx3_mp2650_remove(struct i2c_client *client)
{
	g_fx3_chg.mp2650_ready = false;
	g_mp2650 = NULL;
	return 0;
}

static void fx3_mp2650_shutdown(struct i2c_client *client)
{
	if (g_mp2650 && fx3_enable_mp2650_ctrl) {
		fx3_mp2650_suspend_charger(false);
		fx3_mp2650_set_icl_ma(FX3_ICL_SDP_MA);
	}
}

static const struct of_device_id fx3_mp2650_of_match[] = {
	{ .compatible = "oplus,mp2650-charger" },
	{ }
};
MODULE_DEVICE_TABLE(of, fx3_mp2650_of_match);

static const struct i2c_device_id fx3_mp2650_id[] = {
	{ "mp2650-charger", 0 },
	{ }
};
MODULE_DEVICE_TABLE(i2c, fx3_mp2650_id);

static struct i2c_driver fx3_mp2650_driver = {
	.driver = {
		.name = "fx3-mp2650-charger",
		.of_match_table = fx3_mp2650_of_match,
	},
	.probe = fx3_mp2650_probe,
	.remove = fx3_mp2650_remove,
	.shutdown = fx3_mp2650_shutdown,
	.id_table = fx3_mp2650_id,
};

/* ---------------- DA9313 2S-to-1S Divider ---------------- */
#define DA9313_REG_HWID			0x01
#define DA9313_REG_PVC_CTRL		0x04
#define DA9313_REG_PVC_MODE_MASK	BIT(1)
#define DA9313_REG_PVC_MODE_FIXED	0
#define DA9313_REG_PVC_MODE_AUTO	BIT(1)
#define MAX77932_PVC_MODE_MASK		BIT(0)
#define MAX77932_PVC_MODE_FIXED		BIT(0)
#define MAX77932_PVC_MODE_AUTO		0
#define MAX77938_REG_PVC_CTRL		0x06

struct fx3_da9313_dev {
	struct i2c_client *client;
	struct device *dev;
	struct mutex i2c_lock;
	struct proc_dir_entry *proc_dir;
	struct proc_dir_entry *proc_mode;
	int hwid;
	int work_mode;
};

static struct fx3_da9313_dev *g_da9313;

static int da9313_update_bits(struct fx3_da9313_dev *da, u8 reg, u8 mask, u8 val)
{
	int cur, ret;

	if (!da || !da->client)
		return -ENODEV;

	mutex_lock(&da->i2c_lock);
	cur = i2c_smbus_read_byte_data(da->client, reg);
	if (cur < 0) {
		mutex_unlock(&da->i2c_lock);
		return cur;
	}
	cur = (cur & ~mask) | (val & mask);
	ret = i2c_smbus_write_byte_data(da->client, reg, (u8)cur);
	mutex_unlock(&da->i2c_lock);
	return ret;
}

int fx3_da9313_set_work_mode(int mode)
{
	struct fx3_da9313_dev *da = g_da9313;
	int ret = 0;

	if (!da || !g_fx3_chg.allow_i2c_reading)
		return 0;

	mode = mode ? FX3_DA9313_MODE_AUTO : FX3_DA9313_MODE_FIXED;

	if (da->hwid == 0x60) {
		ret = da9313_update_bits(da, DA9313_REG_PVC_CTRL,
					 MAX77932_PVC_MODE_MASK,
					 mode ? MAX77932_PVC_MODE_AUTO : MAX77932_PVC_MODE_FIXED);
	} else if (da->hwid == 0x63) {
		ret = da9313_update_bits(da, MAX77938_REG_PVC_CTRL,
					 MAX77932_PVC_MODE_MASK,
					 mode ? MAX77932_PVC_MODE_AUTO : MAX77932_PVC_MODE_FIXED);
	} else {
		ret = da9313_update_bits(da, DA9313_REG_PVC_CTRL,
					 DA9313_REG_PVC_MODE_MASK,
					 mode ? DA9313_REG_PVC_MODE_AUTO : DA9313_REG_PVC_MODE_FIXED);
	}
	if (!ret)
		da->work_mode = mode;
	return ret;
}

static ssize_t da9313_work_mode_read(struct file *file, char __user *buf,
				     size_t count, loff_t *ppos)
{
	char tmp[8];
	int len;

	len = scnprintf(tmp, sizeof(tmp), "%d\n",
			g_da9313 ? g_da9313->work_mode : 1);
	return simple_read_from_buffer(buf, count, ppos, tmp, len);
}

static ssize_t da9313_work_mode_write(struct file *file, const char __user *buf,
				      size_t count, loff_t *ppos)
{
	char kbuf[8];
	int val = 1;

	if (count == 0 || count >= sizeof(kbuf))
		return -EINVAL;
	if (copy_from_user(kbuf, buf, count))
		return -EFAULT;
	kbuf[count] = '\0';
	if (kstrtoint(kbuf, 0, &val))
		return -EINVAL;
	fx3_da9313_set_work_mode(val);
	return count;
}

static const struct proc_ops da9313_work_mode_fops = {
	.proc_read = da9313_work_mode_read,
	.proc_write = da9313_work_mode_write,
	.proc_lseek = default_llseek,
};

int fx3_da9313_dump_summary(char *buf, size_t len)
{
	if (!g_da9313)
		return scnprintf(buf, len, "da9313: not bound\n");
	return scnprintf(buf, len, "da9313: bound=1 hwid=0x%02x work_mode=%d\n",
			 g_da9313->hwid, g_da9313->work_mode);
}

static int fx3_da9313_probe(struct i2c_client *client,
			    const struct i2c_device_id *id)
{
	struct fx3_da9313_dev *da;
	int reg01;

	da = devm_kzalloc(&client->dev, sizeof(*da), GFP_KERNEL);
	if (!da)
		return -ENOMEM;

	da->client = client;
	da->dev = &client->dev;
	mutex_init(&da->i2c_lock);
	i2c_set_clientdata(client, da);

	reg01 = i2c_smbus_read_byte_data(client, DA9313_REG_HWID);
	if (reg01 < 0) {
		dev_err(&client->dev, "da9313 I2C probe read failed: %d\n", reg01);
		return reg01;
	}
	da->hwid = reg01;
	da->work_mode = FX3_DA9313_MODE_AUTO;

	g_da9313 = da;
	g_fx3_chg.da9313_ready = true;
	fx3_da9313_set_work_mode(FX3_DA9313_MODE_AUTO);

	da->proc_dir = proc_mkdir("da9313", NULL);
	if (da->proc_dir)
		da->proc_mode = proc_create_data("work_mode", 0644,
						 da->proc_dir,
						 &da9313_work_mode_fops, da);

	dev_info(&client->dev, "da9313 probed cleanly (hwid=0x%02x, mode=AUTO)\n",
		 da->hwid);
	return 0;
}

static int fx3_da9313_remove(struct i2c_client *client)
{
	if (g_da9313) {
		proc_remove(g_da9313->proc_mode);
		proc_remove(g_da9313->proc_dir);
	}
	g_fx3_chg.da9313_ready = false;
	g_da9313 = NULL;
	return 0;
}

static const struct of_device_id fx3_da9313_of_match[] = {
	{ .compatible = "oplus,da9313-divider" },
	{ }
};
MODULE_DEVICE_TABLE(of, fx3_da9313_of_match);

static const struct i2c_device_id fx3_da9313_id[] = {
	{ "da9313-divider", 0 },
	{ }
};
MODULE_DEVICE_TABLE(i2c, fx3_da9313_id);

static struct i2c_driver fx3_da9313_driver = {
	.driver = {
		.name = "fx3-da9313-divider",
		.of_match_table = fx3_da9313_of_match,
	},
	.probe = fx3_da9313_probe,
	.remove = fx3_da9313_remove,
	.id_table = fx3_da9313_id,
};

int fx3_mp2650_init(void)
{
	return i2c_add_driver(&fx3_mp2650_driver);
}

void fx3_mp2650_exit(void)
{
	i2c_del_driver(&fx3_mp2650_driver);
}

int fx3_da9313_init(void)
{
	return i2c_add_driver(&fx3_da9313_driver);
}

void fx3_da9313_exit(void)
{
	i2c_del_driver(&fx3_da9313_driver);
}

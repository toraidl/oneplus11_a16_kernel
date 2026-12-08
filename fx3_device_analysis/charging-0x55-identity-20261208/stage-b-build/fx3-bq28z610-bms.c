// SPDX-License-Identifier: GPL-2.0-only
/*
 * Read-only BQ28Z610/BQ27541-family external gauge bridge for the Find X3
 * 5.15 SMB5 consumer.  This module deliberately implements no charging
 * policy, no calibration, no unseal/configuration writes, and no second
 * battery power_supply.  It publishes measured telemetry as IIO channels
 * consumed by the existing qcom,qpnp-smb5 battery owner and as a minimal
 * notifier-only "bms" power_supply.
 */
#include <linux/bitops.h>
#include <linux/delay.h>
#include <linux/device.h>
#include <linux/err.h>
#include <linux/i2c.h>
#include <linux/jiffies.h>
#include <linux/ktime.h>
#include <linux/soc/qcom/smem.h>
#include <linux/sysfs.h>
#include <linux/iio/iio.h>
#include <linux/mfd/syscon.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/of.h>
#include <linux/power_supply.h>
#include <linux/regmap.h>
#include <linux/slab.h>
#include <linux/types.h>
#include <linux/workqueue.h>

#define BQ_REG_CNTL		0x00
#define BQ_REG_TEMP		0x06
#define BQ_REG_VOLT		0x08
#define BQ_REG_FLAGS		0x0a
#define BQ_REG_RM		0x10
#define BQ_REG_FCC		0x12
#define BQ_REG_AI		0x14
#define BQ_REG_TTE		0x16
#define BQ_REG_TTF		0x18
#define BQ_REG_CC		0x2a
#define BQ_REG_SOC		0x2c

#define BQ_CTRL_DEVICE_TYPE	0x0001
#define BQ_DEVICE_TYPE_BQ28Z610	0xffa5
#define BQ_DEVICE_TYPE_BQ27541	0x0541
#define BQ_DEVICE_TYPE_ZY0603	0xa5ff
#define TENTH_K_TO_TENTH_C	(-2731)

#define FX3_GCC_QUP2_VOTE_REG		0x52010
#define FX3_GCC_QUP2_SE2_GATES		(BIT(6) | BIT(2) | BIT(1))
#define FX3_GCC_QUP2_SE2_STATUS		0x1e26c
#define FX3_GCC_QUP2_SE2_RCG		0x1e270
#define FX3_GCC_QUP2_SE2_RCG_CFG	0x1e274
#define FX3_GCC_CMD_UPDATE		BIT(0)
#define FX3_GCC_CMD_ROOT_EN		BIT(1)
#define FX3_GCC_CFG_MASK		((BIT(5) - 1) | (0x7 << 8) | (0x3 << 12) | BIT(20))
#define FX3_GCC_CFG_19P2M		(BIT(0) | BIT(20))
#define FX3_GCC_BRANCH_CLK_OFF		BIT(31)

static int fx3_bms_enable_qupv3_2_se2_clocks(struct device *dev)
{
	struct regmap *gcc;
	unsigned int val, status;
	int ret, i, vote_ret;

	gcc = syscon_regmap_lookup_by_compatible("qcom,gcc-sm8250");
	if (IS_ERR(gcc)) {
		ret = PTR_ERR(gcc);
		dev_warn(dev, "gcc syscon unavailable: %d\n", ret);
		return ret;
	}

	ret = regmap_read(gcc, FX3_GCC_QUP2_VOTE_REG, &val);
	if (!ret)
		dev_info(dev, "gcc qup2 vote reg before: 0x%08x\n", val);

	ret = regmap_update_bits(gcc, FX3_GCC_QUP2_SE2_RCG_CFG,
				 FX3_GCC_CFG_MASK, FX3_GCC_CFG_19P2M);
	if (!ret)
		ret = regmap_update_bits(gcc, FX3_GCC_QUP2_SE2_RCG,
					 FX3_GCC_CMD_UPDATE, FX3_GCC_CMD_UPDATE);
	for (i = 0; !ret && i < 500; i++) {
		ret = regmap_read(gcc, FX3_GCC_QUP2_SE2_RCG, &val);
		if (ret || !(val & FX3_GCC_CMD_UPDATE))
			break;
		udelay(1);
	}
	if (!ret)
		ret = regmap_update_bits(gcc, FX3_GCC_QUP2_SE2_RCG,
					 FX3_GCC_CMD_ROOT_EN, FX3_GCC_CMD_ROOT_EN);
	if (ret) {
		dev_warn(dev, "failed to configure QUPv3 SE2 clock source: %d\n", ret);
		return ret;
	}

	vote_ret = regmap_update_bits(gcc, FX3_GCC_QUP2_VOTE_REG,
				      FX3_GCC_QUP2_SE2_GATES,
				      FX3_GCC_QUP2_SE2_GATES);
	if (vote_ret) {
		dev_warn(dev, "failed to vote QUPv3 wrapper-2 gates: %d\n", vote_ret);
		return vote_ret;
	}

	status = FX3_GCC_BRANCH_CLK_OFF;
	for (i = 0; i < 500; i++) {
		ret = regmap_read(gcc, FX3_GCC_QUP2_SE2_STATUS, &status);
		if (ret || !(status & FX3_GCC_BRANCH_CLK_OFF))
			break;
		udelay(10);
	}

	if (!regmap_read(gcc, FX3_GCC_QUP2_VOTE_REG, &val))
		dev_info(dev, "gcc qup2 vote reg after: 0x%08x\n", val);
	if (!regmap_read(gcc, FX3_GCC_QUP2_SE2_RCG, &val))
		dev_info(dev, "gcc qup2 se2 rcg cmd: 0x%08x\n", val);
	if (!regmap_read(gcc, FX3_GCC_QUP2_SE2_RCG_CFG, &val))
		dev_info(dev, "gcc qup2 se2 rcg cfg: 0x%08x\n", val);
	dev_info(dev, "gcc qup2 se2 status: 0x%08x (%s)\n", status,
		 (status & FX3_GCC_BRANCH_CLK_OFF) ? "gated" : "running");

	if (ret)
		return ret;
	return (status & FX3_GCC_BRANCH_CLK_OFF) ? -EIO : 0;
}

enum fx3_bms_channel {
	FX3_DEBUG_BATTERY,
	FX3_CAPACITY,
	FX3_REAL_CAPACITY,
	FX3_CC_SOC,
	FX3_CURRENT_NOW,
	FX3_VOLTAGE_NOW,
	FX3_VOLTAGE_MAX,
	FX3_CHARGE_FULL,
	FX3_RESISTANCE_ID,
	FX3_TEMP,
	FX3_CHARGE_COUNTER,
	FX3_CYCLE_COUNT,
	FX3_CHARGE_FULL_DESIGN,
	FX3_TIME_TO_FULL_NOW,
	FX3_MAX_CHANNELS,
};

struct fx3_bms {
	struct i2c_client *client;
	struct device *dev;
	struct mutex lock;
	struct iio_dev *indio;
	struct power_supply *bms_psy;
	bool authenticated;
	bool identity_valid;
	u16 device_type;
	unsigned long probe_identity_jiffies;
	int soc;
	int real_soc;
	int current_ua;
	int voltage_uv;
	int temp_decic;
	int rm_uah;
	int fcc_uah;
	int cycles;
	int ttf_s;
	int tte_s;
	u16 flags;
};

#define FX3_CHAN(_idx, _name, _type) \
	[FX3_##_idx] = { \
		.type = (_type), \
		.channel = FX3_##_idx, \
		.indexed = 1, \
		.info_mask_separate = BIT(IIO_CHAN_INFO_PROCESSED), \
		.datasheet_name = (_name), \
	}

static const struct iio_chan_spec fx3_bms_channels[] = {
	FX3_CHAN(DEBUG_BATTERY, "debug_battery", IIO_INDEX),
	FX3_CHAN(CAPACITY, "capacity", IIO_ENERGY),
	FX3_CHAN(REAL_CAPACITY, "real_capacity", IIO_ENERGY),
	FX3_CHAN(CC_SOC, "cc_soc", IIO_ENERGY),
	FX3_CHAN(CURRENT_NOW, "current_now", IIO_CURRENT),
	FX3_CHAN(VOLTAGE_NOW, "voltage_now", IIO_VOLTAGE),
	FX3_CHAN(VOLTAGE_MAX, "voltage_max", IIO_VOLTAGE),
	FX3_CHAN(CHARGE_FULL, "charge_full", IIO_ENERGY),
	FX3_CHAN(RESISTANCE_ID, "resistance_id", IIO_RESISTANCE),
	FX3_CHAN(TEMP, "temp", IIO_TEMP),
	FX3_CHAN(CHARGE_COUNTER, "charge_counter", IIO_ENERGY),
	FX3_CHAN(CYCLE_COUNT, "cycle_count", IIO_COUNT),
	FX3_CHAN(CHARGE_FULL_DESIGN, "charge_full_design", IIO_ENERGY),
	FX3_CHAN(TIME_TO_FULL_NOW, "time_to_full_now", IIO_TIMESTAMP),
};

static int fx3_bq_read_word(struct fx3_bms *chip, u8 reg, int *val)
{
	struct i2c_client *client = chip->client;
	u8 tx[1] = { reg };
	u8 rx[2];
	struct i2c_msg msgs[2] = {
		{ .addr = client->addr, .flags = 0, .len = 1, .buf = tx },
		{ .addr = client->addr, .flags = I2C_M_RD, .len = 2, .buf = rx },
	};
	int rc;

	rc = i2c_transfer(client->adapter, msgs, 2);
	if (rc == 2) {
		*val = rx[0] | (rx[1] << 8);
		return 0;
	}
	return rc < 0 ? rc : -EIO;
}

/* Discovery-only CONTROL readback.  No unseal/config/calibration command is
 * ever issued by this driver; the only write is the standardized read-only
 * DEVICE_TYPE selector at CONTROL, needed to establish genuine pack identity.
 */
static int fx3_bq_read_device_type(struct fx3_bms *chip, int *val)
{
	struct i2c_client *client = chip->client;
	u8 tx[3] = { BQ_REG_CNTL, BQ_CTRL_DEVICE_TYPE & 0xff,
		BQ_CTRL_DEVICE_TYPE >> 8 };
	struct i2c_msg msg = { .addr = client->addr, .flags = 0, .len = 3, .buf = tx };
	int rc;

	rc = i2c_transfer(client->adapter, &msg, 1);
	if (rc != 1)
		return rc < 0 ? rc : -EIO;
	usleep_range(1000, 2000);
	return fx3_bq_read_word(chip, BQ_REG_CNTL, val);
}


/*
 * Zero-new-write identity snapshot.  The CONTROL value below is only a
 * readback of the DEVICE_TYPE selection already made during probe; this show
 * method deliberately does not write a new CONTROL or ManufacturerAccess
 * selector.  All other reads are direct standard telemetry commands.
 */
enum fx3_ident_index {
	FX3_IDENT_TEMP,
	FX3_IDENT_VOLT,
	FX3_IDENT_FLAGS,
	FX3_IDENT_RM,
	FX3_IDENT_FCC,
	FX3_IDENT_AI,
	FX3_IDENT_TTE,
	FX3_IDENT_TTF,
	FX3_IDENT_CC,
	FX3_IDENT_SOC,
	FX3_IDENT_NR,
};

struct fx3_ident_reg {
	u8 reg;
	const char *name;
};

static const struct fx3_ident_reg fx3_ident_regs[FX3_IDENT_NR] = {
	[FX3_IDENT_TEMP] = { BQ_REG_TEMP, "reg06_temperature" },
	[FX3_IDENT_VOLT] = { BQ_REG_VOLT, "reg08_voltage" },
	[FX3_IDENT_FLAGS] = { BQ_REG_FLAGS, "reg0a_flags" },
	[FX3_IDENT_RM] = { BQ_REG_RM, "reg10_remaining_capacity" },
	[FX3_IDENT_FCC] = { BQ_REG_FCC, "reg12_full_charge_capacity" },
	[FX3_IDENT_AI] = { BQ_REG_AI, "reg14_average_current" },
	[FX3_IDENT_TTE] = { BQ_REG_TTE, "reg16_time_to_empty" },
	[FX3_IDENT_TTF] = { BQ_REG_TTF, "reg18_time_to_full" },
	[FX3_IDENT_CC] = { BQ_REG_CC, "reg2a_cycle_count" },
	[FX3_IDENT_SOC] = { BQ_REG_SOC, "reg2c_state_of_charge" },
};

#define FX3_SMEM_BATTERY_AUTH_ITEM	418
#define FX3_AUTH_RESULT_LEN		44
#define FX3_AUTH_MSG_OFF		4
#define FX3_AUTH_RCV_OFF		24
#define FX3_AUTH_MSG_LEN		20
#define FX3_AUTH_K0_OFF			0
#define FX3_AUTH_K1_OFF			44
#define FX3_AUTH_WLS_OFF		88
#define FX3_AUTH_K2_OFF			104
#define FX3_AUTH_BLOCK_LEN		148

static bool fx3_mem_nonzero(const u8 *p, size_t len)
{
	while (len--)
		if (*p++)
			return true;
	return false;
}

static void fx3_auth_smem_summary(char *buf, ssize_t *off)
{
	size_t size = 0, avail;
	void *mem;
	const u8 *p;
	int rc = 0;
	int k0_result = 0, k1_result = 0, k2_result = 0;
	bool k0_msg = false, k0_rcv = false, k1_msg = false, k1_rcv = false;
	bool k2_msg = false, k2_rcv = false, wls = false;
	bool truncated = false;

	mem = qcom_smem_get(QCOM_SMEM_HOST_ANY, FX3_SMEM_BATTERY_AUTH_ITEM, &size);
	if (IS_ERR(mem)) {
		rc = PTR_ERR(mem);
		*off += sysfs_emit_at(buf, *off, "auth_smem_rc=%d\n", rc);
		return;
	}

	avail = size;
	if (avail < FX3_AUTH_BLOCK_LEN)
		truncated = true;
	else
		avail = FX3_AUTH_BLOCK_LEN;
	p = mem;
	if (avail >= FX3_AUTH_K0_OFF + FX3_AUTH_RESULT_LEN) {
		memcpy(&k0_result, p + FX3_AUTH_K0_OFF, sizeof(k0_result));
		k0_msg = fx3_mem_nonzero(p + FX3_AUTH_K0_OFF + FX3_AUTH_MSG_OFF, FX3_AUTH_MSG_LEN);
		k0_rcv = fx3_mem_nonzero(p + FX3_AUTH_K0_OFF + FX3_AUTH_RCV_OFF, FX3_AUTH_MSG_LEN);
	}
	if (avail >= FX3_AUTH_K1_OFF + FX3_AUTH_RESULT_LEN) {
		memcpy(&k1_result, p + FX3_AUTH_K1_OFF, sizeof(k1_result));
		k1_msg = fx3_mem_nonzero(p + FX3_AUTH_K1_OFF + FX3_AUTH_MSG_OFF, FX3_AUTH_MSG_LEN);
		k1_rcv = fx3_mem_nonzero(p + FX3_AUTH_K1_OFF + FX3_AUTH_RCV_OFF, FX3_AUTH_MSG_LEN);
	}
	if (avail >= FX3_AUTH_K2_OFF + FX3_AUTH_RESULT_LEN) {
		memcpy(&k2_result, p + FX3_AUTH_K2_OFF, sizeof(k2_result));
		k2_msg = fx3_mem_nonzero(p + FX3_AUTH_K2_OFF + FX3_AUTH_MSG_OFF, FX3_AUTH_MSG_LEN);
		k2_rcv = fx3_mem_nonzero(p + FX3_AUTH_K2_OFF + FX3_AUTH_RCV_OFF, FX3_AUTH_MSG_LEN);
	}
	if (avail >= FX3_AUTH_WLS_OFF + 16)
		wls = fx3_mem_nonzero(p + FX3_AUTH_WLS_OFF, 16);

	*off += sysfs_emit_at(buf, *off,
		"auth_smem_rc=%d\n"
		"auth_smem_size=%zu\n"
		"auth_smem_truncated=%u\n"
		"auth_smem_scope=boot_handoff_not_fresh_proof\n"
		"auth_k0_result=%d\nauth_k0_msg_nonzero=%u\nauth_k0_rcv_nonzero=%u\n"
		"auth_k1_result=%d\nauth_k1_msg_nonzero=%u\nauth_k1_rcv_nonzero=%u\n"
		"auth_k2_result=%d\nauth_k2_msg_nonzero=%u\nauth_k2_rcv_nonzero=%u\n"
		"auth_wls_nonzero=%u\n",
		rc, size, truncated, k0_result, k0_msg, k0_rcv,
		k1_result, k1_msg, k1_rcv, k2_result, k2_msg, k2_rcv, wls);
}

static ssize_t identity_snapshot_show(struct device *dev,
		struct device_attribute *attr, char *buf)
{
	struct fx3_bms *chip = dev_get_drvdata(dev);
	int vals[FX3_IDENT_NR] = { 0 };
	int rcs[FX3_IDENT_NR] = { 0 };
	int control = 0, control_rc, errors = 0, i;
	u64 start_ns, end_ns;
	ssize_t off = 0;

	mutex_lock(&chip->lock);
	start_ns = ktime_get_boottime_ns();
	control_rc = fx3_bq_read_word(chip, BQ_REG_CNTL, &control);
	for (i = 0; i < FX3_IDENT_NR; i++)
		rcs[i] = fx3_bq_read_word(chip, fx3_ident_regs[i].reg, &vals[i]);
	end_ns = ktime_get_boottime_ns();
	mutex_unlock(&chip->lock);

	if (control_rc)
		errors++;
	for (i = 0; i < FX3_IDENT_NR; i++)
		if (rcs[i])
			errors++;

	off += sysfs_emit_at(buf, off,
		"format_version=1\n"
		"read_scope=owner_direct_standard_commands_zero_new_write\n"
		"boottime_ns_start=%llu\n"
		"boottime_ns_end=%llu\n"
		"sequence_duration_ns=%llu\n"
		"probe_device_type=0x%04x\n"
		"probe_identity_valid=%u\n"
		"probe_identity_age_ms=%u\n",
		start_ns, end_ns, end_ns - start_ns, chip->device_type,
		chip->identity_valid,
		chip->probe_identity_jiffies ?
			jiffies_to_msecs(jiffies - chip->probe_identity_jiffies) : 0);
	off += sysfs_emit_at(buf, off, "control_live_rc=%d\n", control_rc);
	if (!control_rc)
		off += sysfs_emit_at(buf, off,
			"control_live=0x%04x\n"
			"control_live_semantics=sticky_last_selected_control_readback\n",
			control);
	else
		off += sysfs_emit_at(buf, off, "control_live=INVALID_READ_FAILED\n");

	for (i = 0; i < FX3_IDENT_NR; i++) {
		off += sysfs_emit_at(buf, off, "%s_rc=%d\n",
			fx3_ident_regs[i].name, rcs[i]);
		if (!rcs[i])
			off += sysfs_emit_at(buf, off, "%s_raw=%d\n",
				fx3_ident_regs[i].name, vals[i]);
		else
			off += sysfs_emit_at(buf, off, "%s_raw=INVALID_READ_FAILED\n",
				fx3_ident_regs[i].name);
	}

	if (!rcs[FX3_IDENT_TEMP])
		off += sysfs_emit_at(buf, off, "temperature_deci_c=%d\n",
			vals[FX3_IDENT_TEMP] + TENTH_K_TO_TENTH_C);
	if (!rcs[FX3_IDENT_VOLT])
		off += sysfs_emit_at(buf, off, "voltage_uv=%d\n",
			vals[FX3_IDENT_VOLT] * 1000);
	if (!rcs[FX3_IDENT_RM])
		off += sysfs_emit_at(buf, off, "remaining_capacity_uah=%d\n",
			vals[FX3_IDENT_RM] * 1000);
	if (!rcs[FX3_IDENT_FCC])
		off += sysfs_emit_at(buf, off, "full_charge_capacity_uah=%d\n",
			vals[FX3_IDENT_FCC] * 1000);
	if (!rcs[FX3_IDENT_AI])
		off += sysfs_emit_at(buf, off,
			"current_ua_positive_discharge=%d\n",
			-(int)(s16)vals[FX3_IDENT_AI] * 1000);
	if (!rcs[FX3_IDENT_TTE])
		off += sysfs_emit_at(buf, off, "time_to_empty_s=%d\n",
			vals[FX3_IDENT_TTE] * 60);
	if (!rcs[FX3_IDENT_TTF])
		off += sysfs_emit_at(buf, off, "time_to_full_s=%d\n",
			vals[FX3_IDENT_TTF] * 60);

	off += sysfs_emit_at(buf, off,
		"fw_version=UNAVAILABLE_ZERO_WRITE_POLICY\n"
		"chemistry=UNAVAILABLE_ZERO_WRITE_POLICY\n"
		"design_capacity=UNAVAILABLE_ZERO_WRITE_POLICY\n"
		"serial_number=UNAVAILABLE_ZERO_WRITE_POLICY\n"
		"errors=%d\n", errors);
	fx3_auth_smem_summary(buf, &off);
	return off;
}
static DEVICE_ATTR_RO(identity_snapshot);

static struct attribute *fx3_bms_attrs[] = {
	&dev_attr_identity_snapshot.attr,
	NULL,
};
ATTRIBUTE_GROUPS(fx3_bms);

static bool fx3_valid_soc(int soc)
{
	return soc >= 0 && soc <= 100;
}

static bool fx3_valid_temp(int temp)
{
	return temp > -500 && temp < 1000;
}

static bool fx3_valid_voltage(int uv)
{
	return uv >= 2500000 && uv <= 9500000;
}

static int fx3_bms_refresh_locked(struct fx3_bms *chip)
{
	int val, rc, errors = 0;

	rc = fx3_bq_read_word(chip, BQ_REG_SOC, &val);
	if (!rc && fx3_valid_soc(val)) {
		chip->soc = val;
		chip->real_soc = val;
	} else {
		errors++;
	}

	rc = fx3_bq_read_word(chip, BQ_REG_VOLT, &val);
	if (!rc && fx3_valid_voltage(val * 1000))
		chip->voltage_uv = val * 1000;
	else
		errors++;

	rc = fx3_bq_read_word(chip, BQ_REG_AI, &val);
	if (!rc) {
		s16 ma = (s16)val;
		/* Donor OPLUS convention: expose discharge-positive microamps. */
		chip->current_ua = -(int)ma * 1000;
	} else {
		errors++;
	}

	rc = fx3_bq_read_word(chip, BQ_REG_TEMP, &val);
	if (!rc && fx3_valid_temp(val + TENTH_K_TO_TENTH_C))
		chip->temp_decic = val + TENTH_K_TO_TENTH_C;
	else
		errors++;

	rc = fx3_bq_read_word(chip, BQ_REG_RM, &val);
	if (!rc)
		chip->rm_uah = val * 1000;
	else
		errors++;

	rc = fx3_bq_read_word(chip, BQ_REG_FCC, &val);
	if (!rc)
		chip->fcc_uah = val * 1000;
	else
		errors++;

	rc = fx3_bq_read_word(chip, BQ_REG_CC, &val);
	if (!rc)
		chip->cycles = val;

	rc = fx3_bq_read_word(chip, BQ_REG_TTF, &val);
	if (!rc)
		chip->ttf_s = val * 60;

	rc = fx3_bq_read_word(chip, BQ_REG_TTE, &val);
	if (!rc)
		chip->tte_s = val * 60;

	rc = fx3_bq_read_word(chip, BQ_REG_FLAGS, &val);
	if (!rc)
		chip->flags = val;

	return errors ? -EIO : 0;
}

static int fx3_bms_read_channel(struct fx3_bms *chip, int chan, int *val)
{
	int rc;

	mutex_lock(&chip->lock);
	rc = fx3_bms_refresh_locked(chip);
	if (rc && chan != FX3_DEBUG_BATTERY) {
		mutex_unlock(&chip->lock);
		return rc;
	}

	switch (chan) {
	case FX3_DEBUG_BATTERY:
		*val = 0;
		break;
	case FX3_CAPACITY:
		if (!fx3_valid_soc(chip->soc)) { rc = -ENODATA; break; }
		*val = chip->soc;
		break;
	case FX3_REAL_CAPACITY:
		if (!fx3_valid_soc(chip->real_soc)) { rc = -ENODATA; break; }
		*val = chip->real_soc;
		break;
	case FX3_CC_SOC:
		rc = -ENODATA;
		break;
	case FX3_CURRENT_NOW:
		*val = chip->current_ua;
		break;
	case FX3_VOLTAGE_NOW:
		if (!fx3_valid_voltage(chip->voltage_uv)) { rc = -ENODATA; break; }
		*val = chip->voltage_uv;
		break;
	case FX3_VOLTAGE_MAX:
		rc = -ENODATA;
		break;
	case FX3_CHARGE_FULL:
		if (chip->fcc_uah <= 0) { rc = -ENODATA; break; }
		*val = chip->fcc_uah;
		break;
	case FX3_RESISTANCE_ID:
		rc = -ENODATA;
		break;
	case FX3_TEMP:
		if (!fx3_valid_temp(chip->temp_decic)) { rc = -ENODATA; break; }
		*val = chip->temp_decic;
		break;
	case FX3_CHARGE_COUNTER:
		if (chip->rm_uah < 0) { rc = -ENODATA; break; }
		*val = chip->rm_uah;
		break;
	case FX3_CYCLE_COUNT:
		if (chip->cycles < 0) { rc = -ENODATA; break; }
		*val = chip->cycles;
		break;
	case FX3_CHARGE_FULL_DESIGN:
		rc = -ENODATA;
		break;
	case FX3_TIME_TO_FULL_NOW:
		if (chip->ttf_s < 0) { rc = -ENODATA; break; }
		*val = chip->ttf_s;
		break;
	default:
		rc = -EINVAL;
		break;
	}
	mutex_unlock(&chip->lock);
	return rc;
}

static int fx3_bms_iio_read_raw(struct iio_dev *indio_dev,
		struct iio_chan_spec const *chan, int *val1, int *val2, long mask)
{
	struct fx3_bms *chip = iio_priv(indio_dev);
	int rc;

	if (mask != IIO_CHAN_INFO_PROCESSED)
		return -EINVAL;
	rc = fx3_bms_read_channel(chip, chan->channel, val1);
	return rc < 0 ? rc : IIO_VAL_INT;
}

static const struct iio_info fx3_bms_iio_info = {
	.read_raw = fx3_bms_iio_read_raw,
};

static int fx3_bms_psy_get_property(struct power_supply *psy,
		enum power_supply_property psp, union power_supply_propval *pval)
{
	struct fx3_bms *chip = power_supply_get_drvdata(psy);
	int chan, rc;

	switch (psp) {
	case POWER_SUPPLY_PROP_TYPE:
		pval->intval = POWER_SUPPLY_TYPE_MAINS;
		return 0;
	case POWER_SUPPLY_PROP_CAPACITY:
		chan = FX3_CAPACITY;
		break;
	case POWER_SUPPLY_PROP_VOLTAGE_NOW:
		chan = FX3_VOLTAGE_NOW;
		break;
	case POWER_SUPPLY_PROP_CURRENT_NOW:
		chan = FX3_CURRENT_NOW;
		break;
	case POWER_SUPPLY_PROP_TEMP:
		chan = FX3_TEMP;
		break;
	case POWER_SUPPLY_PROP_CHARGE_COUNTER:
		chan = FX3_CHARGE_COUNTER;
		break;
	case POWER_SUPPLY_PROP_CHARGE_FULL:
		chan = FX3_CHARGE_FULL;
		break;
	case POWER_SUPPLY_PROP_CYCLE_COUNT:
		chan = FX3_CYCLE_COUNT;
		break;
	case POWER_SUPPLY_PROP_TIME_TO_FULL_NOW:
		chan = FX3_TIME_TO_FULL_NOW;
		break;
	case POWER_SUPPLY_PROP_PRESENT:
		mutex_lock(&chip->lock);
		rc = fx3_bq_read_word(chip, BQ_REG_FLAGS, &pval->intval);
		mutex_unlock(&chip->lock);
		if (rc)
			return rc;
		pval->intval = 1;
		return 0;
	default:
		return -EINVAL;
	}

	rc = fx3_bms_read_channel(chip, chan, &pval->intval);
	return rc < 0 ? -ENODATA : 0;
}

static enum power_supply_property fx3_bms_psy_props[] = {
	POWER_SUPPLY_PROP_TYPE,
	POWER_SUPPLY_PROP_CAPACITY,
	POWER_SUPPLY_PROP_VOLTAGE_NOW,
	POWER_SUPPLY_PROP_CURRENT_NOW,
	POWER_SUPPLY_PROP_TEMP,
	POWER_SUPPLY_PROP_CHARGE_COUNTER,
	POWER_SUPPLY_PROP_CHARGE_FULL,
	POWER_SUPPLY_PROP_CYCLE_COUNT,
	POWER_SUPPLY_PROP_TIME_TO_FULL_NOW,
	POWER_SUPPLY_PROP_PRESENT,
};

static const struct power_supply_desc fx3_bms_psy_desc = {
	.name = "bms",
	.type = POWER_SUPPLY_TYPE_MAINS,
	.properties = fx3_bms_psy_props,
	.num_properties = ARRAY_SIZE(fx3_bms_psy_props),
	.get_property = fx3_bms_psy_get_property,
};

static int fx3_bms_probe(struct i2c_client *client, const struct i2c_device_id *id)
{
	struct fx3_bms *chip;
	struct power_supply_config cfg = {};
	int rc, val;

	dev_info(&client->dev, "fx3 read-only gauge probe start\n");

	if (!i2c_check_functionality(client->adapter, I2C_FUNC_I2C)) {
		dev_err(&client->dev, "adapter lacks I2C functionality\n");
		return -EOPNOTSUPP;
	}

	chip = devm_kzalloc(&client->dev, sizeof(*chip), GFP_KERNEL);
	if (!chip)
		return -ENOMEM;
	chip->client = client;
	chip->dev = &client->dev;
	chip->soc = chip->real_soc = chip->cycles = -1;
	chip->ttf_s = chip->tte_s = -1;
	mutex_init(&chip->lock);
	i2c_set_clientdata(client, chip);

	rc = fx3_bms_enable_qupv3_2_se2_clocks(&client->dev);
	if (rc) {
		dev_err(&client->dev, "QUPv3 SE2 clock enable failed rc=%d\n", rc);
		return rc;
	}

	rc = fx3_bq_read_device_type(chip, &val);
	if (rc) {
		dev_err(&client->dev, "gauge identity read failed rc=%d\n", rc);
		return rc;
	}
	chip->device_type = val;
	if (val != BQ_DEVICE_TYPE_BQ28Z610 && val != BQ_DEVICE_TYPE_BQ27541 &&
	    val != BQ_DEVICE_TYPE_ZY0603) {
		dev_err(&client->dev, "unsupported gauge device type 0x%04x\n", val);
		return -ENODEV;
	}
	chip->identity_valid = true;
	chip->probe_identity_jiffies = jiffies;
	dev_info(&client->dev, "read-only external gauge online, device_type=0x%04x\n", val);

	chip->indio = devm_iio_device_alloc(&client->dev, 0);
	if (!chip->indio)
		return -ENOMEM;
	chip->indio->name = "fx3-bq28z610-bms";
	chip->indio->channels = fx3_bms_channels;
	chip->indio->num_channels = ARRAY_SIZE(fx3_bms_channels);
	chip->indio->info = &fx3_bms_iio_info;
	chip->indio->dev.parent = &client->dev;
	chip->indio->dev.of_node = client->dev.of_node;
	iio_device_set_drvdata(chip->indio, chip);

	rc = devm_iio_device_register(&client->dev, chip->indio);
	if (rc) {
		dev_err(&client->dev, "IIO registration failed rc=%d\n", rc);
		return rc;
	}


	cfg.drv_data = chip;
	cfg.of_node = client->dev.of_node;
	chip->bms_psy = devm_power_supply_register(&client->dev, &fx3_bms_psy_desc, &cfg);
	if (IS_ERR(chip->bms_psy)) {
		rc = PTR_ERR(chip->bms_psy);
		dev_err(&client->dev, "bms power_supply registration failed rc=%d\n", rc);
		return rc;
	}

	/* IIO is already visible at this point.  This is
	 * the notifier event that lets the pre-existing SMB5 battery owner retry
	 * its external BMS channel acquisition without adding a battery supply.
	 */
	power_supply_changed(chip->bms_psy);
	dev_info(&client->dev, "read-only bms bridge registered for SMB5 consumer\n");
	return 0;
}

static int fx3_bms_remove(struct i2c_client *client)
{
	struct fx3_bms *chip = i2c_get_clientdata(client);

	(void)chip;
	return 0;
}

static const struct of_device_id fx3_bms_of_match[] = {
	{ .compatible = "oplus,bq27541-battery" },
	{ }
};
MODULE_DEVICE_TABLE(of, fx3_bms_of_match);

static const struct i2c_device_id fx3_bms_id[] = {
	{ "bq27541-battery", 0 },
	{ "fx3-bq28z610-bms", 0 },
	{ }
};
MODULE_DEVICE_TABLE(i2c, fx3_bms_id);

static struct i2c_driver fx3_bms_driver = {
	.driver = {
		.name = "fx3-bq28z610-bms",
		.of_match_table = fx3_bms_of_match,
		.groups = fx3_bms_groups,
	},
	.probe = fx3_bms_probe,
	.remove = fx3_bms_remove,
	.id_table = fx3_bms_id,
};

struct fx3_bms_scan_ctx {
	int candidates;
	int unbound;
	int attached;
	int busy;
	int deferred;
	int errors;
};

static struct delayed_work fx3_bms_scan_work;
static int fx3_bms_scan_pass;

static int fx3_bms_scan_one(struct device *dev, void *data)
{
	struct fx3_bms_scan_ctx *ctx = data;
	struct i2c_client *client;
	const struct i2c_device_id *iid;
	bool ofm;
	int rc;

	if (dev->type != &i2c_client_type)
		return 0;
	client = to_i2c_client(dev);
	ofm = dev->of_node && of_device_is_compatible(dev->of_node, fx3_bms_of_match[0].compatible);
	iid = i2c_match_id(fx3_bms_driver.id_table, client);
	if (!ofm && !iid)
		return 0;

	ctx->candidates++;
	pr_info("fx3_bq28z610_bms: scan dev=%s name=%s addr=0x%02x node=%pOF driver=%s of_match=%s i2c_match=%s\n",
		dev_name(dev), client->name, client->addr, dev->of_node,
		dev->driver ? dev->driver->name : "<none>",
		ofm ? fx3_bms_of_match[0].compatible : "<none>", iid ? iid->name : "<none>");
	if (dev->driver)
		return 0;

	ctx->unbound++;
	rc = device_attach(dev);
	if (rc == 1) {
		ctx->attached++;
	} else if (!rc) {
		ctx->errors++;
	} else if (rc == -EBUSY) {
		ctx->busy++;
	} else if (rc == -EAGAIN) {
		ctx->deferred++;
	} else {
		ctx->errors++;
	}
	pr_info("fx3_bq28z610_bms: device_attach dev=%s rc=%d\n", dev_name(dev), rc);
	return 0;
}

static void fx3_bms_scan_workfn(struct work_struct *work)
{
	struct fx3_bms_scan_ctx ctx = { };

	fx3_bms_scan_pass++;
	bus_for_each_dev(&i2c_bus_type, NULL, &ctx, fx3_bms_scan_one);
	pr_info("fx3_bq28z610_bms: scan pass=%d candidates=%d unbound=%d attached=%d busy=%d deferred=%d errors=%d\n",
		fx3_bms_scan_pass, ctx.candidates, ctx.unbound, ctx.attached,
		ctx.busy, ctx.deferred, ctx.errors);
	if (fx3_bms_scan_pass < 8 && (!ctx.candidates || ctx.unbound || ctx.busy || ctx.deferred))
		schedule_delayed_work(&fx3_bms_scan_work, msecs_to_jiffies(2000));
}

static int __init fx3_bms_driver_init(void)
{
	struct fx3_bms_scan_ctx ctx = { };
	int rc;

	pr_info("fx3_bq28z610_bms: registering i2c driver probe=%ps of0=%s id0=%s\n",
		fx3_bms_driver.probe, fx3_bms_of_match[0].compatible, fx3_bms_id[0].name);
	rc = i2c_add_driver(&fx3_bms_driver);
	pr_info("fx3_bq28z610_bms: i2c_add_driver rc=%d probe=%ps of0=%s id0=%s\n",
		rc, fx3_bms_driver.probe, fx3_bms_of_match[0].compatible, fx3_bms_id[0].name);
	if (rc)
		return rc;

	fx3_bms_scan_pass = 1;
	bus_for_each_dev(&i2c_bus_type, NULL, &ctx, fx3_bms_scan_one);
	pr_info("fx3_bq28z610_bms: scan pass=%d candidates=%d unbound=%d attached=%d busy=%d deferred=%d errors=%d\n",
		fx3_bms_scan_pass, ctx.candidates, ctx.unbound, ctx.attached,
		ctx.busy, ctx.deferred, ctx.errors);
	if (!ctx.candidates || ctx.unbound || ctx.busy || ctx.deferred) {
		INIT_DELAYED_WORK(&fx3_bms_scan_work, fx3_bms_scan_workfn);
		schedule_delayed_work(&fx3_bms_scan_work, msecs_to_jiffies(2000));
	}
	return 0;
}
module_init(fx3_bms_driver_init);

static void __exit fx3_bms_driver_exit(void)
{
	cancel_delayed_work_sync(&fx3_bms_scan_work);
	i2c_del_driver(&fx3_bms_driver);
}
module_exit(fx3_bms_driver_exit);

MODULE_DESCRIPTION("Read-only BQ28Z610 telemetry bridge for Find X3 SMB5");
MODULE_AUTHOR("FX3 5.15 charging port");
MODULE_LICENSE("GPL v2");

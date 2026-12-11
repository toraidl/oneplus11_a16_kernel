#!/usr/bin/env bash
set -euo pipefail
export PATH="/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin:/usr/sbin:/sbin:$PATH"

ROOT=/home/bruce/kernel_build
FX3_CHG="$ROOT/fx3_device_analysis/bringup-20261207/fastchg-live-20261210"
WORK="$ROOT/kebab_device_analysis/boot-v55-charging-20261211"
SRC="$WORK/src"
OUT="$WORK/out"
CAP="$WORK/capture"
IN_IMG=/home/bruce/kernel_sm8250_5.15/out/kebab/boot-kebab-v54-pure.img
OUT_IMG=/home/bruce/kernel_sm8250_5.15/out/kebab/boot-kebab-v55-pure.img

rm -rf "$SRC"
mkdir -p "$SRC/include" "$SRC/oplus_smb5" "$SRC/oplus_fastchg" "$OUT" "$CAP"

echo "=== 1. Stage SM8250-universal charging sources (DT-adaptive, zero board #ifdef) ==="
cp "$FX3_CHG/include/oplus_bms_api.h" "$SRC/include/"
cp "$FX3_CHG/boot-pack/oplus_bq28z610_bms.ko" "$OUT/oplus_bq28z610_bms.ko"
cp "$FX3_CHG/oplus_bq28z610_bms/Module.symvers" "$WORK/bms.symvers"

# Copy clean source files (no stale build artifacts)
cp "$FX3_CHG/oplus_smb5/"*.c "$FX3_CHG/oplus_smb5/"*.h "$FX3_CHG/oplus_smb5/Kbuild" "$SRC/oplus_smb5/"
rm -f "$SRC/oplus_smb5/"*.mod.c
cp "$FX3_CHG/oplus_fastchg/"*.c "$FX3_CHG/oplus_fastchg/"*.h "$SRC/oplus_fastchg/"
rm -f "$SRC/oplus_fastchg/"*.mod.c

cat > "$SRC/oplus_smb5/Kbuild" << EOF
obj-m := qpnp-smb5-main.o
qpnp-smb5-main-y := step-chg-jeita.o battery.o qpnp-smb5.o smb5-lib.o pmic-voter.o storm-watch.o schgm-flash.o battery-profile-loader.o smb5-iio.o smbx-get-chan.o
ccflags-y := -I$ROOT/fx3_device_analysis/review-charging-20261205/impl/smb5-path1/vendor-include -I\$(src)/../include
EOF

cat > "$SRC/oplus_fastchg/Kbuild" << EOF
ccflags-y += -Wall -Werror -I\$(src)/../include
obj-m := oplus_fastchg.o
oplus_fastchg-y := oplus_fastchg_core.o oplus_mp2650.o oplus_vooc_rk826.o
EOF

echo "=== 2. Patch qpnp-smb5.c: universal SM8250 soc:discrete_charger parent for stock SELinux genfscon ==="
python3 - "$SRC/oplus_smb5/qpnp-smb5.c" << 'EOF'
from pathlib import Path
import sys

p = Path(sys.argv[1])
text = p.read_text()

inc_old = "#include <linux/of_device.h>\n"
inc_new = "#include <linux/of_device.h>\n#include <linux/of_platform.h>\n#include <linux/slab.h>\n"
assert inc_old in text, "of_device.h include not found"
text = text.replace(inc_old, inc_new, 1)

struct_old = """struct smb5 {
\tstruct smb_charger\tchg;"""
struct_new = """struct smb5 {
\tstruct smb_charger\tchg;
\tstruct device\t\t*psy_parent;"""
assert struct_old in text, "struct smb5 not found"
text = text.replace(struct_old, struct_new, 1)

helper = """
static bool use_discrete_charger_parent = true;
module_param(use_discrete_charger_parent, bool, 0644);
MODULE_PARM_DESC(use_discrete_charger_parent,
\t\t "Parent battery/usb/pc_port supplies under /soc/soc:discrete_charger for stock SM8250 SELinux genfscon");

struct smb5_discrete_ctx {
\tstruct platform_device *pdev;
\tstruct device *soc_dev;
};

static void smb5_discrete_pdev_release(void *data)
{
\tstruct smb5_discrete_ctx *ctx = data;

\tif (ctx->pdev)
\t\tplatform_device_unregister(ctx->pdev);
\tif (ctx->soc_dev)
\t\tput_device(ctx->soc_dev);
\tkfree(ctx);
}

static void smb5_psy_unregister_action(void *data)
{
\tstruct power_supply *psy = data;

\tif (!IS_ERR_OR_NULL(psy))
\t\tpower_supply_unregister(psy);
}

static struct device *smb5_get_psy_parent(struct smb5 *chip)
{
\tstruct smb_charger *chg = &chip->chg;
\tstruct device_node *soc_np;
\tstruct platform_device *soc_pdev, *dpdev;
\tstruct smb5_discrete_ctx *ctx;
\tint rc;

\tif (chip->psy_parent)
\t\treturn chip->psy_parent;

\tchip->psy_parent = chg->dev;
\tif (!use_discrete_charger_parent)
\t\treturn chip->psy_parent;

\tsoc_np = of_find_node_by_path("/soc");
\tif (!soc_np)
\t\treturn chip->psy_parent;

\tsoc_pdev = of_find_device_by_node(soc_np);
\tof_node_put(soc_np);
\tif (!soc_pdev)
\t\treturn chip->psy_parent;

\tdpdev = platform_device_alloc("soc:discrete_charger", PLATFORM_DEVID_NONE);
\tif (!dpdev) {
\t\tput_device(&soc_pdev->dev);
\t\treturn chip->psy_parent;
\t}

\tdpdev->dev.parent = &soc_pdev->dev;
\trc = platform_device_add(dpdev);
\tif (rc) {
\t\tdev_warn(chg->dev, "smb5: soc:discrete_charger parent unavailable (%d), using chg->dev\\n", rc);
\t\tplatform_device_put(dpdev);
\t\tput_device(&soc_pdev->dev);
\t\treturn chip->psy_parent;
\t}

\tctx = kzalloc(sizeof(*ctx), GFP_KERNEL);
\tif (!ctx) {
\t\tplatform_device_unregister(dpdev);
\t\tput_device(&soc_pdev->dev);
\t\treturn chip->psy_parent;
\t}
\tctx->pdev = dpdev;
\tctx->soc_dev = &soc_pdev->dev;

\trc = devm_add_action_or_reset(chg->dev, smb5_discrete_pdev_release, ctx);
\tif (rc)
\t\treturn chip->psy_parent;

\tchip->psy_parent = &dpdev->dev;
\tdev_info(chg->dev, "smb5: parenting battery/usb/pc_port under /devices/platform/soc/soc:discrete_charger\\n");
\treturn chip->psy_parent;
}

static struct power_supply *smb5_register_psy(struct smb5 *chip,
\t\t\t\t\t      const struct power_supply_desc *desc,
\t\t\t\t\t      const struct power_supply_config *cfg)
{
\tstruct device *parent = smb5_get_psy_parent(chip);
\tstruct power_supply *psy;
\tint rc;

\tif (parent == chip->chg.dev)
\t\treturn devm_power_supply_register(chip->chg.dev, desc, cfg);

\tpsy = power_supply_register(parent, desc, cfg);
\tif (IS_ERR(psy))
\t\treturn psy;

\trc = devm_add_action_or_reset(chip->chg.dev, smb5_psy_unregister_action, psy);
\tif (rc)
\t\treturn ERR_PTR(rc);

\treturn psy;
}

static int smb5_init_usb_psy(struct smb5 *chip)"""

anchor = "static int smb5_init_usb_psy(struct smb5 *chip)"
assert anchor in text, "smb5_init_usb_psy not found"
text = text.replace(anchor, helper, 1)

for old_reg, new_reg in [
    (
        "\tchg->usb_psy = devm_power_supply_register(chg->dev,\n\t\t\t\t\t\t  &usb_psy_desc,\n\t\t\t\t\t\t  &usb_cfg);",
        "\tchg->usb_psy = smb5_register_psy(chip, &usb_psy_desc, &usb_cfg);",
    ),
    (
        "\tchg->usb_port_psy = devm_power_supply_register(chg->dev,\n\t\t\t\t\t\t  &usb_port_psy_desc,\n\t\t\t\t\t\t  &usb_port_cfg);",
        "\tchg->usb_port_psy = smb5_register_psy(chip, &usb_port_psy_desc, &usb_port_cfg);",
    ),
    (
        "\tchg->batt_psy = devm_power_supply_register(chg->dev,\n\t\t\t\t\t   &batt_psy_desc,\n\t\t\t\t\t   &batt_cfg);",
        "\tchg->batt_psy = smb5_register_psy(chip, &batt_psy_desc, &batt_cfg);",
    ),
]:
    assert old_reg in text, f"register call not found: {old_reg[:50]}"
    text = text.replace(old_reg, new_reg, 1)

p.write_text(text)
print("Patched qpnp-smb5.c cleanly!")
EOF

echo "=== 3. Patch oplus_fastchg: DT-adaptive 4-bit/7-bit RK826 + optional PVT chargerid_switch ==="
python3 - "$SRC/oplus_fastchg/oplus_vooc_rk826.c" "$SRC/oplus_fastchg/oplus_fastchg_core.c" << 'EOF'
from pathlib import Path
import sys

rk_p = Path(sys.argv[1])
core_p = Path(sys.argv[2])

rk = rk_p.read_text()

# 1. Add chargerid_switch_gpio_pvt field
old = "\tint chargerid_switch_gpio;\n"
new = "\tint chargerid_switch_gpio;\n\tint chargerid_switch_gpio_pvt;\n"
assert old in rk, "chargerid_switch_gpio field not found"
rk = rk.replace(old, new, 1)

# 2. Drive chargerid_switch_gpio_pvt in lockstep with chargerid_switch_gpio
old_sw_on = """\t\tif (gpio_is_valid(rk->chargerid_switch_gpio))
\t\t\tgpio_direction_output(rk->chargerid_switch_gpio, 1);"""
new_sw_on = """\t\tif (gpio_is_valid(rk->chargerid_switch_gpio))
\t\t\tgpio_direction_output(rk->chargerid_switch_gpio, 1);
\t\tif (gpio_is_valid(rk->chargerid_switch_gpio_pvt))
\t\t\tgpio_direction_output(rk->chargerid_switch_gpio_pvt, 1);"""
assert old_sw_on in rk, "sw_on not found"
rk = rk.replace(old_sw_on, new_sw_on, 1)

old_sw_off = """\t\tif (gpio_is_valid(rk->chargerid_switch_gpio))
\t\t\tgpio_direction_output(rk->chargerid_switch_gpio, 0);"""
new_sw_off = """\t\tif (gpio_is_valid(rk->chargerid_switch_gpio))
\t\t\tgpio_direction_output(rk->chargerid_switch_gpio, 0);
\t\tif (gpio_is_valid(rk->chargerid_switch_gpio_pvt))
\t\t\tgpio_direction_output(rk->chargerid_switch_gpio_pvt, 0);"""
assert old_sw_off in rk, "sw_off not found"
rk = rk.replace(old_sw_off, new_sw_off, 1)

# 3. Adaptive max current level for 4-bit vs 7-bit reply MCU
old_cur = """\tint lvl = rk->strategy_normal_cur; /* default 0x0c = 6500mA */
\tint cap_lvl = clamp(oplus_svooc_max_lvl, 1, 12);"""
new_cur = """\tint max_lvl = (rk->reply_bits == 7) ? 12 : 6;
\tint lvl = rk->strategy_normal_cur; /* 7-bit default 0x0c, 4-bit default 0x06 */
\tint cap_lvl = clamp(oplus_svooc_max_lvl, 1, max_lvl);"""
assert old_cur in rk, "compute_current_level header not found"
rk = rk.replace(old_cur, new_cur, 1)

old_cd = "\t\tint cd_lvl = max(1, 12 - g_oplus_chg.cool_down);"
new_cd = "\t\tint cd_lvl = max(1, max_lvl - g_oplus_chg.cool_down);"
assert old_cd in rk, "cool_down line not found"
rk = rk.replace(old_cd, new_cd, 1)

old_clamp = "\treturn clamp(lvl, 1, 12);"
new_clamp = "\treturn clamp(lvl, 1, max_lvl);"
assert old_clamp in rk, "final clamp not found"
rk = rk.replace(old_clamp, new_clamp, 1)

# 4. Adaptive 0x53 (VOOC_NOTIFY_LOW_TEMP_FULL): 7-bit sends soc/temp, 4-bit exits cleanly per 4.19
old_ltf = """\t} else if (data == VOOC_NOTIFY_LOW_TEMP_FULL) {
\t\tbool was_active = g_oplus_chg.sv_active;"""
new_ltf = """\t} else if (data == VOOC_NOTIFY_LOW_TEMP_FULL) {
\t\tif (rk->reply_bits != 7) {
\t\t\tpending_exit = true;
\t\t\texit_reason = "low_temp_full";
\t\t\tret_info = 0x02;
\t\t} else {
\t\tbool was_active = g_oplus_chg.sv_active;"""
assert old_ltf in rk, "VOOC_NOTIFY_LOW_TEMP_FULL not found"
rk = rk.replace(old_ltf, new_ltf, 1)

old_ltf_end = """\t\tif (g_oplus_chg.sv_active)
\t\t\tmod_timer(&rk->wdt_timer, jiffies + msecs_to_jiffies(RK826_WATCHDOG_MS));
\t} else if (data == VOOC_NOTIFY_NORMAL_TEMP_FULL) {"""
new_ltf_end = """\t\tif (g_oplus_chg.sv_active)
\t\t\tmod_timer(&rk->wdt_timer, jiffies + msecs_to_jiffies(RK826_WATCHDOG_MS));
\t\t}
\t} else if (data == VOOC_NOTIFY_NORMAL_TEMP_FULL) {"""
assert old_ltf_end in rk, "VOOC_NOTIFY_LOW_TEMP_FULL end not found"
rk = rk.replace(old_ltf_end, new_ltf_end, 1)

# 5. Include ver/bits in chg_diag summary
old_diag = """\treturn scnprintf(buf, len,
\t\t"rk826: bound=1 enable=%d max_lvl=%d sw_mode=%d sv_active=%d sv_ing=%d "
\t\t"adapter_id=0x%02x last_rx=0x%02x last_ret=%d irqs=%u wdt=%u\\n",
\t\toplus_enable_svooc ? 1 : 0, oplus_svooc_max_lvl, rk->switch_mode,"""
new_diag = """\treturn scnprintf(buf, len,
\t\t"rk826: bound=1 ver=%u bits=%u enable=%d max_lvl=%d sw_mode=%d sv_active=%d sv_ing=%d "
\t\t"adapter_id=0x%02x last_rx=0x%02x last_ret=%d irqs=%u wdt=%u\\n",
\t\trk->vooc_version, rk->reply_bits,
\t\toplus_enable_svooc ? 1 : 0, oplus_svooc_max_lvl, rk->switch_mode,"""
assert old_diag in rk, "dump_summary not found"
rk = rk.replace(old_diag, new_diag, 1)

# 6. DT parse: propagate -EPROBE_DEFER, wire optional chargerid_switch-gpio-pvt,
#    and derive vooc_version/strategy_normal_cur from reply_bits when DT omits them.
old_defer = """\tif (!gpio_is_valid(rk->switch1_gpio) || !gpio_is_valid(rk->reset_gpio) ||
\t    !gpio_is_valid(rk->clock_gpio) || !gpio_is_valid(rk->data_gpio)) {"""
new_defer = """\tif (rk->switch1_gpio == -EPROBE_DEFER || rk->reset_gpio == -EPROBE_DEFER ||
\t    rk->clock_gpio == -EPROBE_DEFER || rk->data_gpio == -EPROBE_DEFER)
\t\treturn -EPROBE_DEFER;

\tif (!gpio_is_valid(rk->switch1_gpio) || !gpio_is_valid(rk->reset_gpio) ||
\t    !gpio_is_valid(rk->clock_gpio) || !gpio_is_valid(rk->data_gpio)) {"""
assert old_defer in rk, "gpio_is_valid check not found"
rk = rk.replace(old_defer, new_defer, 1)

old_cid = """\trk->chargerid_switch_gpio = -EINVAL;
\t{
\t\tstruct device_node *smb5_np = of_find_compatible_node(NULL, NULL, "qcom,qpnp-smb5");

\t\tif (smb5_np) {
\t\t\trk->chargerid_switch_gpio = of_get_named_gpio(smb5_np, "qcom,chargerid_switch-gpio", 0);
\t\t\tof_node_put(smb5_np);
\t\t}
\t\tif (gpio_is_valid(rk->chargerid_switch_gpio)) {
\t\t\tint rc = devm_gpio_request_one(rk->dev, rk->chargerid_switch_gpio,
\t\t\t\t\t\t       GPIOF_OUT_INIT_LOW, "oplus_chargerid_switch");
\t\t\tif (rc) {
\t\t\t\tdev_warn(rk->dev, "rk826: chargerid_switch gpio %d request failed: %d\\n",
\t\t\t\t\t rk->chargerid_switch_gpio, rc);
\t\t\t\trk->chargerid_switch_gpio = -EINVAL;
\t\t\t} else {
\t\t\t\tdev_info(rk->dev, "rk826: wired chargerid_switch gpio=%d\\n",
\t\t\t\t\t rk->chargerid_switch_gpio);
\t\t\t}
\t\t}
\t}"""
new_cid = """\trk->chargerid_switch_gpio = -EINVAL;
\trk->chargerid_switch_gpio_pvt = -EINVAL;
\t{
\t\tstruct device_node *smb5_np = of_find_compatible_node(NULL, NULL, "qcom,qpnp-smb5");

\t\tif (smb5_np) {
\t\t\trk->chargerid_switch_gpio = of_get_named_gpio(smb5_np, "qcom,chargerid_switch-gpio", 0);
\t\t\trk->chargerid_switch_gpio_pvt = of_get_named_gpio(smb5_np, "qcom,chargerid_switch-gpio-pvt", 0);
\t\t\tof_node_put(smb5_np);
\t\t}
\t\tif (gpio_is_valid(rk->chargerid_switch_gpio)) {
\t\t\tint rc = devm_gpio_request_one(rk->dev, rk->chargerid_switch_gpio,
\t\t\t\t\t\t       GPIOF_OUT_INIT_LOW, "oplus_chargerid_switch");
\t\t\tif (rc) {
\t\t\t\tdev_warn(rk->dev, "rk826: chargerid_switch gpio %d request failed: %d\\n",
\t\t\t\t\t rk->chargerid_switch_gpio, rc);
\t\t\t\trk->chargerid_switch_gpio = -EINVAL;
\t\t\t} else {
\t\t\t\tdev_info(rk->dev, "rk826: wired chargerid_switch gpio=%d\\n",
\t\t\t\t\t rk->chargerid_switch_gpio);
\t\t\t}
\t\t}
\t\tif (gpio_is_valid(rk->chargerid_switch_gpio_pvt)) {
\t\t\tint rc = devm_gpio_request_one(rk->dev, rk->chargerid_switch_gpio_pvt,
\t\t\t\t\t\t       GPIOF_OUT_INIT_LOW, "oplus_chargerid_switch_pvt");
\t\t\tif (rc) {
\t\t\t\tdev_warn(rk->dev, "rk826: chargerid_switch_pvt gpio %d request failed: %d\\n",
\t\t\t\t\t rk->chargerid_switch_gpio_pvt, rc);
\t\t\t\trk->chargerid_switch_gpio_pvt = -EINVAL;
\t\t\t} else {
\t\t\t\tdev_info(rk->dev, "rk826: wired chargerid_switch_pvt gpio=%d\\n",
\t\t\t\t\t rk->chargerid_switch_gpio_pvt);
\t\t\t}
\t\t}
\t}"""
assert old_cid in rk, "chargerid block not found"
rk = rk.replace(old_cid, new_cid, 1)

old_dt_ver = """\tif (of_property_read_u32(np, "qcom,vooc-version", &rk->vooc_version))
\t\trk->vooc_version = 5;
\tif (of_property_read_u32(np, "qcom,vooc_reply_mcu_bits", &rk->reply_bits))
\t\trk->reply_bits = 7;"""
new_dt_ver = """\tif (of_property_read_u32(np, "qcom,vooc_reply_mcu_bits", &rk->reply_bits))
\t\trk->reply_bits = 4;
\tif (of_property_read_u32(np, "qcom,vooc-version", &rk->vooc_version))
\t\trk->vooc_version = (rk->reply_bits == 7) ? 5 : 0;"""
assert old_dt_ver in rk, "vooc-version DT parse not found"
rk = rk.replace(old_dt_ver, new_dt_ver, 1)

old_dt_cur = """\tif (of_property_read_u32(np, "qcom,vooc_strategy_normal_current", &rk->strategy_normal_cur))
\t\trk->strategy_normal_cur = 12;"""
new_dt_cur = """\tif (of_property_read_u32(np, "qcom,vooc_strategy_normal_current", &rk->strategy_normal_cur))
\t\trk->strategy_normal_cur = (rk->reply_bits == 7) ? 12 : 6;"""
assert old_dt_cur in rk, "strategy_normal_cur DT parse not found"
rk = rk.replace(old_dt_cur, new_dt_cur, 1)

rk_p.write_text(rk)

core = core_p.read_text()
core = core.replace(
    'MODULE_DESCRIPTION("OPPO SM8250 (20061) MP2650 + DA9313 + RK826 SuperVOOC/VOOC + ColorOS 17 HAL bridge");',
    'MODULE_DESCRIPTION("OPPO/OnePlus SM8250 MP2650 + DA9313 + RK826 SuperVOOC/VOOC + ColorOS 17 HAL bridge");',
)
core_p.write_text(core)
print("Patched oplus_vooc_rk826.c and oplus_fastchg_core.c cleanly!")
EOF

echo "=== 4. Build qpnp-smb5-main.ko against e5-src + bms.symvers ==="
make -C "$ROOT/.kernel-sources/e5-src" -j8 M="$SRC/oplus_smb5" O="$ROOT/.kernel-sources/e5d9-v8-kernel-out" \
  ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- \
  CONFIG_ARCH_KONA=y CONFIG_CFI_CLANG=y CONFIG_LTO_CLANG_THIN=y \
  KBUILD_EXTRA_SYMBOLS="$WORK/bms.symvers" \
  modules
cp "$SRC/oplus_smb5/qpnp-smb5-main.ko" "$OUT/qpnp-smb5-main.ko"
llvm-strip --strip-debug "$OUT/qpnp-smb5-main.ko"

echo "=== 5. Build oplus_fastchg.ko against e5-src + bms.symvers ==="
make -C "$ROOT/.kernel-sources/e5-src" -j8 M="$SRC/oplus_fastchg" O="$ROOT/.kernel-sources/e5d9-v8-kernel-out" \
  ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- \
  CONFIG_ARCH_KONA=y CONFIG_CFI_CLANG=y CONFIG_LTO_CLANG_THIN=y \
  KBUILD_EXTRA_SYMBOLS="$WORK/bms.symvers" \
  modules
cp "$SRC/oplus_fastchg/oplus_fastchg.ko" "$OUT/oplus_fastchg.ko"
llvm-strip --strip-debug "$OUT/oplus_fastchg.ko"

sha256sum "$OUT/oplus_bq28z610_bms.ko" "$OUT/qpnp-smb5-main.ko" "$OUT/oplus_fastchg.ko"

echo "=== 6. Pack boot-kebab-v55-pure.img (upgrade BMS+SMB5 + add oplus_fastchg) ==="
python3 - "$IN_IMG" "$OUT/oplus_bq28z610_bms.ko" "$OUT/qpnp-smb5-main.ko" "$OUT/oplus_fastchg.ko" "$OUT_IMG" << 'EOF'
import hashlib, struct, subprocess, sys, zlib
from pathlib import Path

in_img, bms_ko, smb5_ko, fastchg_ko, out_img = map(Path, sys.argv[1:6])
PAGE = 4096
TRAILER = b"TRAILER!!!"
align = lambda v, p=PAGE: (v + p - 1) & ~(p - 1)

blob = in_img.read_bytes()
magic, ksize, kaddr, rsize, raddr, ssize, saddr, tags, psize, hver, osver = struct.unpack("<8s10I", blob[:48])
rec_sz = struct.unpack("<I", blob[1632:1636])[0]
dtb_sz, dtb_addr = struct.unpack("<IQ", blob[1648:1660])
off_k = psize
off_r = off_k + align(ksize, psize)
off_s = off_r + align(rsize, psize)
off_rec = off_s + align(ssize, psize)
off_dtb = off_rec + align(rec_sz, psize)

header = bytearray(blob[:psize])
dec = zlib.decompressobj(16 + zlib.MAX_WBITS)
cpio = dec.decompress(blob[off_r:off_r+rsize])
footer = dec.unused_data
assert footer.endswith(b"#BOOTCONFIG\n")

entries = []
pos = 0
max_ino = 0
template_fields = None
replaced_bms = False
replaced_smb5 = False

while pos + 110 <= len(cpio):
    fields = [int(cpio[pos+6+i*8:pos+14+i*8], 16) for i in range(13)]
    fsz, nsz = fields[6], fields[11]
    name = cpio[pos+110:pos+110+nsz-1]
    d0 = align(pos+110+nsz, 4)
    data = cpio[d0:d0+fsz]
    pos = align(d0+fsz, 4)
    if name == TRAILER:
        break
    if fields[0] > max_ino:
        max_ino = fields[0]
    if name == b"lib/modules/5.15/qpnp-smb5-main.ko":
        template_fields = list(fields)
        data = smb5_ko.read_bytes()
        replaced_smb5 = True
    elif name == b"lib/modules/5.15/fx3-bq28z610-bms.ko":
        name = b"lib/modules/5.15/oplus_bq28z610_bms.ko"
        data = bms_ko.read_bytes()
        replaced_bms = True
    elif name == b"lib/modules/5.15/oplus_bq28z610_bms.ko":
        data = bms_ko.read_bytes()
        replaced_bms = True
    elif name == b"lib/modules/5.15/oplus_fastchg.ko":
        continue
    elif name == b"lib/modules/5.15/modules.load":
        lines = data.decode().splitlines()
        new_lines = []
        for l in lines:
            if l.strip() == "fx3-bq28z610-bms.ko":
                new_lines.append("oplus_bq28z610_bms.ko")
            elif l.strip() == "oplus_fastchg.ko":
                continue
            else:
                new_lines.append(l)
        if "oplus_bq28z610_bms.ko" not in new_lines:
            idx = new_lines.index("qpnp-smb5-main.ko")
            new_lines.insert(idx, "oplus_bq28z610_bms.ko")
        new_lines.append("oplus_fastchg.ko")
        data = ("\n".join(new_lines) + "\n").encode()
    elif name == b"lib/modules/5.15/modules.dep":
        lines = data.decode().splitlines()
        new_lines = []
        for l in lines:
            if l.startswith("fx3-bq28z610-bms.ko:"):
                new_lines.append("oplus_bq28z610_bms.ko:")
            elif l.startswith("qpnp-smb5-main.ko:"):
                new_lines.append("qpnp-smb5-main.ko: oplus_bq28z610_bms.ko")
            elif l.startswith("oplus_fastchg.ko:"):
                continue
            else:
                new_lines.append(l)
        new_lines.append("oplus_fastchg.ko: oplus_bq28z610_bms.ko")
        data = ("\n".join(new_lines) + "\n").encode()
    entries.append((name, fields, data))

assert replaced_bms and replaced_smb5 and template_fields is not None
f = list(template_fields)
f[0] = max_ino + 1
entries.append((b"lib/modules/5.15/oplus_fastchg.ko", f, fastchg_ko.read_bytes()))

def build_rec(name, fields, data):
    f = list(fields)
    f[6] = len(data)
    f[11] = len(name) + 1
    rec = b"070701" + "".join(f"{v:08x}" for v in f).encode() + name + b"\x00"
    rec += b"\x00" * (-len(rec) % 4) + data + b"\x00" * (-len(data) % 4)
    return rec

tf = [0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, len(TRAILER)+1, 0]
new_cpio = b"".join(build_rec(n, f, d) for n, f, d in entries) + build_rec(TRAILER, tf, b"")
new_rd = subprocess.run(["gzip", "-9", "-n", "-c"], input=new_cpio, stdout=subprocess.PIPE, check=True).stdout + footer
struct.pack_into("<I", header, 16, len(new_rd))
segs = (blob[off_k:off_k+ksize], new_rd, blob[off_s:off_s+ssize], blob[off_rec:off_rec+rec_sz], blob[off_dtb:off_dtb+dtb_sz])
packed = bytes(header) + b"".join(s + b"\x00" * (-len(s) % psize) for s in segs)
out_img.write_bytes(packed)
print(f"Packed {out_img}: {len(packed)} B sha256={hashlib.sha256(packed).hexdigest()}")
EOF

echo "=== 7. Cohort-reconcile ALL 3 charging modules against v55-pure ==="
for m in oplus_bq28z610_bms.ko qpnp-smb5-main.ko oplus_fastchg.ko; do
  echo "--- reconcile $m ---"
  python3 "$ROOT/fx3_device_analysis/review-dwc3-lpm-smbfix-20261210/cohort-reconcile.py" \
    --boot "$OUT_IMG" \
    --module "$OUT/$m" \
    --kernel-symvers "$ROOT/fx3_device_analysis/review-ksu-20261205/impl/vmlinux.symvers-ksu-v3.2.2" \
    --json "$OUT/reconcile-$m.json"
done

echo "=== 8. fastboot boot v55-pure on 50a390b0 ==="
if ! fastboot devices | grep -q "^50a390b0"; then
  if adb devices | grep -q "^50a390b0"; then
    echo "50a390b0 is in ADB mode; rebooting to bootloader..."
    adb -s 50a390b0 reboot bootloader
    for i in $(seq 1 30); do
      if fastboot devices | grep -q "^50a390b0"; then
        break
      fi
      sleep 1
    done
  fi
fi
fastboot devices
fastboot -s 50a390b0 boot "$OUT_IMG"
T0=$(date +%s)
adb -s 50a390b0 wait-for-device
T1=$(date +%s)
echo "ADB ONLINE at +$((T1 - T0))s!"

adb -s 50a390b0 shell '
echo "=== EARLY CHARGING CHECK ==="
echo "uname: $(uname -r) enforce: $(getenforce)"
echo "--- lsmod charging/pon/tp ---"
lsmod | grep -iE "bms|smb5|fastchg|qpnp_power_on|tp_custom|tcm_oncell" || true
echo "--- I2C charging bindings ---"
for dev in 8-005c 10-0055 10-0068 10-000a 9-004b; do
  echo "  $dev -> $(basename "$(readlink "/sys/bus/i2c/devices/$dev/driver" 2>/dev/null || echo UNBOUND)")"
done
echo "--- /sys/class/power_supply targets & labels ---"
for d in /sys/class/power_supply/*; do
  echo "  $(basename "$d") -> $(readlink -f "$d")"
done
ls -Z /sys/devices/platform/soc/soc:discrete_charger/power_supply/battery/capacity /sys/devices/platform/soc/soc:discrete_charger/power_supply/usb/online 2>&1 || true
echo "--- /sys/class/oplus_chg ---"
ls -la /sys/class/oplus_chg/ 2>&1 || true
cat /sys/class/oplus_chg/common/chg_diag 2>&1 || true
' 2>&1 | tee "$CAP/v55-live.txt"

for i in $(seq 1 60); do
  BC=$(adb -s 50a390b0 shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')
  NOW=$(date +%s)
  if [ "$BC" = "1" ]; then
    echo ">>> BOOT COMPLETED at +$((NOW - T0))s! <<<"
    break
  fi
  sleep 2
done

adb -s 50a390b0 shell '
echo "=== FINAL CHECK ==="
echo "sys.boot_completed=$(getprop sys.boot_completed) bootanim.exit=$(getprop service.bootanim.exit) enforce=$(getenforce)"
echo "--- dumpsys battery ---"
dumpsys battery 2>&1
echo "--- chg_diag ---"
cat /sys/class/oplus_chg/common/chg_diag 2>&1 || true
echo "--- /proc/da9313 & /proc/charger ---"
cat /proc/da9313/work_mode 2>&1 || true
cat /proc/charger/hmac /proc/charger/input_current_now 2>&1 || true
echo "--- dumpsys window focus ---"
dumpsys window displays 2>&1 | grep -iE "mCurrentFocus|mFocusedApp" | head -n 6
echo "--- hal_health AVC check (last 20) ---"
logcat -d 2>&1 | grep -iE "hal_health_default.*avc:.*denied|hal_charger_oplus.*avc:.*denied" | tail -n 20 || true
' 2>&1 | tee -a "$CAP/v55-live.txt"

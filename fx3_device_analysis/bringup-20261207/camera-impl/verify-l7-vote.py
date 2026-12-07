#!/usr/bin/env python3
"""Exercise camera regulator helpers and the pinned shared-rail vote rule."""
import os
from pathlib import Path
import re
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent


def extract(file, name):
    src = (HERE / file).read_text()
    start = re.search(rf"^int {name}\(", src, re.M).start()
    return src[start:src.index("\n}", start) + 2]


CAMERA = "camera-kernel/drivers/cam_utils/cam_soc_util.c"
REGULATOR = "kernel-out/drivers/regulator/core.c"
FIXTURE = r"""
#include <assert.h>
#include <errno.h>
#include <limits.h>
#include <stdint.h>
#include <stdio.h>
#define CAM_UTIL 0
#define CAM_ERR(...) ((void)0)
#define CAM_DBG(...) ((void)0)
#define CAM_WARN(...) ((void)0)
#define list_for_each_entry(item, head, member) \
    for (item = *(head); item; item = item->member)
#define rdev_err(...) ((void)0)
typedef int suspend_state_t;
struct regulator_voltage { int min_uV, max_uV; };
struct regulator_dev { struct regulator *consumer_list; };
struct regulator {
    struct regulator_voltage voltage[1];
    struct regulator_dev *owner;
    struct regulator *list;
    int enabled;
    int switch_only;
    unsigned int voltage_calls;
};
static void msleep(int value) { (void)value; }
static void usleep_range(int low, int high) { (void)low; (void)high; }
static int regulator_count_voltages(struct regulator *r) { return 238; }
static int regulator_enable(struct regulator *r) { r->enabled = 1; return 0; }
static int regulator_disable(struct regulator *r) { r->enabled = 0; return 0; }
static int regulator_set_load(struct regulator *r, int load) { return 0; }
"""
CONSUMER = r"""
static int regulator_set_voltage(struct regulator *r, int min_uV, int max_uV)
{
    struct regulator_voltage old = r->voltage[0];
    const int rail_min = 1504000;
    const int rail_max = 2900000;
    int min = rail_min, max = rail_max;
    r->voltage_calls++;
    if (r->switch_only)
        return -EINVAL;
    if (min_uV < rail_min)
        min_uV = rail_min;
    if (max_uV > rail_max)
        max_uV = rail_max;
    if (min_uV > max_uV)
        return -EINVAL;
    r->voltage[0] = (struct regulator_voltage){ min_uV, max_uV };
    int rc = regulator_check_consumers(r->owner, &min, &max, 0);
    if (rc)
        r->voltage[0] = old;
    return rc;
}
"""
TEST = r"""
int main(void)
{
    struct regulator_dev l7;
    struct regulator front = { .owner = &l7 };
    struct regulator tele = { .owner = &l7, .list = &front, .enabled = 1 };
    l7.consumer_list = &tele;
    assert(!regulator_set_voltage(&tele, 2800000, 2800000));
    assert(regulator_set_voltage(&front, 2900000, 2900000) == -EINVAL);
    puts("active telephoto 2.800 V versus IMX615 2.900 V: conflict preserved");
    assert(!cam_soc_util_regulator_disable(&tele, "cam_vana", 2800000, 2800000, 0, 0));
    int rc = regulator_set_voltage(&front, 2900000, 2900000);
    printf("disabled telephoto vote = %d..%d uV; IMX615 vote rc=%d\n",
           tele.voltage[0].min_uV, tele.voltage[0].max_uV, rc);
    assert(!rc);

    struct regulator clk = { .switch_only = 1 };
    int on = cam_soc_util_regulator_enable(&clk, "cam_clk", 0, 0, 0, 0);
    int enabled = clk.enabled;
    clk.enabled = 1;
    int off = cam_soc_util_regulator_disable(&clk, "cam_clk", 0, 0, 0, 0);
    printf("cam_clk 0..0 uV: on=%d enabled=%d off=%d disabled=%d voltage calls=%u\n",
           on, enabled, off, !clk.enabled, clk.voltage_calls);
    assert(!on && enabled && !off && !clk.enabled && !clk.voltage_calls);
    return 0;
}
"""

with tempfile.TemporaryDirectory(dir=HERE / "out") as tmp:
    exe = Path(tmp) / "l7-vote"
    source = (FIXTURE + extract(REGULATOR, "regulator_check_consumers") + CONSUMER
              + extract(CAMERA, "cam_soc_util_regulator_disable")
              + extract(CAMERA, "cam_soc_util_regulator_enable") + TEST)
    subprocess.run([os.environ.get("CC", "cc"), "-std=c11", "-Wall", "-Werror",
                    "-x", "c", "-o", exe, "-"], input=source, text=True, check=True)
    subprocess.run(["stdbuf", "-oL", exe], check=True)

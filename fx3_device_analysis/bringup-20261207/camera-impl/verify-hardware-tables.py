#!/usr/bin/env python3
"""Exercise Phase 1 voltage selection and compare Kona register tuples offline."""
import hashlib
import os
from pathlib import Path
import re
import runpy
import struct
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True


def function(source, name):
    start = re.search(rf"^static (?:int|void) {name}\(", source, re.M).start()
    return source[start:source.index("\n}", start) + 2]


def verify_voltage(requests):
    # Exercise the actual driver functions with an in-memory VSET register.
    source = (HERE / "pm8008/qcom_pm8008-regulator.c").read_text()
    extract = "\n".join(function(source, name) for name in
                        ("pm8008_vset_to_nominal", "pm8008_init_fx3_nominal_max",
                         "pm8008_write_voltage"))
    fixture = r"""
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#define roundup(x, step) (((x) + (step) - 1) / (step) * (step))
#define VSET_STEP_UV 8000
#define LDO_VSET_LB_REG(base) ((base) + 0x40)
#define PM8008_SUBTYPE 0
#define PM8010_SUBTYPE 1
#define pm8008_err(...) ((void)0)
#define pm8008_debug(...) ((void)0)
typedef uint8_t u8;
typedef uint32_t u32;
struct pm8008_regulator {
    int nominal_max_uv, pmic_subtype, uv, base, regmap;
    struct { int min_uV, n_voltages; } rdesc;
};
struct device_node { u32 project; };
static struct device_node root = { .project = 20061 };
static int physical_uv, writes;
static struct device_node *of_find_node_by_path(const char *path)
{
    assert(strcmp(path, "/") == 0);
    return &root;
}
static void of_node_put(struct device_node *node) { assert(node == &root); }
static int of_property_read_u32(struct device_node *node, const char *key, u32 *value)
{
    assert(strcmp(key, "oplus,project-id") == 0);
    *value = node->project;
    return 0;
}
static int pm8008_write(int map, int addr, const u8 *value, int count)
{
    assert(map == 0 && addr == 0x4040 && count == 2);
    physical_uv = (value[0] | value[1] << 8) * 1000;
    writes++;
    return 0;
}
"""
    test = r"""
static struct pm8008_regulator make_reg(int ldo, int max_uv, int project, int subtype)
{
    int min_uv = ldo < 2 ? 528000 : 1504000;
    int silicon_max_uv = ldo < 2 ? 1504000 : 3400000;
    struct pm8008_regulator reg = {
        .base = 0x4000, .pmic_subtype = subtype,
        .rdesc = { min_uv, (silicon_max_uv - min_uv) / VSET_STEP_UV + 1 },
    };
    root.project = project;
    pm8008_init_fx3_nominal_max(&reg, ldo, max_uv);
    return reg;
}
static void test_rail(int ldo, int dt_max, int min_uv, int max_uv, int actual)
{
    struct pm8008_regulator reg = make_reg(ldo, dt_max, 20061, PM8008_SUBTYPE);
    assert(pm8008_write_voltage(&reg, min_uv, max_uv) == 0);
    assert(physical_uv == actual && reg.uv >= min_uv && reg.uv <= max_uv);
    printf("L%d request %d..%d uV: logical=%d VSET=%d\n",
           ldo + 1, min_uv, max_uv, reg.uv, physical_uv);
}
static void reject(struct pm8008_regulator *reg, int min_uv, int max_uv)
{
    int before = writes;
    assert(pm8008_write_voltage(reg, min_uv, max_uv) == -EINVAL && writes == before);
}
int main(void)
{
    struct pm8008_regulator l1 = make_reg(0, 1100000, 20061, PM8008_SUBTYPE);
    struct pm8008_regulator l7 = make_reg(6, 2900000, 20061, PM8008_SUBTYPE);
    struct pm8008_regulator other = make_reg(0, 1100000, 19805, PM8008_SUBTYPE);
    struct pm8008_regulator pm8010 = make_reg(0, 1100000, 20061, PM8010_SUBTYPE);

    reject(&l1, 1100001, 1100001);
    reject(&l7, 2900000, 2899999);
    reject(&l1, 527999, 528000);
    reject(&l1, 1504001, 1512000);
    reject(&other, 1100000, 1100000);
    reject(&pm8010, 1100000, 1100000);
    reject(&l7, 2897000, 2899999);
    puts("seven rejection cases: PASS, zero VSET writes");
"""
    for ldo, dt_max, low, high in sorted(set(requests)):
        actual = (low + 7999) // 8000 * 8000
        test += f"    test_rail({ldo}, {dt_max}, {low}, {high}, {actual});\n"
    test += "    test_rail(2, 2900000, 2900000, 2900000, 2904000);\n    return 0;\n}\n"
    with tempfile.TemporaryDirectory(dir=HERE / "out") as temp:
        exe = Path(temp) / "voltage-check"
        subprocess.run([os.environ.get("CC", "cc"), "-Werror", "-Wall",
                        "-x", "c", "-o", exe, "-"], input=(fixture + extract + test).encode(),
                       check=True)
        subprocess.run([exe], check=True)


def verify_phy():
    ref = Path("/home/bruce/android_kernel_oneplus_sm8250/techpack/camera/drivers/"
               "cam_sensor_module/cam_csiphy/include/cam_csiphy_1_2_1_hwreg.h")
    port = (HERE / "camera-kernel/drivers/cam_sensor_module/cam_csiphy/include" / ref.name)

    def registers(text):
        pattern = r"\{(0x[\da-fA-F]+),\s*(0x[\da-fA-F]+),\s*(0x[\da-fA-F]+|5000),\s*(CSIPHY_\w+)\}"
        return [(int(addr, 16), int(value, 16), int(delay, 0), kind)
                for addr, value, delay, kind in re.findall(pattern, text)]

    stock = registers(ref.read_text())
    adapted = registers(port.read_text())
    assert len(stock) == len(adapted) and stock
    expected = [(addr, value, delay * 1000 if addr == 0x814 and delay == 5 else delay, kind)
                for addr, value, delay, kind in stock]
    assert expected == adapted
    print(f"CSIPHY v1.2.1: {len(stock)} stock register tuples match in order, "
          "reset delay converted from 5 ms to 5000 us")


def boot20_requests():
    parent = HERE.parent
    baseline = parent / "boot20"
    image = (baseline / "boot-integrated-20-camphase1.img").read_bytes()
    expected_sha = (baseline / "SHA256SUMS").read_text().split()[0]
    assert hashlib.sha256(image).hexdigest() == expected_sha
    stage = runpy.run_path(str(parent.parent / "review-camera-20261204/stage1/verify.py"))
    raw = HERE / "out/boot20-readback.dtb"
    effective = HERE / "out/boot20-effective-readback.dtb"
    raw.write_bytes(stage["extract_boot_sections"](image)["dtb"])
    subprocess.run([HERE / "kernel-out/scripts/dtc/fdtoverlay", "-i", raw, "-o", effective,
                    parent.parent / "dtbo/dtbo.0"], check=True)
    nodes, _ = stage["load_fdt"](effective)
    handles = stage["phandle_map"](nodes)

    def nums(blob):
        return struct.unpack(f">{len(blob) // 4}I", blob)

    assert nums(nodes["/"]["oplus,project-id"]) == (20061,)
    requests = []
    for path, props in sorted(nodes.items()):
        if props.get("compatible") != b"qcom,cam-sensor\0":
            continue
        names = props["regulator-names"].decode().rstrip("\0").split("\0")
        lows, highs = (nums(props[f"rgltr-{limit}-voltage"]) for limit in ("min", "max"))
        for name, low, high in zip(names, lows, highs, strict=True):
            supplier = handles[nums(props[f"{name}-supply"])[0]]
            match = re.search(r"/qcom,pm8008-l([1-7])@", supplier)
            if not match:
                continue
            dt_min, dt_max = (nums(nodes[supplier][f"regulator-{limit}-microvolt"])[0]
                              for limit in ("min", "max"))
            print(f"{path.rsplit('/', 1)[-1]} {name} L{match[1]} "
                  f"consumer={low}..{high} uV provider={dt_min}..{dt_max} uV")
            requests.append((int(match[1]) - 1, dt_max, max(dt_min, low), min(dt_max, high)))
    assert len(requests) == 10
    return requests


if __name__ == "__main__":
    verify_phy()
    verify_voltage(boot20_requests())

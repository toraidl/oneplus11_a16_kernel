#!/usr/bin/env python3
"""Build read-only Kona/TLMM probe diagnostics from the frozen v21 inputs.

The output is for a reviewed, one-shot boot only. This script never invokes
adb, fastboot, or any device command.
"""
from __future__ import annotations

import argparse
import difflib
import gzip
import hashlib
import importlib.util
import json
import os
import shutil
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path("/home/bruce/kernel_build")
EXP = ROOT / "fx3_device_analysis/exp-boot1"
KP = ROOT / "oneplus11_a16/kernel_platform"
KERNEL_SRC = KP / "msm-kernel"
KERNEL_OUT = KP / "out/kona-thinlto/msm-kernel"
BASE = EXP / "candidates/usb-cascade-repair-20261128-v21-tlmm-only-helper"
KERNEL_SYMVERS = ROOT / "oneplus11_a16/kernel_platform/common/Module.symvers"
PEER_SYMVERS = KERNEL_OUT / "Module.symvers"
CLANG_BIN = KP / "prebuilts/clang/host/linux-x86/clang-r450784e/bin"
EXPECTED = {
    "base_image": "7811f51da022e43d924776832c14a1a5e09cb232f1dd865a172897277bb0ad2c",
    "kernel": "0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d",
    "dtb": "7a91c9a188d7b48650a00ca44aa5a1b51b41ad0728053a9ccd57de15e391ed55",
    "cmdline": "91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27",
    "cpio": "b7d13ca67b2c725b23d439168aaf1338740235db9faef4dcd8bcd5fc54f7e3f2",
    "pdc": "a0db04dbdb3a1d894b721f1a156489e08c209908abe971ba648f073ad4e12159",
    "pinctrl_msm": "03a279349fa7ec90fe81bb2010b5d63c7663b7cfef0807d58320ba8ad5afaad3",
    "pinctrl_kona": "5905a72c1736cf5ff067a315b9d326660269582e1b78b3fa6919da024cb86845",
    "pinctrl_msm_source": "a7ed37807de6b732536b862f9093df341b43cf67b4174f7cb4e11d38096e5c21",
    "pinctrl_kona_source": "1bb7fd324fbadb6cfb8c30338b9fcb6138dcb3b885fa71e0a696cfa37c56d04a",
}
ARMS = {
    "arm-a-read-0-22": (-1, 0, 22, 23, 45, 0, -1),
    "arm-b1-read-23-34-force-in": (-1, 0, 34, 23, 45, 0, -1),
    "arm-b2-read-35-45-force-in": (-1, 0, 45, 23, 45, 23, 34),
}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha_file(path: Path) -> str:
    return sha(path.read_bytes())


def import_file(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot import {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise ValueError(f"expected one {label} anchor, found {count}")
    return source.replace(old, new)


def patch_msm_source(source: str) -> str:
    source = replace_once(
        source,
        "\tbool hibernation;\n};\n\nstatic struct msm_pinctrl *msm_pinctrl_data;",
        "\tbool hibernation;\n"
        "\tbool fx3_diag_gpio_direction_scan;\n"
        "};\n\n"
        "static struct msm_pinctrl *msm_pinctrl_data;\n\n"
        "/* Diagnostic-only: select a real-read window during gpiochip registration. */\n"
        "static int fx3_diag_skip_direction = -1;\n"
        "module_param_named(fx3_diag_skip_direction, fx3_diag_skip_direction, int, 0444);\n"
        "MODULE_PARM_DESC(fx3_diag_skip_direction, \"FX3 diagnostic GPIO direction read suppression\");\n"
        "static int fx3_diag_real_direction_first = 0;\n"
        "module_param_named(fx3_diag_real_direction_first, fx3_diag_real_direction_first, int, 0444);\n"
        "MODULE_PARM_DESC(fx3_diag_real_direction_first, \"First GPIO offset whose direction is read from hardware\");\n"
        "static int fx3_diag_real_direction_last = 1000000;\n"
        "module_param_named(fx3_diag_real_direction_last, fx3_diag_real_direction_last, int, 0444);\n"
        "MODULE_PARM_DESC(fx3_diag_real_direction_last, \"Last GPIO offset whose direction is read from hardware\");\n"
                        "static int fx3_diag_skip_range_first = 0;\n"
        "module_param_named(fx3_diag_skip_range_first, fx3_diag_skip_range_first, int, 0444);\n"
        "MODULE_PARM_DESC(fx3_diag_skip_range_first, \"First GPIO offset explicitly skipped inside a real-read range\");\n"
        "static int fx3_diag_skip_range_last = -1;\n"
        "module_param_named(fx3_diag_skip_range_last, fx3_diag_skip_range_last, int, 0444);\n"
        "MODULE_PARM_DESC(fx3_diag_skip_range_last, \"Last GPIO offset explicitly skipped inside a real-read range\");\n"
        "static int fx3_diag_force_input_first = 0;\n"
        "module_param_named(fx3_diag_force_input_first, fx3_diag_force_input_first, int, 0444);\n"
        "MODULE_PARM_DESC(fx3_diag_force_input_first, \"First offset whose cached direction is forced to input during registration\");\n"
        "static int fx3_diag_force_input_last = -1;\n"
        "module_param_named(fx3_diag_force_input_last, fx3_diag_force_input_last, int, 0444);\n"
        "MODULE_PARM_DESC(fx3_diag_force_input_last, \"Last offset whose cached direction is forced to input during registration\");\n"
        "static bool fx3_diag_trace_direction;\n"
        "module_param_named(fx3_diag_trace_direction, fx3_diag_trace_direction, bool, 0444);\n"
        "MODULE_PARM_DESC(fx3_diag_trace_direction, \"FX3 diagnostic GPIO direction trace\");\n\n"
        "/* Keep each raw DT record well below printk's /dev/kmsg record limit. */\n"
        "static void fx3_diag_dump_runtime_property(struct device *dev, struct device_node *node,\n"
        "\t\t\t\t\t   const char *name)\n"
        "{\n"
        "\tstatic const char hex[] = \"0123456789abcdef\";\n"
        "\tconst u8 *data;\n"
        "\tint len = 0, offset, shown, chunk, i;\n"
        "\tchar encoded[65];\n\n"
        "\tdata = of_get_property(node, name, &len);\n"
        "\tif (!data) {\n"
        "\t\tdev_info(dev, \"FX3TLMM: stage=runtime_dt_property name=%s state=absent\\n\", name);\n"
        "\t\treturn;\n"
        "\t}\n"
        "\tif (!len) {\n"
        "\t\tdev_info(dev, \"FX3TLMM: stage=runtime_dt_property name=%s state=empty\\n\", name);\n"
        "\t\treturn;\n"
        "\t}\n\n"
        "\tshown = len > 1024 ? 1024 : len;\n"
        "\toffset = 0;\n"
        "\twhile (offset < shown) {\n"
        "\t\tchunk = shown - offset;\n"
        "\t\tif (chunk > 32)\n"
        "\t\t\tchunk = 32;\n"
        "\t\tfor (i = 0; i < chunk; i++) {\n"
        "\t\t\tencoded[i * 2] = hex[data[offset + i] >> 4];\n"
        "\t\t\tencoded[i * 2 + 1] = hex[data[offset + i] & 0xf];\n"
        "\t\t}\n"
        "\t\tencoded[chunk * 2] = '\\0';\n"
        "\t\tdev_info(dev, \"FX3TLMM: stage=runtime_dt_property name=%s total_len=%d offset=%d hex=%s%s\\n\",\n"
        "\t\t\t name, len, offset, encoded,\n"
        "\t\t\t offset + chunk == shown && shown < len ? \" truncated=1\" : \"\");\n"
        "\t\toffset += chunk;\n"
        "\t}\n"
        "}\n\n"
        "/* of_gpiochip_add() processes GPIO hogs before the valid-line direction scan. */\n"
        "static void fx3_diag_dump_runtime_gpio_hogs(struct device *dev)\n"
        "{\n"
        "\tstruct device_node *child;\n"
        "\tunsigned int count = 0;\n\n"
        "\tfor_each_available_child_of_node(dev->of_node, child) {\n"
        "\t\tif (!of_property_read_bool(child, \"gpio-hog\"))\n"
        "\t\t\tcontinue;\n"
        "\t\tcount++;\n"
        "\t\tdev_info(dev, \"FX3TLMM: stage=runtime_gpio_hog path=%pOF\\n\", child);\n"
        "\t\tfx3_diag_dump_runtime_property(dev, child, \"status\");\n"
        "\t\tfx3_diag_dump_runtime_property(dev, child, \"gpios\");\n"
        "\t\tfx3_diag_dump_runtime_property(dev, child, \"input\");\n"
        "\t\tfx3_diag_dump_runtime_property(dev, child, \"output-low\");\n"
        "\t\tfx3_diag_dump_runtime_property(dev, child, \"output-high\");\n"
        "\t\tfx3_diag_dump_runtime_property(dev, child, \"line-name\");\n"
        "\t}\n"
        "\tdev_info(dev, \"FX3TLMM: stage=runtime_gpio_hogs_complete count=%u\\n\", count);\n"
        "}\n",
        "private state and diagnostic module parameters",
    )

    start = source.index("static int msm_gpio_get_direction(struct gpio_chip *chip, unsigned int offset)\n{")
    end = source.index("\nstatic int msm_gpio_get(struct gpio_chip *chip", start)
    new_get_direction = '''static int msm_gpio_get_direction(struct gpio_chip *chip, unsigned int offset)
{
	struct msm_pinctrl *pctrl = gpiochip_get_data(chip);
	const struct msm_pingroup *g;
	u32 val;
	int direction;
	bool force_input;

	g = &pctrl->soc->groups[offset];

	if (pctrl->fx3_diag_gpio_direction_scan && fx3_diag_trace_direction)
		dev_info(pctrl->dev,
			 "FX3TLMM: stage=get_direction_before gpio=%u name=%s tile=%u ctl=0x%x phys=0x%x oe_bit=%u\\n",
			 offset, g->name, g->tile, g->ctl_reg,
			 pctrl->phys_base[g->tile] + g->ctl_reg, g->oe_bit);

	if (pctrl->fx3_diag_gpio_direction_scan &&
	    (fx3_diag_skip_direction == -2 ||
	     fx3_diag_skip_direction == (int)offset ||
	     (int)offset < fx3_diag_real_direction_first ||
	     (int)offset > fx3_diag_real_direction_last ||
	     ((int)offset >= fx3_diag_skip_range_first &&
	      (int)offset <= fx3_diag_skip_range_last))) {
		if (fx3_diag_trace_direction)
			dev_info(pctrl->dev,
				 "FX3TLMM: stage=get_direction_skipped gpio=%u name=%s assumed=in real_range=%d..%d skip_range=%d..%d\\n",
				 offset, g->name, fx3_diag_real_direction_first,
				 fx3_diag_real_direction_last,
				 fx3_diag_skip_range_first, fx3_diag_skip_range_last);
		return GPIO_LINE_DIRECTION_IN;
	}

	val = msm_readl_ctl(pctrl, g);
	direction = val & BIT(g->oe_bit) ? GPIO_LINE_DIRECTION_OUT :
						GPIO_LINE_DIRECTION_IN;
	force_input = pctrl->fx3_diag_gpio_direction_scan &&
		      (int)offset >= fx3_diag_force_input_first &&
		      (int)offset <= fx3_diag_force_input_last;
	if (pctrl->fx3_diag_gpio_direction_scan && fx3_diag_trace_direction)
		dev_info(pctrl->dev,
			 "FX3TLMM: stage=get_direction_after gpio=%u name=%s ctl_value=0x%08x actual=%s returned=%s force_input=%u\\n",
			 offset, g->name, val,
			 direction == GPIO_LINE_DIRECTION_OUT ? "out" : "in",
			 force_input ? "in" :
			 (direction == GPIO_LINE_DIRECTION_OUT ? "out" : "in"),
			 force_input);

	if (force_input)
		return GPIO_LINE_DIRECTION_IN;
	return direction;
}'''
    source = source[:start] + new_get_direction + source[end:]

    source = replace_once(
        source,
        "\tif (WARN_ON(ngpio > MAX_NR_GPIO))\n\t\treturn -EINVAL;",
        "\tdev_info(pctrl->dev,\n"
        "\t\t \"FX3TLMM: stage=gpio_init_enter ngpio=%u ngroups=%u static_reserved=%u qcom_reserved_cells=%d gpio_reserved_range_cells=%d gpio_ranges=%u gpios_prop_count=%d skip_direction=%d real_range=%d..%d\\n\",\n"
        "\t\t ngpio, pctrl->soc->ngroups, !!pctrl->soc->reserved_gpios,\n"
        "\t\t of_property_count_u32_elems(pctrl->dev->of_node, \"qcom,gpios-reserved\"),\n"
        "\t\t of_property_count_u32_elems(pctrl->dev->of_node, \"gpio-reserved-ranges\"),\n"
        "\t\t of_property_read_bool(pctrl->dev->of_node, \"gpio-ranges\"),\n"
        "\t\t device_property_count_u16(pctrl->dev, \"gpios\"),\n"
        "\t\t fx3_diag_skip_direction, fx3_diag_real_direction_first,\n"
        "\t\t fx3_diag_real_direction_last);\n\n"
        "\tif (WARN_ON(ngpio > MAX_NR_GPIO))\n\t\treturn -EINVAL;",
        "GPIO init entry marker",
    )

    source = replace_once(
        source,
        "\tret = gpiochip_add_data(&pctrl->chip, pctrl);\n"
        "\tif (ret) {\n"
        "\t\tdev_err(pctrl->dev, \"Failed register gpiochip\\n\");\n"
        "\t\treturn ret;\n"
        "\t}",
        "\tdev_info(pctrl->dev,\n"
        "\t\t \"FX3TLMM: stage=gpiochip_add_enter ngpio=%u has_valid_mask=%u skip_direction=%d real_range=%d..%d\\n\",\n"
        "\t\t chip->ngpio, !!chip->valid_mask, fx3_diag_skip_direction,\n"
        "\t\t fx3_diag_real_direction_first, fx3_diag_real_direction_last);\n"
        "\tpctrl->fx3_diag_gpio_direction_scan = true;\n"
        "\tret = gpiochip_add_data(&pctrl->chip, pctrl);\n"
        "\tpctrl->fx3_diag_gpio_direction_scan = false;\n"
        "\tdev_info(pctrl->dev,\n"
        "\t\t \"FX3TLMM: stage=gpiochip_add_return rc=%d has_valid_mask=%u gpio180_valid=%u\\n\",\n"
        "\t\t ret, !!chip->valid_mask,\n"
        "\t\t chip->ngpio > 180 && (!chip->valid_mask || test_bit(180, chip->valid_mask)));\n"
        "\tif (ret) {\n"
        "\t\tdev_err(pctrl->dev, \"Failed register gpiochip\\n\");\n"
        "\t\treturn ret;\n"
        "\t}",
        "gpiochip registration scan markers",
    )

    source = replace_once(
        source,
        "\tif (!of_property_read_bool(pctrl->dev->of_node, \"gpio-ranges\")) {\n"
        "\t\tret = gpiochip_add_pin_range(&pctrl->chip,\n"
        "\t\t\tdev_name(pctrl->dev), 0, 0, chip->ngpio);\n"
        "\t\tif (ret) {\n"
        "\t\t\tdev_err(pctrl->dev, \"Failed to add pin range\\n\");\n"
        "\t\t\tgpiochip_remove(&pctrl->chip);\n"
        "\t\t\treturn ret;\n"
        "\t\t}\n"
        "\t}",
        "\tif (!of_property_read_bool(pctrl->dev->of_node, \"gpio-ranges\")) {\n"
        "\t\tdev_info(pctrl->dev, \"FX3TLMM: stage=manual_pin_range_enter ngpio=%u\\n\", chip->ngpio);\n"
        "\t\tret = gpiochip_add_pin_range(&pctrl->chip,\n"
        "\t\t\tdev_name(pctrl->dev), 0, 0, chip->ngpio);\n"
        "\t\tdev_info(pctrl->dev, \"FX3TLMM: stage=manual_pin_range_return rc=%d\\n\", ret);\n"
        "\t\tif (ret) {\n"
        "\t\t\tdev_err(pctrl->dev, \"Failed to add pin range\\n\");\n"
        "\t\t\tgpiochip_remove(&pctrl->chip);\n"
        "\t\t\treturn ret;\n"
        "\t\t}\n"
        "\t} else {\n"
        "\t\tdev_info(pctrl->dev, \"FX3TLMM: stage=dt_gpio_ranges_present\\n\");\n"
        "\t}",
        "manual gpio range markers",
    )
    source = replace_once(
        source,
        "\treturn 0;\n}\n\nstatic void msm_gpio_setup_dir_connects",
        "\tdev_info(pctrl->dev, \"FX3TLMM: stage=gpio_init_return rc=0\\n\");\n"
        "\treturn 0;\n}\n\nstatic void msm_gpio_setup_dir_connects",
        "GPIO init return marker",
    )

    source = replace_once(
        source,
        "\tpctrl->intr_target_use_scm = of_device_is_compatible(\n"
        "\t\t\t\t\tpctrl->dev->of_node,\n"
        "\t\t\t\t\t\"qcom,ipq8064-pinctrl\");",
        "\tpctrl->intr_target_use_scm = of_device_is_compatible(\n"
        "\t\t\t\t\tpctrl->dev->of_node,\n"
        "\t\t\t\t\t\"qcom,ipq8064-pinctrl\");\n"
        "\tdev_info(&pdev->dev,\n"
        "\t\t \"FX3TLMM: stage=probe_enter ngpios=%u ngroups=%u skip_direction=%d real_range=%d..%d trace=%u\\n\",\n"
        "\t\t soc_data->ngpios, soc_data->ngroups, fx3_diag_skip_direction,\n"
        "\t\t fx3_diag_real_direction_first, fx3_diag_real_direction_last,\n"
        "\t\t fx3_diag_trace_direction);\n"
        "\tfx3_diag_dump_runtime_property(&pdev->dev, pdev->dev.of_node, \"ngpios\");\n"
        "\tfx3_diag_dump_runtime_property(&pdev->dev, pdev->dev.of_node, \"qcom,gpios-reserved\");\n"
        "\tfx3_diag_dump_runtime_property(&pdev->dev, pdev->dev.of_node, \"gpio-reserved-ranges\");\n"
        "\tfx3_diag_dump_runtime_property(&pdev->dev, pdev->dev.of_node, \"gpio-ranges\");\n"
        "\tfx3_diag_dump_runtime_property(&pdev->dev, pdev->dev.of_node, \"gpio-ranges-group-names\");\n"
        "\tfx3_diag_dump_runtime_property(&pdev->dev, pdev->dev.of_node, \"#gpio-cells\");\n"
        "\tfx3_diag_dump_runtime_property(&pdev->dev, pdev->dev.of_node, \"gpios\");\n"
        "\tfx3_diag_dump_runtime_property(&pdev->dev, pdev->dev.of_node, \"interrupts\");\n"
        "\tfx3_diag_dump_runtime_property(&pdev->dev, pdev->dev.of_node, \"wakeup-parent\");\n"
        "\tfx3_diag_dump_runtime_gpio_hogs(&pdev->dev);",
        "probe entry marker",
    )
    source = replace_once(
        source,
        "\tmsm_pinctrl_setup_pm_reset(pctrl);\n\n\tpctrl->irq = platform_get_irq(pdev, 0);",
        "\tdev_info(&pdev->dev, \"FX3TLMM: stage=pm_reset_setup_enter\\n\");\n"
        "\tmsm_pinctrl_setup_pm_reset(pctrl);\n"
        "\tdev_info(&pdev->dev, \"FX3TLMM: stage=pm_reset_setup_return\\n\");\n\n"
        "\tpctrl->irq = platform_get_irq(pdev, 0);\n"
        "\tdev_info(&pdev->dev, \"FX3TLMM: stage=parent_irq_lookup irq=%d\\n\", pctrl->irq);",
        "PM reset and parent irq markers",
    )
    source = replace_once(
        source,
        "\tpctrl->pctrl = devm_pinctrl_register(&pdev->dev, &pctrl->desc, pctrl);\n"
        "\tif (IS_ERR(pctrl->pctrl)) {",
        "\tdev_info(&pdev->dev, \"FX3TLMM: stage=pinctrl_register_enter npins=%u\\n\", pctrl->desc.npins);\n"
        "\tpctrl->pctrl = devm_pinctrl_register(&pdev->dev, &pctrl->desc, pctrl);\n"
        "\tif (IS_ERR(pctrl->pctrl)) {",
        "pinctrl registration entry marker",
    )
    source = replace_once(
        source,
        "\t}\n\n\tret = msm_gpio_init(pctrl);\n\tif (ret)\n\t\treturn ret;\n\n\tnum_irq = platform_irq_count(pdev);",
        "\t}\n"
        "\tdev_info(&pdev->dev, \"FX3TLMM: stage=pinctrl_register_return ok=1\\n\");\n\n"
        "\tdev_info(&pdev->dev, \"FX3TLMM: stage=msm_gpio_init_call\\n\");\n"
        "\tret = msm_gpio_init(pctrl);\n"
        "\tdev_info(&pdev->dev, \"FX3TLMM: stage=msm_gpio_init_return rc=%d\\n\", ret);\n"
        "\tif (ret)\n\t\treturn ret;\n\n\tnum_irq = platform_irq_count(pdev);\n"
        "\tdev_info(&pdev->dev, \"FX3TLMM: stage=platform_irq_count count=%d\\n\", num_irq);",
        "pinctrl and gpio init boundaries",
    )
    source = replace_once(
        source,
        "\tmsm_gpio_setup_dir_connects(pctrl);\n\n\tplatform_set_drvdata(pdev, pctrl);\n\n\tregister_syscore_ops(&msm_pinctrl_pm_ops);\n\tret = register_pm_notifier(&pinctrl_notif_block);\n\tif (ret)\n\t\treturn ret;",
        "\tdev_info(&pdev->dev, \"FX3TLMM: stage=dir_conn_setup_enter n=%d\\n\", pctrl->n_dir_conns);\n"
        "\tmsm_gpio_setup_dir_connects(pctrl);\n"
        "\tdev_info(&pdev->dev, \"FX3TLMM: stage=dir_conn_setup_return\\n\");\n\n"
        "\tplatform_set_drvdata(pdev, pctrl);\n\n"
        "\tregister_syscore_ops(&msm_pinctrl_pm_ops);\n"
        "\tdev_info(&pdev->dev, \"FX3TLMM: stage=syscore_ops_registered\\n\");\n"
        "\tret = register_pm_notifier(&pinctrl_notif_block);\n"
        "\tdev_info(&pdev->dev, \"FX3TLMM: stage=pm_notifier_register rc=%d\\n\", ret);\n"
        "\tif (ret)\n\t\treturn ret;",
        "late probe stage markers",
    )
    source = replace_once(
        source,
        "\tdev_dbg(&pdev->dev, \"Probed Qualcomm pinctrl driver\\n\");\n\n\treturn 0;",
        "\tdev_info(&pdev->dev, \"FX3TLMM: stage=probe_return rc=0\\n\");\n"
        "\tdev_dbg(&pdev->dev, \"Probed Qualcomm pinctrl driver\\n\");\n\n\treturn 0;",
        "probe success marker",
    )
    return source


def patch_kona_source(source: str) -> str:
    return replace_once(
        source,
        "static int kona_pinctrl_probe(struct platform_device *pdev)\n{\n"
        "\treturn msm_pinctrl_probe(pdev, &kona_pinctrl);\n}",
        "static int kona_pinctrl_probe(struct platform_device *pdev)\n{\n"
        "\tint ret;\n\n"
        "\tdev_info(&pdev->dev, \"FX3TLMM: stage=kona_probe_enter name=%s\\n\",\n"
        "\t\t dev_name(&pdev->dev));\n"
        "\tret = msm_pinctrl_probe(pdev, &kona_pinctrl);\n"
        "\tdev_info(&pdev->dev, \"FX3TLMM: stage=kona_probe_return rc=%d\\n\", ret);\n"
        "\treturn ret;\n}",
        "Kona probe wrapper markers",
    )


def patch_init_source(source: str, skip_direction: int, real_first: int, real_last: int, force_first: int, force_last: int, skip_first: int, skip_last: int) -> str:
    start = source.index("static void loadrep(const char*p){")
    end = source.index("\nstatic void diag(", start)
    old_loadrep = source[start:end]
    new_loadrep = '''static void loadrep_params(const char*p,const char*params){
	long fd=sc4(SYS_openat,AT_FDCWD,(long)p,O_RDONLY,0);
	if(fd<0){klog("FX3DIAG: load ");klog(p);klog(" OPENFAIL\\n");return;}
	long r=sc3(SYS_finit_module,fd,(long)params,0);
	sc3(SYS_close,fd,0,0);
	char nb[24];num2str(r,nb);
	klog("FX3DIAG: load ");klog(p);klog(" rc=");klog(nb);klog("\\n");
}
static void loadrep(const char*p){loadrep_params(p,"");}
'''
    if old_loadrep.count("SYS_finit_module") != 1:
        raise ValueError("unexpected v21 loadrep body")
    source = source[:start] + new_loadrep + source[end:]
    source = replace_once(
        source,
        '\tloadrep("/modules/pinctrl-msm.ko");',
        f'\tloadrep_params("/modules/pinctrl-msm.ko", "fx3_diag_skip_direction={skip_direction} fx3_diag_real_direction_first={real_first} fx3_diag_real_direction_last={real_last} fx3_diag_force_input_first={force_first} fx3_diag_force_input_last={force_last} fx3_diag_skip_range_first={skip_first} fx3_diag_skip_range_last={skip_last} fx3_diag_trace_direction=1");',
        "pinctrl-msm diagnostic parameter load",
    )
    return source


def make_diagnostic_modules(out: Path) -> tuple[Path, Path, dict[str, str]]:
    source_root = out / "module-source"
    pinctrl_dir = source_root / "drivers/pinctrl"
    qcom_dir = pinctrl_dir / "qcom"
    qcom_dir.mkdir(parents=True)
    source_paths = {
        "pinctrl-msm.c": KERNEL_SRC / "drivers/pinctrl/qcom/pinctrl-msm.c",
        "pinctrl-kona.c": KERNEL_SRC / "drivers/pinctrl/qcom/pinctrl-kona.c",
        "pinctrl-msm.h": KERNEL_SRC / "drivers/pinctrl/qcom/pinctrl-msm.h",
        "core.h": KERNEL_SRC / "drivers/pinctrl/core.h",
        "pinconf.h": KERNEL_SRC / "drivers/pinctrl/pinconf.h",
        "pinctrl-utils.h": KERNEL_SRC / "drivers/pinctrl/pinctrl-utils.h",
    }
    input_hashes = {name: sha_file(path) for name, path in source_paths.items()}
    if input_hashes["pinctrl-msm.c"] != EXPECTED["pinctrl_msm_source"]:
        raise ValueError(f"pinctrl-msm source changed: {input_hashes['pinctrl-msm.c']}")
    if input_hashes["pinctrl-kona.c"] != EXPECTED["pinctrl_kona_source"]:
        raise ValueError(f"pinctrl-kona source changed: {input_hashes['pinctrl-kona.c']}")

    (qcom_dir / "pinctrl-msm.c").write_text(patch_msm_source(source_paths["pinctrl-msm.c"].read_text()))
    (qcom_dir / "pinctrl-kona.c").write_text(patch_kona_source(source_paths["pinctrl-kona.c"].read_text()))
    shutil.copy2(source_paths["pinctrl-msm.h"], qcom_dir / "pinctrl-msm.h")
    for name in ("core.h", "pinconf.h", "pinctrl-utils.h"):
        shutil.copy2(source_paths[name], pinctrl_dir / name)
    (qcom_dir / "Makefile").write_text(
        "obj-m += pinctrl-msm.o\nobj-m += pinctrl-kona.o\nccflags-y += -I$(src)\n"
    )

    env = os.environ.copy()
    env["PATH"] = str(CLANG_BIN) + os.pathsep + env.get("PATH", "")
    # The mixed msm-kernel output's Module.symvers already aggregates common
    # and peer exports. Adding either file again makes modpost reject duplicate
    # vmlinux exports.
    env.pop("KBUILD_EXTRA_SYMBOLS", None)
    command = [
        "make", "-C", str(KERNEL_SRC), f"O={KERNEL_OUT}", f"M={qcom_dir}",
        "ARCH=arm64", "LLVM=1", "LLVM_IAS=1", "modules",
    ]
    (out / "module-build-command.txt").write_text(" ".join(command) + "\n")
    result = subprocess.run(command, cwd=KP, env=env, check=False,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    (out / "module-build.log").write_text(result.stdout)
    if result.returncode:
        raise RuntimeError(f"diagnostic module build failed; see {out / 'module-build.log'}")
    modules = (qcom_dir / "pinctrl-msm.ko", qcom_dir / "pinctrl-kona.ko")
    for path in modules:
        if not path.is_file():
            raise RuntimeError(f"missing built diagnostic module: {path}")
    return modules[0], modules[1], input_hashes


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    out = args.output_dir.resolve()
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"output directory must be new or empty: {out}")
    out.mkdir(parents=True, exist_ok=True)

    for label, path in (
        ("base_image", BASE / "usb-cascade-repair.img"),
        ("kernel", BASE / "kernel.Image"),
        ("dtb", BASE / "dtb-v3e.dtb"),
        ("cmdline", BASE / "cmdline.txt"),
        ("cpio", BASE / "ramdisk/initramfs-kcap.cpio"),
    ):
        if sha_file(path) != EXPECTED[label]:
            raise SystemExit(f"frozen v21 input mismatch: {label} {path}")

    base_build = import_file("v21_build_pre_tlmm_isolation", BASE / "build-scripts/build_pre_tlmm_isolation.py")
    base_cpio = (BASE / "ramdisk/initramfs-kcap.cpio").read_bytes()
    records = base_build.parse_newc(base_cpio)
    base_blobs = {name: payload for name, _fields, payload in records}
    for name, expected in (
        ("modules/qcom-pdc.ko", EXPECTED["pdc"]),
        ("modules/pinctrl-msm.ko", EXPECTED["pinctrl_msm"]),
        ("modules/pinctrl-kona.ko", EXPECTED["pinctrl_kona"]),
    ):
        if sha(base_blobs[name]) != expected:
            raise SystemExit(f"frozen v21 module mismatch: {name}")

    module_dir = out / "module-build"
    module_dir.mkdir()
    msm_module, kona_module, source_hashes = make_diagnostic_modules(module_dir)
    module_data = {
        "modules/pinctrl-msm.ko": msm_module.read_bytes(),
        "modules/pinctrl-kona.ko": kona_module.read_bytes(),
    }
    module_hashes = {name: sha(data) for name, data in module_data.items()}
    patched_source_root = module_dir / "module-source/drivers/pinctrl/qcom"
    patched_source_hashes = {
        "pinctrl-msm.c": sha_file(patched_source_root / "pinctrl-msm.c"),
        "pinctrl-kona.c": sha_file(patched_source_root / "pinctrl-kona.c"),
    }
    diff_dir = out / "source-diffs"
    diff_dir.mkdir()
    for label, original_path, patched_path in (
        ("pinctrl-msm.c", KERNEL_SRC / "drivers/pinctrl/qcom/pinctrl-msm.c", patched_source_root / "pinctrl-msm.c"),
        ("pinctrl-kona.c", KERNEL_SRC / "drivers/pinctrl/qcom/pinctrl-kona.c", patched_source_root / "pinctrl-kona.c"),
    ):
        diff = difflib.unified_diff(
            original_path.read_text().splitlines(keepends=True),
            patched_path.read_text().splitlines(keepends=True),
            fromfile=f"original/{label}", tofile=f"diagnostic/{label}",
        )
        (diff_dir / f"{label}.patch").write_text("".join(diff))

    shutil.copy2(Path(__file__).resolve(), out / Path(__file__).name)
    build_invocation = [
        sys.executable, str(Path(__file__).resolve()), "--output-dir", str(out),
    ]
    (out / "build-command.txt").write_text(" ".join(build_invocation) + "\n")
    compiler_version = subprocess.run(
        [str(CLANG_BIN / "clang"), "--version"], capture_output=True,
        text=True, check=True,
    ).stdout.splitlines()[0]
    build_environment = {
        "kernel_source": str(KERNEL_SRC),
        "kernel_output": str(KERNEL_OUT),
        "kernel_config_sha256": sha_file(KERNEL_OUT / ".config"),
        "kernel_module_symvers_sha256": sha_file(KERNEL_SYMVERS),
        "peer_module_symvers_sha256": sha_file(PEER_SYMVERS),
        "clang": compiler_version,
        "module_build_command": (module_dir / "module-build-command.txt").read_text().strip(),
        "module_build_environment_extra_symbols": "unset; mixed output Module.symvers already contains common and peer exports",
        "original_source_hashes": source_hashes,
        "patched_source_hashes": patched_source_hashes,
        "diagnostic_module_hashes": module_hashes,
    }
    (out / "module-build-environment.json").write_text(
        json.dumps(build_environment, indent=2, sort_keys=True) + "\n"
    )

    audit_script = BASE / "build-scripts/audit_module_abi.py"
    pack_script = BASE / "build-scripts/pack_boot.py"
    shutil.copy2(audit_script, out / "audit_module_abi.py")
    shutil.copy2(pack_script, out / "pack_boot.py")
    audit_mod = import_file("fx3_diag_module_abi", audit_script)

    frozen_files = {
        "kernel.Image": BASE / "kernel.Image",
        "dtb-v3e.dtb": BASE / "dtb-v3e.dtb",
        "cmdline.txt": BASE / "cmdline.txt",
    }
    for name, src in frozen_files.items():
        shutil.copy2(src, out / name)

    arm_manifest: dict[str, object] = {}
    for arm, (skip_value, scan_first, scan_last, force_first, force_last, skip_first, skip_last) in ARMS.items():
        arm_dir = out / arm
        arm_dir.mkdir()
        init_source = patch_init_source((BASE / "init_kexecfull.c").read_text(), skip_value, scan_first, scan_last, force_first, force_last, skip_first, skip_last)
        init_c = arm_dir / "init_kexecfull.c"
        init_bin = arm_dir / "init_kexecfull"
        init_c.write_text(init_source)
        init_diff = difflib.unified_diff(
            (BASE / "init_kexecfull.c").read_text().splitlines(keepends=True),
            init_source.splitlines(keepends=True),
            fromfile="v21/init_kexecfull.c", tofile=f"{arm}/init_kexecfull.c",
        )
        (arm_dir / "init_kexecfull.patch").write_text("".join(init_diff))
        command = [
            str(CLANG_BIN / "clang"), "--target=aarch64-linux-gnu", "-fuse-ld=lld",
            "-nostdlib", "-static", "-fno-pie", "-Wl,-e,_start",
            "-Wl,--build-id=none", "-O2", "-o", str(init_bin), str(init_c),
        ]
        subprocess.run(command, check=True, cwd=ROOT)
        arm_records = []
        for name, fields, payload in records:
            if name == "init":
                payload = init_bin.read_bytes()
            elif name in module_data:
                payload = module_data[name]
            arm_records.append((name, fields, payload))
        for name, _fields, payload in arm_records:
            if name not in ("init", *module_data) and payload != base_blobs[name]:
                raise RuntimeError(f"unexpected payload change in {arm}: {name}")
        raw = base_build.build_newc(arm_records)
        gz = gzip.compress(raw, compresslevel=9, mtime=0)
        cpio_dir = arm_dir / "ramdisk"
        cpio_dir.mkdir()
        (cpio_dir / "initramfs-kcap.cpio").write_bytes(raw)
        (cpio_dir / "initramfs-kcap.cpio.gz").write_bytes(gz)
        modules = {
            name: payload for name, _fields, payload in arm_records
            if name.startswith("modules/") and name.endswith(".ko")
        }
        audit = audit_mod.audit_module_versions(
            modules, KERNEL_SYMVERS, PEER_SYMVERS, EXPECTED["kernel"]
        )
        (arm_dir / "module-abi-audit.json").write_text(json.dumps(audit, indent=2, sort_keys=True) + "\n")
        if not audit["all_import_crcs_match"]:
            raise RuntimeError(f"module ABI audit failed for {arm}")
        cmdline = (out / "cmdline.txt").read_text()
        image = arm_dir / "usb-cascade-repair.img"
        subprocess.run([
            sys.executable, str(out / "pack_boot.py"), str(image),
            str(out / "kernel.Image"), str(cpio_dir / "initramfs-kcap.cpio.gz"),
            str(out / "dtb-v3e.dtb"), cmdline,
        ], check=True, cwd=ROOT)
        packed_sha = sha_file(image)
        arm_manifest[arm] = {
            "skip_direction": skip_value,
            "real_direction_first": scan_first,
            "real_direction_last": scan_last,
            "force_input_first": force_first,
            "force_input_last": force_last,
            "skip_range_first": skip_first,
            "skip_range_last": skip_last,
            "init_source_sha256": sha_file(init_c),
            "init_binary_sha256": sha_file(init_bin),
            "cpio_sha256": sha_file(cpio_dir / "initramfs-kcap.cpio"),
            "cpio_gzip_sha256": sha_file(cpio_dir / "initramfs-kcap.cpio.gz"),
            "boot_image_sha256": packed_sha,
            "abi_imports": audit["total_imports"],
            "abi_mismatches": len(audit["mismatches"]),
            "abi_untracked": len(audit["untracked_imports"]),
        }

    manifest = {
        "classification": "offline diagnostic candidate; no device boot performed",
        "base_candidate": str(BASE),
        "base_hashes": EXPECTED,
        "source_hashes": source_hashes,
        "patched_source_hashes": patched_source_hashes,
        "diagnostic_module_hashes": module_hashes,
        "arms": arm_manifest,
        "diagnostic_semantics": {
            "arm-a-read-0-22": "real reads and actual directions for offsets 0 through 22; skip and return input for offsets 23 through 180",
            "arm-b1-read-23-34-force-in": "real reads and actual directions for offsets 0 through 22; read 23 through 34 and force the callback return to input; skip and return input above 34",
            "arm-b2-read-35-45-force-in": "real reads and actual directions for offsets 0 through 22; skip 23 through 34; read 35 through 45 and force the callback return to input; skip and return input above 45",
        },
        "notes": [
            "All variants retain the helper-original qcom-pdc.ko and matched Kona DT compatible.",
            "Every variant changes only init plus the same two diagnostic pinctrl modules from v21.",
            "All arms use the same force-input range 23..45 and identical diagnostic modules; only real_direction_last and the explicit skip-range parameters vary.",
            "The module dumps relevant root-node properties and available gpio-hog children before gpiochip_add_data; OF GPIO hog setup can run before the core direction scan.",
            "The forced-input range changes only gpiolib cached direction returns during registration; it performs no direction-setting writes. GPIO hog direction writes are unchanged.",
            "No runner command is generated; execute one range arm at a time with the strict stock-recovery runner.",
            "Synthetic -EPROBE_DEFER is omitted: the existing probe registers a restart handler/poweroff hook before the GPIO stage and does not fully unwind those globals on probe failure.",
        ],
    }
    (out / "diagnostic-manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    review = (
        "# TLMM GPIO selective direction-read diagnostic\n\n"
        "Built offline from pinned v21 helper-original-PDC inputs. All arms read offsets 0–22 and return their actual directions. Arm A skips 23–45; B1 reads 23–34; B2 skips 23–34 and reads 35–45. Every read in 23–45 is forced to return input, so all arms initialize the same direction cache. This isolates read-window halves and is diagnostic only.\n\n"
        "All arms keep kernel Image, DTB, cmdline, original PDC helper, all non-diagnostic modules, capture reader, and diagnostic pinctrl modules fixed. Only init parameters differ. CRC audits and exact hashes are recorded here. Runtime logs identify real reads, actual values, forced-input returns, explicit skips, and skipped offsets.\n\n"
        "Run one arm at a time through `exp-boot1/run-safe-ffs-test.sh` with its unique run tag and 300-second timeout. Require strict stock identity, boot completion, and safe recovery before another arm. A 4.19 FFS capture proves transport and captured 5.15 probe progress only; it does not establish 5.15 UDC/gadget success.\n"
    )
    (out / "REVIEW_BEFORE_BOOT.md").write_text(review)

    sums: list[str] = []
    for path in sorted(out.rglob("*")):
        if path.is_file() and path.name != "SHA256SUMS.txt":
            sums.append(f"{path.relative_to(out)} sha256={sha_file(path)}")
    (out / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n")
    print(f"output={out}")
    print(f"pinctrl_msm_sha256={module_hashes['modules/pinctrl-msm.ko']}")
    print(f"pinctrl_kona_sha256={module_hashes['modules/pinctrl-kona.ko']}")
    for arm, details in arm_manifest.items():
        print(f"arm={arm} image_sha256={details['boot_image_sha256']} abi_imports={details['abi_imports']} mismatches={details['abi_mismatches']}")


if __name__ == "__main__":
    main()

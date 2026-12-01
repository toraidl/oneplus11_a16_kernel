#!/usr/bin/env python3
import re
from pathlib import Path

root = Path(__file__).resolve().parent
kernel = root.parents[1] / "oneplus11_a16/kernel_platform/msm-kernel"
stock = Path("/home/bruce/android_kernel_oneplus_sm8250")

def defines(path):
    return dict(re.findall(r"^#define\s+(\w+)\s+(\d+)\s*$", path.read_text(), re.M))

for kind, legacy in [("disp", "qcom,kona-dispcc"), ("gpu", "qcom,gpucc-kona")]:
    name = f"{kind}cc"
    prefix = f"{kind}_cc"
    base = f"{prefix}_sm8250"
    src = kernel / f"drivers/clk/qcom/{name}-sm8250.c"
    text = src.read_text()
    old = defines(stock / f"include/dt-bindings/clock/qcom,{name}-kona.h")
    new = defines(kernel / f"include/dt-bindings/clock/qcom,{name}-sm8250.h")
    clocks = {key: val for key, val in old.items()
              if key.startswith(prefix.upper() + "_") and not key.endswith("_BCR")}
    if kind == "gpu":
        # Stock consumers request legacy AHB ID 0. The vendor SM8250 table
        # leaves this branch implicit, so restore the physical Kona gate.
        old_src = (stock / "drivers/clk/qcom/gpucc-kona.c").read_text()
        branch = re.search(r"static struct clk_branch gpu_cc_ahb_clk = .*?\n};",
                           old_src, re.S)[0]
        text = text.replace("static struct clk_regmap *gpu_cc_sm8250_clocks",
                            branch + "\n\nstatic struct clk_regmap *gpu_cc_sm8250_clocks")
    array = re.search(rf"(static struct clk_regmap \*{base}_clocks\[\] = \{{)(.*?)(\n\}};)", text, re.S)
    registered = dict(re.findall(r"\[(\w+)\] = (\S+),", array[2]))
    if kind == "gpu":
        registered["GPU_CC_AHB_CLK"] = "&gpu_cc_ahb_clk.clkr"
    table = [f"static struct clk_regmap *{prefix}_kona_clocks[{len(clocks)}] = {{"]
    print(f"\n{name}\tKona\tSM8250\tRegistered")
    for key, idx in clocks.items():
        print(f"{key}\t{idx}\t{new.get(key, '—')}\t{'yes' if key in registered else 'no'}")
        if key in registered:
            table.append(f"\t[{idx}] = {registered[key]}, /* {key} */")
    # Keep the vendor XO source registered. It is independent of legacy XO branch ID 60.
    if kind == "disp":
        table[0] = table[0].replace(f"[{len(clocks)}]", f"[DISP_CC_XO_CLK_SRC + 1]")
        table.append(f"\t[DISP_CC_XO_CLK_SRC] = {registered['DISP_CC_XO_CLK_SRC']},")
    table.append("};")
    text = text[:array.end()] + "\n\n" + "\n".join(table) + text[array.end():]
    desc = re.search(rf"(static (?:const )?struct qcom_cc_desc {base}_desc = \{{).*?\n\}};", text, re.S)
    alt_desc = desc[0].replace(f"{base}_desc", f"{prefix}_kona_desc").replace(
        f"{base}_clocks", f"{prefix}_kona_clocks")
    text = text[:desc.end()] + "\n\n" + alt_desc + text[desc.end():]
    match = f'\t{{ .compatible = "qcom,sm8250-{name}" }},'
    assert text.count(match) == 1
    text = text.replace(match, match + f'\n\t{{ .compatible = "{legacy}" }},')
    probe_start = text.index(f"static int {base}_probe")
    sync_end = text.index(f"static struct platform_driver {base}_driver")
    code = text[probe_start:sync_end].replace(f"&{base}_desc", "desc")
    for signature, node in [(f"{base}_probe(struct platform_device *pdev)", "pdev->dev.of_node"),
                            (f"{base}_sync_state(struct device *dev)", "dev->of_node")]:
        start = f"{signature}\n{{\n"
        decl = ("struct qcom_cc_desc" if kind == "disp" else "const struct qcom_cc_desc")
        code = code.replace(start, start + f"\t{decl} *desc =\n"
                            f'\t\tof_device_is_compatible({node}, "{legacy}") ?\n'
                            f"\t\t&{prefix}_kona_desc : &{base}_desc;\n")
    text = text[:probe_start] + code + text[sync_end:]
    if "#include <linux/of.h>" not in text:
        text = text.replace("#include <linux/clk-provider.h>", "#include <linux/clk-provider.h>\n#include <linux/of.h>")
    (root / f"src/clocks/{name}-sm8250.c").write_text(text)

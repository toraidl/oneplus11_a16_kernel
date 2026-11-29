#!/usr/bin/env python3
"""Build a pinned SPMI GPIO module with safe generic-compatible support.

The stock DTBO emits qcom,spmi-gpio for multiple PMICs. This source patch
derives ngpios from each node's own reg window and refuses non-SPMI parents,
so the I2C PM8008 node and distinct SPMI GPIO banks are not conflated.
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_KERNEL = ROOT / "oneplus11_a16/kernel_platform/msm-kernel"
DEFAULT_OBJ = ROOT / "oneplus11_a16/kernel_platform/out/kona-thinlto/msm-kernel"
DEFAULT_CLANG = ROOT / "oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin"
DEFAULT_SOURCE = DEFAULT_KERNEL / "drivers/pinctrl/qcom/pinctrl-spmi-gpio.c"
DEFAULT_BASE_MODULE = ROOT / "oneplus11_a16/kernel_platform/out/kona-thinlto/dist/pinctrl-spmi-gpio.ko"
SOURCE_SHA256 = "502f5339de77b50b44618f557ebf5808a3dd98fd35156d05faf49099e7037d5e"
BASE_MODULE_SHA256 = "1f66ffa9d081bf8175cb736eb2becd75d5f66bc35cb6f15f01536534ca140e10"
CONFIG_SHA256 = "1be9c51b559fc69d0110954ddebfc6e0996b2ea74f973a3754538c4d16212ec1"
SYMVERS_SHA256 = "925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae"
VERMAGIC = "5.15.197-g8b939bbf6d30-dirty"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"expected exactly one {label} anchor, found {count}")
    return source.replace(old, new, 1)


def patch_source(data: bytes) -> bytes:
    if sha(data) != SOURCE_SHA256:
        raise SystemExit(f"refusing unknown pinctrl-spmi-gpio.c SHA256={sha(data)}")
    source = data.decode()
    source = replace_once(
        source,
        "#define PMIC_GPIO_ADDRESS_RANGE\t\t\t0x100\n",
        "#define PMIC_GPIO_ADDRESS_RANGE\t\t\t0x100\n"
        "#define PMIC_GPIO_GENERIC_MATCH_DATA\t\t((void *)-1UL)\n",
        "generic match sentinel",
    )
    source = replace_once(
        source,
        "\tconst struct spmi_device *parent_spmi_dev;\n\tint ret, npins, i;\n\tu32 reg;\n",
        "\tconst struct spmi_device *parent_spmi_dev;\n"
        "\tconst void *match_data;\n"
        "\tint ret, npins, i;\n"
        "\tu32 reg, reg_size;\n",
        "probe variable block",
    )
    source = replace_once(
        source,
        "\tnpins = (uintptr_t) device_get_match_data(&pdev->dev);\n",
        "\tmatch_data = device_get_match_data(dev);\n"
        "\tif (match_data == PMIC_GPIO_GENERIC_MATCH_DATA) {\n"
        "\t\tif (!dev->parent || !dev->parent->of_node ||\n"
        "\t\t    !of_device_is_compatible(dev->parent->of_node,\n"
        "\t\t\t\t\t\"qcom,spmi-pmic\")) {\n"
        "\t\t\tdev_err(dev, \"generic GPIO node has non-SPMI parent\\n\");\n"
        "\t\t\treturn -ENODEV;\n"
        "\t\t}\n"
        "\t\tret = of_property_read_u32_index(dev->of_node, \"reg\", 1,\n"
        "\t\t\t\t\t   &reg_size);\n"
        "\t\tif (ret) {\n"
        "\t\t\tdev_err(dev, \"generic GPIO node missing reg window size\\n\");\n"
        "\t\t\treturn ret;\n"
        "\t\t}\n"
        "\t\tif (!reg_size || reg_size % PMIC_GPIO_ADDRESS_RANGE) {\n"
        "\t\t\tdev_err(dev, \"invalid generic GPIO reg window 0x%x\\n\",\n"
        "\t\t\t\treg_size);\n"
        "\t\t\treturn -EINVAL;\n"
        "\t\t}\n"
        "\t\tnpins = reg_size / PMIC_GPIO_ADDRESS_RANGE;\n"
        "\t\tif (npins > (int)ARRAY_SIZE(pmic_gpio_groups)) {\n"
        "\t\t\tdev_err(dev, \"generic GPIO reg window too large: 0x%x\\n\",\n"
        "\t\t\t\treg_size);\n"
        "\t\t\treturn -EINVAL;\n"
        "\t\t}\n"
        "\t\tdev_info(dev, \"PMIC_GPIO_GENERIC reg_size=0x%x ngpios=%d\\n\",\n"
        "\t\t\t reg_size, npins);\n"
        "\t} else {\n"
        "\t\tnpins = (uintptr_t)match_data;\n"
        "\t}\n"
        "\tif (npins <= 0 || npins > (int)ARRAY_SIZE(pmic_gpio_groups)) {\n"
        "\t\tdev_err(dev, \"invalid GPIO count %d\\n\", npins);\n"
        "\t\treturn -EINVAL;\n"
        "\t}\n",
        "match-data resolution",
    )
    source = replace_once(
        source,
        "\t{ .compatible = \"qcom,pmxr2230-gpio\", .data = (void *) 12 },\n\t{ },\n",
        "\t{ .compatible = \"qcom,pmxr2230-gpio\", .data = (void *) 12 },\n"
        "\t{ .compatible = \"qcom,spmi-gpio\", .data = PMIC_GPIO_GENERIC_MATCH_DATA },\n"
        "\t{ },\n",
        "generic OF match entry",
    )
    return source.encode()


def run() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output-dir", type=Path, required=True)
    ap.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    ap.add_argument("--base-module", type=Path, default=DEFAULT_BASE_MODULE)
    ap.add_argument("--kernel-tree", type=Path, default=DEFAULT_KERNEL)
    ap.add_argument("--kernel-output", type=Path, default=DEFAULT_OBJ)
    ap.add_argument("--clang-bin", type=Path, default=DEFAULT_CLANG)
    ap.add_argument("--jobs", type=int, default=2)
    args = ap.parse_args()

    out = args.output_dir.resolve()
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"module build output must be new or empty: {out}")
    out.mkdir(parents=True, exist_ok=True)
    source_data = args.source.read_bytes()
    base_data = args.base_module.read_bytes()
    if sha(base_data) != BASE_MODULE_SHA256:
        raise SystemExit(f"refusing unknown base module SHA256={sha(base_data)}")
    config = args.kernel_output / ".config"
    symvers = args.kernel_output / "Module.symvers"
    if sha(config.read_bytes()) != CONFIG_SHA256:
        raise SystemExit("kernel .config hash differs from the pinned build")
    if sha(symvers.read_bytes()) != SYMVERS_SHA256:
        raise SystemExit("kernel Module.symvers hash differs from the pinned build")

    patched = patch_source(source_data)
    original_copy = out / "pinctrl-spmi-gpio.original.c"
    patched_copy = out / "pinctrl-spmi-gpio.patched.c"
    original_copy.write_bytes(source_data)
    patched_copy.write_bytes(patched)
    diff = difflib.unified_diff(
        source_data.decode().splitlines(True), patched.decode().splitlines(True),
        fromfile="pinctrl-spmi-gpio.c.orig", tofile="pinctrl-spmi-gpio.c.patched",
    )
    (out / "pinctrl-spmi-gpio.patch").write_text("".join(diff))

    module_dir = out / "build-source/drivers/pinctrl/qcom"
    pinctrl_dir = module_dir.parent
    pinctrl_dir.mkdir(parents=True)
    module_dir.mkdir()
    shutil.copy2(patched_copy, module_dir / "pinctrl-spmi-gpio.c")
    shutil.copy2(args.kernel_tree / "drivers/pinctrl/core.h", pinctrl_dir / "core.h")
    shutil.copy2(args.kernel_tree / "drivers/pinctrl/pinctrl-utils.h", pinctrl_dir / "pinctrl-utils.h")
    (module_dir / "Makefile").write_text(
        "obj-m += pinctrl-spmi-gpio.o\n"
        "ccflags-y += -I$(srctree)/drivers/pinctrl/qcom\n"
    )

    env = os.environ.copy()
    env["PATH"] = str(args.clang_bin.resolve()) + os.pathsep + env.get("PATH", "")
    build_log = out / "kbuild.log"
    command = [
        "make", "-C", str(args.kernel_tree.resolve()),
        f"O={args.kernel_output.resolve()}", f"M={module_dir.resolve()}",
        "ARCH=arm64", "LLVM=1", "LLVM_IAS=1", f"-j{args.jobs}", "modules",
    ]
    (out / "build-command.txt").write_text(" ".join(command) + "\n")
    with build_log.open("wb") as log:
        result = subprocess.run(command, env=env, stdout=log, stderr=subprocess.STDOUT)
    if result.returncode:
        tail = build_log.read_text(errors="replace")[-12000:]
        raise SystemExit(f"Kbuild failed rc={result.returncode}; see {build_log}\n{tail}")

    built = module_dir / "pinctrl-spmi-gpio.ko"
    module_out = out / "pinctrl-spmi-gpio.ko"
    shutil.copy2(built, module_out)
    modinfo = subprocess.run(["modinfo", str(module_out)], check=True, text=True,
                             stdout=subprocess.PIPE).stdout
    aliases = [line.split(":", 1)[1].strip() for line in modinfo.splitlines()
               if line.startswith("alias:")]
    vermagic = next((line.split(":", 1)[1].strip() for line in modinfo.splitlines()
                    if line.startswith("vermagic:")), "")
    if vermagic.split()[0] != VERMAGIC:
        raise SystemExit(f"built module vermagic mismatch: {vermagic}")
    if not any(alias.startswith("of:N*T*Cqcom,spmi-gpio") for alias in aliases):
        raise SystemExit("built module has no qcom,spmi-gpio OF alias")
    for alias in ("of:N*T*Cqcom,pm8150-gpio", "of:N*T*Cqcom,pm8150b-gpio",
                  "of:N*T*Cqcom,pm8150l-gpio", "of:N*T*Cqcom,pm8009-gpio"):
        if not any(item.startswith(alias) for item in aliases):
            raise SystemExit(f"built module lost preserved chip-specific OF alias {alias}")

    manifest = [
        f"source_original_sha256={sha(source_data)}",
        f"source_patched_sha256={sha(patched)}",
        f"base_module_sha256={sha(base_data)}",
        f"kernel_config_sha256={sha(config.read_bytes())}",
        f"module_symvers_sha256={sha(symvers.read_bytes())}",
        f"patched_module_sha256={sha(module_out.read_bytes())}",
        f"vermagic={vermagic}",
        "generic_match_policy=SPMI-parent-only; ngpios=reg-size/0x100; invalid windows reject",
        "merged-DT expected mappings: PM8150 0xa00->10; PM8150B 0xc00->12; PM8150L 0xc00->12; PM8009 0x400->4; I2C PM8008 parent rejected",
    ]
    (out / "build-manifest.txt").write_text("\n".join(manifest) + "\n")
    print(f"built {module_out}")
    print(f"sha256={sha(module_out.read_bytes())} vermagic={vermagic}")
    print("generic-compatible SPMI window mapping: 0xa00->10, 0xc00->12, 0x400->4")


if __name__ == "__main__":
    run()

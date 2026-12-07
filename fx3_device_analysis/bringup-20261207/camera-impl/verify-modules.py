#!/usr/bin/env python3
"""Check both external modules against boot-19d's pinned export set."""
import json
from pathlib import Path
import re
import subprocess

HERE = Path(__file__).resolve().parent
VERMAGIC = "5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64"


def command(*args):
    return subprocess.check_output(args, text=True).strip()


def exports(*paths):
    result = {}
    for path in paths:
        for row in path.read_text().splitlines():
            crc, symbol, provider, *_ = row.split()
            result.setdefault(symbol, set()).add((int(crc, 16), Path(provider).name))
    return result


def inspect(module, providers):
    vermagic = command("modinfo", "-F", "vermagic", module)
    readelf = command("readelf", "--wide", "--symbols", module)
    imports, cfi = set(), False
    for line in readelf.splitlines():
        fields = line.split()
        if not fields or not re.fullmatch(r"\d+:", fields[0]) or len(fields) < 8:
            continue
        _, _, _, _, bind, _, index, name, *_ = fields
        if index == "UND" and bind == "GLOBAL":
            imports.add(name)
        cfi |= name == "__cfi_check" and index != "UND"
    versions = {
        name: int(crc, 16)
        for crc, name in map(str.split, command("modprobe", "--show-modversions", module).splitlines())
    }
    unresolved = sorted((imports | versions.keys()) - providers.keys())
    unversioned = sorted(imports - versions.keys())
    ambiguous = sorted(name for name in imports | versions.keys()
                       if len(providers.get(name, ())) > 1)
    mismatches = sorted(name for name, crc in versions.items()
                        if name in providers and not any(entry[0] == crc for entry in providers[name]))
    result = {"vermagic": vermagic, "cfi_check": cfi,
              "depends": command("modinfo", "-F", "depends", module),
              "strong_undefined": len(imports), "modversions": len(versions),
              "unresolved": unresolved, "crc_mismatches": mismatches,
              "unversioned": unversioned, "ambiguous_providers": ambiguous}
    result["pass"] = (vermagic == VERMAGIC and cfi and
                      not any((unresolved, mismatches, unversioned, ambiguous)))
    return result


def main():
    baseline = (HERE / "kernel-out/Module.symvers", HERE.parent / "all-exports.symvers",
                HERE.parent / "ramdisk-exports.symvers")
    camcc, camera = (HERE / "out" / name for name in ("camcc-sm8250.ko", "camera.ko"))
    flash = HERE / "out/leds-qpnp-flash-v2.ko"
    flash_symvers = HERE / "flash-led/Module.symvers"
    results = {
        flash.name: inspect(flash, exports(*baseline)),
        camcc.name: inspect(camcc, exports(*baseline)),
        camera.name: inspect(camera, exports(*baseline, HERE / "camcc/Module.symvers", flash_symvers)),
    }
    pm8008_providers = exports(*baseline, HERE / "pm8008/Module.symvers")
    for name in ("qcom-i2c-pmic.ko", "qcom_pm8008-regulator.ko", "pm8008-pinctrl-gpio.ko"):
        results[name] = inspect(HERE / "out" / name, pm8008_providers)
    results[flash.name]["pm8150l_alias"] = "qcom,qpnp-flash-led-v2" in command(
        "modinfo", "-F", "alias", flash)
    results[flash.name]["pass"] &= results[flash.name]["pm8150l_alias"]
    results[camera.name]["flash_dependency"] = "leds-qpnp-flash-v2" in results[
        camera.name]["depends"].split(",")
    results[camera.name]["pass"] &= results[camera.name]["flash_dependency"]
    alias = command("modinfo", "-F", "alias", camcc)
    results[camcc.name]["kona_v2_alias"] = "qcom,camcc-kona-v2" in alias
    results[camcc.name]["pass"] &= results[camcc.name]["kona_v2_alias"]
    text = json.dumps(results, indent=2) + "\n"
    (HERE / "out/module-validation.json").write_text(text)
    print(text, end="")
    return 0 if all(result["pass"] for result in results.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())

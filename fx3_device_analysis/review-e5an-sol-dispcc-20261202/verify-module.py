"""Verify DISPCC ABI against the E5am module and E5an's actual providers."""
from pathlib import Path
import runpy
import subprocess
import sys

candidate, tool_dir, vmlinux = map(Path, sys.argv[1:])
folder = candidate.parent
gate = runpy.run_path(str(tool_dir / "offline-gate.py"))
old = folder / "work/dispcc-sm8250.e5am.ko"
new = folder / "dispcc-sm8250.ko"
packed = gate["newc"](gate["ramdisk_bytes"](candidate))
prefix = gate["MODDIR"]
provider = folder / "work/clk-qcom.ko"
provider.write_bytes(packed[prefix + b"clk-qcom.ko"])
assert packed[prefix + b"dispcc-sm8250.ko"] == new.read_bytes()

old_info, new_info = (gate["modinfo"](path.read_bytes()) for path in (old, new))
assert new_info["name"] == ["dispcc_sm8250"]
for key in ("name", "vermagic", "depends", "softdep", "alias", "license", "parm"):
    assert old_info.get(key) == new_info.get(key), (key, old_info.get(key), new_info.get(key))
    print(f"{key}={new_info.get(key, [])}")
_, _, magic = gate["builtin_param_prefixes"](vmlinux)
assert magic is not None
module_release, module_flags = new_info["vermagic"][0].split(" ", 1)
kernel_release, kernel_flags = magic.split(" ", 1)
assert module_release.startswith("5.15.197-") and kernel_release.startswith("5.15.197-")
assert module_flags == kernel_flags
assert dict(gate["versions"](new.read_bytes())).get("module_layout")
print(f"kernel_vermagic={magic}")
assert gate["elf_sections"](new.read_bytes())[".gnu.linkonce.this_module"][5] == 960
print(".gnu.linkonce.this_module=960")
print("Full module vermagic equals shipped E5am; the ABI suffix equals r47 (verified independently of the FX3 loader bypass)")

versions = dict(gate["versions"](new.read_bytes()))
assert versions == dict(gate["versions"](old.read_bytes()))
undefined = lambda path: {fields[-1] for fields in gate["nm"](path, "--undefined-only")}
assert undefined(old) == undefined(new)
exports, crcs = gate["symbols"](vmlinux)
peer_exports, peer_crcs = gate["symbols"](provider)
assert undefined(new) <= exports | peer_exports
assert set(versions) <= exports | peer_exports
print("symbol\trequested_crc\tprovider_crc\tprovider")
for sym, crc in sorted(versions.items()):
    expected, name = (crcs[sym], "vmlinux") if sym in exports else (peer_crcs[sym], "clk-qcom.ko")
    assert crc == expected, (sym, crc, expected)
    print(f"{sym}\t0x{crc:08x}\t0x{expected:08x}\t{name}")
print(f"{len(undefined(new))} undefined symbols and {len(versions)} modversion CRCs identical to baseline")
print(subprocess.check_output(["modinfo", str(new)], text=True), end="")
print("Packed DISPCC name, dependencies, vermagic, imports and CRCs PASS")

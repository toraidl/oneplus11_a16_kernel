"""Verify the two replacement modules against the actual packed dependency closure."""
from pathlib import Path
import runpy
import sys

base, candidate, tools, vmlinux = map(Path, sys.argv[1:])
gate = runpy.run_path(str(tools / "offline-gate.py"))
old, new = (gate["newc"](gate["ramdisk_bytes"](image)) for image in (base, candidate))
root = candidate.parent
prefix = gate["MODDIR"]
kexports, kcrcs = gate["symbols"](vmlinux)
_, _, kernel_magic = gate["builtin_param_prefixes"](vmlinux)
assert kernel_magic is not None
print(f"kernel_vermagic={kernel_magic}")

load = new[prefix + b"modules.load"].decode().split()
order = {name: i for i, name in enumerate(load)}
deps = {}
for line in new[prefix + b"modules.dep"].decode().splitlines():
    name, _, dependencies = line.partition(":")
    deps[name] = dependencies.split()


def closure(name):
    found = set()
    ready = list(deps.get(name, []))
    while ready:
        dep = ready.pop()
        if dep not in found:
            found.add(dep)
            ready.extend(deps.get(dep, []))
    return sorted(found, key=order.__getitem__)


providers = {}


def module_path(name):
    directory = root / "work/abi-members"
    directory.mkdir(exist_ok=True)
    p = directory / name
    p.write_bytes(new[prefix + name.encode()])
    return p


def provider_symbols(name):
    if name not in providers:
        providers[name] = gate["symbols"](module_path(name))
    return providers[name]


rows = ["module\tsymbol\tcrc_requested\tcrc_provider\tprovider"]
for name in ("msm_drm.ko", "dispcc-sm8250.ko"):
    key = prefix + name.encode()
    source_path = module_path(name)
    old_path = source_path.with_suffix(".baseline.ko")
    old_path.write_bytes(old[key])
    info, baseline = (gate["modinfo"](data) for data in (new[key], old[key]))
    assert info["name"] == [name.removesuffix(".ko").replace("-", "_")]
    for field in ("name", "vermagic", "depends", "softdep", "alias"):
        assert info.get(field) == baseline.get(field), (name, field)
        if field != "alias":
            print(f"{name}: {field}={info.get(field, [])}")
    assert info["vermagic"][0].split(" ", 1)[1] == kernel_magic.split(" ", 1)[1]
    assert gate["elf_sections"](new[key])[".gnu.linkonce.this_module"][5] == 960
    versions = dict(gate["versions"](new[key]))
    old_versions = dict(gate["versions"](old[key]))
    assert "module_layout" in versions
    new_undefined = {fields[-1] for fields in gate["nm"](source_path, "--undefined-only")}
    old_undefined = {fields[-1] for fields in gate["nm"](old_path, "--undefined-only")}
    added = new_undefined - old_undefined
    assert added <= ({"of_node_name_eq"} if name == "msm_drm.ko" else set()), (name, added)
    assert set(versions) - set(old_versions) <= added
    assert all(old_versions[sym] == crc for sym, crc in versions.items() if sym in old_versions)
    reach = closure(name)
    assert all(order[dep] < order[name] for dep in reach)
    for sym in sorted(new_undefined | versions.keys()):
        if sym in kexports:
            provider, expected = "vmlinux", kcrcs.get(sym)
        else:
            owners = [(dep, crcs.get(sym)) for dep in reach
                      for exports, crcs in [provider_symbols(dep)] if sym in exports]
            assert len(owners) == 1, (name, sym, owners)
            provider, expected = owners[0]
        actual = versions.get(sym)
        if actual is not None:
            assert actual == expected, (name, sym, actual, expected)
        rows.append(f"{name}\t{sym}\t{actual:#010x}\t{expected:#010x}\t{provider}"
                    if actual is not None else f"{name}\t{sym}\t-\t-\t{provider}")
    print(f"{name}: this_module=960, undefined={len(new_undefined)}, CRCs={len(versions)}, "
          f"import additions={sorted(added)}, import removals={sorted(old_undefined - new_undefined)}")
    print(f"{name}: ordered dependency closure={', '.join(reach)}")

(root / "work/target-crc-imports.tsv").write_text("\n".join(rows) + "\n")
print("Target module ABI and packed dependency closure PASS")

#!/usr/bin/env python3
"""Compare the strict rebuild (ko/) with the merge-stage ko set: exports, __versions, text/data section sizes."""
import json, pathlib, runpy, subprocess
H = pathlib.Path(__file__).resolve().parent
G = runpy.run_path(str(H.parents[1] / "review-r47-qseecom-module-20261201/tools/offline-gate.py"))
M = H.parent / "slice-merge"
RE = "/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/llvm-readelf"
def secs(p):
    out = subprocess.check_output([RE, "-SW", str(p)], text=True)
    r = {}
    for l in out.splitlines():
        if "] ." in l:
            f = l.split("] ", 1)[1].split(); r[f[0]] = f[4]
    return r
nd = 0
for m in json.load(open(M / "manifest.json"))["modules"]:
    if not m["strict_modpost_pass"]: continue
    a, b = M / "ko" / m["path"], H / "ko" / pathlib.Path(m["path"]).name
    va, vb = dict(G["versions"](a.read_bytes())), dict(G["versions"](b.read_bytes()))
    ea, _ = G["symbols"](a); eb, _ = G["symbols"](b)
    sa, sb = secs(a), secs(b)
    big = sorted(k for k in set(sa) | set(sb) if sa.get(k) != sb.get(k) and k not in (".BTF", ".rodata", ".strtab", ".shstrtab") and not k.startswith((".debug", ".rela.data", ".data", ".symtab")) and ".llvm." not in k)
    crc = {k: (hex(va.get(k, 0)), hex(vb.get(k, 0))) for k in set(va) | set(vb) if va.get(k) != vb.get(k)}
    print(f"{m['path']}: exports_equal={ea == eb} import_set_equal={set(va) == set(vb)} crc_delta={crc or 'none'} other_section_delta={big or 'none'}")

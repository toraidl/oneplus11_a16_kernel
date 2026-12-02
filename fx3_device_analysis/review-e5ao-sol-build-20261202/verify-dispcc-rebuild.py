"""Audit the staged rebuild against the exact clock payload selected for E5ao."""
import hashlib
from pathlib import Path
import runpy
import sys

rebuilt, reference, gate_path = map(Path, sys.argv[1:])
gate = runpy.run_path(str(gate_path))
new, old = (path.read_bytes() for path in (rebuilt, reference))
print(f"rebuilt_sha256={hashlib.sha256(new).hexdigest()}")
print(f"candidate_sha256={hashlib.sha256(old).hexdigest()}")
nsecs, osecs = (gate["elf_sections"](data) for data in (new, old))
assert nsecs.keys() == osecs.keys()
for name, n in nsecs.items():
    o = osecs[name]
    assert n[1:4] == o[1:4], name
    same_data = n[1] == 8 or new[n[4]:n[4] + n[5]] == old[o[4]:o[4] + o[5]]
    if n[5] == o[5] and same_data:
        continue
    print(f"differing_section={name} old_size={o[5]} new_size={n[5]}")
    assert (name.startswith((".debug_", ".rela.debug_")) or
            name in {".note.gnu.build-id", ".modinfo", ".symtab"}), name
ninfo, oinfo = (gate["modinfo"](data) for data in (new, old))
print(f"rebuilt_scmversion={ninfo.pop('scmversion')}")
print(f"candidate_scmversion={oinfo.pop('scmversion')}")
assert ninfo == oinfo
assert gate["nm"](rebuilt) == gate["nm"](reference)
assert dict(gate["versions"](new)) == dict(gate["versions"](old))
print("Runtime code/data and non-debug relocations are byte-identical")
print("Only debug data, ELF symbol metadata, SCM string and build ID differ")
print("DISPCC rebuild equivalence PASS")

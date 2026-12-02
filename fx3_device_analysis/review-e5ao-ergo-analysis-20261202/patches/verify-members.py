#!/usr/bin/env python3
"""Compare E5ao against the E5al base; exactly four newc records may change."""
from pathlib import Path
import hashlib
import runpy
import sys

base, candidate, tool_dir, out = map(Path, sys.argv[1:])
edit = runpy.run_path(str(tool_dir / "edit-initramfs.py"))
gate = runpy.run_path(str(tool_dir / "offline-gate.py"))
before = list(edit["entries"](gate["ramdisk_bytes"](base)))
after = list(edit["entries"](gate["ramdisk_bytes"](candidate)))
expected_files = {
    b"lib/modules/5.15/msm_drm.ko": out / "src/display-drivers/msm/msm_drm.ko",
    b"lib/modules/5.15/dispcc-sm8250.ko": out / "src/clocks/dispcc-sm8250.ko",
    b"fx3-drm-test": out / "work/fx3-drm-test",
    b"lib/modules/5.15/modules.options": out / "work/modules.options",
}
base_hashes = {
    b"lib/modules/5.15/msm_drm.ko": "cda298eef83b537fe06a02d6b10853bd06c7051e08a7830eccdd236850c9ba7c",
    b"lib/modules/5.15/dispcc-sm8250.ko": "85991c6c4a54a289b7c6a2aa45549724bcc24246f1185636588748fb1627f83b",
    b"fx3-drm-test": "de4ee99200517ee10724c42a68865a3f102cd782fc5e1106887994f97313c4c4",
    b"lib/modules/5.15/modules.options": "52228acca6224fe396a15799815234d8f22511bd639038afb9b51b4818af5f83",
}

def digest(data):
    return hashlib.sha256(data).hexdigest()

assert len(before) == len(after)
assert len({record[0] for record in before}) == len(before)
rows = ["member\tresult\told_size\tnew_size\told_sha256\tnew_sha256"]
changed = set()
for old, new in zip(before, after):
    name, old_fields, old_data, _ = old
    new_name, new_fields, new_data, _ = new
    assert name == new_name, (name, new_name)
    if name in expected_files:
        assert digest(old_data) == base_hashes[name], name
        assert new_data == expected_files[name].read_bytes(), name
        assert old_data != new_data, name
        assert old_fields[:6] == new_fields[:6] and old_fields[7:] == new_fields[7:], name
        status = "replaced"
        changed.add(name)
    else:
        assert old == new, name
        status = "identical"
    rows.append(
        f"{name.decode()}\t{status}\t{len(old_data)}\t{len(new_data)}\t"
        f"{digest(old_data)}\t{digest(new_data)}"
    )
assert changed == set(expected_files), changed
(out / "work/member-readback.tsv").write_text("\n".join(rows) + "\n")
print(f"{len(before)} newc records including trailer; exactly {len(changed)} replacements")
for name in sorted(changed):
    print(f"replaced {name.decode()} sha256={digest(expected_files[name].read_bytes())}")
for name in (b"init", b"lib/modules/5.15/modules.load", b"lib/modules/5.15/modules.dep"):
    data = next(data for member, _, data, _ in after if member == name)
    print(f"identical {name.decode()} sha256={digest(data)}")
print("E5ao four-member delta PASS")

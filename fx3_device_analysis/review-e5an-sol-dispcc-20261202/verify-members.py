"""Compare every record from the actual E5am and E5an boot payloads."""
import hashlib
from pathlib import Path
import runpy
import sys

base, candidate, tool_dir = map(Path, sys.argv[1:])
out = candidate.parent
edit = runpy.run_path(str(tool_dir / "edit-initramfs.py"))
gate = runpy.run_path(str(tool_dir / "offline-gate.py"))
before = list(edit["entries"](gate["ramdisk_bytes"](base)))
after = list(edit["entries"](gate["ramdisk_bytes"](candidate)))
target = b"lib/modules/5.15/dispcc-sm8250.ko"
desired = (out / "dispcc-sm8250.ko").read_bytes()


def digest(data):
    return hashlib.sha256(data).hexdigest()


assert len(before) == len(after)
assert len({record[0] for record in before}) == len(before)
rows = ["member\tresult\told_size\tnew_size\told_sha256\tnew_sha256"]
members = {}
for old, new in zip(before, after):
    name, old_fields, old_data, _ = old
    new_name, new_fields, new_data, _ = new
    assert name == new_name, (name, new_name)
    if name == target:
        assert digest(old_data) == "85991c6c4a54a289b7c6a2aa45549724bcc24246f1185636588748fb1627f83b"
        assert new_data == desired and old_data != new_data
        assert old_fields[:6] == new_fields[:6] and old_fields[7:] == new_fields[7:]
        (out / "work/dispcc-sm8250.e5am.ko").write_bytes(old_data)
        status = "replaced"
    else:
        assert old == new, name
        status = "identical"
    members[name] = status, digest(new_data)
    rows.append(f"{name.decode()}\t{status}\t{len(old_data)}\t{len(new_data)}\t{digest(old_data)}\t{digest(new_data)}")

assert set(name for name, (status, _) in members.items() if status == "replaced") == {target}
assert members[b"init"][1] == "90d0087e369220b3c481333af19df6366168912228c8a9859036fbf7594aaf28"
assert members[b"fx3-drm-test"][1] == "9386bddf95c2055df25f612036ec5c1db1a55c67eb5dfbb71aa9a06163420000"
assert members[b"lib/modules/5.15/msm_drm.ko"][1] == "cda298eef83b537fe06a02d6b10853bd06c7051e08a7830eccdd236850c9ba7c"
(out / "newc-member-readback.tsv").write_text("\n".join(rows) + "\n")
print(f"{len(members)} newc records including trailer, {len(members)-1} raw records byte-identical")
for name in (b"init", b"fx3-drm-test", b"lib/modules/5.15/msm_drm.ko",
             b"lib/modules/5.15/modules.load", b"lib/modules/5.15/modules.options", target):
    print(f"{name.decode()} {members[name][0]} sha256={members[name][1]}")
print("Packed newc identity and single replacement PASS")

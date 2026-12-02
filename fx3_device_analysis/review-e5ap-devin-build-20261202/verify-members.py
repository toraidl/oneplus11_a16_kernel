#!/usr/bin/env python3
"""Gate 5: strict newc delta. Exactly four records may change versus E5al.

usage: verify-members.py BASE_CPIO_GZ BASE_IMG CANDIDATE_IMG TOOLS_DIR BUILD_DIR
Every other record (header, name, padding and data bytes) must be identical.
"""
from pathlib import Path
import gzip
import hashlib
import runpy
import sys

base_cpio, base_img, candidate, tool_dir, out = map(Path, sys.argv[1:])
edit = runpy.run_path(str(tool_dir / "edit-initramfs.py"))
gate = runpy.run_path(str(tool_dir / "offline-gate.py"))
raw_base = gzip.decompress(base_cpio.read_bytes())
assert gate["ramdisk_bytes"](base_img) == raw_base, "E5al image ramdisk != initramfs-e5al.cpio.gz"
before = list(edit["entries"](raw_base))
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


print(f"base records={len(before)} candidate records={len(after)}")
assert len(before) == len(after), "record count changed"
assert len({r[0] for r in before}) == len(before), "duplicate names in base"
assert [r[0] for r in before] == [r[0] for r in after], "record names/order changed"
rows = ["member\tresult\tmode\told_size\tnew_size\told_sha256\tnew_sha256"]
changed, identical = set(), 0
for old, new in zip(before, after):
    name, old_fields, old_data, old_raw = old
    _, new_fields, new_data, new_raw = new
    if name in expected_files:
        assert digest(old_data) == base_hashes[name], (name, "base hash")
        assert new_data == expected_files[name].read_bytes(), (name, "payload")
        assert old_data != new_data, (name, "unchanged")
        # Only c_filesize (field 6) may change; inode/mode/uid/gid/nlink/mtime/dev/namesize stay.
        assert old_fields[:6] == new_fields[:6] and old_fields[7:] == new_fields[7:], name
        status = "replaced"
        changed.add(name)
    else:
        assert old_raw == new_raw, (name, "record bytes differ")
        status = "identical"
        identical += 1
    rows.append(f"{name.decode()}\t{status}\t{old_fields[1]:o}\t{len(old_data)}\t{len(new_data)}\t"
                f"{digest(old_data)}\t{digest(new_data)}")
assert changed == set(expected_files), changed
assert identical == len(before) - 4 == 90, identical
(out / "member-readback.tsv").write_text("\n".join(rows) + "\n")
print(f"{len(before)} newc records including TRAILER!!!; replaced={len(changed)} identical={identical}")
for name in sorted(changed):
    data = next(d for n, _, d, _ in after if n == name)
    print(f"readback {name.decode()} size={len(data)} sha256={digest(data)} == {expected_files[name].relative_to(out)}")
for name in (b"init", b"lib/modules/5.15/modules.load", b"lib/modules/5.15/modules.dep",
             b"lib/modules/5.15/mdss-pll.ko", b"lib/modules/5.15/clk-qcom.ko"):
    data = next((d for n, _, d, _ in after if n == name), None)
    if data is not None:
        print(f"identical {name.decode()} sha256={digest(data)}")
print("E5ap strict four-member newc delta PASS")

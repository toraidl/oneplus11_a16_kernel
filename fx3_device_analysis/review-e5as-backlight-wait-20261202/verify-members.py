#!/usr/bin/env python3
"""Gate 6a: strict newc delta. Exactly one record (fx3-drm-test) may change versus E5ar.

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
assert gate["ramdisk_bytes"](base_img) == raw_base, "E5ar image ramdisk != initramfs-e5ar.cpio.gz"
before = list(edit["entries"](raw_base))
after = list(edit["entries"](gate["ramdisk_bytes"](candidate)))
key = b"fx3-drm-test"
expected = {key: out / "work/fx3-drm-test"}
base_hash = {key: "b114f43fc1999f8a798638535e65ca24e61f817a9a53f467700b551d251fb743"}
# E5ar payloads that must stay byte-identical (brief).
pinned = {
    b"lib/modules/5.15/mdss-pll.ko": "8c0812509a4da3fdfbfd22a47d92e50975a75809a9b6b3adb6f6cbca6105ecd0",
    b"lib/modules/5.15/msm_drm.ko": "45ab9c59a5c2ce5dc72381e0bca0d56107f9d3cb00c90ab38fbe0c16220cde22",
    b"lib/modules/5.15/dispcc-sm8250.ko": "dd866fe96ed273c77b425d9a8532295b1a0c1a88ef0b27260a6ec6713b5d8767",
    b"lib/modules/5.15/modules.options": "d8de2285dd9c883c304846e1251f714bc1f443f94fbd9ac45c8ec1374ef4263f",
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


print(f"base records={len(before)} candidate records={len(after)}")
assert len(before) == len(after) == 94, "record count changed"
assert len({r[0] for r in before}) == len(before), "duplicate names in base"
assert [r[0] for r in before] == [r[0] for r in after], "record names/order changed"
rows = ["member\tresult\tmode\told_size\tnew_size\told_sha256\tnew_sha256"]
changed, identical = set(), 0
for old, new in zip(before, after):
    name, old_fields, old_data, old_raw = old
    _, new_fields, new_data, new_raw = new
    if name in expected:
        assert digest(old_data) == base_hash[name], (name, "base hash")
        assert new_data == expected[name].read_bytes(), (name, "payload")
        assert old_data != new_data, (name, "unchanged")
        # Only c_filesize (field 6) may change.
        assert old_fields[:6] == new_fields[:6] and old_fields[7:] == new_fields[7:], name
        status = "replaced"
        changed.add(name)
    else:
        assert old_raw == new_raw, (name, "record bytes differ")
        status = "identical"
        identical += 1
    if name in pinned:
        assert digest(new_data) == pinned[name], (name, "E5ar pinned payload changed")
    rows.append(f"{name.decode()}\t{status}\t{old_fields[1]:o}\t{len(old_data)}\t{len(new_data)}\t"
                f"{digest(old_data)}\t{digest(new_data)}")
assert changed == set(expected), changed
assert identical == 93, identical
(out / "member-readback.tsv").write_text("\n".join(rows) + "\n")
print(f"{len(before)} newc records including TRAILER!!!; replaced={len(changed)} identical={identical}")
data = next(d for n, _, d, _ in after if n == key)
print(f"readback {key.decode()} size={len(data)} sha256={digest(data)} == work/fx3-drm-test")
for name, h in pinned.items():
    print(f"pinned E5ar payload identical {name.decode()} sha256={h}")
for name in (b"init", b"lib/modules/5.15/modules.load", b"lib/modules/5.15/modules.dep", b"lib/modules/5.15/clk-qcom.ko",
             b"lib/modules/5.15/msm_drm.ko", b"lib/modules/5.15/mdss-pll.ko"):
    d = next(d for n, _, d, _ in after if n == name)
    print(f"identical {name.decode()} sha256={digest(d)}")
print("E5as strict one-member newc delta PASS")

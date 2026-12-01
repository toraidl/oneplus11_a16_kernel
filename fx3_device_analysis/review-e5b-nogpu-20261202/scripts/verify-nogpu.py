#!/usr/bin/env python3
"""E5b-noGPU payload readback.

usage: verify-nogpu.py IMAGE KERNEL RAMDISK DTB CMDLINE_FILE REFERENCE_IMG BASE_RAMDISK

Header must equal REFERENCE_IMG (r47m-sg) except the kernel (8), ramdisk (16)
and DTB (1648) size fields; kernel/ramdisk/DTB payloads must be byte-identical
to the inputs with zero padding; the ramdisk must differ from BASE_RAMDISK only
in the five listed records and add fx3-ion.ko.
"""
import gzip
import hashlib
import struct
import sys
from pathlib import Path

image, kernel, ramdisk, dtb, cmdline, ref, base = map(Path, sys.argv[1:])
data, refd = image.read_bytes(), ref.read_bytes()
sha = lambda b: hashlib.sha256(b).hexdigest()
assert data[:8] == b"ANDROID!"
page, version = struct.unpack_from("<II", data, 36)
assert (page, version) == (4096, 2)
size_fields = set(range(8, 12)) | set(range(16, 20)) | set(range(1648, 1652))
diff = [i for i in range(4096) if data[i] != refd[i] and i not in size_fields]
assert not diff, f"header differs at {diff[:8]}"
cmd = (data[64:576] + data[608:1632]).split(b"\0", 1)[0]
assert cmd == cmdline.read_bytes().rstrip(b"\n")
print(f"header: ANDROID! page={page} version={version} cmdline_len={len(cmd)} "
      f"cmdline_sha256={sha(cmd)}")
print("header: identical to reference except kernel/ramdisk/dtb size fields")
offset = page
for label, item, field in (("kernel", kernel, 8), ("ramdisk", ramdisk, 16), ("dtb", dtb, 1648)):
    size, = struct.unpack_from("<I", data, field)
    blob = item.read_bytes()
    assert data[offset:offset + size] == blob, label
    pad_end = offset + ((size + page - 1) & ~(page - 1))
    assert not any(data[offset + size:pad_end]), f"{label} padding"
    print(f"{label}: offset={offset} size={size} sha256={sha(blob)} == {item.name} "
          f"(byte-for-byte), padding zero")
    if label == "kernel":
        i = blob.find(b"Linux version 5.")
        print("kernel banner:", blob[i:blob.index(b"\n", i)].decode())
    offset = pad_end
assert offset == len(data)
print(f"total: {len(data)} bytes, sha256={sha(data)}")


def records(path):
    raw = gzip.decompress(path.read_bytes())
    pos, out = 0, {}
    while True:
        f = [int(raw[i:i + 8], 16) for i in range(pos + 6, pos + 110, 8)]
        name_end = pos + 110 + f[11]
        name = raw[pos + 110:name_end - 1].decode()
        start = (name_end + 3) & ~3
        end = (start + f[6] + 3) & ~3
        out[name] = (f, raw[start:start + f[6]])
        pos = end
        if name == "TRAILER!!!":
            return out


a, b = records(base), records(ramdisk)
same = [n for n in a if n in b and a[n][1] == b[n][1] and a[n][0][1:6] == b[n][0][1:6]]
changed = sorted(n for n in a if n in b and n not in same)
added = sorted(n for n in b if n not in a)
removed = sorted(n for n in a if n not in b)
expected_changed = {
    "fx3-early-adb",
    "lib/modules/5.15/qseecom.ko",
    "lib/modules/5.15/modules.load",
    "lib/modules/5.15/modules.dep",
}
assert set(changed) == expected_changed, changed
assert added == ["fx3-ion-probe", "lib/modules/5.15/fx3-ion.ko"], added
assert not removed, removed
print(f"cpio delta vs {base.name}: {len(same)} records identical, "
      f"changed={changed}, added={added}, removed={removed}")
for n in changed + added:
    print(f"  {n}: {sha(b[n][1])} mode={b[n][0][1]:o} uid={b[n][0][2]} gid={b[n][0][3]}")
for forbidden in ("lib/modules/5.15/mdt_loader.ko", "lib/modules/5.15/gpucc-sm8250.ko",
                  "lib/modules/5.15/msm_kgsl.ko"):
    assert forbidden not in b, f"GPU module unexpectedly present: {forbidden}"
load = b["lib/modules/5.15/modules.load"][1].decode().split()
print("load order:", ", ".join(f"{m}={load.index(m) + 1}" for m in
      ("ufs_qcom.ko", "qcom-scm.ko", "fx3-ion.ko", "qseecom.ko", "sg.ko")))
assert "mdt_loader.ko" not in load and "gpucc-sm8250.ko" not in load and "msm_kgsl.ko" not in load
print(f"modules.load entries: {len(load)}; no GPU modules")
print("RESULT PASS")

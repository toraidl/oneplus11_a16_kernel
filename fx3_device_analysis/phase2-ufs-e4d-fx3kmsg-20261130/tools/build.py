#!/usr/bin/env python3
"""Build E4d: E4 stock ramdisk + fx3kmsg panic dumper as first module.

Offline only.  The only functional changes versus E4 are:
  * add lib/modules/5.15/fx3kmsg.ko (controlled-ABI, no KASAN imports)
  * modules.load: fx3kmsg.ko first, then the unchanged 50-module list
  * modules.dep: add the fx3kmsg.ko line
Everything else (stock init/fstab/AVB keys, kernel, DTB, cmdline, 50 modules)
is byte-identical to phase2-ufs-e4.
"""
import gzip
import hashlib
import json
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TASK = HERE.parent
OUT = TASK / "candidate"
EV = OUT / "evidence"
INP = TASK / "inputs"


def sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha(path):
    return sha_bytes(Path(path).read_bytes())


def must(cond, msg):
    if not cond:
        raise SystemExit("FAIL: " + msg)


def parse_newc(data):
    rows = []
    off = 0
    while off + 110 <= len(data):
        h = data[off:off + 110]
        must(h[:6] == b"070701", f"bad newc magic at {off}")
        f = [int(h[6 + i * 8:14 + i * 8], 16) for i in range(13)]
        ns, sz = f[11], f[6]
        no = off + 110
        name = data[no:no + ns - 1].decode()
        fo = (no + ns + 3) & ~3
        end = fo + sz
        rows.append({"name": name, "fields": f, "data": data[fo:end],
                     "trailer": name == "TRAILER!!!"})
        if rows[-1]["trailer"]:
            break
        off = (end + 3) & ~3
    return rows


def newc(rows):
    out = bytearray()
    for r in rows:
        f = list(r["fields"])
        name = r["name"].encode() + b"\0"
        data = r["data"]
        if r["trailer"]:
            f = [0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, len(name), 0]
            data = b""
        else:
            f[6] = len(data)
            f[11] = len(name)
        out += b"070701" + b"".join(f"{x:08x}".encode() for x in f) + name
        out += b"\0" * ((4 - (110 + len(name)) % 4) % 4) + data
        out += b"\0" * ((4 - len(data) % 4) % 4)
    return bytes(out)


def parse_boot_header(blob):
    must(blob[:8] == b"ANDROID!", "boot magic")
    ks, ka, rs, ra = struct.unpack_from("<IIII", blob, 8)
    page = struct.unpack_from("<I", blob, 36)[0]
    hv = struct.unpack_from("<I", blob, 40)[0]
    hsz = struct.unpack_from("<I", blob, 1644)[0]
    c1 = blob[64:64 + 512].split(b"\0", 1)[0]
    c2 = blob[608:608 + 1024].split(b"\0", 1)[0]
    return {"kernel_size": ks, "ramdisk_size": rs, "page": page,
            "header_version": hv, "header_size": hsz,
            "cmdline": (c1 + c2).decode()}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    EV.mkdir(parents=True, exist_ok=True)

    e4_img = INP / "phase2-ufs-e4.img"
    e4_cpio = INP / "initramfs-e4.cpio"
    kernel = INP / "kernel.Image"
    dtb = INP / "dtb-v3e-clockfix.dtb"
    cmdline = INP / "cmdline.txt"
    fx = INP / "fx3kmsg-e4.ko"

    pins = {
        "e4_image": "92b7126d507fcca16eda5a138f0165c729526a410f0fb16afcb1a2665a11237b",
        "e4_cpio": "2a2ab2bb15ae92bef0bd705d25a4c13ec7b83de281adac7e822f73414d4170ff",
        "kernel": "5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4",
        "dtb": "76686b73d53d0820764db9fabea657c5cf82be22fa9be2ab33d65176d200a07b",
        "cmdline": "638796b8b985e0ca3b4104c1fbf7384ce730899159dfa42f90f2019ad6cfc4a5",
        "fx3kmsg": "3ee42414c405607486a3023c0d46ad6157c0f1dbe906cce350af6b0ae85f611b",
    }
    got = {"e4_image": sha(e4_img), "e4_cpio": sha(e4_cpio),
           "kernel": sha(kernel), "dtb": sha(dtb),
           "cmdline": sha(cmdline), "fx3kmsg": sha(fx)}
    for k, v in pins.items():
        must(got[k] == v, f"{k} pin {got[k]} != {v}")

    rows = parse_newc(e4_cpio.read_bytes())
    by_name = {r["name"]: r for r in rows}
    for required in ("init", "fstab.qcom", "oplus.fstab",
                     "lib/modules/5.15/modules.load",
                     "lib/modules/5.15/modules.dep"):
        must(required in by_name, "missing " + required)
    mod_names = [r["name"] for r in rows if r["name"].startswith("lib/modules/5.15/")
                 and r["name"].endswith(".ko")]
    must(len(mod_names) == 50, f"E4 module count {len(mod_names)}")
    must("lib/modules/5.15/fx3kmsg.ko" not in by_name, "fx3kmsg already present")
    must(sha_bytes(by_name["init"]["data"]) ==
         "8773fd85c7cabc2172622a4afb8b4a7bc99da604c7338abf75bd33ce54b51285",
         "stock init changed")

    # modules.load: fx3kmsg first, then the existing list.
    load = by_name["lib/modules/5.15/modules.load"]
    old_load = load["data"].decode()
    must(old_load.splitlines()[0] == "qcom-scm.ko", "E4 modules.load first")
    load["data"] = ("fx3kmsg.ko\n" + old_load).encode()
    # modules.dep: add one independent line.
    dep = by_name["lib/modules/5.15/modules.dep"]
    old_dep = dep["data"].decode()
    must("fx3kmsg.ko:" not in old_dep, "fx3kmsg dep already present")
    dep["data"] = ("fx3kmsg.ko:\n" + old_dep).encode()

    # append the module before the trailer
    max_ino = max(r["fields"][0] for r in rows)
    fxdata = fx.read_bytes()
    name = "lib/modules/5.15/fx3kmsg.ko"
    entry = {
        "name": name,
        "fields": [max_ino + 1, 0o100644, 0, 0, 1, 0, len(fxdata),
                   0, 0, 0, 0, len(name) + 1, 0],
        "data": fxdata,
        "trailer": False,
    }
    rows = rows[:-1] + [entry, rows[-1]]
    cpio = newc(rows)
    gz = gzip.compress(cpio, compresslevel=9, mtime=0)
    (OUT / "initramfs-e4d.cpio").write_bytes(cpio)
    (OUT / "initramfs-e4d.cpio.gz").write_bytes(gz)

    image = OUT / "phase2-ufs-e4d.img"
    r = subprocess.run([
        sys.executable, str(TASK / "tools/pack_boot.py"), str(image),
        str(kernel), str(OUT / "initramfs-e4d.cpio.gz"), str(dtb),
        cmdline.read_text().strip(),
    ], capture_output=True, text=True)
    (OUT / "pack_boot.log").write_text(r.stdout + r.stderr)
    must(r.returncode == 0, "pack_boot failed")
    img = image.read_bytes()
    hdr = parse_boot_header(img)
    must(hdr["header_version"] == 2 and hdr["page"] == 4096, "boot header")
    must(hdr["cmdline"] == cmdline.read_text().strip(), "cmdline mismatch")
    must(image.stat().st_size == len(img), "image size")

    # Verify the repacked cpio.
    rows2 = parse_newc(cpio)
    by2 = {x["name"]: x for x in rows2}
    mods2 = [x["name"] for x in rows2 if x["name"].startswith("lib/modules/5.15/")
             and x["name"].endswith(".ko")]
    must(len(mods2) == 51, f"E4d module count {len(mods2)}")
    must(sha_bytes(by2[name]["data"]) == pins["fx3kmsg"], "fx3kmsg payload")
    new_load = by2["lib/modules/5.15/modules.load"]["data"].decode().splitlines()
    must(new_load[:2] == ["fx3kmsg.ko", "qcom-scm.ko"], "modules.load order")
    must(new_load[1:] == old_load.splitlines(), "modules.load tail changed")
    must(by2["lib/modules/5.15/modules.dep"]["data"].decode().splitlines()[1:]
         == old_dep.splitlines(), "modules.dep tail changed")
    # all non-fx3kmsg entries must be byte-identical to E4
    for x in rows2:
        if x["name"] in (name, "lib/modules/5.15/modules.load",
                         "lib/modules/5.15/modules.dep") or x["trailer"]:
            continue
        y = by_name.get(x["name"])
        must(y is not None, "unexpected entry " + x["name"])
        must(x["fields"] == y["fields"] and x["data"] == y["data"],
             "entry changed " + x["name"])
    must(by2["init"]["data"] == by_name["init"]["data"], "init changed")

    checks = {
        "e4_pins": True,
        "stock_init_bytes": True,
        "e4_modules_50_preserved": True,
        "fx3kmsg_added": True,
        "module_count_51": True,
        "modules_load_first_fx3kmsg_second_qcom_scm": True,
        "modules_dep_added": True,
        "all_other_cpio_entries_unchanged": True,
        "kernel_dtb_cmdline_pinned": True,
        "boot_header_v2_page4096": True,
        "cmdline_header_exact": True,
        "gzip_mtime_zero": True,
    }
    must(all(checks.values()), "check failed")
    evidence = {
        "task": "phase2-ufs-e4d-fx3kmsg",
        "device_operations_performed": False,
        "git_committed": False,
        "inputs": got,
        "image": str(image),
        "image_sha256": sha_bytes(img),
        "image_size": len(img),
        "header": hdr,
        "initramfs_cpio_sha256": sha_bytes(cpio),
        "initramfs_cpio_gz_sha256": sha_bytes(gz),
        "module_count": 51,
        "fx3kmsg_sha256": pins["fx3kmsg"],
        "fx3kmsg_source": "kmsg515 source rebuilt against controlled 5.15 tree; no KASAN imports; module_layout=0x0222dd63",
        "checks": checks,
        "failed": [],
    }
    (EV / "static-checks.json").write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n")
    (TASK / "evidence.json").write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n")
    (TASK / "SHA256SUMS").write_text(
        f"{sha_bytes(img)}  candidate/phase2-ufs-e4d.img\n"
        f"{sha_bytes(cpio)}  candidate/initramfs-e4d.cpio\n"
        f"{sha_bytes(gz)}  candidate/initramfs-e4d.cpio.gz\n"
    )
    print("IMAGE", image)
    print("SHA256", sha_bytes(img))
    print("SIZE", len(img))
    print("CPIO", sha_bytes(cpio))
    print("GZ", sha_bytes(gz))
    print("MODULES 51")


if __name__ == "__main__":
    main()

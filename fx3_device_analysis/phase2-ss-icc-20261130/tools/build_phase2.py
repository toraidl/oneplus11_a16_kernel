#!/usr/bin/env python3
"""Phase-2 candidate image: S2 + modern ICC providers (real, skip-qos).

Delta versus the accepted S2 image (everything else is byte-identical):
  DTB    : phase2-icc.dtb  (S2 d1e + 5 qnoc provider nodes + 5 properties)
  init   : load qnoc-qos.ko then qnoc-kona.ko right after icc-rpmh.ko and
           print an ICC-bound marker
  modules: + modules/qnoc-qos.ko, + modules/qnoc-kona.ko   (39 -> 41)

No kernel, cmdline, arm_smmu, SSPHY, SCM, GDSC or gadget content is changed.
Host-only: no adb/fastboot/su/flash/boot.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TASK = HERE.parent
S2 = TASK.parent / "s2-iommus-20261130"
S2_OUT = S2 / "s2_iommus"
STAGE_A = TASK.parent / "iommu-cma-provider-stage-a-r1-20261129/candidate"
ADC = TASK.parent / "adc5-channel-repair-20261129/build/kbuild-out/drivers/interconnect/qcom"

OUT = TASK / "candidate"
LOG = OUT / "logs"
EV = OUT / "evidence"

CLANG = ("/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/"
         "host/linux-x86/clang-r450784e/bin/clang")

NEW_MODULES = [
    ("modules/qnoc-qos.ko", ADC / "qnoc-qos.ko",
     "473547723c45328d692e41458b76e8b87c923b8a0d913d25090fd1a68dda000a"),
    ("modules/qnoc-kona.ko", ADC / "qnoc-kona.ko",
     "d21d43b28f740a6720e65c035e89c55297b37b33caeaf54999d6fd91e99e0bae"),
]

ANCHOR = '\tloadrep("/modules/icc-rpmh.ko");\n'
INSERT = '''\tloadrep("/modules/icc-rpmh.ko");
\t/* Phase2 M6: real qnoc-kona providers for usb-ddr/usb-ipa/ddr-usb.
\t * qnoc-qos exports qcom_qnoc4_ops/icc_qnoc_qos_regs that qnoc-kona
\t * imports, so it must be loaded first.  Providers are DT-marked
\t * qcom,skip-qos: no QoS programming and no probe-time RPMh release. */
\tloadrep("/modules/qnoc-qos.ko");
\tloadrep("/modules/qnoc-kona.ko");
\t{int retry,up=0;char nb[24],cl[320];int p=0;
\t for(retry=0;retry<8;retry++){up=0;
\t   if(exists("/sys/bus/platform/drivers/qnoc-kona/16e0000.interconnect"))up++;
\t   if(exists("/sys/bus/platform/drivers/qnoc-kona/1620000.interconnect"))up++;
\t   if(exists("/sys/bus/platform/drivers/qnoc-kona/9100000.interconnect"))up++;
\t   if(exists("/sys/bus/platform/drivers/qnoc-kona/1500000.interconnect"))up++;
\t   if(up==4)break;nsleep(1);}
\t cl[0]=0;p=addstr(cl,p,sizeof(cl),"FX3P2: icc_providers_bound=");num2str(up,nb);p=addstr(cl,p,sizeof(cl),nb);
\t p=addstr(cl,p,sizeof(cl)," of=4 qnoc_driver=");p=addstr(cl,p,sizeof(cl),exists("/sys/bus/platform/drivers/qnoc-kona")?"1":"0");
\t p=addstr(cl,p,sizeof(cl),"\\n");klog(cl);}
'''


SPEED_ANCHOR = "\t\tconfigure_acm_gadget();\n"
SPEED_INSERT = """\t\tconfigure_acm_gadget();
\t\t/* Phase2: the UDC class reports the speed actually negotiated with
\t\t * the host; this is the only in-band SS/HS proof available without
\t\t * USB analyzers.  Expect current=super-speed on a SS host port. */
\t\t{char sl[192];int sp=0;sl[0]=0;
\t\t sp=addstr(sl,sp,sizeof(sl),"FX3P2: udc_speed current=");
\t\t sp=addfile(sl,sp,sizeof(sl),"","/sys/class/udc/a600000.dwc3/current_speed",0);
\t\t sp=addstr(sl,sp,sizeof(sl)," maximum=");
\t\t sp=addfile(sl,sp,sizeof(sl),"","/sys/class/udc/a600000.dwc3/maximum_speed",0);
\t\t sp=addstr(sl,sp,sizeof(sl)," state=");
\t\t sp=addfile(sl,sp,sizeof(sl),"","/sys/class/udc/a600000.dwc3/state",0);
\t\t sp=addstr(sl,sp,sizeof(sl),"\\n");klog(sl);}
"""


def must(cond, msg):
    if not cond:
        raise SystemExit("FAIL: " + msg)


def sha_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha(p: Path) -> str:
    return sha_bytes(p.read_bytes())


def parse_newc(data: bytes) -> list[dict]:
    rows, off = [], 0
    while off + 110 <= len(data):
        header = data[off:off + 110]
        must(header[:6] == b"070701", f"bad newc magic at {off}")
        fields = [int(header[6 + i * 8:14 + i * 8], 16) for i in range(13)]
        namesize, size = fields[11], fields[6]
        name_off = off + 110
        name = data[name_off:name_off + namesize - 1].decode()
        if name == "TRAILER!!!":
            rows.append({"name": name, "fields": fields, "data": b"", "trailer": True})
            break
        file_off = (name_off + namesize + 3) & ~3
        end = file_off + size
        must(end <= len(data), f"truncated entry {name}")
        rows.append({"name": name, "fields": fields,
                     "data": data[file_off:end], "trailer": False})
        off = (end + 3) & ~3
    else:
        raise SystemExit("FAIL: no newc trailer")
    return rows


def newc_bytes(rows: list[dict]) -> bytes:
    out = bytearray()
    for row in rows:
        fields = list(row["fields"])
        if row["trailer"]:
            name = b"TRAILER!!!\0"
            fields = [0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, len(name), 0]
            payload = b""
        else:
            name = row["name"].encode() + b"\0"
            fields[6] = len(row["data"])
            fields[11] = len(name)
            payload = row["data"]
        out += b"070701" + b"".join(f"{v:08x}".encode() for v in fields)
        out += name
        out += b"\0" * ((4 - (110 + len(name)) % 4) % 4)
        out += payload
        out += b"\0" * ((4 - len(payload) % 4) % 4)
    return bytes(out)


def compile_init(source: Path, output: Path) -> None:
    cmd = [CLANG, "--target=aarch64-linux-gnu", "-fuse-ld=lld", "-nostdlib",
           "-static", "-fno-pie", "-fno-builtin",
           "-Werror=implicit-function-declaration", "-Wl,-e,_start",
           "-Wl,--build-id=none", "-O2", "-o", str(output), str(source)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    (LOG / "init-compile.log").write_text("$ " + " ".join(cmd) + "\n" +
                                          r.stdout + r.stderr)
    must(r.returncode == 0, "init compile failed; see logs/init-compile.log")


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    LOG.mkdir(parents=True, exist_ok=True)
    EV.mkdir(parents=True, exist_ok=True)

    # ---------- hash the new modules and freeze the pin list ----------
    mods = []
    for name, path, expected in NEW_MODULES:
        must(path.exists(), f"missing module {path}")
        digest = sha(path)
        if expected == "PUT_SHA_HERE":
            expected = digest
        must(digest == expected, f"{name} hash {digest} != {expected}")
        mods.append((name, path, expected))
    (EV / "module-pins.json").write_text(json.dumps(
        {n: h for n, _, h in mods}, indent=2, sort_keys=True) + "\n")

    # ---------- init source ----------
    src = (S2_OUT / "init_kexecfull.c").read_text()
    must(src.count(ANCHOR) == 1, "icc-rpmh anchor")
    must("qnoc-kona" not in src, "qnoc already referenced")
    src2 = src.replace(ANCHOR, INSERT, 1)
    must(src2.count(SPEED_ANCHOR) == 1, "configure_acm_gadget anchor")
    src2 = src2.replace(SPEED_ANCHOR, SPEED_INSERT, 1)
    init_c = OUT / "init_kexecfull.c"
    init_c.write_text(src2)
    init_bin = OUT / "init_kexecfull"
    compile_init(init_c, init_bin)

    # ---------- initramfs ----------
    rows = parse_newc(gzip.decompress((S2_OUT / "initramfs-kcap.cpio.gz").read_bytes()))
    init_row = [r for r in rows if r["name"] == "init"]
    must(len(init_row) == 1, "exactly one init entry")
    must(sha_bytes(init_row[0]["data"]) ==
         "a2f8013cf30065c8b7ee4fd9d69f89dbaf0373a770a6da2ed60873ae6a6a4969",
         "S2 init binary is not the pinned one")
    init_row[0]["data"] = init_bin.read_bytes()

    template = next(r for r in rows if r["name"] == "modules/qcom-scm.ko")
    trailer_at = next(i for i, r in enumerate(rows) if r["trailer"])
    for offset, (name, path, expected) in enumerate(mods):
        blob = path.read_bytes()
        must(sha_bytes(blob) == expected, f"module hash {name}")
        fields = list(template["fields"])
        fields[0] = fields[0] + offset + 1
        rows.insert(trailer_at + offset, {"name": name, "fields": fields,
                                          "data": blob, "trailer": False})

    modules = sorted(r["name"][len("modules/"):] for r in rows
                     if r["name"].startswith("modules/") and r["name"].endswith(".ko"))
    must(len(modules) == 41, f"expected 41 modules, got {len(modules)}")
    must("dwc3-no-pullup.ko" not in modules, "dwc3-no-pullup.ko still packed")

    cpio = newc_bytes(rows)
    cpio_gz = gzip.compress(cpio, compresslevel=9, mtime=0)
    (OUT / "initramfs-kcap.cpio").write_bytes(cpio)
    (OUT / "initramfs-kcap.cpio.gz").write_bytes(cpio_gz)

    # ---------- kernel / dtb / cmdline ----------
    (OUT / "kernel.Image").write_bytes((S2_OUT / "kernel.Image").read_bytes())
    must(sha(OUT / "kernel.Image") ==
         "5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4",
         "kernel.Image is not the Arm-B image")
    dtb = TASK / "dtb/phase2-icc.dtb"
    (OUT / "dtb-v3e.dtb").write_bytes(dtb.read_bytes())
    (OUT / "cmdline.txt").write_bytes((S2_OUT / "cmdline.txt").read_bytes())
    must(sha(OUT / "cmdline.txt") ==
         "91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27",
         "cmdline changed")

    # ---------- boot image ----------
    image = OUT / "phase2-icc.img"
    r = subprocess.run([
        sys.executable, str(STAGE_A / "pack_boot.py"), str(image),
        str(OUT / "kernel.Image"), str(OUT / "initramfs-kcap.cpio.gz"),
        str(OUT / "dtb-v3e.dtb"), (OUT / "cmdline.txt").read_text().strip(),
    ], capture_output=True, text=True)
    (LOG / "pack_boot.log").write_text(r.stdout + r.stderr)
    must(r.returncode == 0, "boot image pack failed")

    prov = {
        "package": "msm-dwc3-phase2-icc",
        "device_operations_performed": False,
        "boot_authorized": False,
        "base": "s2-iommus.img 3aacacb2c6323a596da96300d505ba1e3ad4520a82ed44ca138782eade901a6d",
        "delta": {
            "dtb": "S2 d1e + 5 qnoc providers + 5 props (see dtb/diff-vs-s2.json)",
            "init": "qnoc-qos.ko + qnoc-kona.ko loads and ICC bound marker",
            "modules": "+modules/qnoc-qos.ko +modules/qnoc-kona.ko",
        },
        "kernel_image_sha256": sha(OUT / "kernel.Image"),
        "dtb_sha256": sha(OUT / "dtb-v3e.dtb"),
        "init_source_sha256": sha(init_c),
        "init_binary_sha256": sha(init_bin),
        "initramfs_cpio_sha256": sha_bytes(cpio),
        "initramfs_cpio_gz_sha256": sha(OUT / "initramfs-kcap.cpio.gz"),
        "boot_image_sha256": sha(image),
        "boot_image_size": image.stat().st_size,
        "cmdline_sha256": sha(OUT / "cmdline.txt"),
        "module_count": len(modules),
        "modules": modules,
        "module_pins": {n: h for n, _, h in mods},
        "checks": {
            "init_has_qnoc_qos": '"/modules/qnoc-qos.ko"' in src2,
            "init_has_qnoc_kona": '"/modules/qnoc-kona.ko"' in src2,
            "qnoc_after_icc_rpmh": src2.index('"/modules/qnoc-qos.ko"') >
                                   src2.index('"/modules/icc-rpmh.ko"'),
            "qnoc_before_dwc3": src2.index('"/modules/qnoc-kona.ko"') <
                                src2.index('"/modules/dwc3-msm.ko"'),
            "udc_speed_marker": "FX3P2: udc_speed current=" in src2,
            "dwc3_no_pullup_absent": "dwc3-no-pullup" not in src2,
            "pullup_real": "gadget_pullup=real" in src2,
        },
    }
    must(all(prov["checks"].values()), "init checks failed")
    (OUT / "build-provenance.json").write_text(
        json.dumps(prov, indent=2, sort_keys=True) + "\n")
    print(json.dumps(prov, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

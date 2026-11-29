#!/usr/bin/env python3
"""Build a paired pre-TLMM isolation image from immutable v15 inputs."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import importlib.util
import json
import shutil
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path("/home/bruce/kernel_build")
EXP = ROOT / "fx3_device_analysis/exp-boot1"
V15 = EXP / "candidates/usb-cascade-repair-20261128-v15"
V14 = EXP / "candidates/usb-cascade-repair-20261128-v14"
TOOLCHAIN = ROOT / "oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/clang"
KERNEL_SYMVERS = ROOT / "oneplus11_a16/kernel_platform/common/Module.symvers"
PEER_SYMVERS = ROOT / "oneplus11_a16/kernel_platform/out/kona-thinlto/msm-kernel/Module.symvers"
EXPECTED_KERNEL = "0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d"
DIRECT_PDC = "92beb5198a50148aea61a1ec417fe14efdfae39bc9c401ebacab76b60b4601f5"
NOP_PDC = "44155ababe3d2a5a54071c19e1f4b5f924d2fb2fc8908313b322861723f9357d"
DROP_MODULES = {
    "modules/pinctrl-msm.ko", "modules/pinctrl-kona.ko",
    "modules/usbpd.ko", "modules/qpnp-pdphy.ko",
    "modules/phy-msm-snps-hs.ko", "modules/phy-msm-ssusb-qmp.ko",
    "modules/redriver.ko", "modules/dwc3-msm.ko",
}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def parse_newc(data: bytes) -> list[tuple[str, list[int], bytes]]:
    records = []
    off = 0
    while off + 110 <= len(data):
        hdr = data[off:off + 110]
        if hdr[:6] != b"070701":
            raise ValueError(f"invalid newc magic at {off}")
        vals = [int(hdr[6 + i * 8:14 + i * 8], 16) for i in range(13)]
        size, namesize = vals[6], vals[11]
        name_off = off + 110
        name = data[name_off:name_off + namesize - 1].decode()
        payload_off = (name_off + namesize + 3) & ~3
        end = payload_off + size
        if end > len(data):
            raise ValueError(f"truncated newc entry {name}")
        payload = data[payload_off:end]
        off = (end + 3) & ~3
        if name == "TRAILER!!!":
            return records
        records.append((name, vals, payload))
    raise ValueError("newc archive has no TRAILER!!!")


def p4(data: bytes) -> bytes:
    return data + b"\0" * ((4 - len(data) % 4) % 4)


def build_newc(records: list[tuple[str, list[int], bytes]]) -> bytes:
    out = bytearray()
    for ino, (name, old, payload) in enumerate(records, 1):
        fields = list(old)
        fields[0] = ino
        fields[4] = 1
        fields[5] = 0
        fields[6] = len(payload)
        fields[11] = len(name.encode()) + 1
        fields[12] = 0
        header = ("070701" + "".join(f"{v:08x}" for v in fields)).encode()
        out += p4(header + name.encode() + b"\0")
        out += p4(payload)
    name = "TRAILER!!!"
    fields = [0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, len(name) + 1, 0]
    out += p4(("070701" + "".join(f"{v:08x}" for v in fields)).encode() + name.encode() + b"\0")
    return bytes(out)


def transform_init(src: str) -> str:
    pdc_start = src.index("\t\tlong cpid=sc5(SYS_clone,SIGCHLD,0,0,0,0);", src.index("panic_on_oops"))
    pdc_end_marker = 'else klog("FX3DIAG: pdc-not-bound\\n");'
    pdc_end = src.index(pdc_end_marker, pdc_start) + len(pdc_end_marker)
    new_pdc = (
        '\t\tklog("FX3ISO: pdc_before load_rc=-999\\n");\n'
        '\t\tlong cpid=sc5(SYS_clone,SIGCHLD,0,0,0,0);\n'
        '\t\tif(cpid==0){\n'
        '\t\t\tklog("FX3ISO: pdc_load_before rc=-999\\n");\n'
        '\t\t\tlong pr=load1("/modules/qcom-pdc.ko");char pnb[24];num2str(pr,pnb);\n'
        '\t\t\tklog("FX3ISO: pdc_after load_rc=");klog(pnb);klog("\\n");\n'
        '\t\t\tsc3(93,0,0,0);\n'
        '\t\t\tfor(;;){}\n'
        '\t\t}\n'
        '\t\t{int w;for(w=0;w<6;w++)nsleep(1);}\n'
        '\t\t{int pb=exists("/sys/bus/platform/devices/b220000.interrupt-controller/driver")?1:0;char pnb[24];num2str(pb,pnb);\n'
        '\t\t\tklog("FX3ISO: pdc_after bound=");klog(pnb);klog("\\n");\n'
        '\t\t\tif(pb)klog("FX3DIAG: pdc-BOUND\\n");else klog("FX3DIAG: pdc-not-bound\\n");}'
    )
    src = src[:pdc_start] + new_pdc + src[pdc_end:]

    desc_start = src.index('\tloadrep("/modules/pinctrl-msm.ko");')
    desc_end_marker = '\t\tklog("FX3DIAG: dwc3-forked-parent-alive\\n");\n\t}'
    desc_end = src.index(desc_end_marker, desc_start) + len(desc_end_marker)
    src = src[:desc_start] + '\tklog("FX3ISO: downstream_loads=0 tlmm_load=0 usbpd_pdphy_phy_redriver_eud_dwc3_load=0\\n");' + src[desc_end:]

    old_kexec = (
        '\tlong kfd=sc4(SYS_openat,AT_FDCWD,(long)"/rkernel",O_RDONLY,0);\n'
        '\tlong ifd=sc4(SYS_openat,AT_FDCWD,(long)"/rinitrd",O_RDONLY,0);\n'
        '\tint extra;\n'
        '\tif(kfd<0||ifd<0){extra=90;goto out;}'
    )
    new_kexec = (
        '\tlong kfd=sc4(SYS_openat,AT_FDCWD,(long)"/rkernel",O_RDONLY,0);\n'
        '\tlong ifd=sc4(SYS_openat,AT_FDCWD,(long)"/rinitrd",O_RDONLY,0);\n'
        '\tint extra;\n'
        '\t{char nb[24];num2str(kfd>=0?1:0,nb);klog("FX3ISO: kexec_file_load_inputs kernel_fd_open=");klog(nb);'
        'num2str(ifd>=0?1:0,nb);klog(" initrd_fd_open=");klog(nb);klog(" cmdline_len_pending=1\\n");}\n'
        '\tif(kfd<0||ifd<0){klog("FX3ISO: kexec_file_load_failed rc=-2\\n");extra=90;goto out;}'
    )
    if src.count(old_kexec) != 1:
        raise ValueError("expected v15 kexec file open block exactly once")
    src = src.replace(old_kexec, new_kexec)

    old_call = (
        '\t\tlong r=sc5(SYS_kexec_file_load,kfd,ifd,sizeof(cmdl),(long)cmdl,0);\n'
        '\t\tif(r<0){extra=40+(int)(-r>45?45:-r);goto out;}'
    )
    new_call = (
        '\t\tchar nb[24];num2str(sizeof(cmdl)-1,nb);klog("FX3ISO: kexec_file_load_before kernel_fd=");\n'
        '\t\tchar fb[24];num2str(kfd,fb);klog(fb);klog(" initrd_fd=");num2str(ifd,fb);klog(fb);klog(" cmdline_bytes=");klog(nb);klog("\\n");\n'
        '\t\tlong r=sc5(SYS_kexec_file_load,kfd,ifd,sizeof(cmdl),(long)cmdl,0);\n'
        '\t\tnum2str(r,nb);if(r<0){klog("FX3ISO: kexec_file_load_failed rc=");klog(nb);klog("\\n");extra=40+(int)(-r>45?45:-r);goto out;}\n'
        '\t\tklog("FX3ISO: kexec_file_load_rc=");klog(nb);klog("\\n");'
    )
    if src.count(old_call) != 1:
        raise ValueError("expected v15 kexec_file_load call exactly once")
    src = src.replace(old_call, new_call)
    return src

def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--pdc-mode", choices=("direct-store", "nop"), required=True)
    ap.add_argument("--output-dir", type=Path, required=True)
    args = ap.parse_args()
    out = args.output_dir.resolve()
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"output directory is not empty: {out}")
    out.mkdir(parents=True, exist_ok=True)
    scripts = out / "build-scripts"
    scripts.mkdir()
    for name in ("pack_boot.py", "audit_module_abi.py", "run-safe-ffs-test.sh", "validate_ffs_capture.py", "pyusb_read.py"):
        source = V15 / "build-scripts" / name
        if not source.exists() and name == "pyusb_read.py":
            source = EXP / "pyusb_read.py"
        shutil.copy2(source, scripts / name)
    this_script = Path(__file__).resolve()
    shutil.copy2(this_script, scripts / this_script.name)

    source = (V15 / "init_kexecfull.c").read_text()
    init_source = transform_init(source)
    (out / "init_kexecfull.c").write_text(init_source)
    compile_cmd = [str(TOOLCHAIN), "--target=aarch64-linux-gnu", "-fuse-ld=lld", "-nostdlib", "-static", "-fno-pie", "-Wl,-e,_start", "-Wl,--build-id=none", "-O2", "-o", str(out / "init_kexecfull"), str(out / "init_kexecfull.c")]
    subprocess.run(compile_cmd, check=True)

    v15_raw = gzip.decompress((V15 / "ramdisk/initramfs-kcap.cpio.gz").read_bytes())
    records = parse_newc(v15_raw)
    blobs = {name: payload for name, _fields, payload in records}
    if blobs.get("init") != (V15 / "init_kexecfull").read_bytes():
        raise SystemExit("v15 packed init does not match preserved v15 init input")
    pdc_name = "modules/qcom-pdc.ko"
    if args.pdc_mode == "direct-store":
        pdc_data = blobs[pdc_name]
        expected_pdc = DIRECT_PDC
    else:
        nop_records = parse_newc(gzip.decompress((V14 / "ramdisk/initramfs-kcap.cpio.gz").read_bytes()))
        nop_blobs = {name: payload for name, _fields, payload in nop_records}
        pdc_data = nop_blobs[pdc_name]
        expected_pdc = NOP_PDC
    if sha(pdc_data) != expected_pdc:
        raise SystemExit(f"unexpected {args.pdc_mode} PDC hash: {sha(pdc_data)}")

    new_records = []
    for name, fields, payload in records:
        if name in DROP_MODULES:
            continue
        if name == "init":
            payload = (out / "init_kexecfull").read_bytes()
        elif name == pdc_name:
            payload = pdc_data
        new_records.append((name, fields, payload))
    present = {name for name, _fields, _payload in new_records}
    missing = DROP_MODULES & present
    if missing:
        raise SystemExit(f"forbidden downstream modules remain: {sorted(missing)}")
    needed = {"modules/qcom-pdc.ko", "modules/pinctrl-spmi-gpio.ko", "modules/qpnp-smb5-main.ko", "rkernel", "rinitrd", "init"}
    if not needed <= present:
        raise SystemExit(f"pre-TLMM chain inputs missing: {sorted(needed - present)}")

    raw = build_newc(new_records)
    ramdisk = gzip.compress(raw, compresslevel=9, mtime=0)
    (out / "ramdisk").mkdir()
    (out / "ramdisk/initramfs-kcap.cpio").write_bytes(raw)
    (out / "ramdisk/initramfs-kcap.cpio.gz").write_bytes(ramdisk)
    shutil.copy2(V15 / "kernel.Image", out / "kernel.Image")
    shutil.copy2(V15 / "dtb-v3e.dtb", out / "dtb-v3e.dtb")
    shutil.copy2(V15 / "cmdline.txt", out / "cmdline.txt")
    pdc_out = out / f"qcom-pdc-{args.pdc_mode}.ko"
    pdc_out.write_bytes(pdc_data)

    # Re-audit the exact reduced module set. The direct-store proof remains
    # tied to the pinned v15 Image/vmlinux; it is not recomputed for the NOP arm.
    spec = importlib.util.spec_from_file_location("audit_module_abi", scripts / "audit_module_abi.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader
    spec.loader.exec_module(mod)
    module_blobs = {name: payload for name, _fields, payload in new_records
                    if name.startswith("modules/") and name.endswith(".ko")}
    audit = mod.audit_module_versions(module_blobs, KERNEL_SYMVERS, PEER_SYMVERS, EXPECTED_KERNEL)
    (out / "module-abi-audit.json").write_text(json.dumps(audit, indent=2, sort_keys=True) + "\n")
    if not audit["all_import_crcs_match"]:
        raise SystemExit("reduced initramfs ABI audit failed")

    cmdline = (out / "cmdline.txt").read_text()
    packer = scripts / "pack_boot.py"
    boot = out / "usb-cascade-repair.img"
    subprocess.run([sys.executable, str(packer), str(boot), str(out / "kernel.Image"), str(out / "ramdisk/initramfs-kcap.cpio.gz"), str(out / "dtb-v3e.dtb"), cmdline], check=True)
    image = boot.read_bytes()
    ks, rs, ds = struct.unpack_from("<I", image, 8)[0], struct.unpack_from("<I", image, 16)[0], struct.unpack_from("<I", image, 1648)[0]
    if sha((out / "kernel.Image").read_bytes()) != EXPECTED_KERNEL or sha(pdc_data) != expected_pdc:
        raise SystemExit("packed Image/PDC identity check failed")
    if rs != len(ramdisk) or ds != len((out / "dtb-v3e.dtb").read_bytes()) or ks != (out / "kernel.Image").stat().st_size:
        raise SystemExit("packed component sizes do not match")

    manifest = []
    for label, path in (
        ("base_v15_image", V15 / "usb-cascade-repair.img"),
        ("base_v15_initramfs", V15 / "ramdisk/initramfs-kcap.cpio.gz"),
        ("v15_pdc_direct", V15 / "qcom-pdc-direct.ko"),
        ("v14_initramfs_pdc_nop_source", V14 / "ramdisk/initramfs-kcap.cpio.gz"),
        ("kernel", out / "kernel.Image"), ("dtb", out / "dtb-v3e.dtb"),
        ("cmdline", out / "cmdline.txt"), ("init_source", out / "init_kexecfull.c"),
        ("init_binary", out / "init_kexecfull"), ("pdc_module", pdc_out),
        ("ramdisk_cpio", out / "ramdisk/initramfs-kcap.cpio"),
        ("ramdisk_gz", out / "ramdisk/initramfs-kcap.cpio.gz"),
        ("abi_audit", out / "module-abi-audit.json"), ("boot_image", boot),
    ):
        manifest.append(f"{label} {path} sha256={sha(path.read_bytes())}")
    for name, _fields, payload in new_records:
        if name.startswith("modules/"):
            manifest.append(f"packed_module:{name} sha256={sha(payload)}")
    (out / "SHA256SUMS.txt").write_text("\n".join(manifest) + "\n")
    tag = out.name.replace("usb-cascade-repair-", "usbfix-qti-")
    command = ["bash", str(scripts / "run-safe-ffs-test.sh"), str(boot), tag, "300"]
    (out / "device-test-command.txt").write_text(" ".join(command) + "\n")
    (out / "build-command.txt").write_text("python3 " + str(this_script) + " --pdc-mode " + args.pdc_mode + " --output-dir " + str(out) + "\n")
    sums = out / "SHA256SUMS.txt"
    with sums.open("a") as f:
        for path in sorted(scripts.iterdir()):
            if path.is_file():
                f.write(f"script:{path.name} {path} sha256={sha(path.read_bytes())}\n")
        for path in (out / "build-command.txt", out / "device-test-command.txt"):
            f.write(f"{path.name} {path} sha256={sha(path.read_bytes())}\n")
    print(f"image={boot} sha256={sha(image)}")
    print(f"pdc_mode={args.pdc_mode} pdc_sha256={sha(pdc_data)} modules={len(module_blobs)} ABI_imports={audit['total_imports']} CRC_mismatches=0")
    print(f"forbidden_modules_absent={len(DROP_MODULES)} cpio_entries={len(new_records)}")


if __name__ == "__main__":
    main()

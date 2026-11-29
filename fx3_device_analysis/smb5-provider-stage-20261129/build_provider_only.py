#!/usr/bin/env python3
"""Derive a provider-only control from the reviewed SMB5 diagnostic package."""
import gzip
import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "smb5-provider-candidate-20261129"
ORIGINAL = BASE / "candidate/arm-a-smb5-provider"
OUT = HERE / "candidate"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def main():
    image = ORIGINAL / "usb-cascade-repair.img"
    assert digest(image.read_bytes()) == "a77043f27dcce12e936ade05ddc0077b3719b9657aab852c64eda4a68e842d0a"
    spec = importlib.util.spec_from_file_location("reviewed_smb5_builder", BASE / "build/build_candidate.py")
    builder = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(builder)
    raw = (ORIGINAL / "initramfs-kcap.cpio").read_bytes()
    records = builder.parse_newc(raw)
    packed = {r["name"]: r["payload"] for r in records}
    assert packed["init"] == (ORIGINAL / "init_kexecfull").read_bytes()
    source = (ORIGINAL / "init_kexecfull.c").read_text()
    anchor = '\tloadrep("/modules/qpnp-smb5-main.ko");'
    assert source.count(anchor) == 1
    updated = source.replace(anchor, '\tklog("FX3DIAG: PROVIDER_ONLY smb5_load=0; RTC ADC5 control\\n");')
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "init_kexecfull.c").write_text(updated)
    command = [str(builder.CLANG), "--target=aarch64-linux-gnu", "-fuse-ld=lld", "-nostdlib", "-static",
               "-fno-pie", "-fno-builtin", "-Wl,-e,_start", "-Wl,--build-id=none", "-O2",
               "-o", str(OUT / "init_kexecfull"), str(OUT / "init_kexecfull.c")]
    subprocess.run(command, check=True)
    (OUT / "init-compile-command.json").write_text(json.dumps(command, indent=2) + "\n")
    init = (OUT / "init_kexecfull").read_bytes()
    derived = b"".join(builder.replace_newc_payload(r, init) if r["name"] == "init" else r["raw"] for r in records)
    reread = {r["name"]: r["payload"] for r in builder.parse_newc(derived)}
    assert set(packed) == set(reread)
    changed = [name for name in packed if packed[name] != reread[name]]
    assert changed == ["init"]
    compressed = gzip.compress(derived, compresslevel=9, mtime=0)
    (OUT / "initramfs-kcap.cpio").write_bytes(derived)
    (OUT / "initramfs-kcap.cpio.gz").write_bytes(compressed)
    cmdline = (ORIGINAL / "cmdline.txt").read_bytes().rstrip(b"\n")
    subprocess.run([sys.executable, str(ORIGINAL / "pack_boot.py"), str(OUT / "usb-cascade-repair.img"),
                    str(ORIGINAL / "kernel.Image"), str(OUT / "initramfs-kcap.cpio.gz"),
                    str(ORIGINAL / "dtb-v3e.dtb"), cmdline.decode("ascii")], check=True)
    readback = builder.verify_bootv2((OUT / "usb-cascade-repair.img").read_bytes(),
                                   (ORIGINAL / "kernel.Image").read_bytes(), compressed,
                                   (ORIGINAL / "dtb-v3e.dtb").read_bytes(), cmdline)
    evidence = {
        "classification": "DIAGNOSTIC_ONLY; inherited TLMM direction overrides; NOT DEVICE TESTED",
        "base_image_sha256": digest(image.read_bytes()),
        "image_sha256": digest((OUT / "usb-cascade-repair.img").read_bytes()),
        "changed_cpio_entries": changed,
        "module_payloads_identical": True,
        "module_count": sum(name.endswith(".ko") for name in packed),
        "inherited_abi_report": str(ORIGINAL / "module-abi-audit.json"),
        "bootv2_readback": readback,
        "smb5_module_present_but_not_loaded": True,
        "source_change": "replace the single SMB5 module load with a provider-only marker",
    }
    (OUT / "pair-evidence.json").write_text(json.dumps(evidence, indent=2) + "\n")
    paths = sorted(p for p in OUT.iterdir() if p.is_file() and p.name != "SHA256SUMS")
    (OUT / "SHA256SUMS").write_text("".join(f"{digest(p.read_bytes())}  {p.name}\n" for p in paths))
    print(json.dumps(evidence, indent=2))


if __name__ == "__main__":
    main()

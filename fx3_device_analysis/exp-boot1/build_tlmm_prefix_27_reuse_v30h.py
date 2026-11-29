#!/usr/bin/env python3
"""Build a v30h-compatible TLMM actual-read prefix 0..27 diagnostic."""
from __future__ import annotations
import gzip, hashlib, importlib.util, json, shutil, subprocess, sys
from pathlib import Path

ROOT = Path("/home/bruce/kernel_build")
EXP = ROOT / "fx3_device_analysis/exp-boot1"
OUT = EXP / "candidates/usb-cascade-repair-20261129-v30m-tlmm-read-prefix-0-27"
V21 = EXP / "candidates/usb-cascade-repair-20261128-v21-tlmm-only-helper"
V30H = EXP / "candidates/usb-cascade-repair-20261128-v30h-tlmm-read-path-split-23-45"
V30H_A = V30H / "arm-a-read-0-22"
PINS = {
    "kernel.Image": (V30H / "kernel.Image", "0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d"),
    "dtb-v3e.dtb": (V30H / "dtb-v3e.dtb", "7a91c9a188d7b48650a00ca44aa5a1b51b41ad0728053a9ccd57de15e391ed55"),
    "cmdline.txt": (V30H / "cmdline.txt", "91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27"),
    "v30h A control image": (V30H_A / "usb-cascade-repair.img", "c2694cb5f1eb1fabe7c75f927726866cfe464200f53160b216911ae2f98ff146"),
}
PDC_SHA = "a0db04dbdb3a1d894b721f1a156489e08c209908abe971ba648f073ad4e12159"

def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod

def sha(data): return hashlib.sha256(data).hexdigest()
def shafile(path): return sha(path.read_bytes())

def main():
    if OUT.exists() and any(OUT.iterdir()):
        raise SystemExit(f"output must be new or empty: {OUT}")
    OUT.mkdir(parents=True, exist_ok=True)
    for label, (path, expected) in PINS.items():
        actual = shafile(path)
        if actual != expected: raise SystemExit(f"pinned input mismatch: {label}: {actual}")
    base = load("v21_builder", V21 / "build-scripts/build_pre_tlmm_isolation.py")
    old = load("v30i_builder", EXP / "candidates/usb-cascade-repair-20261128-v30i-tlmm-singleton-reads-23-35/build_tlmm_singleton_reads_reuse_v30h.py")
    diag = load("v30h_diag", EXP / "build_tlmm_read_window_bisect_force_input.py")
    audit = load("v30h_abi_audit", V30H / "audit_module_abi.py")
    cpio_path = V30H_A / "ramdisk/initramfs-kcap.cpio"
    records = base.parse_newc(cpio_path.read_bytes())
    blobs = {name: payload for name, _fields, payload in records}
    if sha(blobs["modules/qcom-pdc.ko"]) != PDC_SHA: raise SystemExit("helper-original PDC mismatch")
    manifest = json.loads((V30H / "diagnostic-manifest.json").read_text())
    for module, expected in manifest["diagnostic_module_hashes"].items():
        if sha(blobs[module]) != expected: raise SystemExit(f"module mismatch: {module}")
    for name, src in (
        ("kernel.Image", V30H / "kernel.Image"), ("dtb-v3e.dtb", V30H / "dtb-v3e.dtb"),
        ("cmdline.txt", V30H / "cmdline.txt"), ("audit_module_abi.py", V30H / "audit_module_abi.py"),
        ("pack_boot.py", V30H / "pack_boot.py"), ("module-build-environment.json", V30H / "module-build-environment.json"),
    ): shutil.copy2(src, OUT / name)
    shutil.copytree(V30H / "source-diffs", OUT / "source-diffs")
    arm = OUT / "read-prefix-0-27"; arm.mkdir()
    params = (-1, 0, 27, 23, 180, 0, -1)
    src = diag.patch_init_source((V21 / "init_kexecfull.c").read_text(), *params)
    (arm / "init_kexecfull.c").write_text(src)
    init = arm / "init_kexecfull"
    subprocess.run([str(diag.CLANG_BIN / "clang"), "--target=aarch64-linux-gnu", "-fuse-ld=lld",
                    "-nostdlib", "-static", "-fno-pie", "-Wl,-e,_start", "-Wl,--build-id=none",
                    "-O2", "-o", str(init), str(arm / "init_kexecfull.c")], check=True, cwd=ROOT)
    new_records = [(n, f, init.read_bytes() if n == "init" else p) for n, f, p in records]
    cpio = base.build_newc(new_records)
    ram = arm / "ramdisk"; ram.mkdir()
    cpio_file = ram / "initramfs-kcap.cpio"; cpio_file.write_bytes(cpio)
    gz = ram / "initramfs-kcap.cpio.gz"; gz.write_bytes(gzip.compress(cpio, compresslevel=9, mtime=0))
    modules = {n:p for n,_,p in new_records if n.startswith("modules/") and n.endswith(".ko")}
    abi = audit.audit_module_versions(modules, diag.KERNEL_SYMVERS, diag.PEER_SYMVERS,
                                     "0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d")
    (arm / "module-abi-audit.json").write_text(json.dumps(abi, indent=2, sort_keys=True)+"\n")
    if not abi["all_import_crcs_match"] or abi["mismatches"] or abi["untracked_imports"]:
        raise SystemExit("module ABI audit failed")
    image = arm / "usb-cascade-repair.img"
    subprocess.run([sys.executable, str(OUT/"pack_boot.py"), str(image), str(OUT/"kernel.Image"),
                    str(gz), str(OUT/"dtb-v3e.dtb"), (OUT/"cmdline.txt").read_text()], check=True, cwd=ROOT)
    # Assert every payload other than init is byte-identical to the successful v30h A control.
    changed = [n for n,_,p in records if next(q for m,_,q in new_records if m == n) != p]
    if changed != ["init"]: raise SystemExit(f"unexpected CPIO changes: {changed}")
    row = {
      "classification":"offline prefix-read diagnostic; no device operation in builder",
      "base_control_image_sha256":PINS["v30h A control image"][1],
      "actual_read_offsets":list(range(28)),
      "cached_directions":"actual for offsets 0..27, returned input for 23..180",
      "module_parameters":{"skip_direction":-1,"real_direction_first":0,"real_direction_last":27,
                           "force_input_first":23,"force_input_last":180,"skip_range_first":0,"skip_range_last":-1},
      "changed_cpio_entries_from_control":["init"],
      "image_sha256":shafile(image),"cpio_sha256":shafile(cpio_file),"cpio_gzip_sha256":shafile(gz),
      "init_sha256":shafile(init),"abi_imports":abi["total_imports"],
      "abi_mismatches":len(abi["mismatches"]),"abi_untracked":len(abi["untracked_imports"]),
      "kernel_sha256":shafile(OUT/"kernel.Image"),"dtb_sha256":shafile(OUT/"dtb-v3e.dtb"),
      "cmdline_sha256":shafile(OUT/"cmdline.txt"),"helper_original_pdc_sha256":sha(blobs["modules/qcom-pdc.ko"])
    }
    (arm/"diagnostic-manifest.json").write_text(json.dumps(row,indent=2,sort_keys=True)+"\n")
    (arm/"device-test-command.txt").write_text(
       f"timeout 330s bash {EXP}/run-safe-ffs-test.sh {image} usbfix-tlmm-v30m-prefix-27 300\n")
    (OUT/"REVIEW_BEFORE_BOOT.md").write_text(
       "# TLMM actual-read prefix 0..27\n\n"
       "Exact v30h diagnostic modules/common CPIO payloads and frozen Image/DTB/cmdline/helper PDC are reused. "
       "The successful 0..22 control is unchanged except init parameters: this arm performs actual reads through offset 27, "
       "while returned/cached directions remain input for 23..180. This is diagnostic only; it does not identify a GPIO "
       "or justify a permanent assumed-input mask. Use the strict 300 s recovery runner and save reserve5/proc snapshots.\n")
    sums=[]
    for p in sorted(OUT.rglob("*")):
        if p.is_file() and p.name != "SHA256SUMS.txt": sums.append(f"{p.relative_to(OUT)} sha256={shafile(p)}")
    (OUT/"SHA256SUMS.txt").write_text("\n".join(sums)+"\n")
    print(json.dumps(row,indent=2))
if __name__ == "__main__": main()

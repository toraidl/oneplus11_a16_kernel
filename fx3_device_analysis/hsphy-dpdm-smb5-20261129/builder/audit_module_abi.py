#!/usr/bin/env python3
"""Audit every module import CRC in a packed FX3 initramfs against its kernel.

The experimental kernel has local module-version and vermagic bypasses.  This
audit independently checks the imports that the loader would normally check;
it does not infer ABI compatibility from finit_module return codes.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

EXPECTED_KERNEL_IMAGE_SHA256 = "0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d"
EXPECTED_KERNEL_SYMVERS_SHA256 = "b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f"
EXPECTED_PEER_SYMVERS_SHA256 = "925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def parse_symvers(path: Path) -> dict[str, int]:
    result: dict[str, int] = {}
    for line_no, line in enumerate(path.read_text(errors="replace").splitlines(), 1):
        fields = line.split("\t")
        if len(fields) < 3 or not fields[0].startswith("0x"):
            continue
        name, crc = fields[1], int(fields[0], 16)
        if name in result and result[name] != crc:
            raise ValueError(f"conflicting CRCs for {name} in {path}:{line_no}")
        result[name] = crc
    return result


def audit_module_versions(
    module_files: dict[str, bytes],
    kernel_symvers: Path,
    peer_symvers: Path,
    kernel_image_sha256: str,
) -> dict[str, object]:
    kernel_bytes = kernel_symvers.read_bytes()
    peer_bytes = peer_symvers.read_bytes()
    kernel_sha = sha(kernel_bytes)
    peer_sha = sha(peer_bytes)
    if kernel_image_sha256 != EXPECTED_KERNEL_IMAGE_SHA256:
        raise ValueError(f"unexpected kernel Image hash: {kernel_image_sha256}")
    if kernel_sha != EXPECTED_KERNEL_SYMVERS_SHA256:
        raise ValueError(f"unexpected kernel Module.symvers hash: {kernel_sha}")
    if peer_sha != EXPECTED_PEER_SYMVERS_SHA256:
        raise ValueError(f"unexpected peer Module.symvers hash: {peer_sha}")

    kernel = parse_symvers(kernel_symvers)
    peers = parse_symvers(peer_symvers)
    rows: list[dict[str, object]] = []
    mismatches: list[dict[str, object]] = []
    untracked: list[dict[str, object]] = []
    missing_layout: list[str] = []
    total_imports = kernel_checked = peer_checked = 0

    with tempfile.TemporaryDirectory(prefix="fx3-module-abi-", dir=Path(__file__).resolve().parent / ".audit-tmp") as temp_dir:
        temp = Path(temp_dir)
        for index, (name, blob) in enumerate(sorted(module_files.items())):
            module_path = temp / f"module-{index:02d}.ko"
            module_path.write_bytes(blob)
            result = subprocess.run(
                ["modprobe", "--show-modversions", str(module_path)],
                capture_output=True, text=True, check=False,
            )
            if result.returncode:
                raise RuntimeError(f"modprobe could not read {name}: {result.stderr.strip()}")
            module_imports: list[tuple[str, int]] = []
            for line in result.stdout.splitlines():
                fields = line.split()
                if len(fields) >= 2 and fields[0].startswith("0x"):
                    module_imports.append((fields[1], int(fields[0], 16)))
            if not any(symbol == "module_layout" for symbol, _crc in module_imports):
                missing_layout.append(name)
            module_mismatch = module_unknown = module_kernel = module_peer = 0
            total_imports += len(module_imports)
            for symbol, expected_crc in module_imports:
                if symbol in kernel:
                    kernel_checked += 1
                    module_kernel += 1
                    actual_crc = kernel[symbol]
                    source = "kernel"
                elif symbol in peers:
                    peer_checked += 1
                    module_peer += 1
                    actual_crc = peers[symbol]
                    source = "peer"
                else:
                    module_unknown += 1
                    untracked.append({"module": name, "symbol": symbol, "module_crc": f"0x{expected_crc:08x}"})
                    continue
                if expected_crc != actual_crc:
                    module_mismatch += 1
                    mismatches.append({
                        "module": name,
                        "symbol": symbol,
                        "source": source,
                        "module_crc": f"0x{expected_crc:08x}",
                        "target_crc": f"0x{actual_crc:08x}",
                    })
            rows.append({
                "module": name,
                "imports": len(module_imports),
                "kernel_imports": module_kernel,
                "peer_imports": module_peer,
                "mismatches": module_mismatch,
                "untracked": module_unknown,
            })

    complete = bool(module_files) and not mismatches and not untracked and not missing_layout
    return {
        "kernel_image_sha256": kernel_image_sha256,
        "kernel_symvers": str(kernel_symvers),
        "kernel_symvers_sha256": kernel_sha,
        "peer_symvers": str(peer_symvers),
        "peer_symvers_sha256": peer_sha,
        "module_count": len(module_files),
        "total_imports": total_imports,
        "kernel_imports_checked": kernel_checked,
        "peer_imports_checked": peer_checked,
        "module_layout_crc": f"0x{kernel.get('module_layout', 0):08x}",
        "module_layout_present_in": len(module_files) - len(missing_layout),
        "all_import_crcs_match": complete,
        "modules": rows,
        "mismatches": mismatches,
        "untracked_imports": untracked,
        "modules_missing_module_layout": missing_layout,
    }


def main() -> int:
    import argparse
    import gzip
    import struct

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("initramfs", type=Path, help="gzip-compressed newc archive")
    ap.add_argument("--kernel-image", type=Path, required=True)
    ap.add_argument("--kernel-symvers", type=Path, required=True)
    ap.add_argument("--peer-symvers", type=Path, required=True)
    ap.add_argument("--report", type=Path)
    args = ap.parse_args()

    data = gzip.decompress(args.initramfs.read_bytes())
    off = 0
    modules: dict[str, bytes] = {}
    while off + 110 <= len(data):
        header = data[off:off + 110]
        if header[:6] != b"070701":
            raise SystemExit(f"invalid newc magic at offset {off}")
        fields = [int(header[6 + index * 8:14 + index * 8], 16) for index in range(13)]
        size, namesize = fields[6], fields[11]
        name_off = off + 110
        name = data[name_off:name_off + namesize - 1].decode()
        file_off = (name_off + namesize + 3) & ~3
        end = file_off + size
        if end > len(data):
            raise SystemExit(f"truncated newc entry {name}")
        if name == "TRAILER!!!":
            break
        if name.startswith("modules/") and name.endswith(".ko"):
            modules[name] = data[file_off:end]
        off = (end + 3) & ~3

    report = audit_module_versions(
        modules,
        args.kernel_symvers,
        args.peer_symvers,
        sha(args.kernel_image.read_bytes()),
    )
    rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.report:
        args.report.write_text(rendered)
    print(rendered, end="")
    return 0 if report["all_import_crcs_match"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

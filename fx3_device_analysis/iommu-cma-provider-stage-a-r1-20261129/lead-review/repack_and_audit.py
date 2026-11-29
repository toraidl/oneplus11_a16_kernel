#!/usr/bin/env python3
"""Replace only Stage-A's two rebuilt modules and audit the resulting image offline."""

from collections import Counter
from dataclasses import dataclass
import gzip
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile


OUT = Path(__file__).resolve().parent
R1 = OUT.parent
OLD = R1.parent / "iommu-cma-provider-stage-a-20261129"
PINS = {
    "image": "c65009283c01b4986087ef16193aecd1ac2c31c8e592a64f91b726ef7d2df5d1",
    "cpio": "bcb8dce937b3976efc7605f446c4b9de71b5fefb32cf86da928e9e2b1e03a890",
    "kernel": "0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d",
    "dtb": "712f5f1e832b36b7c69c485deec35020d06d704e89106230b2f7935ac12420e0",
    "cmdline": "91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27",
    "kernel_symvers": "b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f",
    "peer_symvers": "925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae",
    "modules/iommu-logger.ko": "dcdf2a2351c20b6cc8f0324a0c36be4f485dfbe8a3c3f6fbaf46b5f45ea8b7bc",
    "modules/qcom_iommu_util.ko": "34d71abbe12780de633e007e4ac1ef49ea3c2e63e975feced03a24fa158b1b13",
}
TARGETS = {"iommu_get_msi_cookie": 0x9267536B, "iommu_put_dma_cookie": 0x94A28868}
VERMAGIC = "5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64"
MODULE_NAMES = {"modules/iommu-logger.ko", "modules/qcom_iommu_util.ko"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def pinned(data, key):
    require(sha(data) == PINS[key], f"{key} SHA-256 mismatch")
    return data


def align(value, size):
    return (value + size - 1) & -size


@dataclass(frozen=True)
class Entry:
    name: str
    fields: tuple
    payload: bytes
    record: bytes
    payload_offset: int

    def replace_payload(self, blob):
        head = self.record[:self.payload_offset]
        head = head[:54] + f"{len(blob):08x}".encode("ascii") + head[62:]
        data = head + blob
        return data + bytes(align(len(data), 4) - len(data))


def parse_newc(data):
    entries = {}
    off = 0
    while off + 110 <= len(data):
        head = data[off:off + 110]
        require(head[:6] == b"070701", f"invalid newc header at {off}")
        fields = tuple(int(head[i:i + 8], 16) for i in range(6, 110, 8))
        size, namesize = fields[6], fields[11]
        name_at, name_end = off + 110, off + 110 + namesize
        start = align(name_end, 4)
        end, next_off = start + size, align(start + size, 4)
        require(namesize > 1 and next_off <= len(data), f"truncated newc record at {off}")
        name_bytes = data[name_at:name_end]
        require(name_bytes[-1:] == b"\0" and b"\0" not in name_bytes[:-1], "bad newc name")
        name = name_bytes[:-1].decode("ascii")
        require(name not in entries, f"duplicate cpio entry {name}")
        entries[name] = Entry(name, fields, data[start:end], data[off:next_off], start - off)
        off = next_off
        if name == "TRAILER!!!":
            require(size == 0 and not any(data[off:]), "invalid cpio trailer")
            return entries, data[off:]
    raise ValueError("missing cpio trailer")


def split_image(image):
    require(len(image) >= 4096 and image[:8] == b"ANDROID!", "invalid boot image magic/size")
    kernel_size, ramdisk_size = struct.unpack_from("<I4xI", image, 8)
    page, version = struct.unpack_from("<II", image, 36)
    recovery_size, recovery_offset, header_size, dtb_size = struct.unpack_from("<IQII", image, 1632)
    require((page, version, header_size, recovery_size, recovery_offset) == (4096, 2, 1660, 0, 0),
            "unexpected boot v2 geometry/recovery")
    ramdisk_at = page + align(kernel_size, page)
    dtb_at = ramdisk_at + align(ramdisk_size, page)
    require(dtb_at + align(dtb_size, page) == len(image), "bad boot image component lengths")
    require(not any(image[page + kernel_size:ramdisk_at])
            and not any(image[ramdisk_at + ramdisk_size:dtb_at])
            and not any(image[dtb_at + dtb_size:]), "nonzero boot image padding")
    pinned(image[page:page + kernel_size], "kernel")
    pinned(image[dtb_at:dtb_at + dtb_size], "dtb")
    cmdline = image[64:576].split(b"\0", 1)[0] + image[608:1632].split(b"\0", 1)[0]
    pinned(cmdline, "cmdline")
    return image[:ramdisk_at], image[ramdisk_at:ramdisk_at + ramdisk_size], image[dtb_at:]


def read_symvers(key, name):
    data = pinned((OLD / "source/kernel" / name).read_bytes(), key)
    out = {}
    for line in data.decode("ascii").splitlines():
        crc, symbol, owner, *_ = line.split("\t")
        row = int(crc, 16), owner
        require(out.setdefault(symbol, row) == row, f"conflicting {key} record: {symbol}")
    return out


def run_metadata(blob, *command):
    # Use a local anonymous fd; neither metadata command invokes a module load.
    fd = os.memfd_create("stagea-module.ko")
    try:
        with os.fdopen(os.dup(fd), "wb") as stream:
            stream.write(blob)
        return subprocess.run([*command, f"/proc/self/fd/{fd}"], pass_fds=(fd,),
                              check=True, text=True, capture_output=True).stdout.strip()
    finally:
        os.close(fd)


def symbol_records(blob, flag):
    out = {}
    for line in run_metadata(blob, "modprobe", flag).splitlines():
        crc, symbol = line.split()
        require(symbol not in out, f"duplicate ELF symbol record: {symbol}")
        out[symbol] = int(crc, 16)
    return out


def identity(path):
    return Path(path).name.removesuffix(".ko").replace("-", "_")


def module_info(blob):
    with tempfile.TemporaryDirectory(dir=OUT) as scratch:
        module = Path(scratch) / "packed.ko"
        module.write_bytes(blob)
        result = subprocess.run(["modinfo", str(module)], check=True, text=True, capture_output=True)
    fields = {line.split(":", 1)[0]: line.split(":", 1)[1].strip()
              for line in result.stdout.splitlines() if ":" in line}
    return {key: fields.get(key, "") for key in ("vermagic", "scmversion", "depends", "license", "signer")}


def audit(entries, old_entries):
    kernel = read_symvers("kernel_symvers", "kernel-Module.symvers")
    peer = read_symvers("peer_symvers", "peer-Module.symvers")
    modules = {n: e.payload for n, e in entries.items() if n.startswith("modules/") and n.endswith(".ko")}
    require(len(modules) == 34 and "modules/arm_smmu.ko" not in modules, "wrong module inventory")
    providers = {identity(path): path for path in modules}
    require(len(providers) == len(modules), "ambiguous module filenames")
    records, exports, details, counts, peer_checks, replaced = [], {}, {}, Counter(), [], {}
    for name, blob in sorted(modules.items()):
        imports = symbol_records(blob, "--show-modversions")
        require(imports.get("module_layout") == 0x0222DD63, f"bad module_layout in {name}")
        details[name] = {"sha256": sha(blob), "imports": len(imports)}
        for symbol, crc in sorted(imports.items()):
            match = kernel.get(symbol)
            if match is not None:
                expected, owner = match
                source = "kernel"
            else:
                require(symbol in peer, f"untracked import: {name}: {symbol}")
                expected, owner = peer[symbol]
                require(identity(owner) in providers, f"peer not in package: {name}: {symbol}: {owner}")
                provider = providers[identity(owner)]
                if provider not in exports:
                    exports[provider] = symbol_records(modules[provider], "--show-exports")
                require(crc == exports[provider].get(symbol), f"on-wire peer CRC: {name}: {symbol}: {provider}")
                source = "peer"
                peer_checks.append({"module": name, "symbol": symbol, "provider": provider})
            require(crc == expected, f"CRC mismatch: {name}: {symbol}: {crc:#010x} != {expected:#010x}")
            counts[source] += 1
            records.append((name, symbol, f"0x{crc:08x}", source, owner))

        if name in MODULE_NAMES:
            old = old_entries[name].payload
            old_imports = symbol_records(old, "--show-modversions")
            require(set(old_imports) == set(imports), f"changed import names: {name}")
            changes = {s: imports[s] for s in imports if old_imports[s] != imports[s]}
            require(changes == (TARGETS if name.endswith("/qcom_iommu_util.ko") else {}),
                    f"unexpected import CRC change set: {name}: {changes}")
            if name not in exports:
                exports[name] = symbol_records(blob, "--show-exports")
            old_exports = symbol_records(old, "--show-exports")
            require(exports[name].keys() == old_exports.keys(), f"changed exports: {name}")
            info = module_info(blob)
            require(info["vermagic"] == VERMAGIC, f"unexpected vermagic: {name}")
            require(info["scmversion"] == "g8b939bbf6d30", f"wrong vendor provenance: {name}")
            require(info["depends"] == ("secure_buffer" if name.endswith("/qcom_iommu_util.ko") else ""),
                    f"wrong dependencies: {name}")
            replaced[name] = {
                "previous_sha256": sha(old),
                "new_sha256": sha(blob),
                "modinfo": info,
                "import_crc_changes": {s: [f"0x{old_imports[s]:08x}", f"0x{v:08x}"] for s, v in changes.items()},
                "export_crc_changes": {s: [f"0x{old_exports[s]:08x}", f"0x{v:08x}"]
                                       for s, v in exports[name].items() if old_exports[s] != v},
            }
    require(set(replaced) == MODULE_NAMES and counts == {"kernel": 1552, "peer": 64},
            f"unexpected ABI coverage: {counts}")
    return {
        "module_count": len(modules), "imports": sum(counts.values()), "source_counts": dict(counts),
        "all_import_crcs_match": True, "mismatches": [], "untracked_imports": [],
        "actual_peer_exports_checked": peer_checks, "replaced_modules": replaced, "modules": details,
    }, records


def main():
    old_img = pinned((OLD / "candidate/usb-cascade-repair.img").read_bytes(), "image")
    old_head, old_ramdisk, old_tail = split_image(old_img)
    old_entries, cpio_suffix = parse_newc(pinned(gzip.decompress(old_ramdisk), "cpio"))
    replacements = {name: pinned((R1 / name).read_bytes(), name) for name in MODULE_NAMES}
    cpio = b"".join(e.replace_payload(replacements[n]) if n in replacements else e.record
                    for n, e in old_entries.items()) + cpio_suffix
    ramdisk = gzip.compress(cpio, compresslevel=9, mtime=0)
    head = old_head[:16] + struct.pack("<I", len(ramdisk)) + old_head[20:]
    image = head + ramdisk + bytes(align(len(ramdisk), 4096) - len(ramdisk)) + old_tail
    new_head, new_ramdisk, new_tail = split_image(image)
    require(new_head[:16] == old_head[:16] and new_head[20:] == old_head[20:]
            and new_tail == old_tail, "boot image content outside ramdisk/size changed")
    readback = gzip.decompress(new_ramdisk)
    require(readback == cpio, "archive readback mismatch")
    entries, readback_suffix = parse_newc(readback)
    require(list(entries) == list(old_entries) and readback_suffix == cpio_suffix, "CPIO inventory/order changed")
    changed = {n for n in entries if entries[n].record != old_entries[n].record}
    require(changed == MODULE_NAMES, f"unexpected changed CPIO records: {changed}")
    for name in changed:
        before, after = old_entries[name], entries[name]
        require(after.payload == replacements[name] and after.fields[:6] == before.fields[:6]
                and after.fields[7:] == before.fields[7:], f"unexpected CPIO metadata change: {name}")
    report, records = audit(entries, old_entries)
    report.update({
        "baseline_image_sha256": PINS["image"], "image_sha256": sha(image), "cpio_sha256": sha(cpio),
        "ramdisk_sha256": sha(ramdisk), "kernel_sha256": PINS["kernel"], "dtb_sha256": PINS["dtb"],
        "cmdline_sha256": PINS["cmdline"], "only_cpio_records_changed": sorted(changed),
        "kernel_symvers_sha256": PINS["kernel_symvers"], "peer_symvers_sha256": PINS["peer_symvers"],
        "boot_authorized": False,
    })
    tsv = "module\tsymbol\tcrc\tsource\towner\n" + "".join("\t".join(row) + "\n" for row in records)
    for name, data in {
        "module-abi-audit.json": (json.dumps(report, indent=2, sort_keys=True) + "\n").encode(),
        "module-imports.tsv": tsv.encode(),
        "usb-cascade-repair-r1.img": image,
    }.items():
        with (OUT / name).open("xb") as stream:
            stream.write(data)
    print(f"Stage-A R1 offline audit PASS: {report['module_count']} modules, {report['imports']} imports")
    print(f"Image SHA-256: {report['image_sha256']} (boot not authorized)")


if __name__ == "__main__":
    main()

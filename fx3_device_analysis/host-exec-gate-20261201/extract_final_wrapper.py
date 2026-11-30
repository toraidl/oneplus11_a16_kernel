#!/usr/bin/env python3
"""Extract and hash-check /init from the exact Android boot image."""
import gzip
import hashlib
import struct
import sys
from pathlib import Path

EXPECTED_IMAGE = "8355c971e781c9d49642bc0fee45dd15db2f734795753d020312fe1bdfac39af"
EXPECTED_WRAPPER = "3c75f035e9f46e91d44a90095112b5d679de6f3b62520b05dd6928410dbb055d"
EXPECTED_SIZE = 21856
PAGE = 4096


def align(n, a=PAGE):
    return (n + a - 1) // a * a


def parse_newc(blob):
    off = 0
    while True:
        if off + 110 > len(blob) or blob[off:off + 6] != b"070701":
            raise ValueError(f"bad/truncated newc header at {off}")
        f = [int(blob[off + 6 + i * 8:off + 14 + i * 8], 16) for i in range(13)]
        namesize, size = f[11], f[6]
        ns = off + 110
        ne = ns + namesize
        if namesize < 1 or ne > len(blob) or blob[ne - 1] != 0:
            raise ValueError(f"bad newc name at {off}")
        name = blob[ns:ne - 1].decode("utf-8", "surrogateescape")
        ds = (ne + 3) & ~3
        de = ds + size
        if de > len(blob):
            raise ValueError(f"truncated newc payload for {name}")
        yield name, blob[ds:de]
        off = (de + 3) & ~3
        if name == "TRAILER!!!":
            return


def main():
    if len(sys.argv) != 3:
        raise SystemExit("usage: extract_final_wrapper.py FINAL_BOOT_IMAGE OUTPUT")
    image_path, output_path = map(Path, sys.argv[1:])
    image = image_path.read_bytes()
    image_sha = hashlib.sha256(image).hexdigest()
    if image_sha != EXPECTED_IMAGE:
        raise SystemExit(f"FAIL image SHA256 {image_sha} != pinned {EXPECTED_IMAGE}")
    if image[:8] != b"ANDROID!":
        raise SystemExit("FAIL Android boot image magic")
    kernel_size, _, ramdisk_size, _ = struct.unpack_from("<IIII", image, 8)
    page_size = struct.unpack_from("<I", image, 36)[0]
    header_version = struct.unpack_from("<I", image, 40)[0]
    if page_size != PAGE or header_version != 2:
        raise SystemExit(f"FAIL unexpected header page={page_size} version={header_version}")
    ramdisk_off = PAGE + align(kernel_size, page_size)
    ramdisk_end = ramdisk_off + ramdisk_size
    if ramdisk_end > len(image):
        raise SystemExit("FAIL ramdisk extent exceeds image")
    cpio = gzip.decompress(image[ramdisk_off:ramdisk_end])
    wrappers = [data for name, data in parse_newc(cpio) if name in ("init", "./init")]
    if len(wrappers) != 1:
        raise SystemExit(f"FAIL expected one init entry, found {len(wrappers)}")
    wrapper = wrappers[0]
    wrapper_sha = hashlib.sha256(wrapper).hexdigest()
    if len(wrapper) != EXPECTED_SIZE or wrapper_sha != EXPECTED_WRAPPER:
        raise SystemExit(
            f"FAIL extracted wrapper size={len(wrapper)} sha256={wrapper_sha}; "
            f"expected size={EXPECTED_SIZE} sha256={EXPECTED_WRAPPER}"
        )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(wrapper)
    output_path.chmod(0o755)
    print(f"image={image_path}")
    print(f"image_size={len(image)}")
    print(f"image_sha256={image_sha}")
    print(f"kernel_size={kernel_size}")
    print(f"ramdisk_offset={ramdisk_off}")
    print(f"ramdisk_size={ramdisk_size}")
    print(f"wrapper_size={len(wrapper)}")
    print(f"wrapper_sha256={wrapper_sha}")
    print(f"wrapper_output={output_path}")


if __name__ == "__main__":
    main()

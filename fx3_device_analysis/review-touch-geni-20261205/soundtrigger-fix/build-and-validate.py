#!/usr/bin/env python3
"""Build and validate the permanent SoundTrigger/ADSP one-shot trigger fix images.

Build-only: no device access, no adb/fastboot, no git operations.
"""
import difflib
import gzip
import hashlib
import json
import runpy
import struct
import subprocess
from pathlib import Path

OUT = Path("/home/bruce/kernel_build/fx3_device_analysis/review-touch-geni-20261205/soundtrigger-fix")
STAGE2_PACK = Path("/home/bruce/kernel_build/fx3_device_analysis/review-battery-20261204/slice-battery-stage2/pack-battery-stage2.py")
STAGE6_PROBE_SRC = Path("/home/bruce/kernel_build/fx3_device_analysis/review-battery-20261204/slice-battery-stage6/tools/stage4-probe.c")
STAGE13_PROBE_SRC = Path("/home/bruce/kernel_build/fx3_device_analysis/review-battery-20261204/slice-battery-stage13/tools/stage4-probe.c")

NDK = Path("/home/bruce/android-sdk/ndk/28.2.13676358/toolchains/llvm/prebuilt/linux-x86_64/bin")
CC = str(NDK / "aarch64-linux-android35-clang")
READELF = str(NDK / "llvm-readelf")

FOOTER_SHA = "87929f6a915f38953e0bccf23099acbce703c95e6d8981e7c6d7d7d2fa02a22c"
PAGE = 4096
HELPER = b"fx3-stage4-probe"

BASE = runpy.run_path(str(STAGE2_PACK))
image_parts = BASE["image_parts"]
split_footer = BASE["split_footer"]
edit_entries = BASE["edit_entries"]
cpio_record = runpy.run_path(str(BASE["EDIT"]))["record"]

PLANT_HELPER_CODE = r"""
/*
 * Once-per-boot planting of the three one-shot ADSP/APR/Bolero bring-up
 * triggers in /data/local/tmp so 5.15 boots autonomously without manual
 * trigger planting on stock 4.19.
 *
 * All downstream consumers keep their exact one-shot validation and unlink
 * semantics:
 *   - /data/local/tmp/fx3_adsp_start     = "start\n"    (6 B, deadline 44 s)
 *   - /data/local/tmp/fx3_populate_start = "populate\n" (9 B, deadline ~134 s)
 *   - /data/local/tmp/fx3_bolero_release = "release\n"  (8 B, polled until armed)
 *
 * A RAM-only sentinel in /dev (tmpfs, cleared on every reboot) ensures
 * planting runs at most once per boot; atomic .tmp + rename prevents any
 * consumer from observing a partial file.
 */
static int plant_one_trigger(const char *path, const char *tmp_path,
			     const char *content, size_t len)
{
	struct stat st;
	int fd, err;
	ssize_t n;

	if (lstat(path, &st) == 0)
		return 0;
	fd = open(tmp_path, O_WRONLY | O_CREAT | O_TRUNC | O_NOFOLLOW | O_CLOEXEC,
		  0600);
	if (fd < 0)
		return -errno;
	n = write(fd, content, len);
	err = n < 0 ? errno : EIO;
	if (close(fd) < 0 && n == (ssize_t)len) {
		n = -1;
		err = errno;
	}
	if (n != (ssize_t)len) {
		unlink(tmp_path);
		return -err;
	}
	if (rename(tmp_path, path) < 0) {
		err = errno;
		unlink(tmp_path);
		return -err;
	}
	return 1;
}

static void plant_audio_triggers(void)
{
	static const char sentinel[] = "/dev/.fx3_audio_triggers_planted";
	static const struct {
		const char *path;
		const char *tmp;
		const char *content;
		size_t len;
	} triggers[] = {
		{ "/data/local/tmp/fx3_adsp_start",
		  "/data/local/tmp/.fx3_adsp_start.tmp", "start\n", 6 },
		{ "/data/local/tmp/fx3_populate_start",
		  "/data/local/tmp/.fx3_populate_start.tmp", "populate\n", 9 },
		{ "/data/local/tmp/fx3_bolero_release",
		  "/data/local/tmp/.fx3_bolero_release.tmp", "release\n", 8 },
	};
	struct stat st;
	int planted = 0, rc = 0, sfd;
	size_t i;

	if (stat(sentinel, &st) == 0) {
		output(" audio_trig=done");
		return;
	}
	if (stat("/data/local/tmp", &st) != 0 || !S_ISDIR(st.st_mode)) {
		output(" audio_trig=no_data");
		return;
	}
	for (i = 0; i < sizeof(triggers) / sizeof(triggers[0]); i++) {
		int r = plant_one_trigger(triggers[i].path, triggers[i].tmp,
					  triggers[i].content, triggers[i].len);
		if (r < 0) {
			rc = r;
			break;
		}
		if (r > 0)
			planted++;
	}
	if (rc < 0) {
		output(" audio_trig=errno_%d", -rc);
		return;
	}
	sfd = open(sentinel, O_WRONLY | O_CREAT | O_TRUNC | O_NOFOLLOW | O_CLOEXEC,
		   0600);
	if (sfd >= 0)
		close(sfd);
	output(" audio_trig=planted_%d", planted);
}
"""


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def patch_probe_source(src_path: Path, dst_path: Path, patch_path: Path, add_sys_stat: bool) -> None:
    orig = src_path.read_text()
    patched = orig
    if add_sys_stat:
        anchor = "#include <string.h>\n"
        assert anchor in patched, f"missing {anchor!r} in {src_path}"
        patched = patched.replace(anchor, anchor + "#include <sys/stat.h>\n", 1)

    fn_anchor = "static void sample(int mount_ns)\n"
    assert fn_anchor in patched, f"missing {fn_anchor!r} in {src_path}"
    patched = patched.replace(fn_anchor, PLANT_HELPER_CODE + "\n" + fn_anchor, 1)

    call_anchor = "\tguard_capacity();\n"
    assert call_anchor in patched, f"missing {call_anchor!r} in {src_path}"
    patched = patched.replace(call_anchor, call_anchor + "\tplant_audio_triggers();\n", 1)

    dst_path.write_text(patched)
    diff = "".join(
        difflib.unified_diff(
            orig.splitlines(keepends=True),
            patched.splitlines(keepends=True),
            fromfile=f"a/{src_path.name}",
            tofile=f"b/{dst_path.name}",
        )
    )
    patch_path.write_text(diff)


def compile_probe(src_path: Path, out_bin: Path) -> dict:
    cmd = [CC, "-static", "-O2", "-Wall", "-Wextra", "-Werror", "-o", str(out_bin), str(src_path)]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=True)
    elf = out_bin.read_bytes()
    assert elf.startswith(b"\x7fELF\x02\x01") and elf[18:20] == b"\xb7\x00", "not ELF64 LE AArch64"
    phdr = subprocess.check_output([READELF, "-l", str(out_bin)], text=True)
    assert "INTERP" not in phdr, "ELF has dynamic INTERP"
    for needle in (b"fx3_adsp_start", b"fx3_populate_start", b"fx3_bolero_release", b".fx3_audio_triggers_planted"):
        assert needle in elf, f"missing {needle!r} in {out_bin}"
    return {
        "source": str(src_path),
        "binary": str(out_bin),
        "size": len(elf),
        "sha256": sha256_bytes(elf),
        "compiler_cmd": " ".join(cmd),
        "compiler_stderr": proc.stderr.strip(),
        "elf_static_aarch64": True,
    }


def pad_page(section: bytes) -> bytes:
    return section + bytes(-len(section) % PAGE)


def repack_and_validate(name: str, base_img: Path, probe_bin: Path, out_img: Path) -> dict:
    base_bytes = base_img.read_bytes()
    base_sha = sha256_bytes(base_bytes)
    base = image_parts(base_img, base_sha)
    old_archive, old_footer = split_footer(base["ramdisk"])
    assert sha256_bytes(old_footer) == FOOTER_SHA, f"unexpected footer sha in {base_img}"

    old_entries = list(edit_entries(gzip.decompress(old_archive)))
    probe_bytes = probe_bin.read_bytes()

    replaced = 0
    packed_records = []
    for entry_name, fields, _data, raw in old_entries:
        if entry_name == HELPER:
            raw = cpio_record(fields, entry_name, probe_bytes)
            replaced += 1
        packed_records.append(raw)
    assert replaced == 1, f"expected 1 {HELPER!r} entry, found {replaced}"

    new_initramfs = gzip.compress(b"".join(packed_records), compresslevel=9, mtime=0)
    new_root = new_initramfs + bytes(-len(new_initramfs) % 4) + old_footer
    header = bytearray(base_bytes[:PAGE])
    struct.pack_into("<I", header, 16, len(new_root))

    packed = bytes(header) + pad_page(base["kernel"]) + pad_page(new_root) + pad_page(base["dtb"])
    out_img.write_bytes(packed)
    out_sha = sha256_bytes(packed)
    out_img.with_suffix(".img.sha256").write_text(f"{out_sha}  {out_img.name}\n")

    # Readback validation
    rb_bytes = out_img.read_bytes()
    rb = image_parts(out_img, out_sha)
    rb_archive, rb_footer = split_footer(rb["ramdisk"])
    assert rb_bytes[:8] == b"ANDROID!", "bad boot magic"
    assert rb_bytes[:16] == base_bytes[:16] and rb_bytes[20:PAGE] == base_bytes[20:PAGE], \
        "header changed outside ramdisk_size"
    k_size, r_size, s_size, page_size, hdr_ver = struct.unpack_from("<I4xI4xI8xII", rb_bytes, 8)
    dtb_size = struct.unpack_from("<I", rb_bytes, 1648)[0]
    assert page_size == PAGE and hdr_ver == 2 and s_size == 0
    assert k_size == len(base["kernel"]) == len(rb["kernel"])
    assert r_size == len(new_root) == len(rb["ramdisk"])
    assert dtb_size == len(base["dtb"]) == len(rb["dtb"])
    assert rb["kernel"] == base["kernel"]
    assert rb["dtb"] == base["dtb"]
    assert rb_footer == old_footer and sha256_bytes(rb_footer) == FOOTER_SHA

    rb_entries = list(edit_entries(gzip.decompress(rb_archive)))
    old_map = {e[0]: e[1:] for e in old_entries}
    new_map = {e[0]: e[1:] for e in rb_entries}
    added = sorted(k.decode() for k in (new_map.keys() - old_map.keys()))
    removed = sorted(k.decode() for k in (old_map.keys() - new_map.keys()))
    changed = sorted(k.decode() for k in (old_map.keys() & new_map.keys()) if old_map[k][2] != new_map[k][2])
    assert added == [] and removed == [] and changed == [HELPER.decode()], \
        f"unexpected CPIO delta: added={added} removed={removed} changed={changed}"
    assert [e[0] for e in rb_entries] == [e[0] for e in old_entries], "CPIO member order changed"
    assert new_map[HELPER][1] == probe_bytes, "probe binary readback mismatch"
    assert len(packed) <= 96 * 1024 * 1024, f"image exceeds 96 MiB boot partition: {len(packed)}"

    return {
        "name": name,
        "output_image": str(out_img),
        "output_size": len(packed),
        "output_sha256": out_sha,
        "base_image": str(base_img),
        "base_sha256": base_sha,
        "header": {
            "version": hdr_ver,
            "page_size": page_size,
            "kernel_size": k_size,
            "ramdisk_size": r_size,
            "dtb_size": dtb_size,
            "only_ramdisk_size_changed": True,
        },
        "components": {
            "kernel_sha256": sha256_bytes(rb["kernel"]),
            "dtb_sha256": sha256_bytes(rb["dtb"]),
            "ramdisk_sha256": sha256_bytes(rb["ramdisk"]),
            "footer_size": len(rb_footer),
            "footer_sha256": sha256_bytes(rb_footer),
            "probe_sha256": sha256_bytes(probe_bytes),
        },
        "cpio_delta": {
            "added": added,
            "removed": removed,
            "changed": changed,
            "member_count": len(rb_entries),
            "order_preserved": True,
        },
    }


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    src_dir = OUT / "src"
    src_dir.mkdir(exist_ok=True)

    s13_src = src_dir / "stage4-probe-stage13.c"
    s13_patch = OUT / "stage4-probe-stage13.patch"
    s13_bin = src_dir / "fx3-stage4-probe-stage13"
    patch_probe_source(STAGE13_PROBE_SRC, s13_src, s13_patch, add_sys_stat=False)
    s13_build = compile_probe(s13_src, s13_bin)

    s6_src = src_dir / "stage4-probe-stage6.c"
    s6_patch = OUT / "stage4-probe-stage6.patch"
    s6_bin = src_dir / "fx3-stage4-probe-stage6"
    patch_probe_source(STAGE6_PROBE_SRC, s6_src, s6_patch, add_sys_stat=True)
    s6_build = compile_probe(s6_src, s6_bin)

    specs = [
        (
            "stage13-95c83605-origdtb",
            Path("/home/bruce/kernel_build/fx3_device_analysis/review-touch-geni-20261205/boot-geni-clkoptional.img"),
            s13_bin,
            OUT / "boot-stage13-95c83605-soundtrigger-fix.img",
        ),
        (
            "bisect-A-95c83605-luna2dtb",
            Path("/home/bruce/kernel_build/fx3_device_analysis/review-touch-geni-20261205/bisect/boot-bisect-A-dtb-only.img"),
            s13_bin,
            OUT / "boot-bisect-A-soundtrigger-fix.img",
        ),
        (
            "stage6-94c4cc16-control",
            Path("/home/bruce/kernel_build/fx3_device_analysis/review-battery-20261204/slice-battery-stage6/boot.img"),
            s6_bin,
            OUT / "boot-stage6-94c4cc16-soundtrigger-fix.img",
        ),
    ]

    images = []
    sha_lines = []
    for name, base_img, probe_bin, out_img in specs:
        res = repack_and_validate(name, base_img, probe_bin, out_img)
        images.append(res)
        sha_lines.append(f"{res['output_sha256']}  {out_img.name}\n")
        print(f"OK {out_img.name}: {res['output_size']} B, sha256={res['output_sha256'][:16]}...")

    (OUT / "SHA256SUMS").write_text("".join(sha_lines))
    report = {
        "builds": {"stage13_probe": s13_build, "stage6_probe": s6_build},
        "images": images,
    }
    (OUT / "validation.json").write_text(json.dumps(report, indent=2) + "\n")
    print("ALL VALIDATIONS PASSED")


if __name__ == "__main__":
    main()

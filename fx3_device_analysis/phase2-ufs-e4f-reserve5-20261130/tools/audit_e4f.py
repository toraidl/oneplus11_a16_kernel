#!/usr/bin/env python3
"""Offline structural, provenance, and determinism audit for E4f."""
import gzip
import hashlib
import json
import re
import struct
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parents[1]
E4 = ROOT / "fx3_device_analysis/phase2-ufs-e4-20261130/candidate"
sys.path.insert(0, str(HERE / "tools"))
from build_initramfs import read_newc  # noqa: E402


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def check(name, ok, detail=None):
    return {"name": name, "ok": bool(ok), "detail": detail}


def main():
    cpio = HERE / "candidate/initramfs-stock-e4f.cpio"
    gz = HERE / "candidate/initramfs-stock-e4f.cpio.gz"
    img = HERE / "candidate/phase2-ufs-e4f.img"
    wrapper = HERE / "candidate/init"
    source = HERE / "source/init_e4f.c"
    checks = []

    original = read_newc((E4 / "initramfs-stock-e4.cpio").read_bytes())
    built = read_newc(cpio.read_bytes())
    orig_by_name = {e["name"]: e for e in original if e["name"] != "TRAILER!!!"}
    built_by_name = {e["name"]: e for e in built if e["name"] != "TRAILER!!!"}
    mapping = {("init.stock" if n == "init" else n): e for n, e in orig_by_name.items()}
    added = set(built_by_name) - set(mapping)
    missing = set(mapping) - set(built_by_name)
    content_diffs = [n for n, e in mapping.items() if built_by_name.get(n, {}).get("data") != e["data"]]
    metadata_diffs = []
    for n, e in mapping.items():
        actual = built_by_name.get(n)
        if actual and actual["fields"][:11] != e["fields"][:11]:
            metadata_diffs.append(n)
    checks.append(check("stock_archive_entries_preserved", not added - {"init"} and not missing and not content_diffs and not metadata_diffs,
                        {"unexpected_added": sorted(added - {"init"}), "missing": sorted(missing),
                         "content_diffs": content_diffs, "metadata_diffs": metadata_diffs}))

    stock_init = built_by_name["init.stock"]["data"]
    checks.append(check("stock_init_payload_byte_identical", stock_init == orig_by_name["init"]["data"],
                        {"sha256": hashlib.sha256(stock_init).hexdigest()}))
    checks.append(check("wrapper_payload_matches_elf", built_by_name["init"]["data"] == wrapper.read_bytes()))

    unchanged_names = ["fstab.qcom", "oplus.fstab"]
    fstab_ok = all(built_by_name[n]["data"] == orig_by_name[n]["data"] for n in unchanged_names)
    avb_names = sorted(n for n in orig_by_name if n == "avb" or n.startswith("avb/"))
    avb_ok = all(built_by_name[n]["data"] == orig_by_name[n]["data"] for n in avb_names)
    checks.append(check("fstab_and_avb_bytes_unchanged", fstab_ok and avb_ok,
                        {"fstab": unchanged_names, "avb_entry_count": len(avb_names)}))

    module_names = sorted(n for n in orig_by_name if n.endswith(".ko"))
    modules_ok = bool(module_names) and all(built_by_name.get(n, {}).get("data") == orig_by_name[n]["data"] for n in module_names)
    checks.append(check("all_stock_modules_unchanged", modules_ok and len(module_names) == 50,
                        {"count": len(module_names), "names_sha256": hashlib.sha256("\n".join(module_names).encode()).hexdigest()}))

    gz_data = gz.read_bytes()
    try:
        decompressed = gzip.decompress(gz_data)
        gzip_ok = decompressed == cpio.read_bytes() and gz_data[4:8] == b"\0\0\0\0"
    except Exception as exc:
        gzip_ok = False
        gzip_error = str(exc)
    checks.append(check("gzip_payload_and_mtime_zero", gzip_ok, {"gzip_mtime": int.from_bytes(gz_data[4:8], "little"),
                                                                   "error": locals().get("gzip_error")}))

    csrc = source.read_text()
    forbidden = [r"\bSYS_mount\b", r"\bfinit_module\b", r"/sys(?:/|\")", r"/proc\s*\"\s*,\s*\"proc"]
    hits = [p for p in forbidden if re.search(p, csrc)]
    checks.append(check("no_module_preload_or_proc_sys_mount", not hits,
                        {"forbidden_pattern_hits": hits, "uses_proc_partitions": "/proc/partitions" in csrc}))
    calls = {
        "creates_required_dev_nodes": all(x in csrc for x in ['"/dev/kmsg"', '"/dev/console"', '"/dev/null"']),
        "logger_child_fork": "SYS_clone" in csrc and "child_entry" in csrc,
        "execs_stock_with_init_argv0": '"/init.stock"' in csrc and '"/init"' in csrc and '"PATH=/sbin:/system/bin"' in csrc,
        "no_pid1_stdio_calls": not re.search(r"\b(?:printf|puts|fprintf)\s*\(", csrc),
    }
    checks.append(check("wrapper_syscall_contract", all(calls.values()), calls))
    pipe_fix = all(x in csrc for x in [
        "int syncpipe[2]", "_Static_assert(sizeof(int) == 4",
        "ensure_std_fds", "SYS_dup3", "LOGGER_SYNC_TIMEOUT", "SYS_reboot",
    ]) and "long syncpipe[2]" not in csrc
    checks.append(check("pid1_pipe_ack_fd_and_exec_safety", pipe_fix,
                        {"int_pipe_array": "int syncpipe[2]" in csrc,
                         "static_assert": "_Static_assert(sizeof(int) == 4" in csrc,
                         "std_fds_null": "ensure_std_fds" in csrc,
                         "bounded_ack": "LOGGER_SYNC_TIMEOUT" in csrc,
                         "exec_failure_reboot": "SYS_reboot" in csrc}))
    abi_ok = ("#define O_NOFOLLOW 0100000" in csrc and
              "#define O_NOFOLLOW 00400000" not in csrc and
              "O_NOFOLLOW == 0100000" in csrc)
    checks.append(check("arm64_open_flag_abi", abi_ok,
                        {"arm64_nofollow": "#define O_NOFOLLOW 0100000" in csrc,
                         "asm_generic_value_rejected": "#define O_NOFOLLOW 00400000" not in csrc,
                         "static_assert": "O_NOFOLLOW == 0100000" in csrc}))
    freeze_ok = all(x in csrc for x in [
        "RESERVE_SIZE", "RESERVE_BLOCKS_1K", "RESV5_PROC_GEOMETRY",
        "bytes != RESERVE_SIZE", "DISK_FROZEN_FULL", "DISK_FROZEN_EIO",
        "disk_frozen",
    ]) and "bytes < RESERVE_MIN_SIZE" not in csrc
    checks.append(check("capacity_exact_and_freeze", freeze_ok,
                        {"exact_size": "bytes != RESERVE_SIZE" in csrc,
                         "proc_size_crosscheck": "RESV5_PROC_GEOMETRY" in csrc,
                         "freeze_full": "DISK_FROZEN_FULL" in csrc,
                         "freeze_eio": "DISK_FROZEN_EIO" in csrc}))
    node_open_idx = csrc.find('fd = sc4(SYS_openat, AT_FDCWD, (long)"/dev/sdf17"')
    node_precheck_idx = csrc.find("if (!ensure_sdf17_node(maj, min))")
    safe_node = all(x in csrc for x in [
        "SYS_newfstatat 79", "SYS_fstat 80", "SYS_unlinkat 35", "AT_SYMLINK_NOFOLLOW",
        "S_IFMT", "st_rdev", "decode_dev_major", "decode_dev_minor", "SDF17_NODE_RDEV_MISMATCH",
        "SDF17_FD_RDEV_MISMATCH", "O_NOFOLLOW",
    ]) and 0 <= node_precheck_idx < node_open_idx
    checks.append(check("sdf17_node_verified_before_open_and_after_open", safe_node,
                        {"precheck_before_open": 0 <= node_precheck_idx < node_open_idx,
                         "uses_fstatat_and_fstat": "SYS_newfstatat" in csrc and "SYS_fstat" in csrc,
                         "invalid_node_unlinked": "SDF17_UNLINK_INVALID" in csrc}))

    proc_loop = all(x in csrc for x in [
        "static char buf[16384]", "for (;;) {", "n = sc3(SYS_read, fd, (long)(buf + used)",
        "if (n == 0)\n\t\t\tbreak;", "if (n == -EINTR)\n\t\t\tcontinue;",
        "buf[used] = 0;",
    ])
    checks.append(check("proc_partitions_read_to_eof", proc_loop,
                        {"buffer_bytes": 16384, "loop_until_eof": proc_loop}))

    idle_ok = "t - last_scan_ms >= 500" in csrc and "nsleep_ms(150);" in csrc
    checks.append(check("logger_idle_backoff_and_slow_scan", idle_ok,
                        {"scan_interval_ms": 500, "idle_sleep_ms": 150}))

    append_body = csrc[csrc.find("static u64 append_mem_record"):csrc.find("static u64 oldest_valid_seq")]
    flush_body = csrc[csrc.find("static int flush_disk_block"):csrc.find("static int append_record_to_disk_block")]
    copied_pending = "s->seq >= disk_next_seq" in append_body and "disk_next_seq = seq + 1;" in csrc
    wrap_event = "DISK_RING_WRAP" in csrc and "disk_ring_overrun_records += overwrite_records" in csrc
    success_write_idx = flush_body.rfind("account_overwrite_touched(target, boff);")
    fsync_block_idx = flush_body.find('fsync_logger_fd(disk_fd, boff')
    wrap_after_write = success_write_idx >= 0 and fsync_block_idx > success_write_idx
    checks.append(check("ram_eviction_and_disk_overrun_accounting", copied_pending and wrap_event and wrap_after_write,
                        {"pending_block_not_counted_as_ram_loss": copied_pending,
                         "disk_wrap_explicit": wrap_event, "count_after_block_write": wrap_after_write}))

    marker_ok = all(x in csrc for x in [
        "static long write_all", "write_all(fd, s, slen(s))", "rr == -EINTR",
        "else\n\t\t\tlogger_ack = 1;", "if (logger_ack)",
        '"FX3E4: LOGGER_ARMED\\n"', '"FX3E4: LOGGER_ARMED_UNCONFIRMED\\n"',
        '"FX3E4: FORK_FAIL\\n"',
    ])
    checks.append(check("parent_markers_require_logger_ack_and_write_all", marker_ok,
                        {"write_all": "static long write_all" in csrc,
                         "armed_only_after_ack": marker_ok,
                         "failure_markers": "LOGGER_ARMED_UNCONFIRMED" in csrc and "FORK_FAIL" in csrc}))

    geometry_ok = all(x in csrc for x in ["DISK_BASE_OFF (62ULL * 1024ULL * 1024ULL)",
                                           "DISK_AREA_LEN (2ULL * 1024ULL * 1024ULL)",
                                           "DISK_BLOCK_SIZE 4096U", "DISK_BLOCK_COUNT 511U"])
    checks.append(check("reserve5_tail_geometry", geometry_ok,
                        {"offset": 62 * 1024 * 1024, "length": 2 * 1024 * 1024,
                         "end": 64 * 1024 * 1024, "payload_blocks": 511}))

    parser_src = (HERE / "tools/parse_reserve5_log.py").read_text()
    parser_updates = all(x in parser_src for x in [
        "head/blocks_written mismatch", "current block write_seq set inconsistent",
        "exceeds header total_seq", '"loss_summary"', '"seq_gap_missing_records"',
        "header_head_consistency", "header_blocks_written_consistency", "header_total_seq_consistency",
    ])
    checks.append(check("parser_header_consistency_loss_summary_and_tests", parser_updates,
                        {"header_consistency_checks": parser_updates,
                         "json_and_cli_loss_fields": '"loss_summary"' in parser_src and '"seq_gap_count"' in parser_src,
                         "selftest_head_blocks_total": all(x in parser_src for x in ["header_head_consistency", "header_blocks_written_consistency", "header_total_seq_consistency"])}))

    runbook = (HERE / "RUNBOOK.md").read_text()
    runbook_ok = all(x in runbook for x in [
        "2f07fb4ead8ca0cddac32462885844c3a4815465c9ae1cdc8003502a6f5a4449",
        "fastboot boot", "oplusreserve5-post.img", "proc-boot_dmesg-post.raw",
        "reserve5_analyze.py", "SLOT_END", "validate_relaxed_diff.py",
        "parse_reserve5_log.py", "结果矩阵", "这不等于没有启动错误",
        "[0x00400000, 0x00400028)", "[0x03e00000, 0x04000000)",
    ])
    checks.append(check("narrow_postimage_runbook_present", runbook_ok,
                        {"required_acceptance_steps_present": runbook_ok}))

    boot = img.read_bytes()
    header = boot[:1660]
    magic = header[:8]
    ksize, kaddr, rsize, raddr = struct.unpack_from("<IIII", header, 8)
    _, _, tags, page = struct.unpack_from("<IIII", header, 24)
    hversion = struct.unpack_from("<I", header, 40)[0]
    dtb_size = struct.unpack_from("<I", header, 1648)[0]
    dtb_addr = struct.unpack_from("<Q", header, 1652)[0]
    cmdline = (header[64:576] + header[608:1632]).split(b"\0", 1)[0].decode("ascii")
    p = page
    kernel = boot[p:p + ksize]
    p += (ksize + page - 1) // page * page
    ramdisk = boot[p:p + rsize]
    p += (rsize + page - 1) // page * page
    dtb = boot[p:p + dtb_size]
    expected_cmd = (E4 / "cmdline.txt").read_text().rstrip("\n")
    boot_ok = (magic == b"ANDROID!" and page == 4096 and hversion == 2 and
               kaddr == 0x8000 and raddr == 0x01000000 and tags == 0x100 and
               dtb_addr == 0x1f00000 and cmdline == expected_cmd and
               kernel == (E4 / "kernel.Image").read_bytes() and
               ramdisk == gz_data and dtb == (E4 / "dtb-v3e-clockfix.dtb").read_bytes() and
               len(boot) == p + ((dtb_size + page - 1) // page * page))
    checks.append(check("boot_v2_page4096_e4_components_cmdline", boot_ok,
                        {"magic": magic.decode("ascii", "replace"), "page_size": page,
                         "header_version": hversion, "kernel_size": ksize, "ramdisk_size": rsize,
                         "dtb_size": dtb_size, "cmdline_sha256": hashlib.sha256(cmdline.encode()).hexdigest(),
                         "image_size": len(boot)}))

    elf = wrapper.read_bytes()
    elf_ok = len(elf) > 64 and elf[:4] == b"\x7fELF" and elf[4:6] == b"\x02\x01" and elf[18:20] == b"\xb7\x00" and struct.unpack_from("<H", elf, 16)[0] == 2
    phoff = struct.unpack_from("<Q", elf, 32)[0] if elf_ok else 0
    phentsize, phnum = struct.unpack_from("<HH", elf, 54) if elf_ok else (0, 0)
    has_interp = False
    for i in range(phnum):
        ptype = struct.unpack_from("<I", elf, phoff + i * phentsize)[0]
        has_interp |= ptype == 3
    checks.append(check("wrapper_static_aarch64_elf", elf_ok and not has_interp,
                        {"elf_size": len(elf), "entrypoint": f"0x{struct.unpack_from('<Q', elf, 24)[0]:x}" if elf_ok else None,
                         "pt_interp": has_interp, "sha256": sha(wrapper)}))

    # Parser and bounded-diff regression fixtures are synthetic and host-only.
    for tool, label in [("parse_reserve5_log.py", "parser"), ("check_reserve5_diff.py", "diff")]:
        proc = subprocess.run([sys.executable, str(HERE / "tools" / tool), "--self-test"],
                              capture_output=True, text=True)
        try:
            result = json.loads(proc.stdout)
            ok = proc.returncode == 0 and result.get("self_test_ok") is True
        except Exception:
            result = {"stdout": proc.stdout, "stderr": proc.stderr, "returncode": proc.returncode}
            ok = False
        checks.append(check(f"{label}_self_test", ok, result))

    try:
        before = {p.name: sha(p) for p in [wrapper, cpio, gz, img]}
        first = subprocess.run(["bash", str(HERE / "tools/rebuild.sh")], cwd=ROOT,
                               capture_output=True, text=True, check=True)
        middle = {p.name: sha(p) for p in [wrapper, cpio, gz, img]}
        second = subprocess.run(["bash", str(HERE / "tools/rebuild.sh")], cwd=ROOT,
                                capture_output=True, text=True, check=True)
        after = {p.name: sha(p) for p in [wrapper, cpio, gz, img]}
        deterministic = before == middle == after
        detail = {"before": before, "after_rebuild_1": middle, "after_rebuild_2": after,
                  "rebuild_outputs_1": first.stdout.strip().splitlines()[-1:],
                  "rebuild_outputs_2": second.stdout.strip().splitlines()[-1:]}
    except Exception as exc:
        deterministic = False
        detail = {"error": str(exc)}
    checks.append(check("deterministic_rebuild_twice", deterministic, detail))

    report = {
        "candidate": str(img),
        "image_size": img.stat().st_size,
        "image_sha256": sha(img),
        "wrapper_sha256": sha(wrapper),
        "init_stock_sha256": hashlib.sha256(stock_init).hexdigest(),
        "checks_passed": sum(x["ok"] for x in checks),
        "checks_total": len(checks),
        "all_pass": all(x["ok"] for x in checks),
        "checks": checks,
    }
    out = HERE / "candidate/evidence/static-checks.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["all_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

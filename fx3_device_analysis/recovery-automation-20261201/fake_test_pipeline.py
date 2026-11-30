#!/usr/bin/env python3
"""Run the real capture/analyze scripts against a strict fake adb under /tmp."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

# The parser module is read from its source tree; keep the test write boundary
# under /tmp and this automation directory only.
sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PRE_SOURCE = ROOT / "fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130/preimage/oplusreserve5-pre.img"
CAPTURE = HERE / "capture_recovery.sh"
ANALYZE = HERE / "analyze_recovery.py"
MOCK_ADB = HERE / "fixtures/mock_adb.py"
PRE_SIZE = 64 * 1024 * 1024
HEADER_OFF = 4 * 1024 * 1024
SLOT_BASE = HEADER_OFF + 4096
SLOT_LEN = 2 * 1024 * 1024
TAIL_START = 62 * 1024 * 1024


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def load_parser_module():
    parser_path = ROOT / "fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130/tools/parse_reserve5_log.py"
    spec = importlib.util.spec_from_file_location("e4f_fixture_parser", parser_path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


PARSER = load_parser_module()


def valid_tail() -> bytes:
    groups = [[
        (1, 0, b"<6>[0.000000] Linux version 5.15.137-perf+ (synthetic fixture)\n"),
        (2, 2, b"FX3E4L EV=LOGGER_READY ERR=0 OFF=0x0 AUX=4194304\n"),
        (3, 2, b"FX3E4L EV=SDF17_SEEN ERR=0 OFF=0x0 AUX=1\n"),
        (4, 2, b"FX3E4L EV=RESV5_OPEN_OK ERR=0 OFF=0x3e00000 AUX=2097152\n"),
    ]]
    return PARSER.synthetic_tail(groups, boot_magic=0x4658334546340001)


def build_post(pre_copy: Path, dest: Path, bootcount: int | None, tail: bool, other_writer: bool = False) -> tuple[Path, Path]:
    shutil.copyfile(pre_copy, dest)
    sidecar = dest.parent / "post-sidecar.raw"
    if bootcount == 1650:
        slot = bootcount % 8
        start = SLOT_BASE + slot * SLOT_LEN
        sidecar.write_text(
            f"Linux version 4.19.325-perf+ #155 SMP PREEMPT synthetic\n"
            f"Now kernel boot count {bootcount}; log number:[{slot} / 8]\n"
            f"Write back start offset {start}\nFinish! write_block_cnt: 63\n", encoding="ascii")
        if tail:
            with dest.open("r+b") as f:
                f.seek(TAIL_START)
                f.write(valid_tail())
        if other_writer:
            with dest.open("r+b") as f:
                f.seek(0x1234)
                f.write(b"X")
        return dest, sidecar
    if bootcount is None:
        shutil.copyfile(pre_copy.with_name("pre-sidecar.raw"), sidecar)
        return dest, sidecar
    slot = bootcount % 8
    start = SLOT_BASE + slot * SLOT_LEN
    with dest.open("r+b") as f:
        f.seek(HEADER_OFF)
        f.write(bootcount.to_bytes(8, "little"))
        f.seek(start)
        # Synthetic complete writer extent: clear 64 blocks so the previous
        # record header at ~243 KiB is gone; the sidecar binds that extent.
        f.write(bytes(64 * 4096))
        f.seek(start)
        f.write((f"Linux version 4.19.325-perf+ #155 SMP PREEMPT synthetic\n"
                 f"Now kernel boot count {bootcount}; log number:[{slot} / 8]\n"
                 f"Write back start offset {start}\n").encode())
    finish = f"Finish! write_block_cnt: 63\n"
    sidecar.write_text(
        f"Linux version 4.19.325-perf+ #155 SMP PREEMPT synthetic\n"
        f"Now kernel boot count {bootcount}; log number:[{slot} / 8]\n"
        f"Write back start offset {start}\n{finish}", encoding="ascii")
    if tail:
        with dest.open("r+b") as f:
            f.seek(TAIL_START)
            f.write(valid_tail())
    if other_writer:
        with dest.open("r+b") as f:
            f.seek(0x1234)
            f.write(b"X")
    return dest, sidecar


def prepare_case(root: Path, name: str, pre_copy: Path) -> tuple[Path, Path]:
    work = root / name
    work.mkdir()
    post = work / "post.img"
    if name == "identical":
        shutil.copyfile(pre_copy, post)
        shutil.copyfile(pre_copy.with_name("pre-sidecar.raw"), work / "post-sidecar.raw")
    elif name == "one_stock_slot_plus_e4f_tail":
        build_post(pre_copy, post, 1651, True)
    elif name == "tail_only_e4f":
        build_post(pre_copy, post, 1650, True)
    elif name == "wrong_size":
        build_post(pre_copy, post, 1651, True)
        with post.open("r+b") as f: f.truncate(PRE_SIZE - 1)
    elif name == "shifted_bootcount":
        build_post(pre_copy, post, 1652, False)
    elif name == "missing_sdf17":
        build_post(pre_copy, post, 1651, True)
    elif name == "other_writer_diff":
        build_post(pre_copy, post, 1651, True, other_writer=True)
    else:
        raise ValueError(name)
    sidecar = work / "post-sidecar.raw"
    (work / "cmdline.raw").write_bytes(b"console=ttyMSM0 androidboot.hardware=qcom\n")
    (work / "pstore-listing.txt").write_bytes(b"total 0\n")
    stop = work / "STOP_ALL_TESTS"
    stop.write_text("STOP fixture: immutable\n", encoding="ascii")
    return work, stop


def run_case(root: Path, name: str, pre_copy: Path) -> dict:
    work, stop = prepare_case(root, name, pre_copy)
    stop_hash = sha(stop)
    audit = work / "mock-adb-audit.jsonl"
    env = os.environ.copy()
    env.update({"MOCK_ADB_CASE": "missing_sdf17" if name == "missing_sdf17" else "ok",
                "MOCK_ADB_FIXTURE_DIR": str(work), "MOCK_ADB_AUDIT": str(audit),
                "MOCK_ADB_SERIAL": "7f95dee9"})
    cap = subprocess.run(["bash", str(CAPTURE), "--serial", "7f95dee9", "--stop-file", str(stop),
                          "--out-root", str(work / "captures"), "--adb", str(MOCK_ADB)],
                         env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=False)
    dirs = list((work / "captures").glob("recovery-*"))
    assert len(dirs) == 1, f"{name}: capture directory count {len(dirs)}; stderr={cap.stderr}"
    capture_dir = dirs[0]
    manifest = json.loads((capture_dir / "capture_manifest.json").read_text())
    assert stop.exists() and sha(stop) == stop_hash, f"{name}: STOP fixture removed or changed"
    assert manifest["stop_all_tests"]["present_after"] and manifest["stop_all_tests"]["unchanged"], name
    audit_rows = [json.loads(x) for x in audit.read_text().splitlines()]
    for argv in audit_rows:
        assert not any(x in argv for x in ("reboot", "push", "sync", "install", "remount", "root")), (name, argv)
        if "shell" in argv:
            remote = " ".join(argv[argv.index("shell") + 1:])
            assert remote.startswith(("getprop ", "uname ", "su -c 'id -u'", "cat /proc/")), (name, remote)
    analysis = subprocess.run([sys.executable, str(ANALYZE), str(capture_dir), "--pre", str(pre_copy)],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=False)
    verdict = json.loads((capture_dir / "analysis/verdict.json").read_text())
    expected_primary = {
        "identical": "A", "one_stock_slot_plus_e4f_tail": "B", "tail_only_e4f": "B",
        "wrong_size": "D", "shifted_bootcount": "C", "missing_sdf17": "D", "other_writer_diff": "E",
    }[name]
    assert verdict["decision"]["primary"] == expected_primary, (name, verdict["decision"])
    if name in ("wrong_size", "missing_sdf17"):
        assert cap.returncode != 0 and manifest["capture_status"] == "failed", (name, cap.returncode, manifest)
        assert analysis.returncode == 2, (name, analysis.returncode, analysis.stderr)
    else:
        assert cap.returncode == 0 and manifest["capture_status"] == "complete", (name, cap.returncode, manifest)
    if name == "one_stock_slot_plus_e4f_tail":
        assert verdict["relaxed_diff"]["valid"] is True
        assert verdict["reserve5"]["post_bootcount"] == 1651 and verdict["reserve5"]["post_slot"] == 3
        assert verdict["tail"]["new_e4f_data"] is True
    if name == "tail_only_e4f":
        assert verdict["byte_diff"]["tail_only"] is True
        assert verdict["tail"]["new_e4f_data"] is True
        assert verdict["relaxed_diff"]["valid"] is False
    if name == "shifted_bootcount":
        assert verdict["reserve5"]["post_bootcount"] == 1652 and verdict["reserve5"]["post_slot"] == 4
        assert verdict["relaxed_diff"]["valid"] is False
    if name == "wrong_size":
        assert manifest["files"]["reserve5_post"]["size_bytes"] == PRE_SIZE - 1
    if name == "missing_sdf17":
        assert not (capture_dir / "raw/oplusreserve5-post.img").stat().st_size
    if name == "other_writer_diff":
        assert verdict["byte_diff"]["unexpected_change_bytes"] > 0
    return {"case": name, "capture_rc": cap.returncode, "analyze_rc": analysis.returncode,
            "capture_status": manifest["capture_status"], "primary": verdict["decision"]["primary"],
            "relaxed_valid": verdict["relaxed_diff"].get("valid"), "stop_preserved": stop.exists() and sha(stop) == stop_hash,
            "mock_commands": len(audit_rows)}


def main() -> int:
    if not PRE_SOURCE.is_file() or PRE_SOURCE.stat().st_size != PRE_SIZE or sha(PRE_SOURCE) != "2f07fb4ead8ca0cddac32462885844c3a4815465c9ae1cdc8003502a6f5a4449":
        print("FAIL: frozen run1 preimage is missing or its pinned hash/size changed", file=sys.stderr)
        return 2
    with tempfile.TemporaryDirectory(prefix="fx3-recovery-automation-", dir="/tmp") as tmp:
        root = Path(tmp)
        pre_copy = root / "frozen-preimage-copy.img"
        shutil.copyfile(PRE_SOURCE, pre_copy)
        assert sha(pre_copy) == sha(PRE_SOURCE) and pre_copy.stat().st_size == PRE_SIZE
        # Sidecar for the unchanged-image scenario binds the existing newest slot.
        (root / "pre-sidecar.raw").write_text(
            "Linux version 4.19.325-perf+ #155 SMP PREEMPT synthetic\n"
            "Now kernel boot count 1650; log number:[2 / 8]\n"
            "Write back start offset 8392704\nFinish! write_block_cnt: 8\n", encoding="ascii")
        cases = ("identical", "one_stock_slot_plus_e4f_tail", "tail_only_e4f", "wrong_size",
                 "shifted_bootcount", "missing_sdf17", "other_writer_diff")
        results = [run_case(root, name, pre_copy) for name in cases]
        summary = {"status": "PASS", "offline_only": True, "frozen_preimage_modified": False,
                   "root": str(root), "results": results}
        print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Offline, read-only analysis of one Find X3 post-recovery capture."""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FX3 = ROOT / "fx3_device_analysis"
DEFAULT_PRE = FX3 / "phase2-ufs-e4f-reserve5-20261130/preimage/oplusreserve5-pre.img"
EXPECTED_PRE_SIZE = 64 * 1024 * 1024
EXPECTED_PRE_SHA256 = "2f07fb4ead8ca0cddac32462885844c3a4815465c9ae1cdc8003502a6f5a4449"
TAIL_START = 62 * 1024 * 1024
TAIL_END = 64 * 1024 * 1024


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def run_command(label: str, argv: list[str], stdout_path: Path, stderr_path: Path) -> dict:
    proc = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    stdout_path.write_bytes(proc.stdout)
    stderr_path.write_bytes(proc.stderr)
    return {"label": label, "argv": argv, "exit_code": proc.returncode,
            "stdout_path": str(stdout_path), "stderr_path": str(stderr_path)}


def write_reports(out: Path, report: dict) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "verdict.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    lines = [
        "# Find X3 恢复后只读取证判定",
        "",
        f"- 判定：**{report['decision']['primary']}** — {report['decision']['label']}",
        f"- 捕获状态：`{report['capture']['status']}`；设备同次 boot_id：`{report['capture'].get('same_boot_id')}`",
        f"- 实际 post slot/count：`{report['reserve5'].get('post_slot')}` / `{report['reserve5'].get('post_bootcount')}`",
        f"- pre→post bootcount delta：`{report['reserve5'].get('bootcount_delta')}`；窄差异验收：`{report['relaxed_diff'].get('valid')}`",
        f"- tail：[62,64) MiB，`{report['tail'].get('valid')}`；新增 E4f 数据：`{report['tail'].get('new_e4f_data')}`",
        "",
        "## 结果依据",
        "",
    ]
    for item in report["decision"].get("reasons", []):
        lines.append(f"- {item}")
    lines += ["", "## 已证实、已观察与边界", ""]
    for title, items in (("已证实（文件/字节/解析结果）", report["claims"]["proven"]),
                         ("已观察（本次 capture manifest）", report["claims"]["observed"]),
                         ("假设或未知", report["claims"]["assumed_or_unknown"])):
        lines += [f"### {title}", ""]
        lines.extend(f"- {x}" for x in (items or ["无"])); lines.append("")
    lines += [
        "## A–E 决策表",
        "",
        "| 分支 | 本次是否匹配 | 判定边界 |",
        "|---|---:|---|",
    ]
    for code, row in report["decision"]["branches"].items():
        lines.append(f"| {code}. {row['label']} | {row['matched']} | {row['meaning']} |")
    lines += ["", "## 自动验收细节", "",
              f"- analyzer：`{report['tools'].get('reserve5_analyzer_exit_code')}`",
              f"- relaxed validator：`{report['relaxed_diff'].get('exit_code')}`；SLOT_END：`{report['reserve5'].get('slot_end')}`",
              f"- tail parser：`{report['tail'].get('exit_code')}`；records/loss/gaps：`{report['tail'].get('record_count')}` / `{report['tail'].get('lost_count')}` / `{report['tail'].get('seq_gap_count')}`",
              f"- strict tail-only diff：`{report['byte_diff'].get('tail_only')}`；unexpected ranges：`{report['byte_diff'].get('unexpected_ranges', [])}`",
              "",
              "无有效 `SDF17_SEEN`/`RESV5_OPEN_OK` 只能说明当前 postimage 没有证实 E4f 持久通道，不能说明启动没有错误。捕获失败时保留原件并停止；不得自动重试、重启或清除 STOP。", ""]
    (out / "verdict.md").write_text("\n".join(lines), encoding="utf-8")


def failed_report(capture_dir: Path, out: Path, reason: str, manifest: dict | None = None, branch: str = "D") -> int:
    status = (manifest or {}).get("capture_status", "missing")
    labels = {"D": "未证实正常 stock Android 回归", "E": "postimage/sidecar 无法唯一验收"}
    report = {
        "schema_version": 1,
        "generated_utc": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
        "decision": {
            "primary": branch, "label": labels[branch],
            "reasons": [reason],
            "branches": {
                "A": {"label": "tail 与 pre 逐字节相同", "matched": False, "meaning": "尚无可验收 postimage。"},
                "B": {"label": "有效 E4f 持久数据", "matched": False, "meaning": "尚无可验收 postimage。"},
                "C": {"label": "bootcount/slot 偏移", "matched": False, "meaning": "postimage 不足以推导。"},
                "D": {"label": "无正常 stock 回归", "matched": branch == "D", "meaning": "采集未通过身份/完整性门。"},
                "E": {"label": "其他 writer 或 partial diff", "matched": branch == "E", "meaning": "capture 成功，但 postimage/sidecar 不能通过归属门。"},
            },
        },
        "capture": {"status": status, "directory": str(capture_dir), "same_boot_id": (manifest or {}).get("same_boot_id")},
        "reserve5": {}, "relaxed_diff": {"valid": False, "exit_code": None},
        "tail": {"valid": False, "new_e4f_data": False}, "byte_diff": {"tail_only": None, "unexpected_ranges": []},
        "tools": {},
        "claims": {"proven": [], "observed": ["capture 未完成或 capture_manifest.json 不存在。"],
                   "assumed_or_unknown": [reason, "无 post capture 不等于没有启动错误。"]},
    }
    write_reports(out, report)
    return 2


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("capture_dir", type=Path)
    ap.add_argument("--pre", type=Path, default=DEFAULT_PRE)
    ap.add_argument("--out", type=Path, help="report directory; default CAPTURE_DIR/analysis")
    args = ap.parse_args()
    capture_dir = args.capture_dir.resolve()
    out = (args.out or capture_dir / "analysis").resolve()
    manifest_path = capture_dir / "capture_manifest.json"
    manifest = load_json(manifest_path) if manifest_path.is_file() else None
    if not manifest:
        return failed_report(capture_dir, out, "capture_manifest.json 缺失。", manifest)
    if manifest.get("capture_status") != "complete":
        return failed_report(capture_dir, out, f"capture_status={manifest.get('capture_status')}: {manifest.get('failure_reason')}", manifest)
    if not manifest.get("same_boot_id") or not manifest.get("stop_all_tests", {}).get("unchanged"):
        return failed_report(capture_dir, out, "boot_id 不同或 STOP_ALL_TESTS 未保持原样。", manifest)

    pre = args.pre.resolve()
    post = capture_dir / "raw/oplusreserve5-post.img"
    sidecar = capture_dir / "raw/proc-boot_dmesg-post.raw"
    if not pre.is_file() or not post.is_file() or not sidecar.is_file():
        return failed_report(capture_dir, out, "缺少 preimage、postimage 或同次 boot sidecar。", manifest)
    pre_size, post_size = pre.stat().st_size, post.stat().st_size
    pre_hash, post_hash = sha256(pre), sha256(post)
    if pre_size != EXPECTED_PRE_SIZE or pre_hash != EXPECTED_PRE_SHA256:
        return failed_report(capture_dir, out, f"冻结 run1 preimage size/hash 不匹配：{pre_size}/{pre_hash}。", manifest)
    if post_size != EXPECTED_PRE_SIZE:
        return failed_report(capture_dir, out, f"postimage size={post_size}，预期 {EXPECTED_PRE_SIZE}。", manifest)
    if manifest.get("reserve5_sha256") != post_hash or not manifest.get("hash_check_ok"):
        return failed_report(capture_dir, out, "postimage manifest SHA-256 与实际文件不匹配或 hash 检查未通过。", manifest)

    out.mkdir(parents=True, exist_ok=True)
    analyzer = ROOT / "fx3_device_analysis/reserve5-tools/reserve5_analyze.py"
    validator = FX3 / "review-reserve5-ownership-20261130/validate_relaxed_diff.py"
    parser = FX3 / "phase2-ufs-e4f-reserve5-20261130/tools/parse_reserve5_log.py"
    analyzer_dir = out / "reserve5-analysis"
    commands = []
    analyzer_result = run_command("reserve5_analyzer", [sys.executable, str(analyzer), "--pre", str(pre), "--post", str(post),
                                                        "--post-sidecar", str(sidecar), "--out", str(analyzer_dir)],
                                  out / "reserve5-analyzer.stdout.txt", out / "reserve5-analyzer.stderr.txt")
    commands.append(analyzer_result)
    if analyzer_result["exit_code"] != 0 or not (analyzer_dir / "report.json").is_file():
        detail = (out / "reserve5-analyzer.stderr.txt").read_text(errors="replace").strip()
        return failed_report(capture_dir, out, f"reserve5_analyze.py 未能验证 64 MiB geometry/header/sidecar：{detail}", manifest, branch="E")
    analysis = load_json(analyzer_dir / "report.json")
    pre_slots = analysis["inputs"]["pre"]["slots"]
    post_slots = analysis["inputs"]["post"]["slots"]
    latest_pre = max(pre_slots, key=lambda x: x["bootcount"])
    bound = [s for s in post_slots if s.get("sidecar_writer_evidence")]
    if len(bound) != 1:
        return failed_report(capture_dir, out, f"sidecar 匹配到 {len(bound)} 个 post slot，不能唯一绑定。", manifest, branch="E")
    current = bound[0]
    post_count, post_slot = current["bootcount"], current["physical_slot"]
    pre_count = latest_pre["bootcount"]
    delta = post_count - pre_count
    boundary = current.get("active_boundary", {})
    slot_end = boundary.get("end_exclusive_upper_bound") if boundary.get("upper_bound_is_final_writer_bound") else None

    validator_report = out / "relaxed-diff.json"
    validator_result = None
    if slot_end is not None:
        validator_result = run_command("relaxed_diff_validator", [sys.executable, str(validator), str(pre), str(post),
                                                                  "--slot-end", str(slot_end), "-o", str(validator_report)],
                                       out / "relaxed-diff.stdout.json", out / "relaxed-diff.stderr.txt")
        commands.append(validator_result)
        if validator_report.is_file():
            validator_json = load_json(validator_report)
        else:
            validator_json = {}
    else:
        validator_json = {"valid": False, "errors": ["sidecar has no unique final same-boot writer bound"]}

    tail_file = out / "oplusreserve5-tail-62_64.bin"
    with post.open("rb") as src, tail_file.open("wb") as dst:
        src.seek(TAIL_START)
        shutil.copyfileobj(src, dst, length=1024 * 1024)
    if tail_file.stat().st_size != TAIL_END - TAIL_START:
        return failed_report(capture_dir, out, "抽取的 [62,64) MiB tail 长度错误。", manifest)
    tail_dir = out / "e4f-tail-parse"
    parser_result = run_command("e4f_tail_parser", [sys.executable, str(parser), str(tail_file), "-o", str(tail_dir)],
                                out / "tail-parser.stdout.json", out / "tail-parser.stderr.txt")
    commands.append(parser_result)
    if (tail_dir / "reserve5-parse-report.json").is_file():
        tail_report = load_json(tail_dir / "reserve5-parse-report.json")
    else:
        tail_report = {"valid": False, "errors": ["tail parser did not produce a report"], "records": {"count": 0},
                       "loss_summary": {}, "header": {}, "block_summary": {}}
    jsonl = tail_dir / "reserve5-records.jsonl"
    record_rows = []
    if jsonl.is_file():
        for line in jsonl.read_text(errors="replace").splitlines():
            try: record_rows.append(json.loads(line))
            except json.JSONDecodeError: pass
    record_texts = [r.get("text", "") for r in record_rows]
    joined = "\n".join(record_texts)
    markers = {name: name in joined for name in ("LOGGER_READY", "SDF17_SEEN", "RESV5_OPEN_OK")}
    marker_positions = [next((i for i, text in enumerate(record_texts) if name in text), None)
                        for name in ("LOGGER_READY", "SDF17_SEEN", "RESV5_OPEN_OK")]
    ordered_markers = all(x is not None for x in marker_positions) and marker_positions == sorted(marker_positions)
    source_5_15 = bool(re.search(r"Linux version 5\.15\.", joined))
    loss = tail_report.get("loss_summary", {})
    no_record_loss = loss.get("lost_count") == 0 and loss.get("seq_gap_count") == 0 and loss.get("seq_gap_missing_records") == 0
    header = tail_report.get("header", {})
    tail_format_valid = bool(tail_report.get("valid"))
    functional_tail = tail_format_valid and markers["LOGGER_READY"] and markers["RESV5_OPEN_OK"]
    b_evidence = functional_tail and markers["SDF17_SEEN"] and source_5_15 and ordered_markers and no_record_loss and header.get("boot_magic", 0) != 0

    with pre.open("rb") as a, post.open("rb") as b:
        a.seek(TAIL_START); b.seek(TAIL_START)
        pre_tail = a.read(TAIL_END - TAIL_START); post_tail = b.read(TAIL_END - TAIL_START)
    tail_identical = pre_tail == post_tail
    byte_diff = {"tail_identical": tail_identical, "tail_only": None, "unexpected_ranges": [], "unexpected_change_bytes": None}
    if pre_size == post_size:
        # Strict tail-only check uses bounded streaming chunks to avoid loading 64 MiB again.
        unexpected = []
        run_start = None
        position = 0
        with pre.open("rb") as a, post.open("rb") as b:
            while position < EXPECTED_PRE_SIZE:
                n = min(1024 * 1024, EXPECTED_PRE_SIZE - position)
                aa, bb = a.read(n), b.read(n)
                if position < TAIL_START:
                    compare_len = min(len(aa), TAIL_START - position)
                    for i, (x, y) in enumerate(zip(aa[:compare_len], bb[:compare_len])):
                        absolute = position + i
                        if x != y:
                            if run_start is None: run_start = absolute
                        elif run_start is not None:
                            unexpected.append([run_start, absolute]); run_start = None
                position += n
        if run_start is not None: unexpected.append([run_start, TAIL_START])
        byte_diff["tail_only"] = not unexpected
        byte_diff["unexpected_ranges"] = [[hex(x), hex(y)] for x, y in unexpected[:128]]
        byte_diff["unexpected_change_bytes"] = sum(y - x for x, y in unexpected)

    identity = manifest.get("identity", {})
    identity_stock = (identity.get("model") == "PEDM00" and identity.get("device") == "OP4E5D" and
                      identity.get("kernel_release") == "4.19.325-perf+" and "#155" in identity.get("kernel_version", "") and
                      identity.get("boot_completed") == "1")
    normal_stock = identity_stock and current.get("kernel_release") == "4.19.325-perf+"
    shifted = delta not in (0, 1) or post_slot != (post_count % 8)
    # Strict tail-only diff intentionally sees allowed stock header/slot writes.
    # E is reserved for changes the narrow reviewer allowlist rejects.
    unexpected = bool(validator_json.get("unexpected_change_bytes", 0))
    incomplete_extent = slot_end is None
    relaxed_valid = bool(validator_json.get("valid")) and bool(validator_result and validator_result["exit_code"] == 0) and slot_end is not None
    if not manifest.get("stop_all_tests", {}).get("unchanged"):
        primary = "D"
        reason = "STOP_ALL_TESTS 未保持原样，捕获不满足门槛。"
    elif not normal_stock:
        primary = "D"
        reason = "capture identity 或 reserve5 post slot 未证明正常 stock 4.19.325-perf+ 回归。"
    elif unexpected or incomplete_extent or (not tail_format_valid and not tail_identical):
        primary = "E"
        reason = "存在 allowlist 外变化、无法绑定 final writer end，或 tail 变化但格式不 valid。"
    elif shifted:
        primary = "C"
        reason = f"bootcount/slot sequence 偏移：pre={pre_count}, post={post_count}, delta={delta}, slot={post_slot}。"
    elif b_evidence and not tail_identical:
        primary = "B"
        reason = "tail 格式、CRC/commit、boot_magic、日志序号、5.15 来源及 E4f 关键 marker 链均通过。"
    elif tail_identical:
        primary = "A"
        reason = "[62,64) MiB tail 与冻结 preimage 逐字节相同；该结果与 PID1 等待死锁相容，但不能区分早期故障或未建立持久通道。"
    else:
        primary = "E"
        reason = "tail 存在变化，但未形成可验证的完整 E4f 数据链。"

    branch_matched = {
        "A": tail_identical,
        "B": bool(b_evidence and not tail_identical),
        "C": delta != 1 or post_slot != ((pre_count + 1) % 8),
        "D": not normal_stock or primary == "D",
        "E": bool(unexpected or incomplete_extent or (not tail_format_valid and not tail_identical) or (not b_evidence and not tail_identical)),
    }
    branch_labels = {"A": "tail 与 pre 逐字节相同", "B": "有效 E4f 持久数据", "C": "bootcount/slot 偏移",
                     "D": "无正常 stock 回归", "E": "其他 writer 或 partial diff"}
    branch_meaning = {
        "A": "已恢复的 stock boot 上尾区无变化；PID1 死锁只是相容解释，不能据此排除早期崩溃或无持久通道。",
        "B": "要求 tail parser valid、LOGGER_READY/SDF17_SEEN/RESV5_OPEN_OK、5.15 来源、无序号缺口及同 tail boot_magic。",
        "C": "post count/slot 不符合从 pre 最新记录的一次 stock writer 步进；不套用固定 1651。",
        "D": "缺失正常 stock capture 或身份不符；USB 沉默本身不诊断故障原因。",
        "E": "窄差异之外变化、sidecar extent 不完整，或 tail 新数据不能通过格式/归因门。",
    }
    reasons = [reason]
    if not relaxed_valid:
        reasons.append("窄 relaxed acceptance 未通过；不得扩大 allowlist。")
    if delta != 1:
        reasons.append(f"窄 relaxed acceptance 要求 bootcount delta=1；本次实际 delta={delta}。")
    report = {
        "schema_version": 1,
        "generated_utc": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
        "decision": {"primary": primary, "label": branch_labels[primary], "reasons": reasons,
                     "branches": {k: {"label": branch_labels[k], "matched": branch_matched[k], "meaning": branch_meaning[k]} for k in "ABCDE"}},
        "capture": {"status": manifest.get("capture_status"), "directory": str(capture_dir),
                    "same_boot_id": manifest.get("same_boot_id"), "boot_id_before": manifest.get("boot_id_before"),
                    "boot_id_after": manifest.get("boot_id_after"), "identity_stock": identity_stock,
                    "slot_suffix": identity.get("slot_suffix"), "stop_unchanged": manifest.get("stop_all_tests", {}).get("unchanged")},
        "reserve5": {"pre_size_bytes": pre_size, "pre_sha256": pre_hash, "post_size_bytes": post_size, "post_sha256": post_hash,
                     "pre_latest_slot": latest_pre["physical_slot"], "pre_latest_bootcount": pre_count,
                     "post_slot": post_slot, "post_bootcount": post_count, "bootcount_delta": delta,
                     "slot_end": slot_end, "final_same_boot_writer_bound": slot_end is not None},
        "relaxed_diff": {"valid": relaxed_valid, "exit_code": validator_result["exit_code"] if validator_result else None,
                         "report": validator_json, "reason": None if relaxed_valid else "strict one-stock-step/final-bound acceptance did not pass"},
        "tail": {"range": [TAIL_START, TAIL_END], "valid": tail_format_valid,
                 "new_e4f_data": bool(b_evidence and not tail_identical), "functional_markers": markers,
                 "ordered_markers": ordered_markers, "source_5_15": source_5_15, "no_record_loss": no_record_loss,
                 "boot_magic": header.get("boot_magic_hex"), "record_count": tail_report.get("records", {}).get("count"),
                 "lost_count": loss.get("lost_count"), "seq_gap_count": loss.get("seq_gap_count"),
                 "parser_errors": tail_report.get("errors", []) + tail_report.get("block_errors", []),
                 "exit_code": parser_result["exit_code"]},
        "byte_diff": byte_diff,
        "tools": {"reserve5_analyzer_exit_code": analyzer_result["exit_code"], "commands": commands},
        "claims": {
            "proven": [
                f"冻结 preimage 哈希与长度匹配：{EXPECTED_PRE_SHA256} / {EXPECTED_PRE_SIZE} bytes。",
                f"post reserve5 长度为 {post_size}，SHA-256 为 {post_hash}。",
                f"reserve5_analyze 将同次 sidecar 唯一绑定到物理 slot {post_slot} / bootcount {post_count}。",
                f"窄 relaxed diff valid={relaxed_valid}；strict tail-only={byte_diff['tail_only']}。",
                f"tail parser valid={tail_format_valid}；E4f 完整证据链={b_evidence}。",
            ],
            "observed": [f"capture manifest 记录 model={identity.get('model')} device={identity.get('device')} kernel={identity.get('kernel_release')} build={identity.get('build_incremental')} boot_completed={identity.get('boot_completed')} slot_suffix={identity.get('slot_suffix')!r}。",
                         f"pre/post capture boot_id 相同：{manifest.get('same_boot_id')}；STOP_ALL_TESTS 保持原哈希：{manifest.get('stop_all_tests', {}).get('unchanged')}。"],
            "assumed_or_unknown": ["有效 reserve5 日志只能证明保存到尾区的消息，不证明 panic-safe、完整捕获或根因。",
                                   "tail boot_magic 是 logger 内部 boot 关联值；除非记录内容含可对齐时间锚点，否则不等价于 Android boot_id。",
                                   "tail 相同不能区分 PID1 wait deadlock、早期故障或没有建立持久写入通道。",
                                   "slot 属性若空，报告保留 unknown；不推断 A/B slot。"],
        },
    }
    write_reports(out, report)
    return 0 if relaxed_valid else 1


if __name__ == "__main__":
    raise SystemExit(main())

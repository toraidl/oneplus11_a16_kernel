#!/usr/bin/env python3
"""Verify that pre/post oplusreserve5 images differ only in [62 MiB, 64 MiB).

Inputs are never modified.  Exit status is zero when all bytes outside the
bounded E4f tail are identical, regardless of whether the tail itself changed.
"""
import argparse
import hashlib
import json
import os
import tempfile
from pathlib import Path

TAIL_OFF = 62 * 1024 * 1024
TAIL_LEN = 2 * 1024 * 1024
EXPECTED_SIZE = 64 * 1024 * 1024
CHUNK = 1024 * 1024


def sha_range(f, start, length):
    h = hashlib.sha256()
    f.seek(start)
    left = length
    while left:
        b = f.read(min(CHUNK, left))
        if not b:
            raise ValueError("short input while hashing")
        h.update(b)
        left -= len(b)
    return h.hexdigest()


def diff_ranges_in_tail(pa, pb):
    ranges = []
    pos = TAIL_OFF
    end = TAIL_OFF + TAIL_LEN
    active = None
    with open(pa, "rb") as fa, open(pb, "rb") as fb:
        while pos < end:
            n = min(CHUNK, end - pos)
            fa.seek(pos)
            fb.seek(pos)
            ba = fa.read(n)
            bb = fb.read(n)
            if len(ba) != n or len(bb) != n:
                raise ValueError("short input in tail")
            i = 0
            while i < n:
                if ba[i] != bb[i]:
                    if active is None:
                        active = [pos + i, pos + i + 1]
                    else:
                        active[1] = pos + i + 1
                elif active is not None:
                    ranges.append({"start": active[0], "end": active[1], "length": active[1] - active[0]})
                    active = None
                i += 1
            pos += n
    if active is not None:
        ranges.append({"start": active[0], "end": active[1], "length": active[1] - active[0]})
    return ranges


def compare_images(pre, post, report_path=None):
    pre = Path(pre)
    post = Path(post)
    sa = pre.stat().st_size
    sb = post.stat().st_size
    errors = []
    if sa != sb:
        errors.append(f"size mismatch pre={sa} post={sb}")
    if sa < TAIL_OFF + TAIL_LEN or sb < TAIL_OFF + TAIL_LEN:
        errors.append("input smaller than 64 MiB reserve5 geometry")
    result = {
        "pre": str(pre),
        "post": str(post),
        "pre_size": sa,
        "post_size": sb,
        "tail_offset": TAIL_OFF,
        "tail_length": TAIL_LEN,
        "tail_end": TAIL_OFF + TAIL_LEN,
        "errors": errors,
    }
    if errors:
        result["outside_tail_identical"] = False
        result["valid"] = False
    else:
        with open(pre, "rb") as fa, open(post, "rb") as fb:
            before_a = sha_range(fa, 0, TAIL_OFF)
            before_b = sha_range(fb, 0, TAIL_OFF)
            after_start = TAIL_OFF + TAIL_LEN
            after_len = sa - after_start
            after_a = sha_range(fa, after_start, after_len)
            after_b = sha_range(fb, after_start, after_len)
            tail_a = sha_range(fa, TAIL_OFF, TAIL_LEN)
            tail_b = sha_range(fb, TAIL_OFF, TAIL_LEN)
        outside_ok = before_a == before_b and after_a == after_b
        ranges = diff_ranges_in_tail(pre, post)
        result.update({
            "outside_tail_identical": outside_ok,
            "before_tail_sha256_pre": before_a,
            "before_tail_sha256_post": before_b,
            "after_tail_sha256_pre": after_a,
            "after_tail_sha256_post": after_b,
            "tail_sha256_pre": tail_a,
            "tail_sha256_post": tail_b,
            "tail_changed": tail_a != tail_b,
            "tail_change_ranges": ranges,
            "tail_change_bytes": sum(x["length"] for x in ranges),
            "valid": outside_ok,
        })
    if report_path:
        rp = Path(report_path)
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    return result


def run_self_test():
    checks = []
    with tempfile.TemporaryDirectory() as td:
        a = Path(td) / "pre.bin"
        b = Path(td) / "post.bin"
        c = Path(td) / "bad.bin"
        for p in (a, b, c):
            with open(p, "wb") as f:
                f.truncate(EXPECTED_SIZE)
        with open(a, "r+b") as f:
            f.seek(123)
            f.write(b"A")
            f.seek(TAIL_OFF)
            f.write(b"OLDTAIL!")
        with open(b, "r+b") as f:
            f.seek(123)
            f.write(b"A")
            f.seek(TAIL_OFF)
            f.write(b"NEWTAIL!")
        with open(c, "r+b") as f:
            f.seek(123)
            f.write(b"B")
            f.seek(TAIL_OFF)
            f.write(b"NEWTAIL!")
        good = compare_images(a, b)
        bad = compare_images(a, c)
        checks.append({"name": "tail_only_change_allowed", "ok": good["valid"] and good["tail_changed"]})
        checks.append({"name": "outside_change_rejected", "ok": not bad["valid"] and not bad["outside_tail_identical"]})
    ok = all(x["ok"] for x in checks)
    print(json.dumps({"self_test_ok": ok, "checks": checks}, indent=2, sort_keys=True))
    return 0 if ok else 1


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("pre", nargs="?")
    ap.add_argument("post", nargs="?")
    ap.add_argument("-o", "--report")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args(argv)
    if args.self_test:
        return run_self_test()
    if not args.pre or not args.post:
        ap.error("pre and post are required unless --self-test is used")
    result = compare_images(args.pre, args.post, args.report)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

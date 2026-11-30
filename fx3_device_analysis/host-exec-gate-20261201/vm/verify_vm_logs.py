#!/usr/bin/env python3
"""Verify the QEMU-virt H0/H1 serial logs and print a pass/fail table."""
import re
import sys
from pathlib import Path

TS = re.compile(r"^\[\s*(\d+\.\d+)\]")

# name -> (rc, token, armed, unconfirmed, execfail, stdfail, sync_timeout,
#          sync_err, sync_eof)
EXPECT = {
    "normal":           (0, 1, 1, 0, 0, 0, 0, 0, 0),
    "red-old":          (124, 0, 0, 0, 0, 0, 0, 0, 0),
    "kmsg-unopenable":  (0, 1, 0, 0, 0, 0, 0, 0, 0),
    "execfail":         (0, 0, 1, 0, 1, 0, 0, 0, 0),
    "null-unopenable":  (0, 0, 0, 0, 0, 1, 0, 0, 0),
    "partial":          (0, 1, 1, 0, 0, 0, 0, 0, 0),
    "closed":           (0, 1, 1, 0, 0, 0, 0, 0, 0),
    "ack-delay":        (0, 1, 0, 1, 0, 0, 1, 0, 0),
    "ack-drop":         (0, 1, 0, 1, 0, 0, 0, 0, 1),
    "ack-eintr":        (0, 1, 0, 1, 0, 0, 0, 1, 0),
    "ack-dup3":         (0, 0, 0, 0, 0, 1, 0, 0, 0),
    "ack-clock":        (0, 1, 0, 1, 0, 0, 1, 0, 0),
    "ack-fcntl":        (0, 1, 0, 1, 0, 0, 1, 0, 0),
}
TOKEN_CASES = {k for k, v in EXPECT.items() if v[1] == 1}


def counts(text):
    lines = text.splitlines()
    c = {
        "token": sum("FX3H0_VM_EXEC_TOKEN" in x for x in lines),
        "armed": sum(x.rstrip().endswith("FX3E4: LOGGER_ARMED") for x in lines),
        "unconfirmed": sum("LOGGER_ARMED_UNCONFIRMED" in x for x in lines),
        "execfail": sum("EV=EXEC_FAIL" in x for x in lines),
        "stdfail": sum("EV=STD_FDS_FAIL" in x for x in lines),
        "sync_timeout": sum("EV=LOGGER_SYNC_TIMEOUT" in x for x in lines),
        "sync_err": sum("EV=LOGGER_SYNC ERR=" in x for x in lines),
        "sync_eof": sum("EV=LOGGER_SYNC_EOF" in x for x in lines),
    }
    return c, lines


def timestamp_before(lines, needle):
    for line in lines:
        m = TS.match(line)
        if m and needle in line:
            return float(m.group(1))
    return None


def check(name, out):
    log = out / f"{name}.log"
    rc_file = out / f"{name}.rc"
    if not log.exists() or not rc_file.exists():
        return False, f"missing {log.name} or {rc_file.name}"
    rc = int(rc_file.read_text().strip())
    text = log.read_text(errors="replace")
    c, lines = counts(text)
    exp = EXPECT[name]
    got = (rc, c["token"], c["armed"], c["unconfirmed"], c["execfail"],
           c["stdfail"], c["sync_timeout"], c["sync_err"], c["sync_eof"])
    if got != exp:
        return False, f"rc/counts got={got} expected={exp}"

    if name in TOKEN_CASES:
        if "pid=1" not in text:
            return False, "token did not report pid=1"
        fds = re.findall(r"^FD ([0-2]) mode=(0x[0-9a-f]+) rdev=(0x[0-9a-f]+)$",
                         text, re.M)
        if len(fds) != 3:
            return False, f"expected 3 fd lines, got {len(fds)}"
        for fd, mode, rdev in fds:
            if int(rdev, 16) != 0x103 or (int(mode, 16) & 0o170000) != 0o020000:
                return False, f"fd {fd} is not /dev/null: mode={mode} rdev={rdev}"
        if "LEAKS_BEFORE_OUTPUT none" not in text:
            return False, "leaked fd detected"
        t0 = timestamp_before(lines, "EV=LOGGER_READY")
        if t0 is None:
            t0 = timestamp_before(lines, "Run /init as init process")
        t1 = timestamp_before(lines, "LOGGER_ARMED")
        if t1 is None:
            t1 = timestamp_before(lines, "LOGGER_ARMED_UNCONFIRMED")
        if t0 is not None and t1 is not None:
            delta = t1 - t0
            limit = 0.5 if name in ("normal", "partial", "closed") else 1.6
            if delta > limit:
                return False, f"ack/exec delta {delta:.3f}s > {limit}s"
            return True, f"ok (ready->marker {delta:.3f}s)"
    return True, "ok"


def main():
    out = Path(sys.argv[1])
    ok = True
    for name in EXPECT:
        passed, detail = check(name, out)
        print(f"{'PASS' if passed else 'FAIL'} {name}: {detail}")
        ok &= passed
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

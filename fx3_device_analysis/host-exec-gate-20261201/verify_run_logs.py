#!/usr/bin/env python3
"""Assert expected red/fixed outcomes from QEMU serial and timeout records."""
import argparse
import json
import re
from pathlib import Path

def rc_for(logs, label):
    p = logs / f"{label}.command.txt"
    m = re.search(r"^qemu_rc=(\d+)$", p.read_text(), re.M)
    return int(m.group(1)) if m else None

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--logs", type=Path, required=True)
    ap.add_argument("--timeout", type=int, required=True)
    a = ap.parse_args()
    checks = []
    def check(label, ok, detail):
        checks.append({"label": label, "result": "PASS" if ok else "FAIL", "detail": detail})

    for label in ("fixed-open", "fixed-closed", "fixed-partial",
                  "fixed-kmsg-absent", "fixed-kmsg-unopenable"):
        p = a.logs / f"{label}.serial.log"
        txt = p.read_text(errors="replace") if p.exists() else ""
        qrc = rc_for(a.logs, label)
        check(f"{label}: QEMU ran to outer timeout", qrc == 124,
              f"qemu_rc={qrc}; expected=124 (fixture intentionally sleeps after reporting)")
        check(f"{label}: fake init token + PID 1", "FX3H0_EXEC_TOKEN_20261201" in txt and "PID=1" in txt,
              "serial contains exec token and PID=1" if "FX3H0_EXEC_TOKEN_20261201" in txt else "token absent")
        check(f"{label}: stdio null and no leaked guest fds",
              "FD_ASSERT=PASS" in txt and "FD_LEAKS none" in txt,
              "fixture readlink/fcntl checks" if "FD_ASSERT=PASS" in txt else "fd assertion did not pass")
        m = re.search(r"^EXEC_DELTA_NS=(\d+)$", txt, re.M)
        delta = int(m.group(1)) if m else None
        limit = 500_000_000 if label.startswith("fixed-") and label in ("fixed-open", "fixed-closed", "fixed-partial") else 1_500_000_000
        check(f"{label}: exec deadline", delta is not None and delta <= limit,
              f"delta_ns={delta}; limit_ns={limit}")
        if label in ("fixed-open", "fixed-closed", "fixed-partial"):
            check(f"{label}: parent markers captured from fake kmsg",
                  "FX3E4: LOGGER_ARMED\n" in txt and "FX3E4: EXEC_STOCK_INIT\n" in txt,
                  "both expected markers present" if "FX3E4: EXEC_STOCK_INIT\n" in txt else "expected markers absent")

    for label in ("fixed-ack-delay", "fixed-ack-drop"):
        p = a.logs / f"{label}.serial.log"
        txt = p.read_text(errors="replace") if p.exists() else ""
        qrc = rc_for(a.logs, label)
        check(f"{label}: QEMU ran to outer timeout", qrc == 124,
              f"qemu_rc={qrc}; expected=124")
        check(f"{label}: fake init token + PID 1", "FX3H0_EXEC_TOKEN_20261201" in txt and "PID=1" in txt,
              "serial contains exec token and PID=1" if "FX3H0_EXEC_TOKEN_20261201" in txt else "token absent")
        check(f"{label}: guest seccomp injector available",
              "BOOT_INIT_SECCOMP_USER_NOTIF_UNAVAILABLE" not in txt,
              "user notification filter installed" if "BOOT_INIT_SECCOMP_USER_NOTIF_UNAVAILABLE" not in txt else "injector unavailable")
        m = re.search(r"^EXEC_DELTA_NS=(\d+)$", txt, re.M)
        delta = int(m.group(1)) if m else None
        check(f"{label}: bounded ack failure exec", delta is not None and delta <= 1_500_000_000,
              f"delta_ns={delta}; limit_ns=1500000000")
        if label == "fixed-ack-delay":
            check("fixed-ack-delay: timeout marker captured",
                  "LOGGER_SYNC_TIMEOUT" in txt and "LOGGER_ARMED_UNCONFIRMED" in txt,
                  "timeout and unconfirmed markers present" if "LOGGER_SYNC_TIMEOUT" in txt else "timeout marker absent")
        else:
            check("fixed-ack-drop: EOF marker captured",
                  "LOGGER_SYNC_EOF" in txt and "LOGGER_ARMED_UNCONFIRMED" in txt,
                  "EOF and unconfirmed markers present" if "LOGGER_SYNC_EOF" in txt else "EOF marker absent")

    for label in ("fixed-ack-hold-fcntl", "fixed-ack-eintr", "fixed-ack-clock-hold"):
        p = a.logs / f"{label}.serial.log"
        txt = p.read_text(errors="replace") if p.exists() else ""
        qrc = rc_for(a.logs, label)
        reproduced = qrc == 124 and "FX3H0_EXEC_TOKEN_20261201" not in txt
        check(f"{label}: guest seccomp injector available",
              "BOOT_INIT_SECCOMP_USER_NOTIF_UNAVAILABLE" not in txt,
              "user notification filter installed" if "BOOT_INIT_SECCOMP_USER_NOTIF_UNAVAILABLE" not in txt else "injector unavailable")
        check(f"{label}: H1 requires bounded exec", not reproduced,
              "exec token present before timeout" if not reproduced else "KNOWN H1 FAILURE: outer timeout, no exec token")
        check(f"{label}: injected defect outcome recorded", reproduced,
              "unbounded wait reproduced under injected syscall fault" if reproduced else "fault did not reproduce")

    for label in ("fixed-null-unopenable", "fixed-ack-dup3"):
        p = a.logs / f"{label}.serial.log"
        txt = p.read_text(errors="replace") if p.exists() else ""
        qrc = rc_for(a.logs, label)
        token = "FX3H0_EXEC_TOKEN_20261201" in txt and "PID=1" in txt
        if label == "fixed-ack-dup3":
            check(f"{label}: guest seccomp injector available",
                  "BOOT_INIT_SECCOMP_USER_NOTIF_UNAVAILABLE" not in txt,
                  "user notification filter installed" if "BOOT_INIT_SECCOMP_USER_NOTIF_UNAVAILABLE" not in txt else "injector unavailable")
        check(f"{label}: wrapper reaches fake init", token,
              "exec token + PID=1 present" if token else "fake init not reached")
        check(f"{label}: stdio safety after injected setup failure", "FD_ASSERT=PASS" in txt,
              "stdio maps to /dev/null" if "FD_ASSERT=PASS" in txt else "KNOWN H1 FAILURE: exec proceeds with unsafe stdio")
        check(f"{label}: injected fd failure observed", qrc == 124 and "FD_ASSERT=FAIL" in txt,
              "fixture saw bad stdio and outer timeout ended VM" if "FD_ASSERT=FAIL" in txt else f"qemu_rc={qrc}; expected visible FD_ASSERT=FAIL")

    label = "fixed-null-unopenable"
    p = a.logs / f"{label}.serial.log"
    txt = p.read_text(errors="replace") if p.exists() else ""
    qrc = rc_for(a.logs, label)
    token = "FX3H0_EXEC_TOKEN_20261201" in txt and "PID=1" in txt
    check(f"{label}: wrapper reaches fake init", token,
          "exec token + PID=1 present" if token else "fake init not reached")
    check(f"{label}: stdio safety with unusable null", "FD_ASSERT=PASS" in txt,
          "stdio maps to /dev/null" if "FD_ASSERT=PASS" in txt else "KNOWN H1 FAILURE: wrapper execs without verified null stdio")
    check(f"{label}: unusable null fault observed", qrc == 124 and "FD_ASSERT=FAIL" in txt,
          "fixture observed unsafe stdio and outer timeout ended VM" if "FD_ASSERT=FAIL" in txt else f"qemu_rc={qrc}; expected visible FD_ASSERT=FAIL")

    for label in ("red-open", "red-closed"):
        p = a.logs / f"{label}.serial.log"
        txt = p.read_text(errors="replace") if p.exists() else ""
        qrc = rc_for(a.logs, label)
        check(f"{label}: old wrapper hangs to outer timeout", qrc == 124,
              f"qemu_rc={qrc}; expected=124")
        check(f"{label}: old wrapper never execs fixture", "FX3H0_EXEC_TOKEN_20261201" not in txt,
              "no fake init token observed" if "FX3H0_EXEC_TOKEN_20261201" not in txt else "unexpected exec token")

    print(json.dumps({"checks": checks,
                      "pass": sum(c["result"] == "PASS" for c in checks),
                      "fail": sum(c["result"] == "FAIL" for c in checks)}, indent=2))
    if any(c["result"] == "FAIL" for c in checks):
        raise SystemExit(1)

if __name__ == "__main__":
    main()

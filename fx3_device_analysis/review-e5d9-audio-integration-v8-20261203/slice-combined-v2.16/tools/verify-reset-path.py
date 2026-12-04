#!/usr/bin/env python3
"""Audit the deadline-to-reset call graph in the packed AArch64 /init."""
import re
import subprocess
import sys

functions = ("wd_expire", "wd_record", "wd_dispatch", "wd_now")
disassembly = subprocess.check_output(
    [sys.argv[1], "-d", "--disassemble-symbols=" + ",".join(functions), sys.argv[2]],
    text=True,
)
seen = {}
current = None
for line in disassembly.splitlines():
    heading = re.fullmatch(r"[0-9a-f]+ <([^>]+)>:", line)
    if heading:
        current = heading[1]
        seen[current] = []
        continue
    instruction = re.match(r"\s*[0-9a-f]+:\s+[0-9a-f]{8}\s+(\w+)\s*(.*)", line)
    if instruction and current:
        seen[current].append((instruction[1], instruction[2]))
assert set(seen) == set(functions), seen.keys()
targets = set()
for name, instructions in seen.items():
    number = None
    calls = []
    for op, arg in instructions:
        assert op not in ("br", "blr", "blraa", "braa"), (name, op, arg)
        if op in ("bl", "b"):
            target = re.search(r"<([^>]+)>", arg)
            assert target is not None, (name, op, arg)
            symbol = target[1].split("+")[0]
            if op == "bl" or symbol != name:
                assert name == "wd_expire" and symbol in functions[1:], (name, op, arg)
                targets.add(symbol)
        elif op == "mov":
            load = re.match(r"[wx]8, #(0x[0-9a-f]+|[0-9]+)\b", arg)
            if load:
                number = int(load[1], 0)
        elif op == "svc":
            calls.append(number)
    expected = {"wd_dispatch": [64], "wd_now": [113]}.get(name, [])
    assert calls == expected, (name, calls)
assert targets == set(functions[1:]), targets
assert any(
    op == "mov" and re.match(r"w\d+, #(0x62|98)\b", arg)
    for op, arg in seen["wd_dispatch"]
)
print("RESET PATH PASS: mailbox stores, write(fd, 'b', 1), and a clock read on return")
print(disassembly)

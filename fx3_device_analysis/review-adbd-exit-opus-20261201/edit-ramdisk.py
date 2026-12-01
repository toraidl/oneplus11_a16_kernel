#!/usr/bin/env python3
import gzip
import stat
import sys
from pathlib import Path


def align4(offset):
    return (offset + 3) & ~3


def header(raw, offset):
    if raw[offset:offset + 6] != b"070701":
        raise ValueError(f"expected newc at {offset}")
    start = offset + 6
    return [int(raw[i:i + 8], 16) for i in range(start, start + 104, 8)]


def entry(fields, name, data):
    fields = fields.copy()
    name += b"\0"
    fields[6], fields[11] = len(data), len(name)
    prefix = b"070701" + b"".join(f"{value:08x}".encode() for value in fields) + name
    prefix += b"\0" * (align4(len(prefix)) - len(prefix))
    return prefix + data + b"\0" * (align4(len(data)) - len(data))


def entries(raw):
    pos = 0
    while True:
        fields = header(raw, pos)
        name_stop = pos + 110 + fields[11]
        name = raw[pos + 110:name_stop - 1]
        if raw[name_stop - 1] != 0 or not name:
            raise ValueError("bad name")
        content = align4(name_stop)
        end = align4(content + fields[6])
        if end > len(raw):
            raise ValueError("truncated entry")
        yield name, fields, raw[content:content + fields[6]], raw[pos:end]
        pos = end
        if name == b"TRAILER!!!":
            if any(raw[pos:]):
                raise ValueError("unexpected second archive or trailing data")
            return


def main():
    source, init, helper, out = map(Path, sys.argv[1:])
    original = list(entries(gzip.decompress(source.read_bytes())))
    if sum(name == b"init" for name, *_ in original) != 1:
        raise ValueError("expected exactly one init")
    if any(name == b"fx3-early-adb" for name, *_ in original):
        raise ValueError("existing helper")
    inode = 1 + max(fields[0] for _, fields, _, _ in original)
    fragments = []
    for name, fields, _, record in original:
        if name == b"init":
            if not stat.S_ISREG(fields[1]) or fields[4] != 1:
                raise ValueError("unsafe init metadata")
            record = entry(fields, name, init.read_bytes())
        elif name == b"TRAILER!!!":
            helper_fields = [inode, stat.S_IFREG | 0o755, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0]
            fragments.append(entry(helper_fields, b"fx3-early-adb", helper.read_bytes()))
        fragments.append(record)
    result = b"".join(fragments)
    parsed = list(entries(result))
    unchanged = {b"init", b"fx3-early-adb"}
    if [x for x in original if x[0] not in unchanged] != [x for x in parsed if x[0] not in unchanged]:
        raise ValueError("unrelated CPIO entries changed")
    for name, binary in ((b"init", init), (b"fx3-early-adb", helper)):
        if [data for n, _, data, _ in parsed if n == name] != [binary.read_bytes()]:
            raise ValueError(f"readback failed for {name!r}")
    with out.open("xb") as output, gzip.GzipFile(fileobj=output, mode="wb", mtime=0, filename="") as stream:
        stream.write(result)


if __name__ == "__main__":
    main()

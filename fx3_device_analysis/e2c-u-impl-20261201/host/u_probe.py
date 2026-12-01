#!/usr/bin/env python3
"""Offline executable model for the E2c rung-U identity/stream/write gate.

This module deliberately has no adb, fastboot, device-node, or subprocess path.
Its interfaces are injected so the same state machine can be exercised with a
fake sysfs tree, fake transport, and fault-injected block object.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path
import struct
import uuid
import zlib

SIZE = 64 * 1024 * 1024
SECTOR = 512
PAGE = 4096
OFFSET = 0x03FFF000
ADB_MAXDATA = 4096
FRAME_HEADER = struct.Struct("<8sBBH16sQIII32s")
FRAME_MAGIC = b"FX3USTR1"
FRAME_VERSION = 1
FRAME_BEGIN, FRAME_DATA, FRAME_END = 1, 2, 3
FRAME_PAYLOAD_MAX = ADB_MAXDATA - FRAME_HEADER.size


class StopError(RuntimeError):
    """Fail-closed condition. Callers must latch STOP and never retry."""


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="ascii").strip()
    except (OSError, UnicodeError) as exc:
        raise StopError(f"required sysfs field unreadable: {path}: {exc}") from exc


def _uevent(path: Path) -> dict[str, str]:
    rows: dict[str, str] = {}
    for line in _read_text(path).splitlines():
        if "=" not in line:
            raise StopError(f"malformed uevent line in {path}")
        key, value = line.split("=", 1)
        if not key or key in rows:
            raise StopError(f"duplicate/empty uevent key in {path}: {key!r}")
        rows[key] = value
    return rows


def _major_minor(value: str) -> tuple[int, int]:
    try:
        major_s, minor_s = value.split(":", 1)
        major, minor = int(major_s, 10), int(minor_s, 10)
        if major < 0 or minor < 0:
            raise ValueError("negative device number")
        return major, minor
    except ValueError as exc:
        raise StopError(f"invalid major:minor {value!r}") from exc


@dataclass(frozen=True)
class Identity:
    name: str
    partname: str
    partn: int
    parent_path: str
    parent_name: str
    parent_dev: tuple[int, int]
    child_dev: tuple[int, int]
    start_512: int
    size_512: int
    logical_block_size: int
    boot_id: str
    diskseq: str | None
    gpt_disk_guid: str
    gpt_type_guid: str
    gpt_partition_guid: str
    gpt_start_lba: int
    gpt_size_lba: int

    def canonical(self) -> bytes:
        return ("\n".join((
            self.name, self.partname, str(self.partn), self.parent_path,
            self.parent_name, f"{self.parent_dev[0]}:{self.parent_dev[1]}",
            f"{self.child_dev[0]}:{self.child_dev[1]}", str(self.start_512),
            str(self.size_512), str(self.logical_block_size), self.boot_id,
            self.diskseq or "<absent>",
            self.gpt_disk_guid, self.gpt_type_guid, self.gpt_partition_guid,
            str(self.gpt_start_lba), str(self.gpt_size_lba),
        )) + "\n").encode("ascii")

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.canonical()).hexdigest()


@dataclass(frozen=True)
class GPTEvidence:
    primary_crc_ok: bool
    backup_crc_ok: bool
    entry_copies_match: bool
    name_utf16: str
    disk_guid: str
    partition_type_guid: str
    partition_guid: str
    start_lba: int
    size_lba: int
    parent_path: str


def identify(sys_root: Path, boot_id: str, node_rdev: dict[str, tuple[int, int]],
             gpt_evidence: GPTEvidence | None = None) -> Identity:
    """Find the unique live PARTNAME and bind all required sysfs identity fields.

    `sys_root` is the fake or real `/sys` root. `node_rdev` represents a
    pre-open stat(2) of the corresponding block node. The production device
    adapter must populate it from stat/fstat and must compare st_rdev.
    """
    if not boot_id or any(c.isspace() for c in boot_id):
        raise StopError("missing/invalid boot_id")
    block = sys_root / "class/block"
    try:
        entries = sorted(block.iterdir(), key=lambda p: p.name)
    except OSError as exc:
        raise StopError(f"cannot enumerate {block}: {exc}") from exc

    matches: list[tuple[Path, dict[str, str]]] = []
    for entry in entries:
        evpath = entry / "uevent"
        if not evpath.exists():
            raise StopError(f"missing uevent for enumerated block entry {entry}")
        ev = _uevent(evpath)
        if ev.get("DEVTYPE") == "partition" and ev.get("PARTNAME") in (
                "oplusreserve5", "opporeserve5"):
            matches.append((entry, ev))
    if len(matches) != 1:
        raise StopError(f"expected exactly one reserve5 PARTNAME match, got {len(matches)}")

    entry, ev = matches[0]
    if ev.get("PARTNAME") not in ("oplusreserve5", "opporeserve5") or ev.get("DEVTYPE") != "partition":
        raise StopError("target uevent identity mismatch")
    try:
        partn = int(ev["PARTN"], 10)
    except (KeyError, ValueError) as exc:
        raise StopError("missing/invalid PARTN") from exc
    canonical = entry.resolve(strict=True)
    parent = canonical.parent
    parent_name = parent.name
    if not parent_name or parent_name == entry.name:
        raise StopError("cannot determine canonical parent block device")

    child_dev = _major_minor(_read_text(canonical / "dev"))
    parent_dev = _major_minor(_read_text(parent / "dev"))
    try:
        uevent_dev = (int(ev["MAJOR"], 10), int(ev["MINOR"], 10))
        sysfs_partn = int(_read_text(canonical / "partition"), 10)
    except (KeyError, ValueError) as exc:
        raise StopError("missing/invalid uevent MAJOR/MINOR or sysfs partition index") from exc
    if uevent_dev != child_dev or sysfs_partn != partn:
        raise StopError("uevent/dev or PARTN/sysfs partition index mismatch")
    if _uevent(parent / "uevent").get("DEVTYPE") != "disk":
        raise StopError("canonical parent is not a disk block device")
    try:
        start = int(_read_text(canonical / "start"), 10)
        size = int(_read_text(canonical / "size"), 10)
        lbs = int(_read_text(parent / "queue/logical_block_size"), 10)
    except ValueError as exc:
        raise StopError("invalid start/size/logical_block_size") from exc
    if start < 0 or size <= 0 or lbs <= 0:
        raise StopError("invalid nonpositive geometry")
    if size * SECTOR != SIZE:
        raise StopError(f"target must be exactly 64 MiB, sysfs size={size} sectors")
    parent_size_path = parent / "size"
    try:
        parent_size = int(_read_text(parent_size_path), 10)
    except ValueError as exc:
        raise StopError("invalid parent size") from exc
    if start + size > parent_size:
        raise StopError("partition extends past parent geometry")
    if lbs % SECTOR:
        raise StopError("parent logical block size is not a multiple of 512")
    if partn <= 0:
        raise StopError("invalid partition index")
    if entry.name not in node_rdev or node_rdev[entry.name] != child_dev:
        raise StopError("block-node stat major:minor missing or mismatched")
    diskseq_path = parent / "diskseq"
    diskseq = _read_text(diskseq_path) if diskseq_path.exists() else None
    if size * SECTOR != SIZE:
        raise StopError("internal exact-size assertion failed")
    if gpt_evidence is None:
        raise StopError("GPT primary/backup evidence missing; fail closed")
    if not (gpt_evidence.primary_crc_ok and gpt_evidence.backup_crc_ok and
            gpt_evidence.entry_copies_match):
        raise StopError("primary/backup GPT CRC or copy-consistency check failed")
    # OPPO stock GPT uses "opporeserve5" while the kernel exposes
    # PARTNAME=oplusreserve5 (and by-name oplusreserve5).  Accept the
    # platform alias but still bind by PARTN/geometry/GUID.
    if gpt_evidence.name_utf16 not in ("oplusreserve5", "opporeserve5"):
        raise StopError("GPT UTF-16 partition name mismatch")
    if (gpt_evidence.parent_path != str(parent) or
            not gpt_evidence.disk_guid or not gpt_evidence.partition_type_guid or
            not gpt_evidence.partition_guid):
        raise StopError("GPT parent/GUID field missing or mismatched")
    for value in (gpt_evidence.disk_guid, gpt_evidence.partition_type_guid,
                  gpt_evidence.partition_guid):
        try:
            if uuid.UUID(value).int == 0:
                raise ValueError("nil GUID")
        except ValueError as exc:
            raise StopError("invalid GPT GUID") from exc
    if (gpt_evidence.start_lba * lbs != start * SECTOR or
            gpt_evidence.size_lba * lbs != size * SECTOR):
        raise StopError("GPT start/size disagree with sysfs geometry")
    identity = Identity(entry.name, ev["PARTNAME"], partn, str(parent), parent_name,
                        parent_dev, child_dev, start, size, lbs, boot_id, diskseq,
                        gpt_evidence.disk_guid, gpt_evidence.partition_type_guid,
                        gpt_evidence.partition_guid, gpt_evidence.start_lba,
                        gpt_evidence.size_lba)
    return identity


def verify_same_identity(before: Identity, after: Identity, current_boot_id: str) -> None:
    if current_boot_id != before.boot_id or after.boot_id != before.boot_id:
        raise StopError("boot_id changed")
    if before != after:
        raise StopError("identity tuple changed")


def encode_frame(kind: int, stream_id: bytes, offset: int, total: int, payload: bytes = b"") -> bytes:
    if len(stream_id) != 16 or kind not in (FRAME_BEGIN, FRAME_DATA, FRAME_END):
        raise ValueError("invalid frame header")
    if len(payload) > FRAME_PAYLOAD_MAX:
        raise ValueError("frame payload exceeds one ADB packet")
    digest = hashlib.sha256(payload).digest()
    header = FRAME_HEADER.pack(FRAME_MAGIC, FRAME_VERSION, kind, 0, stream_id,
                               offset, total, len(payload), zlib.crc32(payload), digest)
    return header + payload


def decode_frame(wire: bytes) -> tuple[int, bytes, int, int, bytes]:
    if len(wire) < FRAME_HEADER.size:
        raise StopError("truncated transport header")
    magic, version, kind, flags, stream, offset, total, length, crc, digest = FRAME_HEADER.unpack_from(wire)
    payload = wire[FRAME_HEADER.size:]
    if magic != FRAME_MAGIC or version != FRAME_VERSION or flags != 0:
        raise StopError("transport magic/version/flags mismatch")
    if len(payload) != length or length > FRAME_PAYLOAD_MAX:
        raise StopError("transport frame length mismatch")
    if zlib.crc32(payload) != crc or hashlib.sha256(payload).digest() != digest:
        raise StopError("transport checksum mismatch")
    if kind not in (FRAME_BEGIN, FRAME_DATA, FRAME_END):
        raise StopError("unknown transport frame type")
    return kind, stream, offset, total, payload


def iter_stream(data: bytes, stream_id: bytes, direction: str = "device-to-host"):
    """Yield bounded frames; payload memory is at most one ADB packet."""
    if direction not in ("device-to-host", "host-to-device"):
        raise ValueError("invalid direction")
    yield encode_frame(FRAME_BEGIN, stream_id, 0, len(data), hashlib.sha256(data).digest())
    for offset in range(0, len(data), FRAME_PAYLOAD_MAX):
        yield encode_frame(FRAME_DATA, stream_id, offset, len(data),
                           data[offset:offset + FRAME_PAYLOAD_MAX])
    yield encode_frame(FRAME_END, stream_id, len(data), len(data), b"")


def stream_bytes(data: bytes, stream_id: bytes, direction: str = "device-to-host") -> list[bytes]:
    """Materialized convenience wrapper for small protocol unit tests."""
    return list(iter_stream(data, stream_id, direction))


def receive_stream(frames, expected_length: int, expected_sha256: str) -> bytes:
    iterator = iter(frames)
    try:
        first = next(iterator)
    except StopIteration:
        raise StopError("empty transport")
    kind, stream, off, total, begin_payload = decode_frame(first)
    if kind != FRAME_BEGIN or off != 0 or total != expected_length:
        raise StopError("invalid BEGIN or declared length")
    if len(begin_payload) != 32 or begin_payload.hex() != expected_sha256:
        raise StopError("BEGIN full-stream hash mismatch")
    out = bytearray()
    ended = False
    for wire in iterator:
        kind, got_stream, offset, got_total, payload = decode_frame(wire)
        if got_stream != stream or got_total != total:
            raise StopError("stream identity/total changed")
        if kind == FRAME_DATA:
            if ended or offset != len(out) or not payload:
                raise StopError("noncontiguous, empty, or post-EOF DATA")
            if len(out) + len(payload) > total:
                raise StopError("stream overrun")
            out.extend(payload)
        elif kind == FRAME_END:
            if ended or payload or offset != len(out) or offset != total:
                raise StopError("invalid EOF position/length")
            ended = True
        else:
            raise StopError("unexpected repeated BEGIN")
    if not ended or len(out) != expected_length:
        raise StopError("missing EOF or short stream")
    if hashlib.sha256(out).hexdigest() != expected_sha256:
        raise StopError("full-stream SHA-256 mismatch")
    return bytes(out)


@dataclass
class Faults:
    pwrite_result: int | str | None = None
    fsync_error: bool = False
    close_write_error: bool = False
    readback_error: bool = False
    close_readonly_error: bool = False
    readback_transform: object | None = None


class FakeBlock:
    """Instrumented fake block backend; all writes are counted and bounded."""
    def __init__(self, data: bytes, faults: Faults | None = None):
        if len(data) != SIZE:
            raise ValueError("fake backend must be exactly 64 MiB")
        self.data = bytearray(data)
        self.faults = faults or Faults()
        self.pwrite_calls: list[tuple[int, int]] = []
        self.fsync_calls = 0
        self.write_fd_closes = 0
        self.readonly_reopens = 0
        self.readonly_fd_closes = 0
        self.stop_latched = False

    def read_all(self) -> bytes:
        return bytes(self.data)

    def pwrite_once(self, page: bytes, offset: int) -> int:
        self.pwrite_calls.append((offset, len(page)))
        fault = self.faults.pwrite_result
        if fault == "EIO":
            raise OSError(5, "injected EIO")
        if isinstance(fault, int):
            n = max(0, min(fault, len(page)))
        else:
            n = len(page)
        self.data[offset:offset + n] = page[:n]
        return n

    def fsync(self) -> None:
        self.fsync_calls += 1
        if self.faults.fsync_error:
            raise OSError(5, "injected fsync EIO")

    def close_write_fd(self) -> None:
        self.write_fd_closes += 1
        if self.faults.close_write_error:
            raise OSError(5, "injected write-fd close error")

    def reopen_readonly(self) -> bytes:
        self.readonly_reopens += 1
        if self.faults.readback_error:
            raise OSError(5, "injected readback EIO")
        page = bytes(self.data[OFFSET:OFFSET + PAGE])
        transform = self.faults.readback_transform
        if callable(transform):
            return transform(page)
        return page

    def close_readonly_fd(self) -> None:
        self.readonly_fd_closes += 1
        if self.faults.close_readonly_error:
            raise OSError(5, "injected readonly-fd close error")


def _one_shot_write(block: FakeBlock, page: bytes, expected_page_sha256: str,
                    preimage_sha256: str, identity_before: Identity,
                    identity_after: Identity, current_boot_id: str,
                    do_write: bool = True) -> dict[str, object]:
    pre = block.read_all()
    if len(pre) != SIZE or hashlib.sha256(pre).hexdigest() != preimage_sha256:
        raise StopError("live preimage length/hash mismatch; STOP latched")
    verify_same_identity(identity_before, identity_after, current_boot_id)
    if len(page) != PAGE or hashlib.sha256(page).hexdigest() != expected_page_sha256:
        raise StopError("staged page length/hash mismatch; STOP latched")
    if OFFSET + PAGE != SIZE:
        raise StopError("fixed page range invalid; STOP latched")
    if not do_write:
        raise StopError("write not authorized; STOP latched")

    # This is the single permitted pwrite invocation. A short/error result is
    # terminal; no retry, completion write, or repair path exists.
    try:
        try:
            written = block.pwrite_once(page, OFFSET)
        except OSError as exc:
            raise StopError(f"single pwrite failed: {exc}; STOP latched") from exc
        if written != PAGE:
            raise StopError(f"single pwrite short/error result={written}; STOP latched")
        try:
            block.fsync()
        except OSError as exc:
            raise StopError(f"fsync failed: {exc}; STOP latched") from exc
    finally:
        block.close_write_fd()
    readback = block.reopen_readonly()
    try:
        if len(readback) != PAGE or readback != page:
            raise StopError("readback mismatch/torn page; STOP latched")
    finally:
        block.close_readonly_fd()
    post = block.read_all()
    if len(post) != SIZE or pre[:OFFSET] != post[:OFFSET] or pre[OFFSET + PAGE:] != post[OFFSET + PAGE:]:
        raise StopError("strict diff is not confined to target page; STOP latched")
    actual_page = post[OFFSET:OFFSET + PAGE]
    if actual_page != page:
        raise StopError("post page does not equal expected page; STOP latched")
    changed = [i for i, (a, b) in enumerate(zip(pre[OFFSET:OFFSET + PAGE], actual_page)) if a != b]
    if not changed:
        raise StopError("probe page produced no byte change; STOP latched")
    return {
        "result": "PASS", "stop_latched": False,
        "pwrite_calls": len(block.pwrite_calls), "pwrite_offset": OFFSET,
        "pwrite_length": PAGE, "pwrite_return": written,
        "fsync_calls": block.fsync_calls, "write_fd_closes": block.write_fd_closes,
        "readonly_reopens": block.readonly_reopens,
        "readonly_fd_closes": block.readonly_fd_closes,
        "preimage_sha256": preimage_sha256,
        "postimage_sha256": hashlib.sha256(post).hexdigest(),
        "changed_min": OFFSET + changed[0], "changed_max_exclusive": OFFSET + changed[-1] + 1,
        "changed_bytes": len(changed),
    }


def one_shot_write(block: FakeBlock, page: bytes, expected_page_sha256: str,
                   preimage_sha256: str, identity_before: Identity,
                   identity_after: Identity, current_boot_id: str,
                   do_write: bool = True) -> dict[str, object]:
    """Fail-closed reference state machine; every failure latches STOP."""
    if block.stop_latched:
        raise StopError("STOP is already latched; refusing further operation")
    try:
        return _one_shot_write(block, page, expected_page_sha256,
                               preimage_sha256, identity_before, identity_after,
                               current_boot_id, do_write)
    except StopError:
        block.stop_latched = True
        raise
    except OSError as exc:
        block.stop_latched = True
        raise StopError(f"I/O failure: {exc}; STOP latched") from exc

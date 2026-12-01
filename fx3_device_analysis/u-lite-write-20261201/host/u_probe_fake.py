"""Host-only fault model for the U-lite fixed-page writer contract.

This is a fake-device model, not an emulator for the target kernel syscalls.
Full preimage SHA-256 binding belongs to the offline build gate; device code
checks the embedded old page only.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib

PAGE = 4096
OFFSET = 0x03FFF000
IMAGE_SIZE = 67_108_864
PREIMAGE_SHA = "582c8d1121fb83de0c632619e6c13527214b579d7c20437ad66ea2a1151c66f8"


@dataclass(frozen=True)
class Identity:
    devtype: str = "partition"
    partname: str = "opporeserve5"
    partn: int = 17
    start: int = 586248
    size: int = 131072
    child_dev: tuple[int, int] = (259, 30)
    node_rdev: tuple[int, int] = (259, 30)
    parent_name: str = "sdf"
    parent_dev: tuple[int, int] = (8, 80)
    logical_block_size: int = 4096
    block_size_bytes: int = IMAGE_SIZE


@dataclass
class Faults:
    pwrite_result: int | str | None = None
    fsync_error: bool = False
    readback: bytes | None = None
    capacity: int = IMAGE_SIZE


class FakeBlock:
    def __init__(self, old_page: bytes, faults: Faults | None = None):
        if len(old_page) != PAGE:
            raise ValueError("old page must be 4096 bytes")
        self.page = bytearray(old_page)
        self.faults = faults or Faults()
        self.pwrite_calls: list[tuple[int, int]] = []
        self.fsync_calls = 0
        self.rw_opens = 0
        self.ro_reopens = 0
        self.reboot_calls = 0

    def run(self, identity: Identity, old_page: bytes, new_page: bytes,
            compiled_preimage_sha: str = PREIMAGE_SHA,
            bound_preimage_sha: str = PREIMAGE_SHA) -> str:
        """Model the call ordering and guaranteed one-shot/no-retry behavior."""
        try:
            if compiled_preimage_sha != bound_preimage_sha:
                raise ProbeFailure("preimage_mismatch")
            _verify_identity(identity)
            if len(new_page) != PAGE:
                raise ProbeFailure("new_page_size")
            self.rw_opens += 1
            if self.faults.capacity != IMAGE_SIZE:
                raise ProbeFailure("capacity")
            if bytes(self.page) != old_page:
                raise ProbeFailure("UPROBE_STALE")

            self.pwrite_calls.append((OFFSET, PAGE))
            result = self.faults.pwrite_result
            if result == "EIO":
                raise ProbeFailure("pwrite")
            if result is not None and result != PAGE:
                if isinstance(result, int) and result > 0:
                    self.page[:min(result, PAGE)] = new_page[:min(result, PAGE)]
                raise ProbeFailure("pwrite")
            self.page[:] = new_page

            self.fsync_calls += 1
            if self.faults.fsync_error:
                raise ProbeFailure("fsync")
            self.ro_reopens += 1
            readback = self.faults.readback if self.faults.readback is not None else bytes(self.page)
            if readback != new_page:
                raise ProbeFailure("readback_mismatch")
            return "UPROBE_OK"
        except ProbeFailure as exc:
            return f"UPROBE_FAIL reason={exc.reason}"
        finally:
            # Target adb_run sends the single result line and then directly
            # reboots, including all fail-closed outcomes.
            self.reboot_calls += 1


class ProbeFailure(RuntimeError):
    def __init__(self, reason: str):
        self.reason = reason
        super().__init__(reason)


def _verify_identity(i: Identity) -> None:
    if i.devtype != "partition":
        raise ProbeFailure("devtype")
    if i.partname not in ("opporeserve5", "oplusreserve5"):
        raise ProbeFailure("partname")
    if i.partn != 17:
        raise ProbeFailure("partn")
    if i.start != 586248:
        raise ProbeFailure("start")
    if i.size != 131072 or i.size * 512 != IMAGE_SIZE:
        raise ProbeFailure("size")
    if i.parent_name != "sdf" or i.parent_dev != (8, 80):
        raise ProbeFailure("parent_dev")
    if i.child_dev != (259, 30) or i.node_rdev != i.child_dev:
        raise ProbeFailure("dev")
    if i.logical_block_size != 4096:
        raise ProbeFailure("logical_block_size")
    if i.block_size_bytes != IMAGE_SIZE:
        raise ProbeFailure("capacity")


def preimage_binding_ok(compiled_sha: str, descriptor_sha: str) -> bool:
    """Offline build-time pin equality; not a live 64 MiB device hash."""
    return compiled_sha == descriptor_sha == PREIMAGE_SHA


def page_prefix_matches(page: bytes, preimage_sha: str) -> bool:
    return len(page) == PAGE and page[32:48].hex() == preimage_sha[:32]


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

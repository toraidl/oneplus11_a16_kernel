#!/usr/bin/env python3
"""Offline KGSL GPU snapshot fault-attribution parser.

Reads a raw kgsl snapshot dump captured via, e.g.::
    adb exec-out cat /sys/class/kgsl/kgsl-3d0/snapshot/dump > snap1.bin
(a single complete read; the kernel frees the snapshot after the dump)
and reports the faulting process, contexts, fault registers and a verdict.

Reference layouts (oneplus11_a16, branch master):
  vendor/qcom/opensource/graphics-kernel/kgsl_snapshot.h  (magic, section ids,
    OS structs) and kgsl_snapshot.c (first-snapshot-kept, dump-gate/END section).
Verified against: SNAPSHOT_MAGIC 0x504D0002, SNAPSHOT_SECTION_MAGIC 0xABCD,
adreno_snapshot_os() writing KGSL_SNAPSHOT_SECTION_OS with a
kgsl_snapshot_linux_v4 payload, register pairs (addr,value), RB_V2/IB_V2 hdrs.

Usage: python3 parse_snap.py snap1.bin [snap2.bin ...]
Exit 0 = parsed, 1 = no-snapshot/usage error, 2 = truncated dump.
"""
import struct
import sys

HDR_MAGIC = 0x504D0002          # SNAPSHOT_MAGIC (kgsl_snapshot.h)
SEC_MAGIC = 0xABCD              # SNAPSHOT_SECTION_MAGIC
SEC_NAMES = {0x0101: "OS", 0x0201: "REGS", 0x0202: "REGS_V2", 0x0301: "RB",
             0x0302: "RB_V2", 0x0401: "IB", 0x0402: "IB_V2",
             0x0501: "INDEXED_REGS", 0x0801: "ISTORE", 0x0901: "DEBUG",
             0x0A01: "DEBUGBUS", 0x0B01: "GPU_OBJECT", 0x0B02: "GPU_OBJECT_V2",
             0x0E01: "MEMLIST", 0x0E02: "MEMLIST_V2", 0x1201: "SHADER",
             0x1202: "SHADER_V2", 0x1501: "MVC", 0x1502: "MVC_V2",
             0x1601: "GMU", 0x1701: "GMU_MEMORY", 0x1801: "SIDE_DEBUGBUS",
             0x1901: "TRACE_BUFFER", 0xFFFF: "END"}
# dword-offset -> name; GEN7 (SM8550/Adreno 740, gen7_reg.h) == A6xx values
FAULT_REGS = {0x201: "RBBM_INT_0_STATUS", 0x210: "RBBM_STATUS",
              0x213: "RBBM_STATUS3", 0x5FE: "LPAC_RBBM_STATUS",
              0x821: "CP_HW_FAULT", 0x823: "CP_INTERRUPT_STATUS",
              0x824: "CP_PROTECT_STATUS", 0x825: "CP_STATUS_1",
              0x903: "CP_CRASH_DUMP_STATUS", 0xA61: "CP_BV_PROTECT_STATUS",
              0xA64: "CP_BV_HW_FAULT"}


class Trunc(Exception):
    """Raised as Trunc(need_off) when the dump ends mid-structure."""


def blob(buf, off, n, parsed):
    if off + n > len(buf):  # bounds-check every section walk
        raise Trunc(off + n)
    return buf[off:off + n]


def cstr(b):
    return b.split(b"\0", 1)[0].decode("ascii", "replace")


def parse_os(pay, parsed):
    """OS section -> (pid, comm, cur_ctx, [(id,q,c,r)...], extra). v4/v2/v1."""
    osid = struct.unpack_from("<i", blob(pay, 0, 4, parsed))[0]
    if osid == 0x203:  # KGSL_SNAPSHOT_OS_LINUX_V4, hdr 160B, 16B ctxv2 recs
        need, rsz, base = 160, 16, 160
        pid, pid2 = struct.unpack_from("<II", blob(pay, 44, 8, parsed))
        cur, cur2, cnt = struct.unpack_from("<III", blob(pay, 52, 12, parsed))
        comm, comm2 = cstr(blob(pay, 128, 16, parsed)), cstr(blob(pay, 144, 16, parsed))
        tail = (" pid_lpac=%d comm_lpac=%s cur_lpac=%d" % (pid2, comm2, cur2)
                if pid2 or comm2 else "")
    elif osid in (0x202, 1):  # V3/V2 (u64 ptbase) / V1 (u32 ptbase+state)
        need, rsz, base = 128, 16 if osid == 0x202 else 12, 128
        pid, cur, cnt = struct.unpack_from("<III", blob(pay, 36, 12, parsed))
        comm, tail = cstr(blob(pay, 112, 16, parsed)), ""
    else:
        return None  # unknown OS rev: section noted, fields skipped
    # context ids use 12B ctx records on V1, 16B ctx_v2 otherwise
    ctxs = [struct.unpack_from("<" + ("IIII" if rsz == 16 else "III"),
            blob(pay, base + i * rsz, rsz, parsed)) for i in range(cnt)]
    return pid, comm, cur, ctxs, tail


def parse_regs(pay, parsed):
    cnt = struct.unpack_from("<I", blob(pay, 0, 4, parsed))[0]
    pairs = struct.unpack_from("<%dI" % (2 * cnt), blob(pay, 4, 8 * cnt, parsed))
    regs = dict(zip(pairs[0::2], pairs[1::2]))
    return regs


def report(path):
    try:
        buf = open(path, "rb").read()
    except OSError as e:
        return "file: %s\nerror: unreadable (%s)\nverdict: no-snapshot" % (path, e), 1
    if len(buf) < 12 or struct.unpack_from("<I", buf)[0] != HDR_MAGIC:
        return ("file: %s (%d bytes)\nerror: bad/missing header magic "
                "(expect 0x504D0002)\nverdict: no-snapshot" % (path, len(buf)), 1)
    _, gpuid, chipid = struct.unpack_from("<III", buf)
    secs, off, regs, osinfo, rbinfo, ibinfo = [], 12, {}, None, [], []
    try:
        while True:  # walk (magic,id,size) sections; size includes header
            magic, sid, size = struct.unpack_from("<HHI", blob(buf, off, 8, off))
            if magic != SEC_MAGIC:
                return ("file: %s\nsections: %s\nerror: bad section magic "
                        "0x%04X at offset %d\nverdict: no-snapshot"
                        % (path, secs, magic, off), 1)
            pay = blob(buf, off + 8, size - 8, off)
            secs.append("%s:%dB" % (SEC_NAMES.get(sid, "0x%04X" % sid), size))
            if sid == 0x0101 and osinfo is None:
                osinfo = parse_os(pay, off)
            elif sid in (0x0201, 0x0202):
                regs.update(parse_regs(pay, off))
            elif sid in (0x0301, 0x0302):  # RB / RB_V2 hdr + payload dwords
                n = 8 if sid == 0x0302 else 6
                v = struct.unpack_from("<%di" % n, blob(pay, 0, 4 * n, off))
                rbinfo.append("wptr=%d rptr=%d count=%d payload=%dB" % (v[3], v[4], v[5], len(pay) - 4 * n))
            elif sid in (0x0401, 0x0402):  # IB / IB_V2: gpuaddr + size
                f = "<QQQ" if sid == 0x0402 else "<III"
                ga, _, sz = struct.unpack_from(f, blob(pay, 0, struct.calcsize(f), off))
                ibinfo.append("gpuaddr=0x%X size=%d payload=%dB" % (ga, sz, len(pay)))
            if sid == 0xFFFF:
                break
            off += size
    except Trunc as t:
        return ("file: %s (%d bytes)\nheader: magic OK gpuid=0x%X chipid=0x%X\n"
                "sections: %s\nerror: truncated dump: parsed %d bytes, "
                "first missing offset %d\nverdict: no-snapshot"
                % (path, len(buf), gpuid, chipid, secs, off, t.args[0]), 2)
    lines = ["file: %s (%d bytes)" % (path, len(buf)),
             "header: magic OK gpuid=0x%X chipid=0x%X" % (gpuid, chipid),
             "sections(%d): %s" % (len(secs), " ".join(secs))]
    if osinfo is None:
        lines.append("fault: no OS section decoded")
        comm, verdict = "", "no-snapshot"
    else:
        pid, comm, cur, ctxs, tail = osinfo
        lines.append("fault: pid=%d comm=%s current_ctx=%d ctxtcount=%d%s"
                     % (pid, comm, cur, len(ctxs), tail))
        lines.append("contexts: %s" % (["id=%d " % c[0] + ("q=%d c=%d r=%d" % c[1:] if len(c) == 4
                         else "q=%d r=%d" % c[1:]) for c in ctxs] or ["none"]))
    hit = {a: v for a, v in sorted(regs.items()) if v and a in FAULT_REGS}
    lines.append("fault-regs: %s" % (", ".join("%s(0x%X)=0x%X" % (FAULT_REGS[a], a, v)
                     for a, v in hit.items()) or "none of watchlist set")
                 + " [%d regs dumped, %d nonzero]" % (len(regs), sum(1 for v in regs.values() if v)))
    lines += ["rb: %s" % (", ".join(rbinfo) or "none"),
              "ib: %s" % (", ".join(ibinfo) or "none"),
              "iommu: %s" % ("GMU/MEMLIST sections present; page-fault FAR must be "
              "correlated from dmesg (no dedicated FAR field in snapshot)"
              if any(s.startswith(("GMU", "MEMLIST")) for s in secs) else "no IOMMU/GMU fault address in snapshot")]
    c = comm.lower()
    if "bootanimation" in c:
        verdict = "bootanimation-execution-fault"
    elif "surfaceflinger" in c:
        verdict = "surfaceflinger-fault"
    elif any(a in hit for a in (0x821, 0x824, 0xA61, 0xA64)) or not osinfo:
        verdict = "IOMMU-mapping-fault"
    else:
        verdict = "IOMMU-mapping-fault" if hit else "no-snapshot"
    return "\n".join(lines) + "\nverdict: %s" % verdict, 0


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: parse_snap.py snap1.bin [snap2.bin ...]")
    rc = 0
    for p in sys.argv[1:]:
        out, r = report(p)
        print(out + ("\n" if p != sys.argv[-1] else ""))
        rc = rc or r
    sys.exit(rc)

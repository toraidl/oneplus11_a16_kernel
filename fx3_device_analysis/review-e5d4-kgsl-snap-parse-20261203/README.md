# parse_snap.py — KGSL snapshot fault-attribution parser

Offline parser for raw `kgsl_snapshot` dumps. No kernel build, no device
access needed to run it.

## Capture

```
adb exec-out cat /sys/class/kgsl/kgsl-3d0/snapshot/dump > snap1.bin
```

Single complete read of the `dump` sysfs node (mode 0444,
`kgsl_snapshot.c`); the kernel frees the snapshot afterwards, and by default
keeps only the first snapshot (`kgsl_device_snapshot`, first-snapshot-kept),
so `snap1.bin` is the oldest unrecovered fault and `snap2.bin` (if any) a
later one.

## Usage

```
python3 parse_snap.py snap1.bin [snap2.bin ...]
```

Exit codes: `0` parsed · `1` no-snapshot (unreadable/bad magic) ·
`2` truncated dump.

## Sample output shape

```
file: snap1.bin (123456 bytes)
header: magic OK gpuid=0xFFFFFFFF chipid=0x43050E01
sections(6): OS:312B REGS_V2:1234B RB_V2:5678B IB_V2:910B MEMLIST_V2:44B END:8B
fault: pid=512 comm=bootanimation current_ctx=7 ctxtcount=3
contexts: ['id=7 q=120 c=118 r=118', 'id=4 q=90 c=90 r=90', ...]
fault-regs: CP_HW_FAULT(0x821)=0x400000, RBBM_STATUS(0x210)=0x8000... [512 regs dumped, 37 nonzero]
rb: wptr=123 rptr=100 count=46 payload=184B
ib: gpuaddr=0x12340000 size=256 payload=1024B
iommu: GMU/MEMLIST sections present; page-fault FAR must be correlated from dmesg (no dedicated FAR field in snapshot)
verdict: bootanimation-execution-fault
```

Verdict is one of `bootanimation-execution-fault` / `IOMMU-mapping-fault` /
`surfaceflinger-fault` / `no-snapshot`, chosen from the guilty `comm` first,
then fault-register evidence (`CP_HW_FAULT` / `CP_PROTECT_STATUS` /
`CP_BV_*`), else `no-snapshot` when there is no actionable fault evidence.

## Self-test (no device)

```
python3 - <<'EOF'
import struct
# minimal synthetic dump: header + OS(v4, bootanimation) + REGS_V2 + END
hdr = struct.pack('<III', 0x504D0002, 0xFFFFFFFF, 0x43050E01)
os  = struct.pack('<i', 0x203) + bytes(40) + struct.pack('<IIIII', 512, 0, 7, 0, 1)
os += b'6.1-rel\0' + b'version\0' + b'bootanimation\0\0\0' + b'\0' * 16
os += struct.pack('<IIII', 7, 120, 118, 118)
os  = struct.pack('<HHI', 0xABCD, 0x0101, 8 + len(os)) + os
rg  = struct.pack('<I', 1) + struct.pack('<II', 0x821, 0x400000)
rg  = struct.pack('<HHI', 0xABCD, 0x0202, 8 + len(rg)) + rg
end = struct.pack('<HHI', 0xABCD, 0xFFFF, 8)
open('/tmp/opencode/test_snap.bin', 'wb').write(hdr + os + rg + end)
EOF
python3 parse_snap.py /tmp/opencode/test_snap.bin
```

Expected: `fault: pid=512 comm=bootanimation ...`, `CP_HW_FAULT(0x821)=0x400000`,
`verdict: bootanimation-execution-fault`, exit 0. Truncate the file
(`head -c 40 ...`) to see the truncation path: `parsed N bytes, first missing
offset M`, exit 2.

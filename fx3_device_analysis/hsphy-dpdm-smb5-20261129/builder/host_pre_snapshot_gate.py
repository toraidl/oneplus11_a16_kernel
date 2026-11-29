#!/usr/bin/env python3
"""Host-only gate: validate saved pre-snapshots and print (never run) next step."""
from __future__ import annotations
import argparse,hashlib,sys
from pathlib import Path

TASK=Path(__file__).resolve().parents[1]
ROOT=TASK.parents[1]
LOGS=ROOT/'fx3_device_analysis/exp-boot1/device-logs'
ARMS={
 'arm-a-hsphy-provider-only':'3e276e0a6e5c0619fa727b6e225b702b6295265f157e1da89d32199252e60be1',
 'arm-b-hsphy-then-smb5':'cbc34c9402d48676eeaf933ce65290caf3d6c9599c533b8b605d1a60c3042451',
}

def sha(p:Path)->str:
 h=hashlib.sha256()
 with p.open('rb') as f:
  for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
 return h.hexdigest()

def main():
 ap=argparse.ArgumentParser(description=__doc__)
 ap.add_argument('arm',choices=ARMS)
 ap.add_argument('run_id',help='pre-created device-logs run directory name')
 a=ap.parse_args()
 if '/' in a.run_id or a.run_id in ('.','..'):raise SystemExit('run_id must be one path component')
 expected=ARMS[a.arm]
 img=TASK/'candidates'/a.arm/'usb-cascade-repair.img'
 if not img.is_file() or sha(img)!=expected:raise SystemExit('candidate image missing or hash mismatch')
 marker=LOGS/'STOP_ALL_TESTS'
 if marker.exists():raise SystemExit(f'STOP_ALL_TESTS present: {marker}')
 d=LOGS/a.run_id
 required={'oplusreserve5-pre.raw':67108864,'proc-boot_dmesg-pre.raw':1}
 for name,min_size in required.items():
  p=d/name
  if not p.is_file() or p.stat().st_size<min_size:raise SystemExit(f'missing or short host pre-snapshot: {p}')
 print(f'HOST_ONLY_PREFLIGHT=PASS arm={a.arm} image_sha256={expected}')
 print(f'HOST_ONLY_PREFLIGHT=PASS reserve5_bytes={required["oplusreserve5-pre.raw"]} proc_boot_dmesg_bytes={ (d/"proc-boot_dmesg-pre.raw").stat().st_size }')
 print('No device command was executed by this gate.')
 print(f'Next command (reviewed text only): timeout 330s bash {ROOT}/fx3_device_analysis/exp-boot1/run-safe-ffs-test.sh {img} {a.run_id} 300')

if __name__=='__main__':main()

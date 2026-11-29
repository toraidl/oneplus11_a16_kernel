#!/usr/bin/env python3
"""Write a SHA-256 inventory of every deliverable file except itself."""
from __future__ import annotations
import hashlib
from pathlib import Path

TASK=Path(__file__).resolve().parents[1]
MANIFEST=TASK/'SHA256SUMS.txt'

def main():
    rows=[]
    for p in sorted(x for x in TASK.rglob('*') if x.is_file() and x!=MANIFEST):
        h=hashlib.sha256()
        with p.open('rb') as f:
            for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
        rows.append(f'{h.hexdigest()}  {p.relative_to(TASK)}')
    MANIFEST.write_text('\n'.join(rows)+'\n')
    print(f'files={len(rows)} sha256_manifest={MANIFEST}')

if __name__=='__main__':main()

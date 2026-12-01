#!/usr/bin/env python3
"""Extract IKCONFIG from an Image without temporary files outside this gate."""
import argparse, gzip, hashlib
from pathlib import Path
p=argparse.ArgumentParser()
p.add_argument('image',type=Path)
p.add_argument('output',type=Path)
a=p.parse_args()
b=a.image.read_bytes(); start=b.find(b'IKCFG_ST\x1f\x8b\x08'); end=b.find(b'IKCFG_ED',start)
if start<0 or end<0: raise SystemExit('IKCONFIG start/end marker not found')
cfg=gzip.decompress(b[start+8:end]); a.output.parent.mkdir(parents=True,exist_ok=True); a.output.write_bytes(cfg)
print(f'start={start} end={end} compressed_bytes={end-start-8} config_bytes={len(cfg)} sha256={hashlib.sha256(cfg).hexdigest()} output={a.output}')

#!/usr/bin/env python3
import importlib.util, json, struct, zlib
from pathlib import Path
TOOL='/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130/tools/parse_reserve5_log.py'
spec=importlib.util.spec_from_file_location('prsv',TOOL)
m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
out={}
# Wrapped ring: slot0..510 contain seq1..511/write1..511, then slot0..2 overwritten seq512..514/write512..514.
boot=0xabcdef1234567890
blocks=[]
for i in range(511):
    seq=i+1
    ws=i+1
    if i<3:
        seq=512+i; ws=512+i
    raw=(f'6,{1000+seq},123456,-;record {seq}\n').encode()
    blocks.append(m.synthetic_block([(seq,0,raw)],i,boot,ws))
tail=bytearray(m.TAIL_LEN)
for i,b in enumerate(blocks): tail[m.BLOCK_SIZE+i*m.BLOCK_SIZE:m.BLOCK_SIZE+(i+1)*m.BLOCK_SIZE]=b
hdr=bytearray(m.BLOCK_SIZE); hdr[:8]=m.MAGIC_HEADER
for off,val in [(8,m.VERSION),(12,m.BLOCK_SIZE),(16,m.BLOCK_COUNT),(20,3)]: struct.pack_into('<I',hdr,off,val)
for off,val in [(24,514),(32,0),(40,boot),(48,514)]: struct.pack_into('<Q',hdr,off,val)
struct.pack_into('<I',hdr,56,zlib.crc32(hdr[:56])&0xffffffff)
tail[:m.BLOCK_SIZE]=hdr
rep,recs,bl=m.parse_tail(bytes(tail))
seqs=[r['seq'] for r in recs]
out['wrapped_ring_order']={'valid':rep['valid'],'count':len(recs),'first':seqs[:5],'last':seqs[-5:],'continuous_4_to_514':seqs==list(range(4,515)),'seq_gaps':rep['records']['seq_gaps'][:3],'errors':rep['errors']+rep['block_errors']}
# Non-monotonic inside one block must be reported.
badtail=m.synthetic_tail([[(2,0,b'a\n'),(1,0,b'b\n')]],boot_magic=boot,total_seq=2)
r2,rec2,_=m.parse_tail(badtail)
out['non_monotonic_detected']={'valid':r2['valid'],'seq_gaps':r2['records']['seq_gaps'],'detected':any(x.get('type')=='non_monotonic' for x in r2['records']['seq_gaps'])}
# Inconsistent header head/blocks_written is accepted today: mutate head to zero while keeping correct CRC.
mt=bytearray(m.synthetic_tail([[(1,0,b'a\n')]],boot_magic=boot,total_seq=1,head=1))
struct.pack_into('<I',mt,20,0); struct.pack_into('<I',mt,56,zlib.crc32(mt[:56])&0xffffffff)
r3,_,_=m.parse_tail(bytes(mt))
out['inconsistent_header_head']={'valid':r3['valid'],'head':r3['header']['head'],'blocks_written':r3['header']['blocks_written'],'errors':r3['errors']+r3['block_errors'],'accepted_without_consistency_error':r3['valid']}
# CLI output/report exposes lost only nested in header; record summary here.
out['lost_reporting_surface']={'header_lost_present':'lost' in r3['header'],'top_level_cli_includes_lost':False}
p=Path('/home/bruce/kernel_build/fx3_device_analysis/review-e4f-build-20261130/parser-extra-results.json')
p.write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
print(json.dumps(out,indent=2,sort_keys=True))

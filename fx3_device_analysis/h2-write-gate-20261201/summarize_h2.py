#!/usr/bin/env python3
"""Summarize retained H2 serial, diff, and actual-parser evidence."""
import json, re
from pathlib import Path
G=Path(__file__).resolve().parent
CASES={'normal':'normal','fake_proc_capacity_32M_over_64M_backend':'fake-low',
 'wrong_major':'wrong-major','wrong_minor':'wrong-minor','wrong_partition_name':'wrong-name',
 'actual_backend_32M':'actual-under64','blkdebug_persistent_EIO':'blkdebug-eio-persistent',
 'ring_wrap':'ring-wrap-no-rate-limit'}
out={}
for label,name in CASES.items():
 c=G/'cases'/name
 if not (c/'result.json').exists():
  continue
 d=json.loads((c/'result.json').read_text()); serial=(c/'serial.log').read_text(errors='replace')
 diff=json.loads((c/'diff.json').read_text()) if (c/'diff.json').exists() else None
 summary={'case_dir':str(c.relative_to(G)),'qemu_rc':d['qemu_rc'],'qemu_elapsed_s':d['qemu_elapsed_s'],
  'backend':d['backend'],'fake_proc_line':d['fake_proc_line'],'pre_size':d['pre_size'],'post_size':d['post_size'],
  'pre_sha256':d['pre_sha256'],'post_sha256':d['post_sha256'],
  'markers':{'bootstrap_no_proc_mount':'H2_BOOTSTRAP_NO_PROC_MOUNT' in serial,
   'logger_armed':'FX3E4: LOGGER_ARMED' in serial,'logger_ready':'EV=LOGGER_READY' in serial,
   'sdf17_seen':'EV=SDF17_SEEN' in serial,'resv5_open_ok':'EV=RESV5_OPEN_OK' in serial,
   'resv5_geometry':'EV=RESV5_GEOMETRY' in serial,'resv5_open_error':'EV=RESV5_OPEN ERR=' in serial,
   'disk_ring_wrap':'EV=DISK_RING_WRAP' in serial,'producer_done':'H2_RING_PRODUCER_DONE' in serial,
   'resv5_proc_geometry':'EV=RESV5_PROC_GEOMETRY' in serial,
   'disk_frozen_full':'EV=DISK_FROZEN_FULL' in serial,
   'disk_frozen_eio':'EV=DISK_FROZEN_EIO' in serial}}
 if diff:
  summary['diff']={'valid':diff['valid'],'outside_tail_identical':diff['outside_tail_identical'],
   'tail_changed':diff['tail_changed'],'tail_change_bytes':diff['tail_change_bytes'],
   'tail_sha256_pre':diff['tail_sha256_pre'],'tail_sha256_post':diff['tail_sha256_post'],
   'pre_tail_sha256':diff['before_tail_sha256_pre'],'post_tail_sha256':diff['before_tail_sha256_post'],
   'pre_after_sha256':diff['after_tail_sha256_pre'],'post_after_sha256':diff['after_tail_sha256_post']}
 if (c/'parsed'/'reserve5-parse-report.json').exists():
  p=json.loads((c/'parsed'/'reserve5-parse-report.json').read_text()); h=p['header']; l=p['loss_summary']; b=p['block_summary']; r=p['records']
  summary['parser']={'valid':p['valid'],'header_magic':h['magic'],'blocks_written':h['blocks_written'],
   'head':h['head'],'total_seq':h['total_seq'],'header_crc_ok':h['crc_ok'],'boot_magic':h['boot_magic_hex'],
   'committed_valid_current_blocks':b['current_boot_blocks'],'record_count':r['count'],
   'first_seq':r['first_seq'],'last_seq':r['last_seq'],'lost_count':l['lost_count'],
   'seq_gap_count':l['seq_gap_count'],'seq_gap_missing_records':l['seq_gap_missing_records'],
   'block_error_count':len(p['block_errors']),'error_count':len(p['errors']),
   'tail_contains_logger_ready':'LOGGER_READY' in (c/'parsed'/'reserve5-records.jsonl').read_text(errors='replace'),
   'tail_contains_resv5_open_ok':'RESV5_OPEN_OK' in (c/'parsed'/'reserve5-records.jsonl').read_text(errors='replace'),
   'tail_contains_disk_ring_wrap':'DISK_RING_WRAP' in (c/'parsed'/'reserve5-records.jsonl').read_text(errors='replace')}
 if name=='actual-under64': summary['whole_file_unchanged']=d['whole_file_unchanged']
 if name=='blkdebug-eio-persistent':
  summary['persistent_fsync_eio_events']=len(re.findall(r'EV=RESV5_FSYNC_BLOCK ERR=-5',serial))
  summary['disk_frozen_eio_event_count']=serial.count('EV=DISK_FROZEN_EIO')
  summary['distinct_fsync_error_offsets']=sorted(set(re.findall(r'EV=RESV5_FSYNC_BLOCK ERR=-5 OFF=(0x[0-9a-f]+)',serial)))
  summary['freeze_marker_present']='FREEZE' in serial or 'FROZEN' in serial
 if name=='ring-wrap-no-rate-limit':
  summary['disk_ring_wrap_event_count']=serial.count('EV=DISK_RING_WRAP')
  summary['disk_frozen_full_event_count']=serial.count('EV=DISK_FROZEN_FULL')
 out[label]=summary
(G/'results.json').write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
print(json.dumps(out,indent=2,sort_keys=True))

#!/usr/bin/env python3
"""Parse the PEDM00 KGSL runtime trace and summarize the GPU_COMMAND ABI fix.

Input: ftrace text produced by repro2-phone.sh (KGSL/dma_fence tracepoints,
libgsl uprobe at file offset 0x1eb254, kprobe/kretprobe on
kgsl_ioctl_gpu_command).

Pairing:
  * gsl_ep0 -> kgsl_gc: same TID, nearest preceding gsl_ep0 (the uprobe sits on
    the libgsl ioctl call site; non-GPU_COMMAND ioctls also hit it, so only the
    gsl_ep0 immediately preceding a kgsl_gc carries the GPU_COMMAND record).
  * kgsl_gc -> kgsl_gcr: same TID, FIFO (one ioctl in flight per thread).
  * adreno_cmdbatch_queued/retired: keyed by (ctx, timestamp).
"""

import argparse
import collections
import json
import re

HDR = re.compile(r'^\s*(\S+)-(\d+)\s+\[\d+\]\s+\S+\s+([\d.]+):\s+(.*)$')
EP = re.compile(
    r'gsl_ep0: \(0x[0-9a-f]+\) arg=(0x[0-9a-f]+) '
    r'cmdsize=(\d+) numcmds=(\d+) objsize=(\d+) numobjs=(\d+) '
    r'syncsize=(\d+) numsyncs=(\d+) ctx=(\d+) ts=(\d+)')
GC = re.compile(r'kgsl_gc: .*?cmd=(0x[0-9a-f]+) arg=(0x[0-9a-f]+)')
GR = re.compile(r'kgsl_gcr: .*?ret=(0x[0-9a-f]+)')
QUEUED = re.compile(r'adreno_cmdbatch_queued: ctx=(\d+) .*?ts=(\d+)')
RETIRED = re.compile(r'adreno_cmdbatch_retired: ctx=(\d+) .*?ts=(\d+)')
WAIT_START = re.compile(r'adreno_drawctxt_wait_start: rb=\S+ ctx=(\d+) ts=(\d+)')
WAIT_DONE = re.compile(r'adreno_drawctxt_wait_done: rb=\S+ ctx=(\d+) ts=(\d+) status=(-?\d+)')

# PID -> app, taken from repro2-final.log (/proc/<pid>/cmdline while the
# processes were still alive after the run).
APP = {
    20238: 'com.android.launcher',
    29294: 'com.android.mms',
    29828: 'com.heytap.quicksearchbox',
    28812: 'com.baidu.input_oppo',
    1206: '/system/bin/surfaceflinger',
}


def parse(path):
    recs = []
    with open(path, encoding='utf-8', errors='replace') as fh:
        for line in fh:
            m = HDR.match(line)
            if not m:
                continue
            name, tid, t, msg = m.group(1), int(m.group(2)), float(m.group(3)), m.group(4)
            if 'gsl_ep0:' in msg:
                x = EP.search(msg)
                if x:
                    recs.append(dict(kind='ep', name=name, tid=tid, t=t,
                                     cs=int(x.group(2)), nc=int(x.group(3)),
                                     os=int(x.group(4)), no=int(x.group(5)),
                                     ss=int(x.group(6)), ns=int(x.group(7)),
                                     ctx=int(x.group(8)), ts=int(x.group(9))))
            elif 'kgsl_gc:' in msg:
                x = GC.search(msg)
                if x:
                    recs.append(dict(kind='gc', name=name, tid=tid, t=t,
                                     cmd=x.group(1), kernel_arg=x.group(2)))
            elif 'kgsl_gcr:' in msg:
                x = GR.search(msg)
                if x:
                    recs.append(dict(kind='gr', name=name, tid=tid, t=t,
                                     ret=to_signed(int(x.group(1), 16))))
            elif 'adreno_cmdbatch_queued:' in msg:
                x = QUEUED.search(msg)
                if x:
                    recs.append(dict(kind='q', tid=tid, t=t,
                                     ctx=int(x.group(1)), ts=int(x.group(2))))
            elif 'adreno_cmdbatch_retired:' in msg:
                x = RETIRED.search(msg)
                if x:
                    recs.append(dict(kind='r', tid=tid, t=t,
                                     ctx=int(x.group(1)), ts=int(x.group(2))))
    return recs


def to_signed(v):
    v &= 0xFFFFFFFFFFFFFFFF
    return v - (1 << 64) if v >= (1 << 63) else v


def pair(recs):
    last_ep = {}
    pending = collections.defaultdict(list)
    pairs = []
    for x in recs:
        if x['kind'] == 'ep':
            last_ep[x['tid']] = x
        elif x['kind'] == 'gc':
            x['ep'] = last_ep.get(x['tid'])
            pending[x['tid']].append(x)
        elif x['kind'] == 'gr':
            if pending[x['tid']]:
                g = pending[x['tid']].pop(0)
                g['ret'] = x['ret']
                pairs.append(g)
    return pairs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('trace')
    ap.add_argument('--json', required=True)
    ap.add_argument('--table', required=True)
    args = ap.parse_args()

    recs = parse(args.trace)
    for i, x in enumerate(recs):
        x['order'] = i
    pairs = pair(recs)

    qmap = collections.defaultdict(list)
    rmap = collections.defaultdict(list)
    for x in recs:
        if x['kind'] == 'q':
            qmap[(x['ctx'], x['ts'])].append(x['t'])
        elif x['kind'] == 'r':
            rmap[(x['ctx'], x['ts'])].append(x['t'])

    # context waits (parsed from the raw file because the done record carries status)
    starts = collections.defaultdict(list)
    waits = []
    with open(args.trace, encoding='utf-8', errors='replace') as fh:
        for line in fh:
            m = HDR.match(line)
            if not m:
                continue
            t, msg = float(m.group(3)), m.group(4)
            xs = WAIT_START.search(msg)
            if xs:
                starts[(m.group(2), int(xs.group(1)), int(xs.group(2)))].append(t)
                continue
            xd = WAIT_DONE.search(msg)
            if xd:
                k = (m.group(2), int(xd.group(1)), int(xd.group(2)))
                if starts[k]:
                    waits.append(dict(duration_s=round(t - starts[k].pop(0), 6),
                                      tid=int(m.group(2)), ctx=int(xd.group(1)),
                                      ts=int(xd.group(2)), status=int(xd.group(3))))

    # faults
    fault_counts = {'adreno_gpu_fault': 0, 'adreno_cmdbatch_fault': 0}
    with open(args.trace, encoding='utf-8', errors='replace') as fh:
        for line in fh:
            for k in fault_counts:
                if (' ' + k + ':') in line:
                    fault_counts[k] += 1

    aggs = [g for g in pairs if g.get('ep') and g['ep']['nc'] > 1]
    agg_rows = []
    for g in aggs:
        e = g['ep']
        key = (e['ctx'], e['ts'])
        q = qmap.get(key, [])
        r = rmap.get(key, [])
        agg_rows.append(dict(
            app=APP.get(g['tid'], g['name']), pid=g['tid'], ctx=e['ctx'], ts=e['ts'],
            cmdsize=e['cs'], numcmds=e['nc'], objsize=e['os'], numobjs=e['no'],
            syncsize=e['ss'], numsyncs=e['ns'], ret=g['ret'],
            queued=len(q), retired=len(r),
            queue_delay_us=None if not q else round((q[0] - e['t']) * 1e6, 1),
            retire_delay_ms=None if not r else round((r[0] - e['t']) * 1e3, 3)))
    agg_rows.sort(key=lambda r: (r['pid'], r['ts']))

    shapes = collections.Counter()
    for g in pairs:
        e = g['ep']
        shapes[(e['cs'], e['nc'], e['os'], e['no'], e['ss'], e['ns'])] += 1

    summary = dict(
        trace=args.trace,
        trace_lines=sum(1 for _ in open(args.trace, encoding='utf-8', errors='replace')),
        records=dict(collections.Counter(x['kind'] for x in recs)),
        gpu_command_ioctls=len(pairs),
        gpu_command_cmd=dict(collections.Counter(g['cmd'] for g in pairs)),
        gpu_command_returns=dict(collections.Counter(str(g['ret']) for g in pairs)),
        aggregates=dict(
            total=len(agg_rows),
            by_shape=dict(collections.Counter(
                f"{r['cmdsize']}/{r['numcmds']}" for r in agg_rows)),
            by_app=dict(collections.Counter(r['app'] for r in agg_rows)),
            all_ret_zero=all(r['ret'] == 0 for r in agg_rows),
            all_queued=all(r['queued'] >= 1 for r in agg_rows),
            retired_in_window=sum(1 for r in agg_rows if r['retired'] >= 1),
            pending_at_cutoff=[dict(ctx=r['ctx'], ts=r['ts']) for r in agg_rows if not r['retired']],
        ),
        shapes={f"cs={k[0]} nc={k[1]} os={k[2]} no={k[3]} ss={k[4]} ns={k[5]}": v
                for k, v in shapes.most_common()},
        waits=dict(count=len(waits), max_s=max((w['duration_s'] for w in waits), default=0),
                   all_status_zero=all(w['status'] == 0 for w in waits),
                   any_ge_5s=any(w['duration_s'] >= 5 for w in waits)),
        faults=fault_counts,
    )

    with open(args.json, 'w') as fh:
        json.dump(summary, fh, indent=2)
        fh.write('\n')
    with open(args.table, 'w') as fh:
        fh.write('app pid ctx ts cmdsize numcmds objsize numobjs syncsize numsyncs '
                 'ret queued retired queue_delay_us retire_delay_ms\n')
        for r in agg_rows:
            fh.write(' '.join(str(r[k]) for k in (
                'app', 'pid', 'ctx', 'ts', 'cmdsize', 'numcmds', 'objsize', 'numobjs',
                'syncsize', 'numsyncs', 'ret', 'queued', 'retired',
                'queue_delay_us', 'retire_delay_ms')) + '\n')
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()

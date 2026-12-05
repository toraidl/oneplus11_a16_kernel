#!/usr/bin/env python3
"""Evaluate host GPU_COMMAND vector output and emit machine-readable JSON."""
import json
import sys
from pathlib import Path


def parse(path):
    cases = {}
    for line in Path(path).read_text().splitlines():
        if not line.startswith('CASE '):
            continue
        parts = line.split()
        name = parts[1]
        values = {}
        for token in parts[2:]:
            key, value = token.split('=', 1)
            try:
                value = int(value, 0)
            except ValueError:
                pass
            values[key] = value
        cases[name] = values
    return cases


def check_case(cases, name, expected):
    actual = cases.get(name)
    if actual is None:
        return {'pass': False, 'missing': True, 'expected': expected}
    mismatches = {}
    for key, want in expected.items():
        got = actual.get(key)
        if got != want:
            mismatches[key] = {'want': want, 'got': got}
    return {'pass': not mismatches, 'actual': actual, 'mismatches': mismatches}


def aggregate_expect(extra=None):
    base = {
        'baseline_ret': -14, 'candidate_ret': 0,
        'baseline_queue': 0, 'candidate_queue': 1,
        'baseline_stage': 'sync', 'candidate_stage': 'queue',
        'baseline_cmd_eff': 64, 'candidate_cmd_eff': 32,
        'baseline_obj_eff': 64, 'candidate_obj_eff': 32,
        'baseline_sync_eff': 48, 'candidate_sync_eff': 24,
        'candidate_cmd_copy0': 32, 'candidate_cmd_copy1': 32,
        'candidate_mem_copy0': 32, 'candidate_mem_copy1': 32,
        'candidate_sync_copy0': 24, 'candidate_sync_copy1': 24,
        'candidate_cmd_outside': 0, 'candidate_mem_outside': 0,
        'candidate_sync_outside': 0,
        'candidate_copyout': 0,
        'outer_cmdsize': 64, 'outer_objsize': 64, 'outer_syncsize': 48,
        'user_timestamp': 17152,
        'baseline_raw_sync': -7,
        'candidate_raw_cmd': 0, 'candidate_raw_mem': 0, 'candidate_raw_sync': 0,
    }
    if extra:
        base.update(extra)
    return base


def main():
    cases = parse(sys.argv[1])
    expectations = {
        'layout': {
            'outer': 64, 'command_object': 32, 'syncpoint': 24,
            'fence': 4, 'timestamp': 8, 'timeline': 16,
            'ioctl': 0xc040094a,
            'offsets': '0,8,16,20,24,32,36,40,48,52,56,60',
        },
        'aggregate_two_all': aggregate_expect(),
        'native_two_all': {
            'baseline_ret': 0, 'candidate_ret': 0,
            'baseline_queue': 1, 'candidate_queue': 1,
            'baseline_stage': 'queue', 'candidate_stage': 'queue',
            'baseline_cmd_eff': 32, 'candidate_cmd_eff': 32,
            'baseline_obj_eff': 32, 'candidate_obj_eff': 32,
            'baseline_sync_eff': 24, 'candidate_sync_eff': 24,
            'candidate_cmd_copy0': 32, 'candidate_cmd_copy1': 32,
            'candidate_mem_copy0': 32, 'candidate_mem_copy1': 32,
            'candidate_sync_copy0': 24, 'candidate_sync_copy1': 24,
            'candidate_copyout': 0,
        },
        'mixed_lengths': aggregate_expect({
            'baseline_obj_eff': 32, 'candidate_obj_eff': 32,
            'candidate_mem_copy1': 0,
            'outer_objsize': 32,
        }),
        'single_entries': {
            'baseline_ret': 0, 'candidate_ret': 0,
            'baseline_queue': 1, 'candidate_queue': 1,
            'candidate_cmd_copy0': 32, 'candidate_mem_copy0': 32,
            'candidate_sync_copy0': 24,
            'candidate_cmd_copy1': 0, 'candidate_mem_copy1': 0,
            'candidate_sync_copy1': 0,
        },
        'zero_entries': {
            'baseline_ret': 0, 'candidate_ret': 0,
            'baseline_queue': 1, 'candidate_queue': 1,
            'candidate_cmd_eff': 0, 'candidate_obj_eff': 0, 'candidate_sync_eff': 0,
            'outer_cmdsize': 0, 'outer_objsize': 0, 'outer_syncsize': 0,
        },
        'marker_bad_lists_ignored': {
            'baseline_ret': 0, 'candidate_ret': 0,
            'baseline_queue': 1, 'candidate_queue': 1,
            'candidate_cmd_copy0': 0, 'candidate_mem_copy0': 0,
            'outer_cmdsize': 64, 'outer_objsize': 64,
        },
        'near_miss_minus_one': {
            'baseline_ret': -14, 'candidate_ret': -14,
            'baseline_queue': 0, 'candidate_queue': 0,
            'baseline_stage': 'cmd', 'candidate_stage': 'cmd',
            'baseline_cmd_eff': 63, 'candidate_cmd_eff': 63,
            'baseline_raw_cmd': -7, 'candidate_raw_cmd': -7,
        },
        'oversized_plus_one_not_admitted': {
            'baseline_ret': -14, 'candidate_ret': -14,
            'baseline_queue': 0, 'candidate_queue': 0,
            'baseline_cmd_eff': 65, 'candidate_cmd_eff': 65,
            'baseline_raw_cmd': -7, 'candidate_raw_cmd': -7,
        },
        'ordinary_zero_extended_size': {
            'baseline_ret': 0, 'candidate_ret': 0,
            'baseline_queue': 1, 'candidate_queue': 1,
            'baseline_cmd_eff': 40, 'candidate_cmd_eff': 40,
            'candidate_cmd_copy0': 32,
        },
        'count_over_limit': {
            'baseline_ret': -22, 'candidate_ret': -22,
            'baseline_stage': 'input', 'candidate_stage': 'input',
            'baseline_queue': 0, 'candidate_queue': 0,
        },
        'overflow_widened_math': {
            'count': 134217728,
            'advertised': 0,
            'effective': 0,
            'widened_product': 4294967296,
            'normalized': 0,
        },
        'invalid_list_pointer': {
            'baseline_ret': -14, 'candidate_ret': -14,
            'baseline_stage': 'cmd', 'candidate_stage': 'cmd',
            'baseline_raw_cmd': -14, 'candidate_raw_cmd': -14,
        },
        'null_list_pointer': {
            'baseline_ret': -22, 'candidate_ret': -22,
            'baseline_stage': 'cmd', 'candidate_stage': 'cmd',
        },
        'invalid_cmd_flags': {
            'baseline_ret': -22, 'candidate_ret': -22,
            'baseline_stage': 'cmd', 'candidate_stage': 'cmd',
        },
        'invalid_mem_flags': {
            'baseline_ret': -22, 'candidate_ret': -22,
            'baseline_stage': 'mem', 'candidate_stage': 'mem',
        },
        'invalid_sync_type': {
            'baseline_ret': -22, 'candidate_ret': -22,
            'baseline_stage': 'sync', 'candidate_stage': 'sync',
        },
        'invalid_sync_payload_size': {
            'baseline_ret': -14, 'candidate_ret': -14,
            'baseline_stage': 'sync', 'candidate_stage': 'sync',
        },
        'guard_end_aggregate': aggregate_expect(),
        'copyout_fault': {
            'candidate_ret': -14, 'candidate_queue': 1,
            'candidate_stage': 'copyout', 'copyout_ret': -14,
            'user_timestamp': 7, 'duplicate_submit': 0,
            'outer_cmdsize': 64,
        },
        'compat_fixed_width_same_handler': aggregate_expect(),
    }
    results = {name: check_case(cases, name, expected)
               for name, expected in expectations.items()}
    missing_cases = sorted(set(cases) - set(expectations))
    passed = sum(1 for r in results.values() if r['pass'])
    output = {
        'result': 'PASS' if passed == len(expectations) and not missing_cases else 'FAIL',
        'passed': passed,
        'total': len(expectations),
        'unexpected_cases': missing_cases,
        'cases': results,
        'notes': [
            'Host model: not kernel execution; it models the relevant copy_struct_from_user/list/ioctl-copyout semantics on LP64. Valid payload cases stop at parser/copy validation and use a queue stub; dma-fence, context-event, reclaim and hardware queueing are not instantiated.',
            'Negative errno values: -14 is -EFAULT and -22 is -EINVAL; parser raw -7 is -E2BIG before KGSL list-parser normalization to -EFAULT.',
            'ordinary_zero_extended_size intentionally exercises unchanged native extensible-zero-padding behavior, so list-access-boundary proof is applied only to the accepted stock aggregate vectors.',
        ],
    }
    Path(sys.argv[2]).write_text(json.dumps(output, indent=2, sort_keys=True) + '\n')
    return 0 if output['result'] == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())

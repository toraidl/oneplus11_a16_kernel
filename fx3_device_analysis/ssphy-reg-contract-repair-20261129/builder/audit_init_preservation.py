#!/usr/bin/env python3
"""Audit that the tested 3ff6 clock-gate source survived verbatim in candidate init."""
import json
from pathlib import Path
T=Path(__file__).resolve().parents[1]
old=(T/'source/tested-3ff6-baseline/init_kexecfull.c').read_text()
new=(T/'candidate/init_kexecfull.c').read_text()
def slice_between(x,start,end):
    a=x.index(start);b=x.index(end,a);return x[a:b]
start='static int ssphy_target_dt_ready(void){'
end='static int ssphy_platform_match'
clock_body=old[old.index(start):old.index(end,old.index(start))]
checks={
 'prior_clock_dt_gate_function_verbatim':clock_body in new,
 'regcontract_gate_present':'ssphy_target_regcontract_ready' in new,
 'regcontract_skip_reason_present':'runtime_regcontract_mismatch' in new,
 'no_manual_clock_regulator_reset_phy_control':all(x not in new for x in ['clk_prepare_enable(','reset_control_assert(','usb_phy_init=1']),
}
for name,nextname in [('ssphy_check_clocks','ssphy_check_resets'),('ssphy_check_resets','ssphy_check_gcc_inputs'),('ssphy_check_gcc_inputs','ssphy1_disabled_live')]:
    def sl(x):return slice_between(x,'static int '+name+'(','static int '+nextname+'(')
    checks[name+'_verbatim']=sl(old)==sl(new)
checks['all_required']=all(checks.values())
(T/'evidence/init-preservation-audit.json').write_text(json.dumps(checks,indent=2,sort_keys=True)+'\n')
if not checks['all_required']:raise SystemExit('init preservation audit failed')
print(json.dumps({'result':'PASS','checks':len(checks)}))

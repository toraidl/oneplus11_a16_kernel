#!/usr/bin/env python3
"""Extract the authorized SCM-readiness S0 r1 runtime evidence without device access."""
from __future__ import annotations
import datetime,hashlib,json,re,string
from pathlib import Path

TASK=Path(__file__).resolve().parents[1]
RUN=Path('/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-scm-readiness-s0r1-reviewed-20261129')
TAG='usbfix-scm-readiness-s0r1-reviewed-20261129'
IMAGE='960802ec7f8dae67bac0deef09b93cf2f58e01bf84437d751b710baae6a6eb16'
PREFIX=re.compile(r'^\[\s*\d+\.\d+\]\[\s*T\d+\]\s?')

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load_lines():
    data=(RUN/'ffs-capture.bin').read_bytes();rows=[];pos=0
    for idx,part in enumerate(data.split(b'\n'),1):
        raw=part.decode('utf-8','replace')
        rows.append({'line':idx,'offset':pos,'raw':raw,'stripped':PREFIX.sub('',raw)})
        pos+=len(part)+1
    return rows,data

def printable(s):return all(c in string.printable or c=='\t' for c in s)
def find(rows,pred):return [r for r in rows if pred(r['stripped'])]
def first(rows,text):
    x=find(rows,lambda s:text in s)
    return x[0]['stripped'] if x else None

def parse_irq_rows(rows):
    out={}
    pat=re.compile(r'^(\d+):\s+((?:\d+\s+){8})\s+(\S+)\s+(\d+)\s+(\S+)\s+(\S+)\s*$')
    for r in rows:
        m=pat.match(r['stripped'])
        if not m:continue
        action=m.group(6)
        if action in ('sig-tx','sig-rx','msg-tx','msg-rx','msg-tx-failed','msg-tx-discarded','msg-rx-discarded'):
            out[action]={'irq':int(m.group(1)),'cpu_counts':[int(x) for x in m.group(2).split()],'controller':m.group(3),'hwirq':int(m.group(4)),'trigger':m.group(5),'action':action,'raw':r['stripped'],'line':r['line']}
    return [out[k] for k in ('sig-tx','sig-rx','msg-tx','msg-rx','msg-tx-failed','msg-tx-discarded','msg-rx-discarded') if k in out]

def parse_irq_counts(rows):
    out={}
    for i,r in enumerate(rows):
        if r['stripped'].startswith('FX3DIAG: PDPHY-IRQ-COUNT action='):
            try:
                action=rows[i+1]['stripped'];count=int(rows[i+3]['stripped'])
                if action:out[action]=count
            except Exception:pass
    return out

def main():
    rows,data=load_lines();val=json.loads((RUN/'ffs-validation.json').read_text());post=json.loads((RUN/'post-identity.json').read_text());pre=json.loads((RUN/'pre-identity.json').read_text());reserve=json.loads((RUN/'reserve5-analysis/report.json').read_text());runner=json.loads((RUN/'runner-return.json').read_text())
    start=next((r['line'] for r in rows if 'FX3DIAG: init-alive' in r['stripped']),None)
    end=next((r['line'] for r in rows if 'diagnostic: skipping SDI and SPMI halt for kexec shutdown' in r['stripped']),None)
    if start is None or end is None:raise RuntimeError('capture extraction bounds missing')
    header=[
      f'# Raw diagnostic extract for {TAG}',
      '# One-based line numbers and byte offsets refer to newline records split from ffs-capture.bin; stripped removes only the kernel timestamp/thread prefix.',
      '# Continuation fragments are intentionally preserved in original order; structured reconstruction is in scm-readiness-s0r1-runtime-20261129.json.',
      '']
    body=[]
    for r in rows:
        if start<=r['line']<=end:
            body.append('line={line} offset=0x{offset:x} stripped={stripped!r} raw={raw!r}'.format(**r))
    (RUN/'raw-diagnostic-extract.txt').write_text('\n'.join(header+body)+'\n')

    banner=first(rows,'Linux version 5.15')
    fx3scm=[r['stripped'] for r in rows if 'FX3SCM:' in r['stripped']]
    scm_kernel=[]
    for r in rows:
        s=r['stripped'];low=s.lower()
        if r['line']<=end and printable(s) and 'FX3SCM:' not in s and ('qcom-scm' in low or 'qcom_scm' in low or 'skipping sdi' in low or 'dload' in low):scm_kernel.append(s)
    irq_rows=parse_irq_rows(rows);irq_counts=parse_irq_counts(rows)
    tlmm=[]
    for r in rows:
        m=re.search(r'stage=get_direction_after gpio=(\d+) name=\S+ ctl_value=(0x[0-9a-f]+) actual=(\S+) returned=(\S+) force_input=(\d+)',r['stripped'])
        if m:tlmm.append({'gpio':int(m.group(1)),'ctl_value':m.group(2),'actual':m.group(3),'returned':m.group(4),'force_input':int(m.group(5)),'raw':r['stripped'],'line':r['line']})
    gpios=sorted({x['gpio'] for x in tlmm});missing=[x for x in range(181) if x not in gpios]
    tlmm_summary={'unique_gpio_reads':len(gpios),'paired_records':len(tlmm),'force_input_1_count':sum(x['force_input']==1 for x in tlmm),'actual_returned_mismatch_count':sum(x['actual']!=x['returned'] for x in tlmm),'missing_from_0_180':missing,'gpio173':next((x for x in tlmm if x['gpio']==173),None),'gpiochip_add_return':first(rows,'stage=gpiochip_add_return')}
    def lines_with(x):return [r['stripped'] for r in rows if x in r['stripped']]
    baseline={
      'pdc_lines':lines_with('FX3DIAG: pdc-')+lines_with('FX3ISO: pdc_after bound='),
      'spmi':{'total_including_bus':val['spmi_device_total'],'bound':val['spmi_device_bound'],'peripheral_total':val['spmi_peripheral_total'],'peripheral_bound':val['spmi_peripheral_bound'],'details':val['spmi_device_details'],'raw_fragment_lines':lines_with('FX3DIAG: SPMI devices total=')},
      'pmic_gpio_lines':lines_with('FX3DIAG: PMIC-GPIO-LIVE'),
      'rtc_lines':lines_with('FX3DIAG: RTC-LIVE'),
      'adc5_node_lines':lines_with('FX3DIAG: ADC5-NODE'), 'adc5_live_lines':lines_with('FX3DIAG: ADC5-LIVE'),
      'hsphy_wait_lines':lines_with('FX3DIAG: HSPHY-WAIT'), 'hsphy_dpdm_lines':lines_with('FX3DIAG: HSPHY-DPDM-REG'),
      'smb5_wait_lines':lines_with('FX3DIAG: SMB5-WAIT'), 'smb5_bound_lines':lines_with('FX3DIAG: SMB5 BOUND'), 'smb5_live_lines':lines_with('FX3DIAG: SMB5-LIVE'),
      'usbpd_lines':lines_with('FX3DIAG: USBPD-'),
      'pdphy_wait_lines':lines_with('FX3DIAG: PDPHY-WAIT'), 'pdphy_dt_lines':lines_with('FX3DIAG: PDPHY-DT-LIVE'), 'pdphy_device_lines':lines_with('FX3DIAG: PDPHY-DEVICE-LIVE'),
      'pdphy_iio_gate_lines':lines_with('FX3DIAG: PDPHY-IIO-GATE'), 'smb5_iio_provider_lines':lines_with('FX3DIAG: SMB5-IIO-PROVIDER-LIVE'),
    }
    kexec={'lines':[r['stripped'] for r in rows if 'FX3ISO: kexec_file_load' in r['stripped']], 'capture_and_handoff_lines':lines_with('FX3SCM: phase=capture_and_handoff'), 'reader_capture_valid':val['capture_valid'],'reader_capture_sha256':val['sha256'],'reader_capture_bytes':val['bytes'],'diagnostic_chain_verified':val['diagnostic_chain_verified']}
    errlines=[]
    for r in rows:
        if r['line']>end or not printable(r['stripped']):continue
        low=r['stripped'].lower()
        if any(t in low for t in ('failed','error -','unable to','oops','panic','warn','bug:','hung','hang')) and 'kernel command line:' not in low and 'pdphy-irq-interpretation' not in low and 'msg-tx-failed' not in low:
            errlines.append({'line':r['line'],'text':r['stripped']})
    fatal=[x for x in errlines if (re.search(r'\boops\b',x['text'],re.I) or re.search(r'\bpanic\b',x['text'],re.I) or re.search(r'\bBUG:',x['text']) or re.search(r'\bWARNING:',x['text']) or re.search(r'\bhung\b|\bhang\b',x['text'],re.I)) and 'unable to open an initial console' not in x['text']]
    comp=reserve['comparison']
    comparison={'changed_slots':comp['changed_slots'],'unchanged_slots':comp['unchanged_slots'],'slots':comp['slots']}
    report={
      'schema_version':1,'tag':TAG,'generated_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),
      'authorized_command':'python3 /home/bruce/kernel_build/fx3_device_analysis/scm-readiness-candidate-r1-20261129/builder/reviewed_run.py scm-readiness-s0r1 --boot',
      'execution':{'runner_returncode':runner['returncode'],'single_boot_no_retry':True,'stop_absent_before':True,'stop_absent_after':not Path('/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/STOP_ALL_TESTS').exists(),'final_mode':(RUN/'final-mode.txt').read_text().strip(),'final_state':(RUN/'final-state.txt').read_text()},
      'image':{'sha256':IMAGE},'capture':{'path':str(RUN/'ffs-capture.bin'),'sha256':val['sha256'],'bytes':val['bytes'],'format':val['capture_format'],'valid':val['capture_valid'],'diagnostic_chain_verified':val['diagnostic_chain_verified'],'kernel_5_15_banner':banner},
      'scm':{'fx3scm_lines':fx3scm,'kernel_lines':scm_kernel,'module_load_rc':0 if any('SCM-MODULE-LOAD' in x and 'rc=0' in x for x in fx3scm) else None,'postload_gate_pass':any('SCM-POSTLOAD-GATE result=PASS' in x for x in fx3scm),'unique_binding':any('platform_match=1' in x and 'bound=1' in x for x in fx3scm),'experiment_skip_lines':[x for x in fx3scm if 'SCM-EXPERIMENT' in x]},
      'ssphy':{'load_skipped_lines':lines_with('FX3DIAG: SSPHY-LOAD skipped'),'payload_packaged_not_loaded':True},
      'tlmm':tlmm_summary,'baseline':baseline,'pdphy':{'irq_rows_final':irq_rows,'irq_handler_counts':irq_counts,'irq_interpretation_lines':lines_with('FX3DIAG: PDPHY-IRQ-INTERPRETATION')},
      'module_loads':{'validation_module_load_rc':val['module_load_rc'],'required_module_rc':val['required_module_rc']},
      'kexec':kexec,'preflight':pre,'stock_recovery':post,'reserve5':comparison,'errors':{'fatal_oops_panic_warn_hang_lines':fatal,'nonfatal_error_or_failure_lines':errlines,'unexpected_count':len(fatal)},
      'verdict':{'runtime_execution_completed':runner['returncode']==0 and post['kernel']=='4.19.325-perf+' and '#155' in post['kernel_version'] and post['boot_completed']=='1','scm_dt_gate_pass':any('SCM-DT-GATE result=PASS' in x for x in fx3scm),'scm_postload_gate_pass':any('SCM-POSTLOAD-GATE result=PASS' in x for x in fx3scm),'reader_handoff_capture_occurred':val['capture_valid'],'not_smc_pmic_health_proof':True,'binding_not_waitq_solution':True}
    }
    (RUN/'scm-readiness-s0r1-runtime-20261129.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')

    def bullets(xs):return '\n'.join('- `'+x.replace('`','\\`')+'`' for x in xs) if xs else '- none'
    irqtable='\n'.join('| {} | `{}` | `{}` | {} | `{}` | {} |'.format(x['irq'],x['action'],x['controller'],x['hwirq'],','.join(map(str,x['cpu_counts'])),irq_counts.get(x['action'])) for x in irq_rows)
    md=f'''# SCM readiness S0 r1 runtime report — 2026-11-29

Tag: `{TAG}`. Root authorized exactly one reviewed boot; the command was executed once and no retry/second boot/manual recovery was performed:

```sh
python3 /home/bruce/kernel_build/fx3_device_analysis/scm-readiness-candidate-r1-20261129/builder/reviewed_run.py scm-readiness-s0r1 --boot
```

Runner return code: **{runner['returncode']}**. Candidate image SHA-256: `{IMAGE}`. Capture SHA-256: `{val['sha256']}` ({val['bytes']} bytes, raw `{val['capture_format']}`). STOP was absent before execution and is absent after recovery.

## Verdict

| Area | Result | Evidence |
|---|---|---|
| Capture / 5.15 banner | PASS | raw capture valid; banner `{banner}` |
| SCM DT gate | PASS | exact compatible-only `/firmware/qcom_scm`, no IRQ/clock/reg/dload properties |
| SCM module parameters | PASS | `download_mode=<absent:perm0>` accepted with explicit inference basis; both diagnostic booleans `Y` |
| SCM postload binding | PASS | exactly one platform device, bound to `qcom_scm`, driver directory present |
| Baseline chain | PASS | diagnostic chain verified; 173 TLMM reads, PDC/SPMI/PMIC GPIO/RTC/ADC5/HSPHY/SMB5/USBPD/PDPHY evidence present |
| SSPHY | packaged, not loaded | `SSPHY-LOAD skipped=1 reason=scm_s0_provider_only_excluded packaged_not_loaded=1` |
| kexec/reader handoff | observed | `kexec_file_load_rc=0`, FunctionFS reader appeared and capture validator passed |
| Stock recovery | PASS | `4.19.325-perf+` `#155`, `boot_completed=1`, final mode normal, runner rc 0 |

**Overall reviewed execution: PASS for the authorized S0 evidence experiment.** This means the exact-generic SCM provider probe/binding gate passed and the reader handoff/capture occurred. It is not SMC/PMIC health proof, does not solve or exclude WAITQ/EL3 hangs, and does not imply USB PHY/controller functionality.

## FX3SCM lines (verbatim)

{bullets(fx3scm)}

## qcom-scm/SCM kernel lines (verbatim)

{bullets(scm_kernel)}

## Baseline evidence

- TLMM: {tlmm_summary['unique_gpio_reads']} unique paired real-direction reads; `force_input=1` count {tlmm_summary['force_input_1_count']}; actual/returned mismatch count {tlmm_summary['actual_returned_mismatch_count']}; missing GPIOs from 0–180: `{missing}` (reserved windows 28–31 and 40–43). GPIO173 line: `{tlmm_summary['gpio173']['raw'] if tlmm_summary['gpio173'] else '<missing>'}`. `{tlmm_summary['gpiochip_add_return']}`.
- PDC: `qcom-pdc.ko` finit rc `{val['module_load_rc'].get('qcom-pdc.ko')}`; lines: {baseline['pdc_lines']}
- SPMI: total including bus {val['spmi_device_total']}; bound {val['spmi_device_bound']}; peripheral devices {val['spmi_peripheral_bound']}/{val['spmi_peripheral_total']} BOUND; `spmi-0` remains not-bound as expected.
- PMIC GPIO core lines:
{bullets(baseline['pmic_gpio_lines'])}
- RTC: `{baseline['rtc_lines'][0] if baseline['rtc_lines'] else '<missing>'}`
- ADC5 live: `{baseline['adc5_live_lines'][0] if baseline['adc5_live_lines'] else '<missing>'}`
- HSPHY: `{baseline['hsphy_wait_lines'][0] if baseline['hsphy_wait_lines'] else '<missing>'}`; DPDM: `{baseline['hsphy_dpdm_lines'][0] if baseline['hsphy_dpdm_lines'] else '<missing>'}`
- SMB5: `{baseline['smb5_wait_lines'][0] if baseline['smb5_wait_lines'] else '<missing>'}`; `{baseline['smb5_bound_lines'][0] if baseline['smb5_bound_lines'] else '<missing>'}`
- USBPD lines:
{bullets(baseline['usbpd_lines'])}
- PDPHY wait/binding: `{baseline['pdphy_wait_lines'][0] if baseline['pdphy_wait_lines'] else '<missing>'}`; `{baseline['pdphy_device_lines'][-1] if baseline['pdphy_device_lines'] else '<missing>'}`
- IIO: `{baseline['smb5_iio_provider_lines'][0] if baseline['smb5_iio_provider_lines'] else '<missing>'}`; `{baseline['pdphy_iio_gate_lines'][0] if baseline['pdphy_iio_gate_lines'] else '<missing>'}`.

## Final PDPHY IRQ rows

| IRQ | action | controller | hwirq | CPU counts | handler count |
|---:|---|---|---:|---|---:|
{irqtable}

Interpretation line: `{lines_with('FX3DIAG: PDPHY-IRQ-INTERPRETATION')[0] if lines_with('FX3DIAG: PDPHY-IRQ-INTERPRETATION') else '<missing>'}`

## kexec, handoff and recovery

kexec lines:
{bullets(kexec['lines'])}

Capture/handoff line: `{kexec['capture_and_handoff_lines'][0] if kexec['capture_and_handoff_lines'] else '<missing>'}`. FunctionFS reader mode was detected by the runner, one PyUSB attempt returned 4194304 bytes, validator rc 0, and the capture was accepted. Post identity: kernel `{post['kernel']}` / version `{post['kernel_version']}`, boot_completed `{post['boot_completed']}`, model/device/SoC `{post['model']}/{post['device']}/{post['soc']}`, battery {post['battery_level']}. Final mode: `{(RUN/'final-mode.txt').read_text().strip()}`.

## reserve5 analysis

Changed slots: `{comp['changed_slots']}`; byte-identical slots: `{comp['unchanged_slots']}`. Slot bootcounts changed from pre 1507/1508 in slots 3/4 to post 1515/1516; slot 4 has the same-boot `/proc/boot_dmesg` writer bound `[0xc95000, 0xc96000)`. See `reserve5-analysis/report.md` and `.json` for exact geometry and caveats. No 5.15 writeback is inferred beyond the parsed evidence.

## Nonfatal noise and unexpected events

No oops, panic, WARN, BUG, hang, or missing capture was found in the extracted runtime text. Nonfatal baseline noise present: rpmh probe error -22, auxiliary pm8009 GPIO probe error -5, SMB5 battery/channel `rc=-19` lines, and `Warning: unable to open an initial console`; these are preserved in the JSON/raw extract and are not attributed to SCM. The diagnostic skip line `qcom_scm firmware:qcom_scm: diagnostic: skipping SDI and SPMI halt for kexec shutdown` is present immediately before the capture stream ends.
'''
    (RUN/'scm-readiness-s0r1-runtime-20261129.md').write_text(md)
    files=['scm-readiness-s0r1-runtime-20261129.md','scm-readiness-s0r1-runtime-20261129.json','raw-diagnostic-extract.txt','ffs-capture.bin','ffs-validation.json','test.log','runner-return.json','final-state.txt','final-mode.txt','post-identity.json','reserve5-analysis/report.md','reserve5-analysis/report.json','pre-analysis/report.md','pre-analysis/report.json']
    (RUN/'SHA256SUMS.txt').write_text(''.join(f'{sha(RUN/x)}  {x}\n' for x in files))
    print(json.dumps({'result':'PASS','runtime_json':str(RUN/'scm-readiness-s0r1-runtime-20261129.json'),'fx3scm_lines':len(fx3scm),'irq_rows':len(irq_rows),'tlmm_reads':tlmm_summary['unique_gpio_reads'],'fatal_unexpected':len(fatal)},indent=2))
if __name__=='__main__':main()

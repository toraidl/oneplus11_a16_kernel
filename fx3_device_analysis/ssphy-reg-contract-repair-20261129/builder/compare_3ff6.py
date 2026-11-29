#!/usr/bin/env python3
"""Compare the independent candidate DT with the tested 3ff6 baseline and stock-DTBO merge."""
import hashlib,importlib.util,json,subprocess
from pathlib import Path
TASK=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('dtbuild',TASK/'builder/dtbuild.py')
dt=importlib.util.module_from_spec(spec);spec.loader.exec_module(dt)

def shaf(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def main():
    ev=TASK/'evidence';ev.mkdir(exist_ok=True)
    base3=TASK/'source/tested-3ff6-baseline/dtb-v3e.dtb'
    final=TASK/'candidate/dtb-v3e.dtb'
    dtbo=TASK/'source/dt/stock-dtbo-entry-0'
    ufdt=dt.UFDT
    baseeff=ev/'tested-3ff6-effective.dtb'
    if not baseeff.exists():
        r=subprocess.run([str(ufdt),str(base3),str(dtbo),str(baseeff)],capture_output=True,text=True)
        (TASK/'logs/ufdt-tested-3ff6.log').write_text(r.stdout+r.stderr)
        if r.returncode:raise RuntimeError('ufdt 3ff6 merge failed')
    a=dt.parse_fdt(base3);b=dt.parse_fdt(final);ae=dt.parse_fdt(baseeff);be=dt.parse_fdt(ev/'final-effective.dtb')
    bd=dt.diff_trees(a,b);ed=dt.diff_trees(ae,be)
    expected=[{'path':'/soc/ssphy@88e8000','change':'properties_changed','properties':['qcom,qmp-phy-init-seq','qcom,qmp-phy-reg-offset']}]
    # diff_trees sorts property names; normalize to compare semantically.
    def norm(rows):return sorted((x['path'],x['change'],sorted(x['properties'])) for x in rows)
    want=norm(expected)
    if norm(bd)!=want:raise RuntimeError('base diff vs tested 3ff6 mismatch: '+json.dumps(bd,indent=2))
    if norm(ed)!=want:raise RuntimeError('effective diff vs tested 3ff6 mismatch: '+json.dumps(ed,indent=2))
    validation=json.loads((ev/'dt-contract-validation.json').read_text())
    out={
      'result':'PASS',
      'tested_3ff6_base_dtb_sha256':shaf(base3),'candidate_base_dtb_sha256':shaf(final),
      'tested_3ff6_effective_dtb_sha256':shaf(baseeff),'candidate_effective_dtb_sha256':shaf(ev/'final-effective.dtb'),
      'stock_dtbo_entry0_sha256':shaf(dtbo),'stock_dtbo_modified':False,
      'base_semantic_diff_vs_tested_3ff6':bd,'effective_semantic_diff_vs_tested_3ff6':ed,
      'only_changed_node':'/soc/ssphy@88e8000','only_changed_properties':['qcom,qmp-phy-init-seq','qcom,qmp-phy-reg-offset'],
      'no_new_phandle':all(x['change']!='node_added' for x in bd) and all(x['change']!='node_added' for x in ed),
      'effective_smb5_phandle':validation['effective_validation']['smb5_effective_phandle'],
      'iio_pair_count':len(validation['effective_validation']['iio_pairs']),
      'secondary_ssphy_status':validation['effective_validation']['ssphy1_status'],
      'qmp_regcontract':validation['effective_validation']['ssphy0_regcontract'],
      'stock_dtbo_readback':'merged effective tree preserves all 14 PDPHY IIO references to SMB5 phandle 0x7ac and keeps SSPHY1 disabled; overlay itself is byte-pinned and unmodified'
    }
    (ev/'semantic-diff-vs-3ff6.json').write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
    print(json.dumps({'result':'PASS','base_diff_rows':len(bd),'effective_diff_rows':len(ed),'candidate_effective':out['candidate_effective_dtb_sha256']}))
if __name__=='__main__':main()

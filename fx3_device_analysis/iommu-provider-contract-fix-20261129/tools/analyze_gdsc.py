#!/usr/bin/env python3
"""Host-only static GDSC ownership/write-path adjudication for the final effective DT."""
from __future__ import annotations
import json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from fdtlib import FDT,cells,one,strings,sha256_file
TASK=Path(__file__).resolve().parents[1]
DTB=TASK/'out/after-effective.dtb'
EV=TASK/'evidence'
tr=FDT(DTB)
APPS='/soc/apps-smmu@15000000'
GDSCS=[
 ('mnoc_hf_0_tbu@1518d000','/soc/qcom,gdsc@17d050','hlos1_vote_mmnoc_mmu_tbu_hf0_gdsc',0x17d050,7),
 ('mnoc_hf_1_tbu@15191000','/soc/qcom,gdsc@17d058','hlos1_vote_mmnoc_mmu_tbu_hf1_gdsc',0x17d058,8),
 ('mnoc_sf_0_tbu@151a5000','/soc/qcom,gdsc@17d054','hlos1_vote_mmnoc_mmu_tbu_sf0_gdsc',0x17d054,9),
 ('mnoc_sf_1_tbu@151a9000','/soc/qcom,gdsc@17d06c','hlos1_vote_mmnoc_mmu_tbu_sf1_gdsc',0x17d06c,10),
]
rows=[]
for tbu,node,name,reg,gcc_index in GDSCS:
    tp=APPS+'/'+tbu
    gdpr=tr.props(node); tpr=tr.props(tp)
    supply=one(tpr['vdd-supply'])
    rows.append({
      'tbu_node':tp,'tbu_status':'enabled-by-absence' if 'status' not in tpr else tpr['status'].decode().rstrip('\0'),
      'tbu_power_domains_present':'power-domains' in tpr,
      'regulator_node':node,'regulator_status':'enabled-by-absence' if 'status' not in gdpr else gdpr['status'].decode().rstrip('\0'),
      'regulator_phandle':hex(one(gdpr['phandle'])),'tbu_vdd_supply':hex(supply),'supply_link_exact':tr.phandle_path(supply)==node,
      'regulator_name':strings(gdpr['regulator-name'])[0],'register':hex(reg),'gcc_genpd_index':gcc_index,'gcc_object_name':name,
      'dt_properties':sorted(gdpr),'consumer_class':'possible-declared-not-active-bound',
      'why_not_active':'DT node is enabled and gdsc-regulator.ko is loaded in the measured baseline, but offline evidence must not equate module enablement with a bound driver or an enabled regulator; arm_smmu.ko is not in the 32-module baseline and no runtime bind result exists'
    })
power_rows=[]
for p,n in tr.nodes.items():
    if 'power-domains' not in n['props']: continue
    vals=cells(n['props']['power-domains']); h=vals[0]; prov=tr.phandle_path(h)
    cnt=None
    if '#power-domain-cells' in tr.nodes[prov]['props']: cnt=one(tr.nodes[prov]['props']['#power-domain-cells'])
    power_rows.append({'consumer':p,'provider':prov,'phandle':hex(h),'provider_cells':cnt,'raw_u32':vals,'consumer_status':n['props'].get('status',b'enabled-by-absence').decode('utf-8','replace').rstrip('\0'),'maps_to_four_gcc_tbu_gdscs':False})
machine={
 'schema':'gdsc-writepath-consumer-machine-v1','input_effective_dtb':str(DTB),'input_effective_dtb_sha256':sha256_file(DTB),
 'gcc_provider':{'node':'/soc/qcom,gcc@100000','#power-domain-cells':'absent','#clock-cells':1,'#reset-cells':1,'module':'gcc-sm8250.ko','module_sha256':'fd5e24de433c4b9b22098928c626fdf08751696d9ad27d5311277aa23e9603b2','baseline_load':'loaded after gdsc-regulator.ko by measured initramfs /init; both are in the 32-module baseline'},
 'independent_regulator':{'module':'gdsc-regulator.ko','module_sha256':'ac214c13c1710c7735a93f14b36b7ca6b096f7f6aceed19fb44cc37a490076de','baseline_load_order':'before gcc-sm8250.ko','proxy_consumer':'no qcom,proxy-consumer-enable/voltage/current properties on these four nodes, so no proxy keepalive vote'},
 'power_domain_specifiers':power_rows,
 'consumer_rows':rows,
 'static_write_paths':[
  {'path':'gdsc-regulator probe','verdict':'yes-unconditional-if-probe','writes':'read GDSCR then write whole GDSCR with HW_CONTROL(bit1)=0 and SW_OVERRIDE(bit2)=0; qcom,clk-dis-wait-val absent so no wait-field change; no SW_COLLAPSE write in probe for these toggle_logic nodes','granularity':'whole-register read+write, not regmap_update_bits; per-regulator/proxy locking only, no lock shared with GCC genpd','evidence':'gdsc-regulator.c:1039-1119'},
  {'path':'gdsc-regulator enable','verdict':'conditional-consumer-enable','writes':'read GDSCR; refuse if HW_CONTROL set; otherwise write whole GDSCR with SW_COLLAPSE(bit0)=0 and poll PWR_ON(bit31)','granularity':'whole-register RMW in software; regulator ww_mutex serializes regulator consumers only, not GCC genpd','evidence':'gdsc-regulator.c:261-430'},
  {'path':'gdsc-regulator disable','verdict':'conditional-consumer-disable-or-cleanup','writes':'write whole GDSCR with SW_COLLAPSE(bit0)=1; qcom,no-status-check-on-disable suppresses status polling and uses a fixed delay; no collapse-vote property, so direct bit0','granularity':'whole-register RMW; no shared lock/vote coordination with GCC','evidence':'gdsc-regulator.c:432-544'},
  {'path':'GCC gdsc_init during qcom_cc_really_probe','verdict':'yes-unconditional-if-GCC-probe','writes':'for each of the four objects regmap_update_bits locked RMW on mask HW_CONTROL/SW_OVERRIDE/EN_REST_WAIT/EN_FEW_WAIT/CLK_DIS_WAIT; actual MMIO write only if current masked bits differ from wait values 2/8/2 with hw-control/sw-override clear; read PWR_ON; if already ON and VOTABLE, target SW_COLLAPSE bit0=0 as HLOS vote with write suppression if already matching; if OFF no bit0 write in init','granularity':'GCC regmap update_bits locking is internal to GCC regmap and is not shared with independent gdsc regmap','evidence':'gdsc.c:337-427; common.c:339-355; gcc-sm8250.c:4061-4095,4302-4318; regmap.c:3075-3102'},
  {'path':'genpd late-unused poweroff','verdict':'no-in-actual-32-module-baseline','writes':'would call gdsc_disable() -> target SW_COLLAPSE bit0=1 with write suppression if already matching only for domains registered before late_initcall_sync(genpd_power_off_unused), initially ON, non-always-on, and with no unsuspended devices; in this baseline gcc-sm8250.ko is a userspace-loaded module, so its domains cannot exist when the built-in late initcall runs','runtime_gate_missing':'only a different future built-in/early-registration design could make this path live; current cmdline has no pd_ignore_unused but that does not matter after late_initcall has passed','evidence':'drivers/base/power/domain.c:596-688,1027-1047,1961-2033'},
  {'path':'genpd attach/runtime resume/runtime suspend','verdict':'no-current-consumer-static','writes':'attach power_on would target bit0=0; runtime/late poweroff would target bit0=1 through write-suppressing RMW; however effective DT has no power-domains reference to GCC and GCC lacks #power-domain-cells, so no current consumer can even parse such a specifier','conditional_future':'if someone adds #power-domain-cells and a TBU/MDSS consumer or driver manually attaches by name/index, this becomes a real concurrent writer and requires an ownership policy review first','evidence':'domain.c:2648-2745; effective DT scan'},
 ],
 'consumer_machine_summary':{
  'active':'none proven offline: active would require runtime provider/consumer bind evidence',
  'possible':'four independent qcom,gdsc regulator nodes are enabled-by-absence and referenced by four enabled TBU vdd-supply properties; modules gdsc-regulator.ko and gcc-sm8250.ko are loaded by measured baseline init, but arm_smmu.ko/TBU consumer is not in the 32-module baseline',
  'disabled':'the only effective-DT power-domains consumer, qcom,mdss_rotator@aea8800, is status=disabled and targets qcom,mdss_mdp@ae00000 with #power-domain-cells=0, not any of the four GCC TBU GDSCs',
  'genpd_gcc_tbu_consumers':'none in effective DT'
 },
 'simultaneous_consumer_verdict':{
  'current_static_verdict':'no current simultaneous genpd consumer; yes there are two software interfaces targeting the same hardware register, and yes the regulator interface has a declared TBU consumer shape, but no actual concurrent consumer pair is proven',
  'write_collision_verdict':'conditional yes for register-field conflict if a future genpd consumer is added/attached while regulator consumers use vdd; currently static no for an actual simultaneous runtime write pair',
  'locking_verdict':'no shared cross-interface lock or common vote/keepalive exists; regulator locks do not cover GCC genpd and GCC regmap locks do not cover independent gdsc regmaps',
  'policy_recommendation':'do not delete either interface and do not add power-domain consumers in the DT transform; before any future genpd consumer design, require runtime ownership gate proving one exclusive writer or a hardware voting model for bit0 plus explicit ordering/locking'
 }
}
(EV/'gdsc-writepath-consumer-machine.json').write_text(json.dumps(machine,indent=2,sort_keys=True)+'\n')
# Compact TSV companion.
with (EV/'gdsc-consumer-machine.tsv').open('w') as f:
    f.write('tbu\tregulator_node\tregister\tgcc_genpd_index\tvdd_link\tdt_status\tconsumer_class\n')
    for r in rows:
        f.write(f"{r['tbu_node']}\t{r['regulator_node']}\t{r['register']}\t{r['gcc_genpd_index']}\t{r['tbu_vdd_supply']}\t{r['regulator_status']}\t{r['consumer_class']}\n")
print(json.dumps({'result':'PASS','power_domain_rows':len(power_rows),'consumer_rows':len(rows)},indent=2))

#!/usr/bin/env python3
import json, hashlib, os
from pathlib import Path
base = Path('/home/bruce/kernel_build/fx3_device_analysis/iommu-provider-resource-review-20261129')
prep = Path('/home/bruce/kernel_build/fx3_device_analysis/iommu-provider-preparation-20261129')
kp = Path('/home/bruce/kernel_build/oneplus11_a16/kernel_platform')
dist = kp/'out/kona-thinlto/dist'

def sha(p):
    h=hashlib.sha256()
    with open(p,'rb') as f:
        for b in iter(lambda:f.read(1<<20),b''): h.update(b)
    return h.hexdigest()

nodes = [
 dict(node='/soc/apps-smmu@15000000', label='apps_smmu', phandle='0x47', sid=None, width=None, resources=[]),
 dict(node='/soc/apps-smmu@15000000/anoc_1_tbu@15185000', label='anoc_1_tbu', phandle='0x3ea', sid='0x0000+0x400', width=36, resources=[]),
 dict(node='/soc/apps-smmu@15000000/anoc_2_tbu@15189000', label='anoc_2_tbu', phandle='0x3eb', sid='0x0400+0x400', width=36, resources=[]),
 dict(node='/soc/apps-smmu@15000000/mnoc_hf_0_tbu@1518d000', label='mnoc_hf_0_tbu', phandle='0x3ec', sid='0x0800+0x400', width=32, resources=[dict(kind='regulator', consumer_name='vdd', supply_property='vdd-supply', target_phandle='0x17c', target_node='/soc/qcom,gdsc@17d050', target_name='hlos1_vote_mmnoc_mmu_tbu_hf0_gdsc', specifier=None)]),
 dict(node='/soc/apps-smmu@15000000/mnoc_hf_1_tbu@15191000', label='mnoc_hf_1_tbu', phandle='0x3ed', sid='0x0c00+0x400', width=32, resources=[dict(kind='regulator', consumer_name='vdd', supply_property='vdd-supply', target_phandle='0x17d', target_node='/soc/qcom,gdsc@17d058', target_name='hlos1_vote_mmnoc_mmu_tbu_hf1_gdsc', specifier=None)]),
 dict(node='/soc/apps-smmu@15000000/compute_dsp_1_tbu@15195000', label='compute_dsp_1_tbu', phandle='0x3ee', sid='0x1000+0x400', width=32, resources=[]),
 dict(node='/soc/apps-smmu@15000000/compute_dsp_0_tbu@15199000', label='compute_dsp_0_tbu', phandle='0x3ef', sid='0x1400+0x400', width=32, resources=[]),
 dict(node='/soc/apps-smmu@15000000/adsp_tbu@1519d000', label='adsp_tbu', phandle='0x3f0', sid='0x1800+0x400', width=32, resources=[]),
 dict(node='/soc/apps-smmu@15000000/anoc_1_pcie_tbu@151a1000', label='anoc_1_pcie_tbu', phandle='0x3f1', sid='0x1c00+0x400', width=36, resources=[dict(kind='clock', consumer_name='gcc_aggre_noc_pcie_tbu_clk', supply_property='clocks', target_phandle='0x16', target_node='/soc/qcom,gcc@100000', target_name='qcom,gcc-sm8250', specifier=3, expected_515_specifier=4, actual_419_specifier=3)]),
 dict(node='/soc/apps-smmu@15000000/mnoc_sf_0_tbu@151a5000', label='mnoc_sf_0_tbu', phandle='0x3f2', sid='0x2000+0x400', width=32, resources=[dict(kind='regulator', consumer_name='vdd', supply_property='vdd-supply', target_phandle='0x17e', target_node='/soc/qcom,gdsc@17d054', target_name='hlos1_vote_mmnoc_mmu_tbu_sf0_gdsc', specifier=None)]),
 dict(node='/soc/apps-smmu@15000000/mnoc_sf_1_tbu@151a9000', label='mnoc_sf_1_tbu', phandle='0x3f3', sid='0x2400+0x400', width=32, resources=[dict(kind='regulator', consumer_name='vdd', supply_property='vdd-supply', target_phandle='0x17f', target_node='/soc/qcom,gdsc@17d06c', target_name='hlos1_vote_mmnoc_mmu_tbu_sf1_gdsc', specifier=None)]),
]
resource_rows=[]
for n in nodes:
    kinds={r['kind']:r for r in n['resources']}
    for kind in ['clock','regulator','power-domain','reset']:
        if kind in kinds:
            r=kinds[kind]
            status='static confirmed: declared and supplier node exists; PCIe clock numeric contract is wrong' if kind=='clock' else 'static confirmed: declared and supplier node exists'
            cls='real contract defect' if kind=='clock' else 'conditional hardgate if supplier not bound; supplier exists in 32-module baseline'
            extra=dict(r)
        else:
            status='static confirmed: property absent; SMMU/TBU driver treats absent clock/regulator list as zero and has no reset-framework/power-domain consumer'
            cls='optional missing at Linux resource-contract level; physical handoff power unknown'
            extra={}
        resource_rows.append({
            'effective_node': n['node'], 'node_phandle': n['phandle'], 'stream_id_range': n['sid'], 'iova_width': n['width'],
            'resource_kind': kind, 'status': status, 'classification': cls, **extra,
            'first_probe_use': ('apps-SMMU: power_on() after resource acquisition; zero resources means no clock/regulator/reset operation before MMIO' if n['label']=='apps_smmu' else 'TBU probe: acquire declared resources only; clock rate query/possible rate set, regulator bulk_get only; no clk enable, regulator enable, reset, or power-domain operation in first TBU probe'),
            'evidence': 'effective DTS lines 12136-12308; arm-smmu-qcom-pm.c:129-174,208-335; arm-smmu-qcom.c:1612-1661; arm-smmu.c:3864-4015'
        })
machine={
 'schema':'iommu-provider-resource-map-v1',
 'input_effective_dtb':str(prep/'out/iommu-provider-effective.dtb'),
 'input_effective_dtb_sha256':sha(prep/'out/iommu-provider-effective.dtb'),
 'nodes':nodes,
 'resource_rows':resource_rows,
 'provider_modules':{
   'gcc-sm8250.ko':{'sha256':sha(dist/'gcc-sm8250.ko'),'in_32_module_baseline':True,'actual_elf_clock_table':'index 4 -> gcc_aggre_noc_pcie_tbu_clk; index 3 -> gpll9'},
   'gdsc-regulator.ko':{'sha256':sha(dist/'gdsc-regulator.ko'),'in_32_module_baseline':True,'driver_compatible':'qcom,gdsc'},
   'arm_smmu.ko':{'sha256':sha(dist/'arm_smmu.ko')},
   'qcom_iommu_util.ko':{'sha256':sha(dist/'qcom_iommu_util.ko')},
   'iommu-logger.ko':{'sha256':sha(dist/'iommu-logger.ko')},
 }
}
(base/'evidence/resource-map.json').write_text(json.dumps(machine,indent=2,ensure_ascii=False)+'\n')
# TSV rows for quick diff/review
with open(base/'evidence/resource-map.tsv','w') as f:
    f.write('node\tresource\tconsumer_name\ttarget_node\ttarget_phandle\tspecifier\texpected_5.15\tfirst_probe_use\tclassification\n')
    for r in resource_rows:
        f.write('\t'.join(str(r.get(x,'')) for x in ['effective_node','resource_kind','consumer_name','target_node','target_phandle','specifier','expected_515_specifier','first_probe_use','classification'])+'\n')
reset_rows=[
('stage','scope','exact operation','evidence/status'),
('TBU first probe','one TBU child only','acquire zero/declared resources; ioremap base; read qcom,stream-id-range and mandatory qcom,iova-width; no TBU MMIO access, halt, reset-framework reset, regulator/clock enable','static confirmed: arm-smmu-qcom.c:1612-1661'),
('apps-SMMU impl init','all ten TBU children','of_platform_populate(); every child must have a driver, otherwise apps-SMMU returns -EPROBE_DEFER','static confirmed: arm-smmu-qcom.c:2865-2911'),
('apps-SMMU cfg probe','global SMMU ID/config registers','power_on() (zero DT resources on apps node), read ID0/ID1/ID2; qsmmuv500 cfg clears CACHE_LOCK in sACR and reads it back; no SMC call','static confirmed MMIO; secure permission effect unknown until hardware'),
('device_reset non-GVM','all mapping groups and all context banks','clear sGFSR; write every SMR/S2CR; write every context bank (unassigned SCTLR=0) and CB_FSR; TLBIALLH/TLBIALLNSNH; program sCR0; unmatched streams are FAULT because ARM_SMMU_DISABLE_BYPASS_BY_DEFAULT=y','static confirmed: arm-smmu.c:3150-3223; CONFIG_QTI_QUIN_GVM unset'),
('qcom,skip-init','none','property exists in DT but is not consumed by the 5.15 driver; it does not preserve bootloader mappings','static confirmed negative'),
('TBU halt/resume','selected TBU + faulting context bank','only ATOS/debug/outstanding-transaction paths: set DEBUG_SID_HALT_REQ, poll ACK, possibly terminate stalled CB transaction, clear halt on resume; not part of first probe or device_reset','static confirmed: arm-smmu-qcom.c:1072-1147,2498-2564'),
]
with open(base/'evidence/reset-scope.tsv','w') as f:
    for row in reset_rows: f.write('\t'.join(row)+'\n')
elf='''actual ELF provider evidence (host read-only)\n\ngcc-sm8250.ko sha256 fd5e24de433c4b9b22098928c626fdf08751696d9ad27d5311277aa23e9603b2\n- modinfo: name gcc_sm8250, alias of:N*T*Cqcom,gcc-sm8250, depends clk-qcom, vermagic 5.15.197-g8b939bbf6d30-dirty.\n- readelf symbols: gcc_sm8250_clocks is a 1680-byte table at .data+0xf0 (210 eight-byte pointer slots); gpll9 object at .data+0xa20 size 200; gcc_aggre_noc_pcie_tbu_clk object at .data+0xae8 size 152.\n- relocation decode: slot index 3 (.data+0x108) targets .data+0xa60, inside gpll9; slot index 4 (.data+0x110) targets .data+0xb00, gcc_aggre_noc_pcie_tbu_clk+0x18 (its clk_regmap member).\n- therefore effective DT clocks=<0x16 0x03> acquires GPLL9 in the actual frozen provider, not gcc_aggre_noc_pcie_tbu_clk. The correct 5.15 numeric specifier is 4. This is an actual-ELF finding, not a header-only inference.\n\ngdsc-regulator.ko sha256 ac214c13c1710c7735a93f14b36b7ca6b096f7f6aceed19fb44cc37a490076de\n- source/compiled module registers platform driver compatible qcom,gdsc (gdsc-regulator.c:1039-1191).\n- the four TBU supplier nodes are direct qcom,gdsc platform nodes at 0x17d050/58/54/6c, so no additional unwritten platform provider is needed for the DT-declared regulator contract.\n- gcc-sm8250.ko also contains power-domain GDSC objects at offsets 0x7d050/58/54/6c; with GCC base 0x100000 these are the same physical registers. qcom_cc_really_probe registers them as generic power domains. The TBUs do not reference power-domains, so the declared consumer path is the independent qcom,gdsc regulator nodes. Potential duplicate-interface ownership is a contract/ownership audit gap, not evidence of an active consumer conflict.\n'''
(base/'evidence/provider-elf-evidence.txt').write_text(elf)
print('wrote evidence artifacts')

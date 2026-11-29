/* Stage A read-only IOMMU/CMA provider runtime gate.  This code reads only
 * sysfs device-tree, driver, device, class and module metadata.  It never
 * touches MMIO, regulators, clocks, GDSCR, SCM, or peripheral DMA state. */
static int stagea_read_u32_dt(const char *base,const char *prop,unsigned long *out){
	char path[512];unsigned char b[4];long n;int p;
	p=addstr(path,0,sizeof(path),base);p=addstr(path,p,sizeof(path),"/");addstr(path,p,sizeof(path),prop);
	n=readprop(path,b,sizeof(b));
	if(n!=4)return 0;
	*out=prop_be32(b);return 1;
}
static int stagea_dt_prop_exists(const char *base,const char *prop){
	char path[512];int p;
	p=addstr(path,0,sizeof(path),base);p=addstr(path,p,sizeof(path),"/");addstr(path,p,sizeof(path),prop);
	return exists(path);
}
static long stagea_dt_prop_len(const char *base,const char *prop,unsigned char *buf,int cap){
	char path[512];int p;
	p=addstr(path,0,sizeof(path),base);p=addstr(path,p,sizeof(path),"/");addstr(path,p,sizeof(path),prop);
	return readprop(path,buf,cap);
}
static int stagea_dt_string_exact(const char *base,const char *prop,const char *want){
	unsigned char b[256];long n=stagea_dt_prop_len(base,prop,b,sizeof(b));int i;
	if(n<=0||n>250||b[n-1]!=0)return 0;
	for(i=0;want[i];i++)if(i>=n-1||b[i]!=(unsigned char)want[i])return 0;
	return i==n-1;
}
static int stagea_u32_list_exact(const char *base,const char *prop,const unsigned long *want,int count){
	unsigned char b[160];long n=stagea_dt_prop_len(base,prop,b,sizeof(b));int i;
	if(n!=count*4)return 0;
	for(i=0;i<count;i++)if(prop_be32(b+4*i)!=want[i])return 0;
	return 1;
}
static int stagea_cma_dma_dt_ready(void){
	static const char *const dma="/sys/firmware/devicetree/base/soc/dma_dev";
	static const char *const cma="/sys/firmware/devicetree/base/reserved-memory/linux,cma";
	static const unsigned long cma_size[]={0,0x2000000};
	static const unsigned long cma_align[]={0,0x400000};
	static const unsigned long cma_alloc[]={0,0,0,0xffffffffUL};
	unsigned long cmaph=0,dmaph=0;unsigned char compat[128];long nc;
	int err=0,p;char line[900],nb[32];
	nc=stagea_dt_prop_len(dma,"compatible",compat,sizeof(compat));
	if(nc<=0||!prop_has_token((char*)compat,nc,"qcom,iommu-dma"))err|=1;
	if(!stagea_read_u32_dt(dma,"memory-region",&dmaph))err|=2;
	if(!stagea_read_u32_dt(cma,"phandle",&cmaph))err|=4;
	if(!dmaph||!cmaph||dmaph!=cmaph)err|=8;
	if(stagea_dt_prop_exists(dma,"dma-coherent")||stagea_dt_prop_exists(dma,"reg"))err|=16;
	nc=stagea_dt_prop_len(cma,"compatible",compat,sizeof(compat));
	if(nc<=0||!prop_has_token((char*)compat,nc,"shared-dma-pool"))err|=32;
	if(!stagea_u32_list_exact(cma,"size",cma_size,2))err|=64;
	if(!stagea_u32_list_exact(cma,"alignment",cma_align,2))err|=128;
	if(!stagea_dt_prop_exists(cma,"reusable")||!stagea_dt_prop_exists(cma,"linux,cma-default"))err|=256;
	if(stagea_dt_prop_exists(cma,"no-map")||stagea_dt_prop_exists(cma,"reg"))err|=512;
	if(!stagea_u32_list_exact(cma,"alloc-ranges",cma_alloc,4))err|=1024;
	line[0]=0;p=addstr(line,0,sizeof(line),"FX3DIAG: IOMMU-CMA-DT-GATE dma_compatible_exact=required memory_region_scalar=required cma_size_mib=32 alignment_mib=4 reusable=required cma_default=required no_dma_coherent=required no_new_reg_address=required cma_phandle=");num2str(cmaph,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," dma_memory_region=");num2str(dmaph,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," error_mask=");num2str(err,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," result=");p=addstr(line,p,sizeof(line),err?"FAIL":"PASS");p=addstr(line,p,sizeof(line),"\n");klog(line);
	return !err;
}
struct stagea_tbu_row {
	const char *node;
	unsigned long sid;
	unsigned long width;
	unsigned long supply_addr;
};
static const struct stagea_tbu_row stagea_tbus[]={
	{"anoc_1_tbu@15185000",0x0000,36,0},
	{"anoc_2_tbu@15189000",0x0400,36,0},
	{"mnoc_hf_0_tbu@1518d000",0x0800,32,0x17d050},
	{"mnoc_hf_1_tbu@15191000",0x0c00,32,0x17d058},
	{"compute_dsp_1_tbu@15195000",0x1000,32,0},
	{"compute_dsp_0_tbu@15199000",0x1400,32,0},
	{"adsp_tbu@1519d000",0x1800,32,0},
	{"anoc_1_pcie_tbu@151a1000",0x1c00,36,0},
	{"mnoc_sf_0_tbu@151a5000",0x2000,32,0x17d054},
	{"mnoc_sf_1_tbu@151a9000",0x2400,32,0x17d06c},
};
struct stagea_gdsc_row {
	unsigned long addr;
	const char *name;
	const char *supply_prop;
};
static const struct stagea_gdsc_row stagea_gdscs[]={
	{0x17d050,"hlos1_vote_mmnoc_mmu_tbu_hf0_gdsc","vdd-supply"},
	{0x17d058,"hlos1_vote_mmnoc_mmu_tbu_hf1_gdsc","vdd-supply"},
	{0x17d054,"hlos1_vote_mmnoc_mmu_tbu_sf0_gdsc","vdd-supply"},
	{0x17d06c,"hlos1_vote_mmnoc_mmu_tbu_sf1_gdsc","vdd-supply"},
};
static void stagea_gdsc_dt_base(unsigned long addr,char *out,int cap){
	static const char *const prefix="/sys/firmware/devicetree/base/soc/qcom,gdsc@";
	static const char hex[]="0123456789abcdef";int p=addstr(out,0,cap,prefix);int shift;
	for(shift=20;shift>=0;shift-=4)out[p++]=hex[(addr>>shift)&15];out[p]=0;
}
static int stagea_tbu_dt_ready(void){
	char base[512],path[640],line[760],nb[32];unsigned long width=0,ph=0,gccph=0,supplyph=0,gdscph=0;unsigned char blob[32];long n;
	int i,j,err=0,supply_errors=0,p;
	if(!stagea_read_u32_dt("/sys/firmware/devicetree/base/soc/qcom,gcc@100000","phandle",&gccph))err|=1;
	for(i=0;i<10;i++){
		int e=0;p=addstr(base,0,sizeof(base),"/sys/firmware/devicetree/base/soc/apps-smmu@15000000/");addstr(base,p,sizeof(base),stagea_tbus[i].node);
		if(!stagea_read_u32_dt(base,"qcom,iova-width",&width)||width!=stagea_tbus[i].width)e|=1;
		n=stagea_dt_prop_len(base,"qcom,stream-id-range",blob,sizeof(blob));
		if(n!=8||prop_be32(blob)!=stagea_tbus[i].sid||prop_be32(blob+4)!=0x400)e|=2;
		if(stagea_tbus[i].node[0]=='a'&&stagea_tbus[i].node[5]=='1'&&stagea_tbus[i].node[6]=='_'&&stagea_tbus[i].node[7]=='p'){
			n=stagea_dt_prop_len(base,"clocks",blob,sizeof(blob));
			if(n!=8||!gccph||prop_be32(blob)!=gccph||prop_be32(blob+4)!=4)e|=4;
		}
		if(stagea_tbus[i].supply_addr){
			if(!stagea_read_u32_dt(base,stagea_gdscs[0].supply_prop,&supplyph))e|=8;
			else{
				gdscph=0;
				for(j=0;j<4;j++)if(stagea_gdscs[j].addr==stagea_tbus[i].supply_addr){
					char gb[128];stagea_gdsc_dt_base(stagea_gdscs[j].addr,gb,sizeof(gb));
					if(!stagea_read_u32_dt(gb,"phandle",&gdscph))gdscph=0;
				}
				if(!gdscph||supplyph!=gdscph){e|=8;supply_errors++;}
			}
		}
		if(e)err|=0x100;
		line[0]=0;p=addstr(line,0,sizeof(line),"FX3DIAG: IOMMU-TBU-DT node=");p=addstr(line,p,sizeof(line),stagea_tbus[i].node);
		p=addstr(line,p,sizeof(line)," sid=");num2str(stagea_tbus[i].sid,nb);p=addstr(line,p,sizeof(line),nb);
		p=addstr(line,p,sizeof(line)," width=");num2str(stagea_tbus[i].width,nb);p=addstr(line,p,sizeof(line),nb);
		p=addstr(line,p,sizeof(line)," error_mask=");num2str(e,nb);p=addstr(line,p,sizeof(line),nb);
		p=addstr(line,p,sizeof(line)," result=");p=addstr(line,p,sizeof(line),e?"FAIL":"PASS");p=addstr(line,p,sizeof(line),"\n");klog(line);
	}
	if(err&1)klog("FX3DIAG: IOMMU-TBU-DT gcc_phandle_read=FAIL\n");
	line[0]=0;p=addstr(line,0,sizeof(line),"FX3DIAG: IOMMU-TBU-DT-SUMMARY expected_tbus=10 pcie_clock_gcc_index=4 width_36bit=anoc1_anoc2_pcie width_32bit=other7 supply_errors=");num2str(supply_errors,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," result=");p=addstr(line,p,sizeof(line),err?"FAIL":"PASS");p=addstr(line,p,sizeof(line),"\n");klog(line);
	return !err;
}
static int stagea_count_regulator_name(const char *target){
	char dent[4096],path[512],name[256],link[512],line[760];long fd;int count=0;
	fd=sc4(SYS_openat,AT_FDCWD,(long)"/sys/class/regulator",O_RDONLY,0);
	if(fd<0)return -1;
	for(;;){
		long n=sc3(SYS_getdents64,fd,(long)dent,sizeof(dent));long pos=0;
		if(n<=0)break;
		while(pos+19<n){
			unsigned short reclen=(unsigned short)((unsigned char)dent[pos+16]|((unsigned char)dent[pos+17]<<8));
			char *entry=dent+pos+19;int z=0,p,or,pr;
			if(reclen<20||pos+reclen>n)break;
			while(entry[z]&&z<80)z++;
			if(z>0&&entry[0]!='.'){
				p=addstr(path,0,sizeof(path),"/sys/class/regulator/");
				for(int q=0;q<z;q++)path[p++]=entry[q];path[p]=0;
				{int end=p;p=addstr(path,p,sizeof(path),"/name");int rr=read_text_value(path,name,sizeof(name));path[end]=0;
				if(rr==1&&str_eq(name,target)){
					count++;
					p=addstr(path,end,sizeof(path),"/of_node");or=read_link_value(path,link,sizeof(link));path[end]=0;
					p=addstr(path,end,sizeof(path),"/device");pr=read_link_value(path,link,sizeof(link));path[end]=0;
					line[0]=0;p=addstr(line,0,sizeof(line),"FX3DIAG: IOMMU-GDSC-REGULATOR object=");for(int q=0;q<z;q++)line[p++]=entry[q];line[p]=0;
					p=addstr(line,p,sizeof(line)," name=");p=addstr(line,p,sizeof(line),target);
					p=addstr(line,p,sizeof(line)," of_node_read=");p=addstr(line,p,sizeof(line),or==1?"OK":"FAIL");
					p=addstr(line,p,sizeof(line)," parent_device_read=");p=addstr(line,p,sizeof(line),pr==1?"OK":"FAIL");
					p=addstr(line,p,sizeof(line),"\n");klog(line);
					if(or!=1||pr!=1)count+=1000;
				}}
			}
			pos+=reclen;
		}
	}
	sc3(SYS_close,fd,0,0);
	return count;
}
static int stagea_gdsc_gcc_ready(void){
	char gb[160],dev[192],path[640],line[900],nb[32];int i,err=0,p,rc;
	if(!exists("/sys/bus/platform/devices/100000.qcom,gcc/driver"))err|=1;
	if(!exists("/sys/bus/platform/drivers/gcc-sm8250"))err|=2;
	for(i=0;i<4;i++){
		int e=0;stagea_gdsc_dt_base(stagea_gdscs[i].addr,gb,sizeof(gb));
		if(!stagea_dt_string_exact(gb,"compatible","qcom,gdsc"))e|=1;
		if(!stagea_dt_string_exact(gb,"regulator-name",stagea_gdscs[i].name))e|=2;
		{static const unsigned long wantreg[2]={0,4};unsigned long rr[2]={stagea_gdscs[i].addr,4};if(!stagea_u32_list_exact(gb,"reg",rr,2))e|=4;(void)wantreg;}
		p=addstr(dev,0,sizeof(dev),"/sys/bus/platform/devices/");{const char hex[]="0123456789abcdef";int shift;for(shift=20;shift>=0;shift-=4)dev[p++]=hex[(stagea_gdscs[i].addr>>shift)&15];dev[p]=0;}addstr(dev,p,sizeof(dev),".qcom,gdsc");
		path[0]=0;p=addstr(path,0,sizeof(path),dev);addstr(path,p,sizeof(path),"/of_node/compatible");
		{unsigned char cc[128];long nc=readprop(path,cc,sizeof(cc));if(nc<=0||!prop_has_token((char*)cc,nc,"qcom,gdsc"))e|=8;}
		path[0]=0;p=addstr(path,0,sizeof(path),dev);addstr(path,p,sizeof(path),"/driver");
		if(!exists(path))e|=16;
		if(!exists("/sys/bus/platform/drivers/gdsc"))e|=32;
		rc=stagea_count_regulator_name(stagea_gdscs[i].name);
		if(rc!=1)e|=64;
		if(e)err|=0x100;
		line[0]=0;p=addstr(line,0,sizeof(line),"FX3DIAG: IOMMU-GDSC-GATE addr=");num2str(stagea_gdscs[i].addr,nb);p=addstr(line,p,sizeof(line),nb);
		p=addstr(line,p,sizeof(line)," regulator_name=");p=addstr(line,p,sizeof(line),stagea_gdscs[i].name);
		p=addstr(line,p,sizeof(line)," dt_read=required driver_symlink=required regulator_object_count=");num2str(rc,nb);p=addstr(line,p,sizeof(line),nb);
		p=addstr(line,p,sizeof(line)," error_mask=");num2str(e,nb);p=addstr(line,p,sizeof(line),nb);
		p=addstr(line,p,sizeof(line)," result=");p=addstr(line,p,sizeof(line),e?"FAIL":"PASS");p=addstr(line,p,sizeof(line),"\n");klog(line);
	}
	line[0]=0;p=addstr(line,0,sizeof(line),"FX3DIAG: IOMMU-GCC-GDSC-SUMMARY gcc_driver=gcc-sm8250 gdsc_driver=gdsc raw_gdscr_read=0 regulator_enable=0 result=");p=addstr(line,p,sizeof(line),err?"FAIL":"PASS");p=addstr(line,p,sizeof(line),"\n");klog(line);
	return !err;
}
static int stagea_iommu_preload_gate(void){
	int cma=stagea_cma_dma_dt_ready();
	int tbu=stagea_tbu_dt_ready();
	int gdsc=stagea_gdsc_gcc_ready();
	int ssphydt=ssphy_target_dt_ready();
	int ssphyreg=ssphy_target_regcontract_ready();
	int ready=cma&&tbu&&gdsc&&ssphydt&&ssphyreg;
	char line[320];int p=0;
	p=addstr(line,p,sizeof(line),"FX3DIAG: IOMMU-CMA-STAGEA-PREGATE cma=");p=addstr(line,p,sizeof(line),cma?"PASS":"FAIL");
	p=addstr(line,p,sizeof(line)," tbu=");p=addstr(line,p,sizeof(line),tbu?"PASS":"FAIL");
	p=addstr(line,p,sizeof(line)," gcc_gdsc=");p=addstr(line,p,sizeof(line),gdsc?"PASS":"FAIL");
	p=addstr(line,p,sizeof(line)," ssphy_keyprops=");p=addstr(line,p,sizeof(line),ssphydt?"PASS":"FAIL");
	p=addstr(line,p,sizeof(line)," ssphy_13reg_144pairs=");p=addstr(line,p,sizeof(line),ssphyreg?"PASS":"FAIL");
	p=addstr(line,p,sizeof(line)," result=");p=addstr(line,p,sizeof(line),ready?"PASS":"FAIL");p=addstr(line,p,sizeof(line),"\n");klog(line);
	return ready;
}
static void stagea_iommu_boundary_log(void){
	char device[192]="",driver[512]="",line[768],nb[32];int rc=of_platform_find("/soc/apps-smmu@15000000","qcom,qsmmu-v500",0x15000000UL,device,sizeof(device),driver,sizeof(driver));int p=0;
	line[0]=0;p=addstr(line,p,sizeof(line),"FX3DIAG: IOMMU-STAGEA-BOUNDARY arm_smmu_module=");p=addstr(line,p,sizeof(line),exists("/sys/module/arm_smmu")?"PRESENT-UNEXPECTED":"absent-expected");
	p=addstr(line,p,sizeof(line)," arm_smmu_driver=");p=addstr(line,p,sizeof(line),exists("/sys/bus/platform/drivers/arm-smmu")?"REGISTERED-UNEXPECTED":"absent-expected");
	p=addstr(line,p,sizeof(line)," apps_smmu_match=");num2str(rc,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," apps_smmu_driver=");p=addstr(line,p,sizeof(line),driver[0]?driver:"<unbound>");
	p=addstr(line,p,sizeof(line)," msm_dwc3_registered=");p=addstr(line,p,sizeof(line),exists("/sys/bus/platform/drivers/msm-dwc3")?"1-UNEXPECTED":"0-expected");
	p=addstr(line,p,sizeof(line)," udc=");p=addstr(line,p,sizeof(line),exists("/sys/class/udc/a600000.dwc3")?"PRESENT-UNEXPECTED":"absent-expected");
	p=addstr(line,p,sizeof(line)," classification=expected_stage_boundary_not_hardware_failure\n");klog(line);
}
static void stagea_iommu_load_sequence(void){
	char line[512],nb[32];long rcl,rcc;int p,bound,retry;
	stagea_iommu_boundary_log();
	if(!stagea_iommu_preload_gate()){
		klog("FX3DIAG: IOMMU-CMA-LOAD skipped=1 reason=stagea_pregate_failed\n");
		stagea_iommu_boundary_log();
		return;
	}
	loadrep("/modules/iommu-logger.ko");
	loadrep("/modules/qcom_iommu_util.ko");
	bound=0;
	for(retry=0;retry<8;retry++){
		if(exists("/sys/bus/platform/devices/soc:dma_dev/driver")){bound=1;break;}
		nsleep(1);
	}
	line[0]=0;p=addstr(line,0,sizeof(line),"FX3DIAG: IOMMU-CMA-PROBE driver_registered=");p=addstr(line,p,sizeof(line),exists("/sys/bus/platform/drivers/qcom_dma_iommu")?"1":"0");
	p=addstr(line,p,sizeof(line)," dma_dev_driver_symlink=");p=addstr(line,p,sizeof(line),exists("/sys/bus/platform/devices/soc:dma_dev/driver")?"BOUND":"NOT-BOUND");
	p=addstr(line,p,sizeof(line)," ready_bool_inference=probe_code_plus_driver_symlink_only no_unreviewed_helper=1 wait_limit_s=8 result=");p=addstr(line,p,sizeof(line),bound?"BOUND":"NOT-BOUND");
	p=addstr(line,p,sizeof(line),"\n");klog(line);
	stagea_iommu_boundary_log();
}

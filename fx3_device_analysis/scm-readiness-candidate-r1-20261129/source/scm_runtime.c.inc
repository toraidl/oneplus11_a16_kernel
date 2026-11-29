/* SCM readiness S0 runtime gates: read-only flattened-DT/sysfs evidence.
 * No private structure offsets, no extra SMC calls, no MMIO. */
static int scm_name_eq(const char *a,const char *b){int i=0;while(a[i]&&b[i]&&a[i]==b[i])i++;return !a[i]&&!b[i];}
static int scm_exact_generic_compat(const char *b,long n){
	static const char want[]="qcom,scm";int i;
	if(n!=9)return 0;
	for(i=0;i<8;i++)if(b[i]!=want[i])return 0;
	return b[8]==0;
}
static int scm_compat_has_scm_prefix(const char *b,long n){
	long i=0;int j;static const char pfx[]="qcom,scm";
	while(i<n){
		for(j=0;j<8&&i+j<n&&b[i+j]==pfx[j];j++);
		if(j==8&&(i+j==n||b[i+j]==0||b[i+j]=='-'))return 1;
		while(i<n&&b[i])i++;i++;
	}
	return 0;
}
static void scm_scan_node_props(int *irqs,int *clks,int *regs,int *dloads){
	static const char *dir="/sys/firmware/devicetree/base/firmware/qcom_scm";
	char dent[2048];long fd;int scanerr=0;
	*irqs=0;*clks=0;*regs=0;*dloads=0;
	fd=sc4(SYS_openat,AT_FDCWD,(long)dir,O_RDONLY,0);
	if(fd<0){*irqs=-1;return;}
	for(;;){
		long n=sc3(SYS_getdents64,fd,(long)dent,sizeof(dent)),pos=0;
		if(n<0){scanerr=1;break;}if(n==0)break;
		while(pos+19<n){
			unsigned short reclen=(unsigned short)((unsigned char)dent[pos+16]|((unsigned char)dent[pos+17]<<8));
			char *name=dent+pos+19;int z=0;
			if(reclen<20||pos+reclen>n)break;
			while(name[z]&&z<120)z++;
			if(z&&name[0]!='.'){
				if(scm_name_eq(name,"interrupts")||scm_name_eq(name,"interrupts-extended")||scm_name_eq(name,"interrupt-parent"))(*irqs)++;
				if(scm_name_eq(name,"clocks")||scm_name_eq(name,"clock-names"))(*clks)++;
				if(scm_name_eq(name,"reg"))(*regs)++;
				if(byte_contains(name,z,"dload")||byte_contains(name,z,"qcom,dload"))(*dloads)++;
			}
			pos+=reclen;
		}
	}
	sc3(SYS_close,fd,0,0);
	if(scanerr)*irqs=-1;
}
static int scm_scan_firmware_dt(int *anyscm,int *exactscm,int *v11,int *tee){
	static const char *dir="/sys/firmware/devicetree/base/firmware";
	char dent[2048],path[512],compat[512];long fd;int scanerr=0;
	*anyscm=0;*exactscm=0;*v11=0;*tee=0;
	fd=sc4(SYS_openat,AT_FDCWD,(long)dir,O_RDONLY,0);
	if(fd<0)return -1;
	for(;;){
		long n=sc3(SYS_getdents64,fd,(long)dent,sizeof(dent)),pos=0;
		if(n<0){scanerr=1;break;}if(n==0)break;
		while(pos+19<n){
			unsigned short reclen=(unsigned short)((unsigned char)dent[pos+16]|((unsigned char)dent[pos+17]<<8));
			char *name=dent+pos+19;int z=0,p;
			if(reclen<20||pos+reclen>n)break;
			while(name[z]&&z<120)z++;
			if(z&&name[0]!='.'){
				long nc;
				p=addstr(path,0,sizeof(path),"/sys/firmware/devicetree/base/firmware/");
				for(int q=0;q<z&&p<(int)sizeof(path)-16;q++)path[p++]=name[q];path[p]=0;
				addstr(path,p,sizeof(path),"/compatible");
				nc=readprop(path,(unsigned char *)compat,sizeof(compat));
				if(nc>0){
					if(scm_compat_has_scm_prefix(compat,nc))(*anyscm)++;
					if(scm_exact_generic_compat(compat,nc))(*exactscm)++;
					if(prop_has_token(compat,nc,"qcom,scm-v1.1"))(*v11)++;
					if(prop_has_token(compat,nc,"qcom,tee-shared-memory-bridge"))(*tee)++;
				}
			}
			pos+=reclen;
		}
	}
	sc3(SYS_close,fd,0,0);
	return scanerr?-1:0;
}
static int scm_runtime_dt_gate(void){
	static const char *node="/sys/firmware/devicetree/base/firmware/qcom_scm";
	char path[512],compat[128],line[1500],status[64],nb[32];
	long nc;int p,bad=0,irqs=0,clks=0,regs=0,dloads=0,anyscm=-1,exactscm=-1,v11=-1,tee=-1,scanrc,statusbad=0;
	p=addstr(path,0,sizeof(path),node);addstr(path,p,sizeof(path),"/compatible");
	nc=readprop(path,(unsigned char *)compat,sizeof(compat));
	if(!scm_exact_generic_compat(compat,nc))bad|=1;
	if(read_text_value("/sys/firmware/devicetree/base/firmware/qcom_scm/status",status,sizeof(status))==1&&
	   !str_eq(status,"okay")&&!str_eq(status,"ok")){bad|=2;statusbad=1;}
	scm_scan_node_props(&irqs,&clks,&regs,&dloads);
	if(irqs||clks||regs||dloads)bad|=4;
	scanrc=scm_scan_firmware_dt(&anyscm,&exactscm,&v11,&tee);
	if(scanrc||anyscm!=1||exactscm!=1||v11||tee)bad|=8;
	line[0]=0;p=addstr(line,0,sizeof(line),"FX3SCM: SCM-DT-GATE result=");
	p=addstr(line,p,sizeof(line),bad?"FAIL":"PASS");
	p=addstr(line,p,sizeof(line)," code=");num2str(bad,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," of_path=/firmware/qcom_scm exact_generic=");
	p=addstr(line,p,sizeof(line),scm_exact_generic_compat(compat,nc)?"1":"0");
	p=addstr(line,p,sizeof(line)," status=");p=addstr(line,p,sizeof(line),statusbad?status:"absent-or-okay");
	p=addstr(line,p,sizeof(line)," irq_props=");num2str(irqs,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," clock_props=");num2str(clks,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," reg_props=");num2str(regs,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," dload_props=");num2str(dloads,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," firmware_any_scm=");num2str(anyscm,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," exact_generic_scm=");num2str(exactscm,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," v1_1_nodes=");num2str(v11,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," tee_bridge_nodes=");num2str(tee,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," no_v1_1_irq_dload_clocks=1\n");klog(line);
	return !bad;
}
static int scm_platform_scan(char *device,int device_cap,char *driver,int driver_cap,int *bound){
	char dent[4096],entry[192],base[512],path[768],compat[256],link[512];
	long fd;int count=0,scanerr=0;
	if(device_cap)device[0]=0;if(driver_cap)driver[0]=0;if(bound)*bound=0;
	fd=sc4(SYS_openat,AT_FDCWD,(long)"/sys/bus/platform/devices",O_RDONLY,0);
	if(fd<0)return -1;
	for(;;){
		long n=sc3(SYS_getdents64,fd,(long)dent,sizeof(dent)),pos=0;
		if(n<0){scanerr=1;break;}if(n==0)break;
		while(pos+19<n){
			unsigned short reclen=(unsigned short)((unsigned char)dent[pos+16]|((unsigned char)dent[pos+17]<<8));
			char *name=dent+pos+19;int i=0,p;long nc;
			if(reclen<20||pos+reclen>n)break;
			while(name[i]&&i<(int)sizeof(entry)-1){entry[i]=name[i];i++;}entry[i]=0;
			if(i&&entry[0]!='.'){
				p=addstr(base,0,sizeof(base),"/sys/bus/platform/devices/");addstr(base,p,sizeof(base),entry);
				p=addstr(path,0,sizeof(path),base);addstr(path,p,sizeof(path),"/of_node/compatible");
				nc=readprop(path,(unsigned char *)compat,sizeof(compat));
				if(scm_exact_generic_compat(compat,nc)){
					count++;
					if(count==1){
						int lr;
						addstr(device,0,device_cap,entry);
						p=addstr(path,0,sizeof(path),base);addstr(path,p,sizeof(path),"/driver");
						lr=read_link_value(path,link,sizeof(link));
						addstr(driver,0,driver_cap,lr==1?link:"<unbound>");
						if(bound)*bound=(lr==1);
					}
				}
			}
			pos+=reclen;
		}
	}
	sc3(SYS_close,fd,0,0);
	if(scanerr)return -1;
	if(count==1)return 1;
	if(count>1)return -2;
	return 0;
}
static int scm_bool_true(const char *s){return str_eq(s,"Y")||str_eq(s,"y")||str_eq(s,"1")||str_eq(s,"true");}
static int scm_bool_false(const char *s){return str_eq(s,"N")||str_eq(s,"n")||str_eq(s,"0")||str_eq(s,"false");}
static int scm_module_params_valid(int logline){
	char dm[32],dq[32],kp[32],line[900],nb[24];int r1,r2,r3,p,ok,dm_absent,dm_ok;
	r1=read_text_value("/sys/module/qcom_scm/parameters/download_mode",dm,sizeof(dm));
	r2=read_text_value("/sys/module/qcom_scm/parameters/diag_skip_dload_query",dq,sizeof(dq));
	r3=read_text_value("/sys/module/qcom_scm/parameters/diag_skip_kexec_poweroff_actions",kp,sizeof(kp));
	dm_absent=(r1==-1);
	dm_ok=(dm_absent||(r1==1&&scm_bool_false(dm)));
	ok=(dm_ok&&r2==1&&scm_bool_true(dq)&&r3==1&&scm_bool_true(kp));
	if(logline){
		line[0]=0;p=addstr(line,0,sizeof(line),"FX3SCM: SCM-MODULE-PARAMS result=");
		p=addstr(line,p,sizeof(line),ok?"PASS":"FAIL");p=addstr(line,p,sizeof(line)," download_mode=");
		p=addstr(line,p,sizeof(line),r1==1?dm:(dm_absent?"<absent:perm0>":"<unavailable>"));p=addstr(line,p,sizeof(line)," diag_skip_dload_query=");
		p=addstr(line,p,sizeof(line),r2==1?dq:"<unavailable>");p=addstr(line,p,sizeof(line)," diag_skip_kexec_poweroff_actions=");
		p=addstr(line,p,sizeof(line),r3==1?kp:"<unavailable>");
		if(dm_absent)p=addstr(line,p,sizeof(line)," download_mode_false_basis=probe_rejects_skip_query_with_download_mode");
		p=addstr(line,p,sizeof(line)," accepted_bool_encoding=Y/N/1/0/true/false\n");klog(line);
	}
	num2str(ok,nb);return ok;
}

static void scm_failure_prepare_capture(void){
	sc5(SYS_mount,(long)"proc",(long)"/proc",(long)"proc",0,0);
	{long pf=sc4(SYS_openat,AT_FDCWD,(long)"/proc/sys/kernel/panic_on_oops",1,0);if(pf>=0){sc3(SYS_write,pf,(long)"0",1);sc3(SYS_close,pf,0,0);}}
}
static long loadrep_scm_once(const char *p,const char *params){
	long fd=sc4(SYS_openat,AT_FDCWD,(long)p,O_RDONLY,0);
	if(fd<0){klog("FX3SCM: SCM-MODULE-LOAD result=OPENFAIL path=/modules/qcom-scm.ko params=download_mode=0 diag_skip_dload_query=1 diag_skip_kexec_poweroff_actions=1\n");return -2;}
	long r=sc3(SYS_finit_module,fd,(long)params,0);sc3(SYS_close,fd,0,0);
	char nb[24],line[500];int q=0;num2str(r,nb);
	q=addstr(line,q,sizeof(line),"FX3SCM: SCM-MODULE-LOAD result=RET path=");q=addstr(line,q,sizeof(line),p);
	q=addstr(line,q,sizeof(line)," params=");q=addstr(line,q,sizeof(line),params);
	q=addstr(line,q,sizeof(line)," rc=");q=addstr(line,q,sizeof(line),nb);q=addstr(line,q,sizeof(line)," rc0_not_probe_proof=1\n");klog(line);
	return r;
}
static void diag_scm_live(const char *phase){
	char line[1800],path[600],device[192],driver[512],nb[32];int p,irqs=0,clks=0,regs=0,dloads=0,bound=0,match,drreg;
	scm_scan_node_props(&irqs,&clks,&regs,&dloads);
	match=scm_platform_scan(device,sizeof(device),driver,sizeof(driver),&bound);
	drreg=exists("/sys/bus/platform/drivers/qcom_scm");
	line[0]=0;p=addstr(line,0,sizeof(line),"FX3SCM: SCM-LIVE phase=");p=addstr(line,p,sizeof(line),phase);
	p=addstr(line,p,sizeof(line)," of_path=/firmware/qcom_scm compatible=");
	p=addfile(line,p,sizeof(line),"","/sys/firmware/devicetree/base/firmware/qcom_scm/compatible",1);
	p=addfile(line,p,sizeof(line)," status=","/sys/firmware/devicetree/base/firmware/qcom_scm/status",0);
	p=addstr(line,p,sizeof(line)," irq_props=");num2str(irqs,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," platform_match=");num2str(match,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," device=");p=addstr(line,p,sizeof(line),device[0]?device:"<not-unique>");
	p=addstr(line,p,sizeof(line)," driver=");p=addstr(line,p,sizeof(line),driver[0]?driver:"<unbound>");
	p=addstr(line,p,sizeof(line)," bound=");num2str(bound,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," driver_registered=");num2str(drreg,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," convention=unknown convention_source=no_sysfs_visible_value no_private_struct_offsets=1 no_extra_smc=1\n");klog(line);
	if(device[0]){
		p=addstr(path,0,sizeof(path),"/sys/bus/platform/devices/");p=addstr(path,p,sizeof(path),device);addstr(path,p,sizeof(path),"/uevent");
		line[0]=0;p=addstr(line,0,sizeof(line),"FX3SCM: SCM-PLATFORM-UEVENT ");p=addfile(line,p,sizeof(line),"",path,0);p=addstr(line,p,sizeof(line),"\n");klog(line);
	}
	scm_module_params_valid(1);
}
static int scm_postload_gate(void){
	char device[192],driver[512],line[900],nb[32];int retry,bound=0,match=0,params_ok=0,ready=0,p;
	params_ok=scm_module_params_valid(1);
	for(retry=0;retry<12;retry++){
		bound=0;match=scm_platform_scan(device,sizeof(device),driver,sizeof(driver),&bound);
		if(match==1&&bound&&exists("/sys/bus/platform/drivers/qcom_scm")){ready=1;break;}
		nsleep(1);
	}
	line[0]=0;p=addstr(line,0,sizeof(line),"FX3SCM: SCM-POSTLOAD-GATE result=");
	p=addstr(line,p,sizeof(line),(ready&&params_ok)?"PASS":"FAIL");p=addstr(line,p,sizeof(line)," wait_limit_s=12 platform_match=");
	num2str(match,nb);p=addstr(line,p,sizeof(line),nb);p=addstr(line,p,sizeof(line)," device=");p=addstr(line,p,sizeof(line),device[0]?device:"<not-unique>");
	p=addstr(line,p,sizeof(line)," driver=");p=addstr(line,p,sizeof(line),driver[0]?driver:"<unbound>");
	p=addstr(line,p,sizeof(line)," bound=");num2str(bound,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," params_ok=");num2str(params_ok,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," unique_of_binding_required=1\n");klog(line);
	return ready&&params_ok;
}

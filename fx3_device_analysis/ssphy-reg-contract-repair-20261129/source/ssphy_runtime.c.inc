/* Read-only target identification by OF_FULLNAME + compatible + reg. */
static int of_platform_find(const char *fullpath, const char *compatible,
			    unsigned long reg0, char *device, int device_cap,
			    char *driver, int driver_cap)
{
	char dent[4096], entry[192], base[512], path[768];
	char compat[512], uevent[2048], link[512];
	unsigned char reg[16];
	long fd, count = 0;
	int result = 0;
	fd = sc4(SYS_openat, AT_FDCWD,(long)"/sys/bus/platform/devices", O_RDONLY, 0);
	if (fd < 0)return -1;
	for (;;) {
		long n = sc3(SYS_getdents64, fd, (long)dent, sizeof(dent));
		long pos = 0;
		if (n <= 0)break;
		while (pos + 19 < n) {
			unsigned short reclen=(unsigned short)((unsigned char)dent[pos+16]|((unsigned char)dent[pos+17]<<8));
			char *name=dent+pos+19;int i=0,p;
			if(reclen<20||pos+reclen>n)break;
			while(name[i]&&i<(int)sizeof(entry)-1){entry[i]=name[i];i++;}entry[i]=0;
			if(i&&entry[0]!='.'){
				p=addstr(base,0,sizeof(base),"/sys/bus/platform/devices/");p=addstr(base,p,sizeof(base),entry);
				p=addstr(path,0,sizeof(path),base);p=addstr(path,p,sizeof(path),"/of_node/compatible");long nc=readprop(path,(unsigned char*)compat,sizeof(compat));
				p=addstr(path,0,sizeof(path),base);p=addstr(path,p,sizeof(path),"/of_node/reg");long nr=readprop(path,reg,sizeof(reg));
				p=addstr(path,0,sizeof(path),base);p=addstr(path,p,sizeof(path),"/uevent");long nu=readprop(path,(unsigned char*)uevent,sizeof(uevent));
				char full_line[320];int q=addstr(full_line,0,sizeof(full_line),"OF_FULLNAME=");addstr(full_line,q,sizeof(full_line),fullpath);
				if(nc>0&&nr>=8&&nu>0&&prop_has_token(compat,nc,compatible)&&prop_be32(reg)==reg0&&prop_has_line(uevent,nu,full_line)){
					count++;
					if(count==1){addstr(device,0,device_cap,entry);p=addstr(path,0,sizeof(path),base);p=addstr(path,p,sizeof(path),"/driver");int lr=read_link_value(path,link,sizeof(link));addstr(driver,0,driver_cap,lr==1?link:"<unbound>");}
				}
			}
			pos+=reclen;
		}
	}
	sc3(SYS_close,fd,0,0);
	if(count==1)result=1;else if(count>1)result=-2;
	return result;
}

struct ssphy_live_provider {
	unsigned int kind;
	const char *dtbase;
	unsigned long phandle;
	unsigned int clock_cells;
	unsigned int reset_cells;
};
static const char *const ssphy_dt_gcc_base="/sys/firmware/devicetree/base/soc/qcom,gcc@100000";
static const char *const ssphy_dt_rpmh_base="/sys/firmware/devicetree/base/soc/rsc@18200000/drv@2/clock-controller";
static const char *const ssphy_dt_fixed_base="/sys/firmware/devicetree/base/soc/clocks/usb3-phy-wrapper-gcc-usb30-pipe-clk";
static const char *const ssphy_dt_sleep_base="/sys/firmware/devicetree/base/soc/clocks/sleep-clk";

static int ssphy_read_u32_dt(const char *base,const char *prop,unsigned long *out){
	char path[512];unsigned char b[8];long n;int p;
	p=addstr(path,0,sizeof(path),base);p=addstr(path,p,sizeof(path),"/");addstr(path,p,sizeof(path),prop);
	n=readprop(path,b,sizeof(b));
	if(n!=4)return 0;
	*out=prop_be32(b);return 1;
}
static int ssphy_compatible_has(const char *base,const char *want){
	char path[512],buf[512];long n;int p;
	p=addstr(path,0,sizeof(path),base);p=addstr(path,p,sizeof(path),"/compatible");
	n=readprop(path,(unsigned char*)buf,sizeof(buf));
	return n>0&&n<(long)sizeof(buf)&&prop_has_token(buf,n,want);
}
static int ssphy_read_named_string_dt(const char *base,const char *prop,const char *want){
	char path[512],buf[256];long n;int p,i;
	p=addstr(path,0,sizeof(path),base);p=addstr(path,p,sizeof(path),"/");addstr(path,p,sizeof(path),prop);
	n=readprop(path,(unsigned char*)buf,sizeof(buf));
	if(n<=0||n==(long)sizeof(buf)||buf[n-1]!=0)return 0;
	for(i=0;want[i];i++)if(i>=n-1||buf[i]!=want[i])return 0;
	return i==n-1&&buf[i]==0;
}
static int ssphy_provider_live_read(struct ssphy_live_provider *p){
	unsigned long v;
	if(!ssphy_read_u32_dt(p->dtbase,"phandle",&p->phandle))return 0;
	if(!ssphy_read_u32_dt(p->dtbase,"#clock-cells",&v)||v>4)return 0;
	p->clock_cells=(unsigned int)v;
	if(!ssphy_read_u32_dt(p->dtbase,"#reset-cells",&v))v=0;
	if(v>4)return 0;
	p->reset_cells=(unsigned int)v;
	return 1;
}
static int ssphy_fixed_metadata_ready(void){
	unsigned long freq;
	if(!ssphy_compatible_has(ssphy_dt_fixed_base,"fixed-clock"))return 0;
	if(!ssphy_read_u32_dt(ssphy_dt_fixed_base,"clock-frequency",&freq)||freq!=1000)return 0;
	if(!ssphy_read_named_string_dt(ssphy_dt_fixed_base,"clock-output-names","usb3_phy_wrapper_gcc_usb30_pipe_clk"))return 0;
	return 1;
}
static int ssphy_provider_table_ready(struct ssphy_live_provider *live,struct dt_provider_desc *clockprov,struct dt_provider_desc *resetprov){
	live[0].kind=DT_KIND_GCC;live[0].dtbase=ssphy_dt_gcc_base;
	live[1].kind=DT_KIND_RPMH;live[1].dtbase=ssphy_dt_rpmh_base;
	live[2].kind=DT_KIND_FIXED_PIPE;live[2].dtbase=ssphy_dt_fixed_base;
	live[3].kind=DT_KIND_SLEEP;live[3].dtbase=ssphy_dt_sleep_base;
	if(!ssphy_compatible_has(ssphy_dt_gcc_base,"qcom,gcc-sm8250"))return 0;
	if(!ssphy_compatible_has(ssphy_dt_rpmh_base,"qcom,sm8250-rpmh-clk"))return 0;
	if(!ssphy_fixed_metadata_ready())return 0;
	if(!ssphy_compatible_has(ssphy_dt_sleep_base,"fixed-clock"))return 0;
	if(!ssphy_read_named_string_dt(ssphy_dt_sleep_base,"clock-output-names","chip_sleep_clk"))return 0;
	for(int i=0;i<4;i++)if(!ssphy_provider_live_read(&live[i]))return 0;
	if(live[0].clock_cells!=1||live[0].reset_cells!=1||live[1].clock_cells!=1||live[2].clock_cells!=0||live[3].clock_cells!=1)return 0;
	for(int i=0;i<4;i++){
		clockprov[i].phandle=live[i].phandle;clockprov[i].kind=live[i].kind;clockprov[i].cells=live[i].clock_cells;
		resetprov[i].phandle=live[i].phandle;resetprov[i].kind=live[i].kind;resetprov[i].cells=live[i].reset_cells;
	}
	return 1;
}
static int ssphy_read_spec_prop(const char *nodebase,const char *prop,unsigned char *out,int cap,long *len){
	char path[512];int p=addstr(path,0,sizeof(path),nodebase);p=addstr(path,p,sizeof(path),"/");addstr(path,p,sizeof(path),prop);
	*len=readprop(path,out,cap);
	return *len>0&&*len<cap;
}
static int ssphy_check_clocks(struct dt_provider_desc *prov){
	static const char *const node="/sys/firmware/devicetree/base/soc/ssphy@88e8000";
	static const char *const names[]={"aux_clk","pipe_clk","pipe_clk_mux","pipe_clk_ext_src","ref_clk_src","com_aux_clk"};
	static const struct dt_expected_spec want[]={
		{DT_KIND_GCC,1,185},{DT_KIND_GCC,1,188},{DT_KIND_GCC,1,189},{DT_KIND_FIXED_PIPE,0,0},{DT_KIND_RPMH,1,0},{DT_KIND_GCC,1,187}};
	unsigned char blob[128],nbuf[256];long nl,nn;
	if(!ssphy_read_spec_prop(node,"clocks",blob,sizeof(blob),&nl))return 201;
	if(!ssphy_read_spec_prop(node,"clock-names",nbuf,sizeof(nbuf),&nn))return 202;
	{int rc=dt_validate_names_core((char*)nbuf,nn,names,6);if(rc)return rc;}
	return dt_parse_validate_specs_core(blob,nl,prov,4,want,6);
}
static int ssphy_check_resets(struct dt_provider_desc *prov){
	static const char *const node="/sys/firmware/devicetree/base/soc/ssphy@88e8000";
	static const char *const names[]={"global_phy_reset","phy_reset"};
	static const struct dt_expected_spec want[]={{DT_KIND_GCC,1,36},{DT_KIND_GCC,1,38}};
	unsigned char blob[64],nbuf[128];long nl,nn;
	if(!ssphy_read_spec_prop(node,"resets",blob,sizeof(blob),&nl))return 301;
	if(!ssphy_read_spec_prop(node,"reset-names",nbuf,sizeof(nbuf),&nn))return 302;
	{int rc=dt_validate_names_core((char*)nbuf,nn,names,2);if(rc)return rc+200;}
	return dt_parse_validate_specs_core(blob,nl,prov,4,want,2);
}
static int ssphy_check_gcc_inputs(struct dt_provider_desc *prov){
	static const char *const names[]={"bi_tcxo","bi_tcxo_ao","sleep_clk","usb3_phy_wrapper_gcc_usb30_pipe_clk"};
	static const struct dt_expected_spec want[]={{DT_KIND_RPMH,1,0},{DT_KIND_RPMH,1,1},{DT_KIND_SLEEP,1,0},{DT_KIND_FIXED_PIPE,0,0}};
	unsigned char blob[96],nbuf[256];long nl,nn;
	if(!ssphy_read_spec_prop(ssphy_dt_gcc_base,"clocks",blob,sizeof(blob),&nl))return 401;
	if(!ssphy_read_spec_prop(ssphy_dt_gcc_base,"clock-names",nbuf,sizeof(nbuf),&nn))return 402;
	{int rc=dt_validate_names_core((char*)nbuf,nn,names,4);if(rc)return rc+300;}
	return dt_parse_validate_specs_core(blob,nl,prov,4,want,4);
}
static int ssphy1_disabled_live(void){
	char status[48];int rc=read_text_value("/sys/firmware/devicetree/base/soc/ssphy@88eb000/status",status,sizeof(status));
	return rc==1&&dt_status_disabled_valid_core(status);
}
static void ssphy_log_parsed_clocks(struct dt_provider_desc *prov){
	static const char *const node="/sys/firmware/devicetree/base/soc/ssphy@88e8000";
	static const char *const names[]={"aux_clk","pipe_clk","pipe_clk_mux","pipe_clk_ext_src","ref_clk_src","com_aux_clk"};
	unsigned char blob[128];long len;int pos=0,i,j;
	if(!ssphy_read_spec_prop(node,"clocks",blob,sizeof(blob),&len))return;
	for(i=0;i<6&&pos+4<=len;i++){
		unsigned long ph=prop_be32(blob+pos);int kind=0,cells=0;pos+=4;
		for(j=0;j<4;j++)if(prov[j].phandle==ph){kind=prov[j].kind;cells=prov[j].cells;break;}
		char line[300],nb[32];int p=addstr(line,0,sizeof(line),"FX3DIAG: SSPHY-CLOCK-PARSED name=");
		p=addstr(line,p,sizeof(line),names[i]);p=addstr(line,p,sizeof(line)," provider_kind=");num2str(kind,nb);p=addstr(line,p,sizeof(line),nb);
		p=addstr(line,p,sizeof(line)," phandle=");num2str(ph,nb);p=addstr(line,p,sizeof(line),nb);
		p=addstr(line,p,sizeof(line)," nargs=");num2str(cells,nb);p=addstr(line,p,sizeof(line),nb);
		if(cells>0&&pos+4<=len){unsigned long a=prop_be32(blob+pos);p=addstr(line,p,sizeof(line)," arg0=");num2str(a,nb);p=addstr(line,p,sizeof(line),nb);}
		p=addstr(line,p,sizeof(line)," metadata_only=1\n");klog(line);
		pos+=cells*4;
	}
}
static int ssphy_target_dt_ready(void){
	static const char *const sp="/sys/firmware/devicetree/base/soc/ssphy@88e8000/";
	static const char *const pp="/sys/firmware/devicetree/base/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,usb-pdphy@1700/";
	char path[512],line[1500],status[32],nb[32];
	unsigned char compat[512],reg[16],extcon[8],phandle[8];
	struct ssphy_live_provider live[4];struct dt_provider_desc clockprov[4],resetprov[4];
	long nc,nr,ne,np,ns;int p,basic=0,provider_ok,clock_rc,reset_rc,gcc_rc,ssphy1_ok,ready;
	p=addstr(path,0,sizeof(path),sp);addstr(path,p,sizeof(path),"compatible");nc=readprop(path,compat,sizeof(compat));
	p=addstr(path,0,sizeof(path),sp);addstr(path,p,sizeof(path),"reg");nr=readprop(path,reg,sizeof(reg));
	p=addstr(path,0,sizeof(path),sp);addstr(path,p,sizeof(path),"extcon");ne=readprop(path,extcon,sizeof(extcon));
	p=addstr(path,0,sizeof(path),pp);addstr(path,p,sizeof(path),"phandle");np=readprop(path,phandle,sizeof(phandle));
	p=addstr(path,0,sizeof(path),sp);addstr(path,p,sizeof(path),"status");ns=read_text_value(path,status,sizeof(status));
	if(nc<=0||!prop_has_token((char*)compat,nc,"qcom,usb-ssphy-qmp-dp-combo"))basic|=1;
	if(nr<8||prop_be32(reg)!=0x088e8000UL||prop_be32(reg+4)!=0x3000UL)basic|=2;
	if(ne!=4||np!=4||prop_be32(extcon)!=prop_be32(phandle))basic|=4;
	if(ns==1&&!str_eq(status,"okay")&&!str_eq(status,"ok"))basic|=8;
	provider_ok=ssphy_provider_table_ready(live,clockprov,resetprov);
	clock_rc=provider_ok?ssphy_check_clocks(clockprov):500;
	reset_rc=provider_ok?ssphy_check_resets(resetprov):501;
	gcc_rc=provider_ok?ssphy_check_gcc_inputs(clockprov):502;
	ssphy1_ok=ssphy1_disabled_live();
	ready=!basic&&provider_ok&&!clock_rc&&!reset_rc&&!gcc_rc&&ssphy1_ok;
	line[0]=0;p=addstr(line,0,sizeof(line),"FX3DIAG: SSPHY-DT-LIVE path=/soc/ssphy@88e8000 compatible=");
	p=addfile(line,p,sizeof(line),"", "/sys/firmware/devicetree/base/soc/ssphy@88e8000/compatible",1);
	p=addfile(line,p,sizeof(line)," status=", "/sys/firmware/devicetree/base/soc/ssphy@88e8000/status",0);
	p=addfile(line,p,sizeof(line)," reg_hex=", "/sys/firmware/devicetree/base/soc/ssphy@88e8000/reg",2);
	p=addfile(line,p,sizeof(line)," extcon_hex=", "/sys/firmware/devicetree/base/soc/ssphy@88e8000/extcon",2);
	p=addfile(line,p,sizeof(line)," clock_names=", "/sys/firmware/devicetree/base/soc/ssphy@88e8000/clock-names",1);
	p=addfile(line,p,sizeof(line)," clocks_hex=", "/sys/firmware/devicetree/base/soc/ssphy@88e8000/clocks",2);
	p=addfile(line,p,sizeof(line)," reset_names=", "/sys/firmware/devicetree/base/soc/ssphy@88e8000/reset-names",1);
	p=addfile(line,p,sizeof(line)," resets_hex=", "/sys/firmware/devicetree/base/soc/ssphy@88e8000/resets",2);
	p=addstr(line,p,sizeof(line)," validation_basic=");num2str(basic,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," provider_metadata=");num2str(provider_ok,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," clock_code=");num2str(clock_rc,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," reset_code=");num2str(reset_rc,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," gcc_input_code=");num2str(gcc_rc,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," ssphy1_disabled=");num2str(ssphy1_ok,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," result=");p=addstr(line,p,sizeof(line),ready?"PASS":"FAIL");p=addstr(line,p,sizeof(line),"\n");klog(line);
	if(provider_ok)ssphy_log_parsed_clocks(clockprov);
	return ready;
}
static int ssphy_add_hex(char *line,int p,int cap,const unsigned char *buf,long len){
	static const char h[]="0123456789abcdef";long i;
	for(i=0;i<len&&p+2<cap;i++){line[p++]=h[(buf[i]>>4)&15];line[p++]=h[buf[i]&15];}
	line[p]=0;return p;
}
static unsigned long ssphy_fnv1a32(const unsigned char *buf,long len){
	unsigned long h=2166136261UL;long i;
	for(i=0;i<len;i++){h^=buf[i];h*=16777619UL;h&=0xffffffffUL;}
	return h;
}
static long ssphy_first_diff(const unsigned char *a,const unsigned char *b,long len){
	long i;for(i=0;i<len;i++)if(a[i]!=b[i])return i;return -1;
}
/* Read-only exact SSPHY0 register/init contract gate.  It validates bytes in
 * the live flattened DT only; it never touches the PHY MMIO window. */
static int ssphy_target_regcontract_ready(void){
	static const char *const node="/sys/firmware/devicetree/base/soc/ssphy@88e8000";
	unsigned char regblob[96],initblob[1200],ovblob[512];
	char path[512],line[1500],nb[40];
	long rl,il,ol,firstdiff;int p,reg_rc=480,init_rc=481,ovshape_rc=0,ov_present=0,ready;
	p=addstr(path,0,sizeof(path),node);p=addstr(path,p,sizeof(path),"/qcom,qmp-phy-reg-offset");
	rl=readprop(path,regblob,sizeof(regblob));
	if(rl>0&&rl<(long)sizeof(regblob))reg_rc=dt_validate_qmp_reg_offsets_core(regblob,rl,1);
	p=addstr(path,0,sizeof(path),node);p=addstr(path,p,sizeof(path),"/qcom,qmp-phy-init-seq");
	il=readprop(path,initblob,sizeof(initblob));
	if(il>0&&il<(long)sizeof(initblob))init_rc=dt_validate_qmp_init_seq_core(initblob,il,ssphy_qmp_init_expected_be,SSPHY_QMP_INIT_EXPECTED_LEN);
	p=addstr(path,0,sizeof(path),node);p=addstr(path,p,sizeof(path),"/qcom,qmp-phy-override-seq");
	ol=readprop(path,ovblob,sizeof(ovblob));
	if(ol>=0){
		ov_present=1;
		ovshape_rc=dt_validate_qmp_override_seq_core(ovblob,ol);
		if(!ovshape_rc)ovshape_rc=440; /* target contract is exactly absent */
	}
	ready=!reg_rc&&!init_rc&&!ov_present;
	firstdiff=(il==SSPHY_QMP_INIT_EXPECTED_LEN)?ssphy_first_diff(initblob,ssphy_qmp_init_expected_be,il):-2;
	line[0]=0;p=addstr(line,0,sizeof(line),"FX3DIAG: SSPHY-REGCONTRACT path=/soc/ssphy@88e8000 reg_len=");num2str(rl,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," reg_code=");num2str(reg_rc,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," reg_raw_hex=");p=ssphy_add_hex(line,p,sizeof(line),regblob,rl>0?rl:0);
	p=addstr(line,p,sizeof(line)," init_len=");num2str(il,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," init_pairs=");num2str(il>0?il/8:0,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," init_code=");num2str(init_rc,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," init_fnv32=");num2str(il>0?ssphy_fnv1a32(initblob,il):0,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," init_firstdiff=");num2str(firstdiff,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," override_present=");num2str(ov_present,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," override_len=");num2str(ol>0?ol:0,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," override_code=");num2str(ovshape_rc,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," result=");p=addstr(line,p,sizeof(line),ready?"PASS":"FAIL");p=addstr(line,p,sizeof(line),"\n");klog(line);
	if(il>=32){
		line[0]=0;p=addstr(line,0,sizeof(line),"FX3DIAG: SSPHY-INIT-RAW first32=");
		p=ssphy_add_hex(line,p,sizeof(line),initblob,32);
		p=addstr(line,p,sizeof(line)," last32=");p=ssphy_add_hex(line,p,sizeof(line),initblob+il-32,32);
		p=addstr(line,p,sizeof(line)," shape=offset_value_pairs_u32be sentinel_free_required=1 mmio_limit=0x3000\n");klog(line);
	}
	return ready;
}
static int ssphy_platform_match(const char *fullpath,char *device,char *driver){
	int rc=of_platform_find(fullpath,"qcom,usb-ssphy-qmp-dp-combo",0x088e8000UL,device,192,driver,512);
	char nb[24],line[1100];int p=0;line[0]=0;
	p=addstr(line,p,sizeof(line),"FX3DIAG: SSPHY-PLATFORM fullpath=");p=addstr(line,p,sizeof(line),fullpath);p=addstr(line,p,sizeof(line)," match_result=");num2str(rc,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," device=");p=addstr(line,p,sizeof(line),device[0]?device:"<not-unique>");p=addstr(line,p,sizeof(line)," driver=");p=addstr(line,p,sizeof(line),driver[0]?driver:"<unbound>");p=addstr(line,p,sizeof(line),"\n");klog(line);
	return rc;
}
static int pdphy_platform_match(char *device,char *driver){
	return of_platform_find("/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,usb-pdphy@1700","qcom,qpnp-pdphy",0x1700UL,device,192,driver,512);
}

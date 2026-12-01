/* init_kexecfull - END-TO-END: load rpmh/usb chain modules (errors captured by pstore console
 * into ramoops DDR), then kexec jump to stock419 reader. Reader extracts ramoops->reserve5.
 * If load/jump fails: still try to jump anyway (logs still valuable), else errno timing. */
typedef unsigned long u64;
#define AT_FDCWD (-100)
#define O_RDONLY 0
#define SYS_mount 40
#define SYS_openat 56
#define SYS_close 57
#define SYS_read 63
#define SYS_write 64
#define SYS_getdents64 61
#define SYS_openat2 56
#define SYS_nanosleep 101
#define SYS_reboot 142
#define SYS_clone 220
#define SYS_finit_module 273
#define SYS_kexec_file_load 294
#define SIGCHLD 17
#define LINUX_REBOOT_MAGIC1 0xfee1dead
#define LINUX_REBOOT_MAGIC2 672274793
#define LINUX_REBOOT_CMD_RESTART 0x1234567
#define LINUX_REBOOT_CMD_KEXEC 0x45584543
static int phase2_reboot_pending;
static void phase2_direct_reboot(void);
struct timespec { long sec; long nsec; };
static inline long sc3(long n,long a,long b,long c){register long x0 asm("x0")=a;register long x1 asm("x1")=b;register long x2 asm("x2")=c;register long x8 asm("x8")=n;asm volatile("svc #0":"+r"(x0):"r"(x1),"r"(x2),"r"(x8):"memory");return x0;}
static inline long sc4(long n,long a,long b,long c,long d){register long x0 asm("x0")=a;register long x1 asm("x1")=b;register long x2 asm("x2")=c;register long x3 asm("x3")=d;register long x8 asm("x8")=n;asm volatile("svc #0":"+r"(x0):"r"(x1),"r"(x2),"r"(x3),"r"(x8):"memory");return x0;}
static inline long sc5(long n,long a,long b,long c,long d,long e){register long x0 asm("x0")=a;register long x1 asm("x1")=b;register long x2 asm("x2")=c;register long x3 asm("x3")=d;register long x4 asm("x4")=e;register long x8 asm("x8")=n;asm volatile("svc #0":"+r"(x0):"r"(x1),"r"(x2),"r"(x3),"r"(x4),"r"(x8):"memory");return x0;}
static void phase2_direct_reboot(void){sc4(SYS_reboot,LINUX_REBOOT_MAGIC1,LINUX_REBOOT_MAGIC2,LINUX_REBOOT_CMD_RESTART,0);for(;;){}}
static void nsleep(int s){struct timespec ts={s,0};sc3(SYS_nanosleep,(long)&ts,0,0);}
static void wdchild(void){struct timespec ts={170,0};sc3(SYS_nanosleep,(long)&ts,0,0);sc4(SYS_reboot,LINUX_REBOOT_MAGIC1,LINUX_REBOOT_MAGIC2,LINUX_REBOOT_CMD_RESTART,0);for(;;){}}
static long load1(const char*p){long fd=sc4(SYS_openat,AT_FDCWD,(long)p,O_RDONLY,0);if(fd<0)return -2;long r=sc3(SYS_finit_module,fd,(long)"",0);sc3(SYS_close,fd,0,0);return r;}
static char db[4096];
static void klog(const char*m){long fd=sc4(SYS_openat,AT_FDCWD,(long)"/dev/kmsg",1,0);if(fd<0)return;int l=0;while(m[l])l++;sc3(SYS_write,fd,(long)m,l);sc3(SYS_close,fd,0,0);}
static int exists(const char*p){long fd=sc4(SYS_openat,AT_FDCWD,(long)p,O_RDONLY,0);if(fd<0)return 0;sc3(SYS_close,fd,0,0);return 1;}
static int addstr(char*out,int p,int cap,const char*s){int i=0;while(s[i]&&p<cap-1)out[p++]=s[i++];out[p]=0;return p;}
static int addfile(char*out,int p,int cap,const char*label,const char*path,int mode){
	char buf[256];int i;p=addstr(out,p,cap,label);
	long fd=sc4(SYS_openat,AT_FDCWD,(long)path,O_RDONLY,0);
	if(fd<0)return addstr(out,p,cap,"<unavailable>");
	long n=sc3(SYS_read,fd,(long)buf,sizeof(buf));sc3(SYS_close,fd,0,0);
	if(n<=0)return addstr(out,p,cap,n==0?"<empty>":"<read-error>");
	if(n>(long)sizeof(buf))n=sizeof(buf);
	if(mode==2){const char*hex="0123456789abcdef";for(i=0;i<n&&p<cap-2;i++){unsigned char c=(unsigned char)buf[i];out[p++]=hex[c>>4];out[p++]=hex[c&15];}out[p]=0;return p;}
	for(i=0;i<n&&p<cap-1;i++){
		unsigned char c=(unsigned char)buf[i];
		if(c==0){if(mode==1&&i+1<n)out[p++]='|';}
		else if(c=='\n'||c=='\r')out[p++]=' ';
		else if(c>=32&&c<127)out[p++]=c;
		else out[p++]='?';
	}
	while(p>0&&out[p-1]==' ')p--;out[p]=0;return p;
}
static void diag_smb5_live(void){
	char line[1024];int p=0;
	line[0]=0;p=addstr(line,p,sizeof(line),"FX3DIAG: SMB5-LIVE dt_compatible=");p=addfile(line,p,sizeof(line),"", "/sys/firmware/devicetree/base/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,qpnp-smb5/compatible",1);
	p=addfile(line,p,sizeof(line)," dt_status=", "/sys/firmware/devicetree/base/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,qpnp-smb5/status",0);
	p=addfile(line,p,sizeof(line)," dt_reg_hex=", "/sys/firmware/devicetree/base/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,qpnp-smb5/reg",2);
	p=addfile(line,p,sizeof(line)," parent_compatible=", "/sys/firmware/devicetree/base/soc/qcom,spmi@c440000/qcom,pm8150b@2/compatible",1);
	p=addfile(line,p,sizeof(line)," modalias=", "/sys/bus/platform/devices/c440000.qcom,spmi:qcom,pm8150b@2:qcom,qpnp-smb5/modalias",0);
	p=addfile(line,p,sizeof(line)," driver_override=", "/sys/bus/platform/devices/c440000.qcom,spmi:qcom,pm8150b@2:qcom,qpnp-smb5/driver_override",0);
	p=addstr(line,p,sizeof(line)," device_driver=");p=addstr(line,p,sizeof(line),exists("/sys/bus/platform/devices/c440000.qcom,spmi:qcom,pm8150b@2:qcom,qpnp-smb5/driver")?"bound":"unbound");
	p=addstr(line,p,sizeof(line)," driver_registered=");p=addstr(line,p,sizeof(line),exists("/sys/bus/platform/drivers/qcom,qpnp-smb5")?"1":"0");
	p=addfile(line,p,sizeof(line)," uevent=", "/sys/bus/platform/devices/c440000.qcom,spmi:qcom,pm8150b@2:qcom,qpnp-smb5/uevent",0);
	if(p<sizeof(line)-2){line[p++]='\n';line[p]=0;}klog(line);
}
static void diag_tlmm_live(void){
	char line[1200];int p=0;
	line[0]=0;p=addstr(line,p,sizeof(line),"FX3DIAG: TLMM-LIVE dt_compatible=");p=addfile(line,p,sizeof(line),"", "/sys/firmware/devicetree/base/soc/pinctrl@f000000/compatible",1);
	p=addfile(line,p,sizeof(line)," dt_status=", "/sys/firmware/devicetree/base/soc/pinctrl@f000000/status",0);
	p=addfile(line,p,sizeof(line)," dt_reg_hex=", "/sys/firmware/devicetree/base/soc/pinctrl@f000000/reg",2);
	p=addfile(line,p,sizeof(line)," wakeup_parent_hex=", "/sys/firmware/devicetree/base/soc/pinctrl@f000000/wakeup-parent",2);
	p=addfile(line,p,sizeof(line)," modalias=", "/sys/bus/platform/devices/f000000.pinctrl/modalias",0);
	p=addfile(line,p,sizeof(line)," driver_override=", "/sys/bus/platform/devices/f000000.pinctrl/driver_override",0);
	p=addstr(line,p,sizeof(line)," device_driver=");p=addstr(line,p,sizeof(line),exists("/sys/bus/platform/devices/f000000.pinctrl/driver")?"bound":"unbound");
	p=addstr(line,p,sizeof(line)," driver_registered=");p=addstr(line,p,sizeof(line),exists("/sys/bus/platform/drivers/kona-pinctrl")?"1":"0");
	p=addfile(line,p,sizeof(line)," uevent=", "/sys/bus/platform/devices/f000000.pinctrl/uevent",0);
	if(p<sizeof(line)-2){line[p++]='\n';line[p]=0;}klog(line);
}
static void diag_pmic_gpio(void){
	static const struct {const char *name;const char *base;} nodes[]={
		{"pm8150@0","/sys/bus/platform/devices/c440000.qcom,spmi:qcom,pm8150@0:pinctrl@c000"},
		{"pm8150b@2","/sys/bus/platform/devices/c440000.qcom,spmi:qcom,pm8150b@2:pinctrl@c000"},
		{"pm8150l@4","/sys/bus/platform/devices/c440000.qcom,spmi:qcom,pm8150l@4:pinctrl@c000"},
		{"pm8009@a","/sys/bus/platform/devices/c440000.qcom,spmi:qcom,pm8009@a:pinctrl@c000"},
	};
	char line[768],path[320];int i,j,p;
	for(i=0;i<(int)(sizeof(nodes)/sizeof(nodes[0]));i++){
		line[0]=0;p=addstr(line,0,sizeof(line),"FX3DIAG: PMIC-GPIO-LIVE name=");
		p=addstr(line,p,sizeof(line),nodes[i].name);
		j=0;while(nodes[i].base[j]&&j<(int)sizeof(path)-24){path[j]=nodes[i].base[j];j++;}
		{const char*s="/of_node/compatible";int k=0;while(s[k]&&j<(int)sizeof(path)-1)path[j++]=s[k++];}path[j]=0;
		p=addfile(line,p,sizeof(line)," compatible=",path,1);
		j=0;while(nodes[i].base[j]&&j<(int)sizeof(path)-18){path[j]=nodes[i].base[j];j++;}
		{const char*s="/of_node/reg";int k=0;while(s[k]&&j<(int)sizeof(path)-1)path[j++]=s[k++];}path[j]=0;
		p=addfile(line,p,sizeof(line)," reg_hex=",path,2);
		p=addstr(line,p,sizeof(line)," driver=");
		j=0;while(nodes[i].base[j]&&j<(int)sizeof(path)-8){path[j]=nodes[i].base[j];j++;}
		{const char*s="/driver";int k=0;while(s[k]&&j<(int)sizeof(path)-1)path[j++]=s[k++];}path[j]=0;
		p=addstr(line,p,sizeof(line),exists(path)?"bound":"unbound");
		p=addstr(line,p,sizeof(line)," modalias=");
		j=0;while(nodes[i].base[j]&&j<(int)sizeof(path)-10){path[j]=nodes[i].base[j];j++;}
		{const char*s="/modalias";int k=0;while(s[k]&&j<(int)sizeof(path)-1)path[j++]=s[k++];}path[j]=0;
		p=addfile(line,p,sizeof(line),"",path,0);
		if(p<sizeof(line)-2){line[p++]='\n';line[p]=0;}klog(line);
	}
}
static void num2str(long v,char*b){int i=0;if(v<0){b[i++]=45;v=-v;}if(!v){b[i++]=48;b[i]=0;return;}char t[20];int j=0;while(v){t[j++]=48+v%10;v/=10;}while(j)b[i++]=t[--j];b[i]=0;}
static void diag_spmi(void){
	char buf[4096],path[192],nb[24];
	long fd=sc4(SYS_openat,AT_FDCWD,(long)"/sys/bus/spmi/devices",O_RDONLY,0);
	int total=0,bound=0;
	if(fd<0){klog("FX3DIAG: SPMI devices unavailable\n");return;}
	for(;;){
		long n=sc3(SYS_getdents64,fd,(long)buf,sizeof(buf));
		long pos=0;
		if(n<=0)break;
		while(pos+19<n){
			unsigned short reclen=(unsigned short)((unsigned char)buf[pos+16]|((unsigned char)buf[pos+17]<<8));
			char *name=buf+pos+19;
			int j=0,k=0;
			if(reclen<20||pos+reclen>n)break;
			if(name[0]&&!(name[0]=='.'&&(name[1]==0||(name[1]=='.'&&name[2]==0)))){
				total++;
				while(j<160&&name[j])j++;
				k=0;
				{const char *prefix="/sys/bus/spmi/devices/";while(prefix[k]&&k<(int)sizeof(path)-1){path[k]=prefix[k];k++;}}
				for(j=0;name[j]&&k<(int)sizeof(path)-10;j++)path[k++]=name[j];
				{const char *suffix="/driver";for(j=0;suffix[j]&&k<(int)sizeof(path)-1;j++)path[k++]=suffix[j];}
				path[k]=0;
				if(exists(path)){bound++;klog("FX3DIAG: spmi-device ");klog(name);klog(" BOUND\n");}
				else {klog("FX3DIAG: spmi-device ");klog(name);klog(" not-bound\n");}
			}
			pos+=reclen;
		}
	}
	sc3(SYS_close,fd,0,0);
	if(exists("/sys/bus/platform/devices/c440000.qcom,spmi/driver"))klog("FX3DIAG: c440000.qcom,spmi arbiter BOUND\n");
	else klog("FX3DIAG: c440000.qcom,spmi arbiter not-bound\n");
	num2str(total,nb);klog("FX3DIAG: SPMI devices total=");klog(nb);klog(" bound=");
	num2str(bound,nb);klog(nb);klog("\n");
}
static void loadrep_params(const char*p,const char*params){
	long fd=sc4(SYS_openat,AT_FDCWD,(long)p,O_RDONLY,0);
	if(fd<0){klog("FX3DIAG: load ");klog(p);klog(" OPENFAIL\n");return;}
	long r=sc3(SYS_finit_module,fd,(long)params,0);
	sc3(SYS_close,fd,0,0);
	char nb[24];num2str(r,nb);
	klog("FX3DIAG: load ");klog(p);klog(" rc=");klog(nb);klog("\n");
}
static void loadrep(const char*p){loadrep_params(p,"");}

static int byte_contains(const char *buf,long n,const char *needle){
	int i,j;for(i=0;i<n;i++){for(j=0;needle[j]&&i+j<n&&buf[i+j]==needle[j];j++){ }if(!needle[j])return 1;}return 0;
}
static int append_adc_channel_attrs(char *line,int p,int cap,const char *devpath){
	char buf[2048];long fd=sc4(SYS_openat,AT_FDCWD,(long)devpath,O_RDONLY,0);int count=0;
	if(fd<0)return addstr(line,p,cap," adc_attributes=<unavailable>");
	p=addstr(line,p,cap," adc_attributes=");
	for(;;){long n=sc3(SYS_getdents64,fd,(long)buf,sizeof(buf));long pos=0;if(n<=0)break;
		while(pos+19<n){unsigned short reclen=(unsigned short)((unsigned char)buf[pos+16]|((unsigned char)buf[pos+17]<<8));char *name=buf+pos+19;int len=0,j;
			if(reclen<20||pos+reclen>n)break;while(name[len]&&len<190)len++;
			if(len>4&&name[0]=='i'&&name[1]=='n'&&name[2]=='_'&&
			   (byte_contains(name,len,"_raw")||byte_contains(name,len,"_input"))&&count<24){
				if(count)p=addstr(line,p,cap,"|");for(j=0;j<len;j++){if(p<cap-1)line[p++]=name[j];}line[p]=0;count++;
			}
			pos+=reclen;
		}
	}
	sc3(SYS_close,fd,0,0);if(!count)p=addstr(line,p,cap,"<none>");return p;
}
static int readprop(const char *path, unsigned char *out, int cap){
 long fd=sc4(SYS_openat,AT_FDCWD,(long)path,O_RDONLY,0);long n;if(fd<0)return (int)fd;
 n=sc3(SYS_read,fd,(long)out,cap);sc3(SYS_close,fd,0,0);return (int)n;
}
static unsigned long prop_be32(const unsigned char *b){return ((unsigned long)b[0]<<24)|((unsigned long)b[1]<<16)|((unsigned long)b[2]<<8)|b[3];}
static int prop_has_token(const char *b,long n,const char *word){long i=0;int j;while(i<n){j=0;while(word[j]&&i+j<n&&b[i+j]==word[j])j++;if(!word[j]&&(i+j==n||b[i+j]==0))return 1;while(i<n&&b[i])i++;i++;}return 0;}
static int prop_has_line(const char *b,long n,const char *word){long i=0;int j;while(i<n){j=0;while(word[j]&&i+j<n&&b[i+j]==word[j])j++;if(!word[j]&&(i+j==n||b[i+j]=='\n'||b[i+j]=='\r'))return 1;while(i<n&&b[i]!='\n')i++;i++;}return 0;}
static int adc5_find(char *out,int cap){
 char buf[2048],entry[192],path[512],ofc[256],pc[256],uev[512];unsigned char reg[16],sid[8];long fd;int i;
 fd=sc4(SYS_openat,AT_FDCWD,(long)"/sys/bus/iio/devices",O_RDONLY,0);if(fd<0)return 0;
 for(;;){long n=sc3(SYS_getdents64,fd,(long)buf,sizeof(buf));long pos=0;if(n<=0)break;
  while(pos+19<n){unsigned short reclen=(unsigned short)((unsigned char)buf[pos+16]|((unsigned char)buf[pos+17]<<8));char *name=buf+pos+19;int len=0,p;long cc,pn,rr,sn,un;
   if(reclen<20||pos+reclen>n)break;while(name[len]&&len<(int)sizeof(entry)-1)len++;
   if(len>10&&name[0]=='i'&&name[1]=='i'&&name[2]=='o'&&name[3]==':'){
    for(i=0;i<len;i++)entry[i]=name[i];entry[len]=0;
    p=addstr(path,0,sizeof(path),"/sys/bus/iio/devices/");p=addstr(path,p,sizeof(path),entry);p=addstr(path,p,sizeof(path),"/of_node/compatible");cc=readprop(path,(unsigned char *)ofc,sizeof(ofc));
    p=addstr(path,0,sizeof(path),"/sys/bus/iio/devices/");p=addstr(path,p,sizeof(path),entry);p=addstr(path,p,sizeof(path),"/of_node/reg");rr=readprop(path,reg,sizeof(reg));
    p=addstr(path,0,sizeof(path),"/sys/bus/iio/devices/");p=addstr(path,p,sizeof(path),entry);p=addstr(path,p,sizeof(path),"/of_node/../compatible");pn=readprop(path,(unsigned char *)pc,sizeof(pc));
    p=addstr(path,0,sizeof(path),"/sys/bus/iio/devices/");p=addstr(path,p,sizeof(path),entry);p=addstr(path,p,sizeof(path),"/of_node/../reg");sn=readprop(path,sid,sizeof(sid));
    p=addstr(path,0,sizeof(path),"/sys/bus/iio/devices/");p=addstr(path,p,sizeof(path),entry);p=addstr(path,p,sizeof(path),"/../driver");int driver_link_bound=exists(path);
    p=addstr(path,0,sizeof(path),"/sys/bus/iio/devices/");p=addstr(path,p,sizeof(path),entry);p=addstr(path,p,sizeof(path),"/../uevent");un=readprop(path,(unsigned char *)uev,sizeof(uev));
    if(cc>0&&rr>=4&&pn>0&&sn>=4&&un>0&&prop_has_token(ofc,cc,"qcom,spmi-adc5")&&prop_has_token(pc,pn,"qcom,spmi-pmic")&&prop_has_line(uev,un,"DRIVER=qcom-spmi-adc5")&&prop_has_line(uev,un,"OF_FULLNAME=/soc/qcom,spmi@c440000/qcom,pm8150b@2/vadc@3100")&&prop_be32(reg)==0x3100&&prop_be32(sid)==2&&driver_link_bound&&exists("/sys/bus/platform/drivers/qcom-spmi-adc5")){
     p=addstr(out,0,cap,"/sys/bus/iio/devices/");addstr(out,p,cap,entry);sc3(SYS_close,fd,0,0);return 1;
    }
   }pos+=reclen;
  }
 }sc3(SYS_close,fd,0,0);if(cap)out[0]=0;return 0;
}
static void diag_adc5_nodes(void){
 static const struct {const char *name,*dt,*dev,*meta;} nodes[]={
  {"pm8150@0","/sys/firmware/devicetree/base/soc/qcom,spmi@c440000/qcom,pm8150@0/vadc@3100","/sys/bus/platform/devices/c440000.qcom,spmi:qcom,pm8150@0:vadc@3100","00:ref_gnd:1/1;01:vref_1p25:1/1;06:die_temp:1/1;83:vph_pwr:1/3;85:vcoin:1/3;4c:xo_therm:1/1,R,200;4d:skin_therm:1/1,R,200;4e:pa_therm1:1/1,R,200"},
  {"pm8150b@2","/sys/firmware/devicetree/base/soc/qcom,spmi@c440000/qcom,pm8150b@2/vadc@3100","/sys/bus/platform/devices/c440000.qcom,spmi:qcom,pm8150b@2:vadc@3100","00:ref_gnd:1/1;01:vref_1p25:1/1;06:die_temp:1/1;09:chg_temp:1/1;4b:bat_id:1/1,R,200;0e:smb1390_therm:1/1,200;4e:smb1355_therm:1/1,R,200;50:usb_temp_adc:1/1,R,200;12:board_id_vdata:1/1,R;53:pm8150b_therm1:1/1,R,200;54:pm8150b_therm2:1/1,R,200;83:vph_pwr:1/3;4f:conn_therm:1/1,R,200;99:chg_sbux:1/3;1e:chg_mid:1/6;07:usb_in_i_uv:1/1;08:usb_in_v_div_16:1/16;55:usb_supplementary_temp_adc:1/1,R"},
  {"pm8150l@4","/sys/firmware/devicetree/base/soc/qcom,spmi@c440000/qcom,pm8150l@4/vadc@3100","/sys/bus/platform/devices/c440000.qcom,spmi:qcom,pm8150l@4:vadc@3100","00:ref_gnd:1/1;01:vref_1p25:1/1;06:die_temp:1/1;12:board_id_vdata:1/1,R;54:pm8150l_therm1:1/1,R,200;83:vph_pwr:1/3;4d:camera_flash_therm:1/1,R,200;4e:skin_msm_therm:1/1,R,200;4f:pa_therm2:1/1,R,200"}};
 char line[900],meta[1500],path[512];int i,p,q;
 for(i=0;i<3;i++){line[0]=0;p=addstr(line,0,sizeof(line),"FX3DIAG: ADC5-NODE name=");p=addstr(line,p,sizeof(line),nodes[i].name);
  q=addstr(path,0,sizeof(path),nodes[i].dt);q=addstr(path,q,sizeof(path),"/compatible");p=addfile(line,p,sizeof(line)," compatible=",path,1);
  q=addstr(path,0,sizeof(path),nodes[i].dt);q=addstr(path,q,sizeof(path),"/status");p=addfile(line,p,sizeof(line)," status=",path,0);
  q=addstr(path,0,sizeof(path),nodes[i].dt);q=addstr(path,q,sizeof(path),"/reg");p=addfile(line,p,sizeof(line)," reg_hex=",path,2);
  q=addstr(path,0,sizeof(path),nodes[i].dt);q=addstr(path,q,sizeof(path),"/../compatible");p=addfile(line,p,sizeof(line)," parent_compatible=",path,1);
  q=addstr(path,0,sizeof(path),nodes[i].dt);q=addstr(path,q,sizeof(path),"/../reg");p=addfile(line,p,sizeof(line)," parent_reg_hex=",path,2);
  q=addstr(path,0,sizeof(path),nodes[i].dev);q=addstr(path,q,sizeof(path),"/driver");p=addstr(line,p,sizeof(line)," driver_bound=");p=addstr(line,p,sizeof(line),exists(path)?"1":"0");
  q=addstr(path,0,sizeof(path),nodes[i].dev);q=addstr(path,q,sizeof(path),"/uevent");p=addfile(line,p,sizeof(line)," driver_uevent=",path,0);
  if(p<sizeof(line)-2){line[p++]='\n';line[p]=0;}klog(line);
  meta[0]=0;p=addstr(meta,0,sizeof(meta),"FX3DIAG: ADC5-CHANNEL-REFERENCE-STATIC name=");p=addstr(meta,p,sizeof(meta),nodes[i].name);p=addstr(meta,p,sizeof(meta)," reg_label_ratio_flags=");p=addstr(meta,p,sizeof(meta),nodes[i].meta);if(p<sizeof(meta)-2){meta[p++]='\n';meta[p]=0;}klog(meta);
 }
}
static int rtc_alarmtimer_selected(char *path,int cap){
	char buf[2048],entry[192],base[512];long fd;fd=sc4(SYS_openat,AT_FDCWD,(long)"/sys/bus/platform/devices",O_RDONLY,0);if(fd<0){if(cap)path[0]=0;return 0;}
	for(;;){long n=sc3(SYS_getdents64,fd,(long)buf,sizeof(buf));long pos=0;if(n<=0)break;
		while(pos+19<n){unsigned short reclen=(unsigned short)((unsigned char)buf[pos+16]|((unsigned char)buf[pos+17]<<8));char *name=buf+pos+19;int len=0,p;
			if(reclen<20||pos+reclen>n)break;while(name[len]&&len<(int)sizeof(entry)-1)len++;
			if(len>10&&name[0]=='a'&&name[1]=='l'&&name[2]=='a'&&name[3]=='r'&&name[4]=='m'&&name[5]=='t'&&name[6]=='i'&&name[7]=='m'&&name[8]=='e'&&name[9]=='r'&&name[10]=='.'){
				int i;for(i=0;i<len;i++)entry[i]=name[i];entry[len]=0;
				p=addstr(base,0,sizeof(base),"/sys/bus/platform/devices/");p=addstr(base,p,sizeof(base),entry);
				p=addstr(path,0,cap,base);p=addstr(path,p,cap,"/driver");
				if(exists(path)){p=addstr(path,0,cap,base);sc3(SYS_close,fd,0,0);return 1;}
			}
			pos+=reclen;
		}
	}
	sc3(SYS_close,fd,0,0);if(cap)path[0]=0;return 0;
}
static void diag_rtc_adc(void){
	char line[1500],path[512],rtcdev[256],adcdev[512];int p,q,alarm,adc;
	line[0]=0;p=addstr(line,0,sizeof(line),"FX3DIAG: RTC-LIVE rtc0_present=");p=addstr(line,p,sizeof(line),exists("/sys/class/rtc/rtc0/name")?"1":"0");
	p=addfile(line,p,sizeof(line)," name=","/sys/class/rtc/rtc0/name",0);
	p=addfile(line,p,sizeof(line)," compatible=","/sys/class/rtc/rtc0/device/of_node/compatible",1);
	p=addstr(line,p,sizeof(line)," driver_bound=");p=addstr(line,p,sizeof(line),exists("/sys/class/rtc/rtc0/device/driver")?"1":"0");
	p=addfile(line,p,sizeof(line)," modalias=","/sys/class/rtc/rtc0/device/modalias",0);
	p=addfile(line,p,sizeof(line)," wakeup=","/sys/class/rtc/rtc0/device/power/wakeup",0);
	alarm=rtc_alarmtimer_selected(rtcdev,sizeof(rtcdev));
	p=addstr(line,p,sizeof(line)," alarmtimer_driver_bound=");p=addstr(line,p,sizeof(line),alarm?"1":"0");
	if(alarm){p=addstr(line,p,sizeof(line)," alarmtimer_selected_device=");p=addstr(line,p,sizeof(line),rtcdev);}
	if(p<sizeof(line)-2){line[p++]='\n';line[p]=0;}klog(line);
	adc=adc5_find(adcdev,sizeof(adcdev));line[0]=0;p=addstr(line,0,sizeof(line),"FX3DIAG: ADC5-LIVE provider_iio_bound=");p=addstr(line,p,sizeof(line),adc?"1":"0");
	p=addfile(line,p,sizeof(line)," smb5_io_channel_names=","/sys/firmware/devicetree/base/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,qpnp-smb5/io-channel-names",1);
	p=addstr(line,p,sizeof(line)," required_channels_reference=mid_voltage,usb_in_current,sbux_res,vph_voltage,chg_temp");
	if(adc){
		q=addstr(path,0,sizeof(path),adcdev);q=addstr(path,q,sizeof(path),"/name");p=addfile(line,p,sizeof(line)," iio_name=",path,0);
		p=addstr(line,p,sizeof(line)," provider_device=");p=addstr(line,p,sizeof(line),adcdev);
		q=addstr(path,0,sizeof(path),adcdev);q=addstr(path,q,sizeof(path),"/of_node/compatible");p=addfile(line,p,sizeof(line)," provider_compatible=",path,1);
		q=addstr(path,0,sizeof(path),adcdev);q=addstr(path,q,sizeof(path),"/../driver");p=addstr(line,p,sizeof(line)," provider_driver_bound=");p=addstr(line,p,sizeof(line),exists(path)?"1":"0");
		p=append_adc_channel_attrs(line,p,sizeof(line),adcdev);
	}
	if(p<sizeof(line)-2){line[p++]='\n';line[p]=0;}klog(line);
}


static void diag_tlmm_reserved_ranges_live(void){
 char line[512];int p=0;line[0]=0;
 p=addstr(line,p,sizeof(line),"FX3DIAG: TLMM-RESERVED-RANGES-LIVE source=sysfs gpio-reserved-ranges_hex=");
 p=addfile(line,p,sizeof(line),"","/sys/firmware/devicetree/base/soc/pinctrl@f000000/gpio-reserved-ranges",2);
 if(p<sizeof(line)-2){line[p++]='\n';line[p]=0;}klog(line);
}
#define SYS_readlinkat 78
static int read_text_value(const char *path,char *out,int cap){
	long fd=sc4(SYS_openat,AT_FDCWD,(long)path,O_RDONLY,0);long n;int i,j=0;
	if(fd<0)return -1;n=sc3(SYS_read,fd,(long)db,255);sc3(SYS_close,fd,0,0);
	if(n<0)return -2;if(n==0)return 0;if(n>255)n=255;
	for(i=0;i<n&&j<cap-1;i++){unsigned char c=(unsigned char)db[i];if(!c)break;if(c=='\n'||c=='\r')continue;if(c>=32&&c<127)out[j++]=c;else out[j++]='?';}
	while(j>0&&out[j-1]==' ')j--;out[j]=0;return j?1:0;
}
static int read_link_value(const char *path,char *out,int cap){
	long n=sc4(SYS_readlinkat,AT_FDCWD,(long)path,(long)out,cap-1);if(n<0)return -1;if(n==0)return 0;if(n>=cap)n=cap-1;out[n]=0;return 1;
}
static void diag_hsphy_live(void){
	char line[1800];int p=0;
	line[0]=0;p=addstr(line,p,sizeof(line),"FX3DIAG: HSPHY-DT-LIVE node=/soc/hsphy@88e3000 compatible=");
	p=addfile(line,p,sizeof(line),"","/sys/firmware/devicetree/base/soc/hsphy@88e3000/compatible",1);
	p=addfile(line,p,sizeof(line)," status=","/sys/firmware/devicetree/base/soc/hsphy@88e3000/status",0);
	p=addfile(line,p,sizeof(line)," reg_hex=","/sys/firmware/devicetree/base/soc/hsphy@88e3000/reg",2);
	p=addfile(line,p,sizeof(line)," clock_names=","/sys/firmware/devicetree/base/soc/hsphy@88e3000/clock-names",1);
	p=addfile(line,p,sizeof(line)," clocks_hex=","/sys/firmware/devicetree/base/soc/hsphy@88e3000/clocks",2);
	p=addfile(line,p,sizeof(line)," reset_names=","/sys/firmware/devicetree/base/soc/hsphy@88e3000/reset-names",1);
	p=addfile(line,p,sizeof(line)," resets_hex=","/sys/firmware/devicetree/base/soc/hsphy@88e3000/resets",2);
	p=addfile(line,p,sizeof(line)," vdd_supply_phandle_hex=","/sys/firmware/devicetree/base/soc/hsphy@88e3000/vdd-supply",2);
	p=addfile(line,p,sizeof(line)," vdda18_supply_phandle_hex=","/sys/firmware/devicetree/base/soc/hsphy@88e3000/vdda18-supply",2);
	p=addfile(line,p,sizeof(line)," vdda33_supply_phandle_hex=","/sys/firmware/devicetree/base/soc/hsphy@88e3000/vdda33-supply",2);
	if(p<sizeof(line)-2){line[p++]='\n';line[p]=0;}klog(line);
	line[0]=0;p=addstr(line,p,sizeof(line),"FX3DIAG: HSPHY-LIVE device=88e3000.hsphy compatible=");
	p=addfile(line,p,sizeof(line),"","/sys/bus/platform/devices/88e3000.hsphy/of_node/compatible",1);
	p=addfile(line,p,sizeof(line)," status=","/sys/bus/platform/devices/88e3000.hsphy/of_node/status",0);
	p=addfile(line,p,sizeof(line)," modalias=","/sys/bus/platform/devices/88e3000.hsphy/modalias",0);
	p=addfile(line,p,sizeof(line)," uevent=","/sys/bus/platform/devices/88e3000.hsphy/uevent",0);
	p=addstr(line,p,sizeof(line)," driver_bound=");p=addstr(line,p,sizeof(line),exists("/sys/bus/platform/devices/88e3000.hsphy/driver")?"1":"0");
	p=addstr(line,p,sizeof(line)," driver_registered=");p=addstr(line,p,sizeof(line),exists("/sys/bus/platform/drivers/msm-usb-hsphy")?"1":"0");
	if(p<sizeof(line)-2){line[p++]='\n';line[p]=0;}klog(line);
}
static void diag_dpdm_regulator(void){
	char dent[4096],path[320],attr[256],link[256],line[1200];long fd;int found=0,scan=1,name_errors=0;
	fd=sc4(SYS_openat,AT_FDCWD,(long)"/sys/class/regulator",O_RDONLY,0);
	if(fd<0){klog("FX3DIAG: HSPHY-DPDM-REG class_scan=OPENFAIL object=UNKNOWN\n");return;}
	for(;;){long n=sc3(SYS_getdents64,fd,(long)dent,sizeof(dent)),pos=0;if(n<0){scan=0;break;}if(n==0)break;
		while(pos+19<n){unsigned short reclen=(unsigned short)((unsigned char)dent[pos+16]|((unsigned char)dent[pos+17]<<8));char *name=dent+pos+19;int i,j=0,rc;
			if(reclen<20||pos+reclen>n){scan=0;break;}
			if(name[0]=='r'&&name[1]=='e'&&name[2]=='g'&&name[3]=='u'&&name[4]=='l'&&name[5]=='a'&&name[6]=='t'&&name[7]=='o'&&name[8]=='r'&&name[9]=='.'){
				while(name[j]&&j<100)j++;path[0]=0;for(i=0;i<j;i++)path[i]=name[i];path[j]=0;
				{char q[320];int k=0;const char *pre="/sys/class/regulator/";while(pre[k]){q[k]=pre[k];k++;}for(i=0;i<j&&k<300;i++)q[k++]=name[i];q[k]=0;
					int x=k;const char *suf="/name";for(i=0;suf[i];i++)q[x++]=suf[i];q[x]=0;rc=read_text_value(q,attr,sizeof(attr));if(rc<0)name_errors++;
					if(rc==1&&attr[0]=='h'&&attr[1]=='s'&&attr[2]=='p'&&attr[3]=='h'&&attr[4]=='y'&&attr[5]=='@'&&attr[6]=='8'&&attr[7]=='8'&&attr[8]=='e'&&attr[9]=='3'&&attr[10]=='0'&&attr[11]=='0'&&attr[12]=='0'){
						found=1;line[0]=0;int p=0;p=addstr(line,p,sizeof(line),"FX3DIAG: HSPHY-DPDM-REG class_scan=OK object=");p=addstr(line,p,sizeof(line),path);p=addstr(line,p,sizeof(line)," name=");p=addstr(line,p,sizeof(line),attr);p=addstr(line,p,sizeof(line)," name_read=OK of_node=");
						{int z=k;const char *s="/of_node";for(i=0;s[i];i++)q[z++]=s[i];q[z]=0;}x=read_link_value(q,link,sizeof(link));if(x==1)p=addstr(line,p,sizeof(line),link);else p=addstr(line,p,sizeof(line),x==0?"<empty>":"<readlink-fail>");p=addstr(line,p,sizeof(line),x==1?" of_node_read=OK":" of_node_read=FAIL");
						{int z=k;const char *s="/device";for(i=0;s[i];i++)q[z++]=s[i];q[z]=0;}x=read_link_value(q,link,sizeof(link));p=addstr(line,p,sizeof(line)," parent_device=");if(x==1)p=addstr(line,p,sizeof(line),link);else p=addstr(line,p,sizeof(line),x==0?"<empty>":"<readlink-fail>");p=addstr(line,p,sizeof(line),x==1?" parent_read=OK":" parent_read=FAIL");
						p=addstr(line,p,sizeof(line)," parent_driver_bound=");p=addstr(line,p,sizeof(line),exists("/sys/bus/platform/devices/88e3000.hsphy/driver")?"1":"0");if(p<sizeof(line)-2){line[p++]='\n';line[p]=0;}klog(line);
					}
				}
			}
			pos+=reclen;
		}
		if(!scan)break;
	}
	sc3(SYS_close,fd,0,0);
	if(!found){if(!scan)klog("FX3DIAG: HSPHY-DPDM-REG class_scan=READFAIL object=UNKNOWN\n");else if(name_errors)klog("FX3DIAG: HSPHY-DPDM-REG class_scan=OK object=UNKNOWN name_read=FAIL\n");else klog("FX3DIAG: HSPHY-DPDM-REG class_scan=OK object=NOT-FOUND name_read=OK no_match=1\n");}
}

static int str_eq(const char *a,const char *b){int i=0;while(a[i]&&b[i]&&a[i]==b[i])i++;return !a[i]&&!b[i];}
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

/* D3 configfs ACM gadget helpers.  These use raw aarch64 syscalls only;
 * every configfs operation is reported as FX3DIAG: GADGET step=<name> rc=<n>. */
#define SYS_mkdirat 34
#define SYS_symlinkat 36
#define GADGET_O_WRONLY 1
#define GADGET_EEXIST 17
#define GADGET_EBUSY 16
#define GADGET_ROOT "/sys/kernel/config/usb_gadget/g1"

static int gadget_cstr_len(const char *s){int n=0;while(s[n])n++;return n;}

static void gadget_log_step(const char *step,long rc){
	char line[240],nb[24];int p=0;
	num2str(rc,nb);
	p=addstr(line,p,sizeof(line),"FX3DIAG: GADGET step=");
	p=addstr(line,p,sizeof(line),step);
	p=addstr(line,p,sizeof(line)," rc=");
	p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line),"\n");
	klog(line);
}

static long gadget_write_raw(const char *path,const char *value){
	long fd,n;int len;
	fd=sc4(SYS_openat,AT_FDCWD,(long)path,GADGET_O_WRONLY,0);
	if(fd<0)return fd;
	len=gadget_cstr_len(value);
	n=sc3(SYS_write,fd,(long)value,len);
	sc3(SYS_close,fd,0,0);
	return n;
}

static int gadget_write_step(const char *step,const char *path,const char *value){
	long rc=gadget_write_raw(path,value);
	gadget_log_step(step,rc);
	return rc==gadget_cstr_len(value);
}

static int gadget_mkdir_step(const char *step,const char *path){
	long rc=sc3(SYS_mkdirat,AT_FDCWD,(long)path,0755);
	gadget_log_step(step,rc);
	return rc==0||rc==-GADGET_EEXIST;
}

static int gadget_symlink_step(const char *step,const char *target,const char *linkpath){
	long rc=sc3(SYS_symlinkat,(long)target,AT_FDCWD,(long)linkpath);
	gadget_log_step(step,rc);
	return rc==0||rc==-GADGET_EEXIST;
}

static int gadget_mount_configfs(void){
	long rc;
	if(exists("/sys/kernel/config/usb_gadget")){
		gadget_log_step("mount_configfs",0);
		gadget_log_step("verify_configfs",0);
		return 1;
	}
	rc=sc5(SYS_mount,(long)"configfs",(long)"/sys/kernel/config",(long)"configfs",0,0);
	gadget_log_step("mount_configfs",rc);
	if(rc<0&&rc!=-GADGET_EBUSY)return 0;
	if(exists("/sys/kernel/config/usb_gadget")){
		gadget_log_step("verify_configfs",0);
		return 1;
	}
	gadget_log_step("verify_configfs",-2);
	return 0;
}

static int gadget_verify_udc(void){
	char udc[80];
	int rr=read_text_value(GADGET_ROOT "/UDC",udc,sizeof(udc));
	if(rr==1&&str_eq(udc,"a600000.dwc3")){
		gadget_log_step("verify_UDC",0);
		return 1;
	}
	gadget_log_step("verify_UDC",-2);
	return 0;
}


/* PM8150 SDAM persistent marker.  QG uses 0x40..0xBD; 0xBE/0xBF are free.
 * Reads the previous marker, prints it, then writes magic/counter. */
#define FX3_SYS_lseek 62
#define FX3_O_RDWR 2
static void diag_sdam_rw(void){
	static const char *paths[] = {
		"/sys/bus/nvmem/devices/spmi_sdam0/nvmem",
		"/sys/bus/nvmem/devices/spmi_sdam/nvmem",
	};
	unsigned char tail[16], m[2], w[2];
	char line[320], nb[24];
	int i, k, p = 0;
	long fd = -1, n;
	for (k = 0; k < 2; k++) {
		fd = sc4(SYS_openat, AT_FDCWD, (long)paths[k], FX3_O_RDWR, 0);
		if (fd >= 0)
			break;
	}
	if (fd < 0) {
		klog("FX3SDAM: open-failed\n");
		return;
	}
	sc4(FX3_SYS_lseek, fd, 0x70, 0, 0);
	n = sc3(SYS_read, fd, (long)tail, sizeof(tail));
	p = addstr(line, p, sizeof(line), "FX3SDAM: tail_rc=");
	num2str(n, nb); p = addstr(line, p, sizeof(line), nb);
	p = addstr(line, p, sizeof(line), " tail=");
	for (i = 0; i < (int)sizeof(tail) && i < n; i++) {
		const char *hex = "0123456789abcdef";
		line[p++] = hex[(tail[i] >> 4) & 0xf];
		line[p++] = hex[tail[i] & 0xf];
	}
	line[p++] = '\n'; line[p] = 0; klog(line);

	sc4(FX3_SYS_lseek, fd, 0x7f, 0, 0);
	n = sc3(SYS_read, fd, (long)m, 1);
	p = 0;
	p = addstr(line, p, sizeof(line), "FX3SDAM: prev_rc=");
	num2str(n, nb); p = addstr(line, p, sizeof(line), nb);
	p = addstr(line, p, sizeof(line), " prev=");
	for (i = 0; i < 1; i++) {
		const char *hex = "0123456789abcdef";
		line[p++] = hex[(m[i] >> 4) & 0xf];
		line[p++] = hex[m[i] & 0xf];
	}
	line[p++] = '\n'; line[p] = 0; klog(line);

	w[0] = 0xA5;
	sc4(FX3_SYS_lseek, fd, 0x7f, 0, 0);
	n = sc3(SYS_write, fd, (long)w, 1);
	p = 0;
	p = addstr(line, p, sizeof(line), "FX3SDAM: write_rc=");
	num2str(n, nb); p = addstr(line, p, sizeof(line), nb);
	p = addstr(line, p, sizeof(line), " wrote=");
	for (i = 0; i < 1; i++) {
		const char *hex = "0123456789abcdef";
		line[p++] = hex[(w[i] >> 4) & 0xf];
		line[p++] = hex[w[i] & 0xf];
	}
	line[p++] = '\n'; line[p] = 0; klog(line);

	sc4(FX3_SYS_lseek, fd, 0x7f, 0, 0);
	n = sc3(SYS_read, fd, (long)m, 1);
	p = 0;
	p = addstr(line, p, sizeof(line), "FX3SDAM: readback_rc=");
	num2str(n, nb); p = addstr(line, p, sizeof(line), nb);
	p = addstr(line, p, sizeof(line), " readback=");
	for (i = 0; i < 1; i++) {
		const char *hex = "0123456789abcdef";
		line[p++] = hex[(m[i] >> 4) & 0xf];
		line[p++] = hex[m[i] & 0xf];
	}
	line[p++] = '\n'; line[p] = 0; klog(line);
	sc3(SYS_close, fd, 0, 0);
}
static void configure_acm_gadget(void){
	int ok=1,bind_ok;
	if(!gadget_mount_configfs())ok=0;
	if(!gadget_mkdir_step("mkdir_g1",GADGET_ROOT))ok=0;
	if(!gadget_write_step("write_idVendor",GADGET_ROOT "/idVendor","0x1d6b\n"))ok=0;
	if(!gadget_write_step("write_idProduct",GADGET_ROOT "/idProduct","0x0104\n"))ok=0;
	if(!gadget_write_step("write_bcdDevice",GADGET_ROOT "/bcdDevice","0x0100\n"))ok=0;
	if(!gadget_write_step("write_bcdUSB",GADGET_ROOT "/bcdUSB","0x0200\n"))ok=0;
	if(!gadget_mkdir_step("mkdir_strings_0x409",GADGET_ROOT "/strings/0x409"))ok=0;
	if(!gadget_write_step("write_serialnumber",GADGET_ROOT "/strings/0x409/serialnumber","fx3d3acm0001\n"))ok=0;
	if(!gadget_write_step("write_manufacturer",GADGET_ROOT "/strings/0x409/manufacturer","Linux\n"))ok=0;
	if(!gadget_write_step("write_product",GADGET_ROOT "/strings/0x409/product","FX3 D3 ACM Gadget\n"))ok=0;
	if(!gadget_mkdir_step("mkdir_configs_c1",GADGET_ROOT "/configs/c.1"))ok=0;
	if(!gadget_write_step("write_MaxPower",GADGET_ROOT "/configs/c.1/MaxPower","250\n"))ok=0;
	if(!gadget_mkdir_step("mkdir_functions_acm_usb0",GADGET_ROOT "/functions/acm.usb0"))ok=0;
	if(!gadget_symlink_step("symlink_acm_usb0",GADGET_ROOT "/functions/acm.usb0",GADGET_ROOT "/configs/c.1/acm.usb0"))ok=0;
	bind_ok=gadget_write_step("write_UDC",GADGET_ROOT "/UDC","a600000.dwc3\n");
	nsleep(6);
	if(!gadget_verify_udc())ok=0;
	if(ok&&bind_ok)klog("FX3DIAG: GADGET result=BOUND\n");
	else klog("FX3DIAG: GADGET result=FAIL\n");
}

/* ===== phase2 ADB: protocol core (I/O agnostic) ===== */
/* Phase2 ADB protocol core.
 *
 * No libc, no syscalls, no global state: the same translation unit is
 * compiled into the freestanding aarch64 init and into the x86-64 host
 * protocol test (test_adb_core.c).  All I/O and command execution are
 * supplied through struct adb_io.
 *
 * Wire format (little endian, 24-byte header):
 *   command, arg0, arg1, data_length, data_check(crc32), magic(=~command)
 *
 * Verified against the kernel's FFS endpoint ordering: ep1 is the first
 * endpoint descriptor (0x81 IN), ep2 the second (0x02 OUT).
 */

#define ADB_CNXN 0x4e584e43u
#define ADB_AUTH 0x48545541u
#define ADB_OPEN 0x4e45504fu
#define ADB_OKAY 0x59414b4fu
#define ADB_CLSE 0x45534c43u
#define ADB_WRTE 0x45545257u

#define ADB_VERSION 0x01000000u
#define ADB_MAXDATA 4096
#define ADB_MAX_STREAMS 8
#define ADB_TX_MAX (24 + ADB_MAXDATA)
#define ADB_OUT_MAX 3000
#define ADB_LINE_MAX 192

struct adb_io {
	void *ctx;
	/* Write one complete wire packet; returns 0 on success, <0 on error. */
	int (*write)(void *ctx, const unsigned char *buf, int len);
	/* Free-form diagnostic line; value is printed as an unsigned decimal. */
	void (*log)(void *ctx, const char *msg, unsigned int value);
	/* Run a shell command.  Returns bytes written to out (>=0), or -1 to
	 * request that the ADB window end immediately. */
	int (*exec)(void *ctx, const char *cmd, int clen, char *out, int cap);
};

struct adb_stream {
	unsigned int dev_id;
	unsigned int host_id;
	unsigned char used;
	unsigned char interactive;
};

struct adb_ctx {
	struct adb_io *io;
	unsigned int next_id;
	unsigned int saw_cnxn;
	unsigned int want_exit;
	struct adb_stream streams[ADB_MAX_STREAMS];
	unsigned char tx[ADB_TX_MAX];
	char line[ADB_LINE_MAX];
	int line_len;
	int line_idx;
};

static unsigned int adb_get32(const unsigned char *p)
{
	return (unsigned int)p[0] | ((unsigned int)p[1] << 8) |
	       ((unsigned int)p[2] << 16) | ((unsigned int)p[3] << 24);
}

static void adb_put32(unsigned char *p, unsigned int v)
{
	p[0] = (unsigned char)(v & 0xff);
	p[1] = (unsigned char)((v >> 8) & 0xff);
	p[2] = (unsigned char)((v >> 16) & 0xff);
	p[3] = (unsigned char)((v >> 24) & 0xff);
}

/* Standard IEEE CRC-32 (poly 0xedb88320, init/xorout 0xffffffff), the same
 * checksum adb uses.  Bitwise so no table and no libc are needed. */
static unsigned int adb_crc32(const unsigned char *p, int n)
{
	unsigned int crc = 0xffffffffu;
	int i, k;

	for (i = 0; i < n; i++) {
		crc ^= p[i];
		for (k = 0; k < 8; k++)
			crc = (crc >> 1) ^ (0xedb88320u & (0u - (crc & 1u)));
	}
	return crc ^ 0xffffffffu;
}

static int adb_prefix(const char *s, int n, const char *p)
{
	int i = 0;

	while (p[i]) {
		if (i >= n || s[i] != p[i])
			return 0;
		i++;
	}
	return 1;
}

static void adb_init(struct adb_ctx *c, struct adb_io *io)
{
	int i;

	c->io = io;
	c->next_id = 1;
	c->saw_cnxn = 0;
	c->want_exit = 0;
	c->line_len = 0;
	c->line_idx = -1;
	for (i = 0; i < ADB_MAX_STREAMS; i++) {
		c->streams[i].dev_id = 0;
		c->streams[i].host_id = 0;
		c->streams[i].used = 0;
		c->streams[i].interactive = 0;
	}
}

static int adb_send(struct adb_ctx *c, unsigned int cmd, unsigned int a0,
		    unsigned int a1, const char *data, int len)
{
	unsigned char *b = c->tx;
	int i;

	if (len < 0 || len > ADB_MAXDATA)
		return -1;
	adb_put32(b + 0, cmd);
	adb_put32(b + 4, a0);
	adb_put32(b + 8, a1);
	adb_put32(b + 12, (unsigned int)len);
	adb_put32(b + 16, adb_crc32((const unsigned char *)data, len));
	adb_put32(b + 20, cmd ^ 0xffffffffu);
	for (i = 0; i < len; i++)
		b[24 + i] = (unsigned char)data[i];
	if (c->io->write(c->io->ctx, b, 24) < 0)
		return -1;
	if (len == 0)
		return 0;
	return c->io->write(c->io->ctx, b + 24, len);
}

static int adb_find(struct adb_ctx *c, unsigned int dev_id)
{
	int i;

	for (i = 0; i < ADB_MAX_STREAMS; i++)
		if (c->streams[i].used && c->streams[i].dev_id == dev_id)
			return i;
	return -1;
}

/* A new CNXN means a new transport session (possibly a host reconnect after
 * a USB reset).  Drop any streams left from the previous session. */
static void adb_reset_streams(struct adb_ctx *c)
{
	int i;

	for (i = 0; i < ADB_MAX_STREAMS; i++) {
		c->streams[i].used = 0;
		c->streams[i].interactive = 0;
		c->streams[i].dev_id = 0;
		c->streams[i].host_id = 0;
	}
	c->next_id = 1;
	c->line_len = 0;
	c->line_idx = -1;
}

static int adb_alloc(struct adb_ctx *c, unsigned int host_id)
{
	int i;

	for (i = 0; i < ADB_MAX_STREAMS; i++) {
		if (!c->streams[i].used) {
			c->streams[i].used = 1;
			c->streams[i].interactive = 0;
			c->streams[i].host_id = host_id;
			c->streams[i].dev_id = c->next_id++;
			if (c->next_id == 0)
				c->next_id = 1;
			return i;
		}
	}
	return -1;
}

/* Run one command on stream idx.  close_after=1 sends CLSE and releases the
 * stream (one-shot shell:cmd); close_after=0 keeps an interactive stream. */
static void adb_run(struct adb_ctx *c, int idx, const char *cmd, int clen,
		    int close_after)
{
	static char out[ADB_OUT_MAX];
	struct adb_stream *s = &c->streams[idx];
	int n;

	n = c->io->exec(c->io->ctx, cmd, clen, out, (int)sizeof(out));
	if (n < 0) {
		c->want_exit = 1;
		n = 0;
	}
	if (n > ADB_MAXDATA - 24)
		n = ADB_MAXDATA - 24;
	if (n > 0)
		adb_send(c, ADB_WRTE, s->dev_id, s->host_id, out, n);
	if (close_after) {
		adb_send(c, ADB_CLSE, s->dev_id, s->host_id, 0, 0);
		s->used = 0;
		if (c->line_idx == idx)
			c->line_idx = -1;
	}
	if (phase2_reboot_pending) {
		phase2_reboot_pending = 0;
		phase2_direct_reboot();
	}
}

static void adb_interactive_input(struct adb_ctx *c, int idx,
				  const char *data, int len)
{
	int i;

	for (i = 0; i < len; i++) {
		char ch = data[i];

		if (ch == '\n' || ch == '\r') {
			int n = c->line_len;

			c->line_len = 0;
			if (n > 0) {
				/* "exit" closes the interactive stream. */
				if (n == 4 && c->line[0] == 'e' &&
				    c->line[1] == 'x' && c->line[2] == 'i' &&
				    c->line[3] == 't') {
					struct adb_stream *s = &c->streams[idx];

					adb_send(c, ADB_CLSE, s->dev_id,
						 s->host_id, 0, 0);
					s->used = 0;
					c->line_idx = -1;
					return;
				}
				adb_run(c, idx, c->line, n, 0);
				if (c->want_exit)
					return;
			}
			continue;
		}
		if (ch == 8 || ch == 127) {
			if (c->line_len > 0)
				c->line_len--;
			continue;
		}
		if (ch == '\t')
			ch = ' ';
		if (ch >= 32 && ch < 127 && c->line_len < ADB_LINE_MAX - 1)
			c->line[c->line_len++] = ch;
	}
}

static void adb_open(struct adb_ctx *c, unsigned int host_id,
		     const char *svc, int slen)
{
	int idx;
	int is_shell = adb_prefix(svc, slen, "shell:");
	int is_exec = adb_prefix(svc, slen, "exec:");

	if (!is_shell && !is_exec) {
		/* Refuse with CLSE(0, host-id) per protocol.txt. */
		adb_send(c, ADB_CLSE, 0, host_id, 0, 0);
		c->io->log(c->io->ctx, "refused_service", (unsigned int)slen);
		return;
	}
	idx = adb_alloc(c, host_id);
	if (idx < 0) {
		adb_send(c, ADB_CLSE, 0, host_id, 0, 0);
		c->io->log(c->io->ctx, "no_stream_slot", 0);
		return;
	}
	adb_send(c, ADB_OKAY, c->streams[idx].dev_id, host_id, 0, 0);
	{
		const char *cmd = svc + 6;
		int clen = slen - 6;

		/* The on-wire service is NUL terminated; clamp at the NUL. */
		{
			int k = 0;

			while (k < clen && cmd[k])
				k++;
			clen = k;
		}
		if (clen <= 0) {
			c->streams[idx].interactive = 1;
			c->line_len = 0;
			c->line_idx = idx;
			c->io->log(c->io->ctx, "shell_interactive", host_id);
		} else {
			c->io->log(c->io->ctx, "shell_cmd", (unsigned int)clen);
			adb_run(c, idx, cmd, clen, 1);
		}
	}
}

static void adb_feed(struct adb_ctx *c, const unsigned char *p, int n)
{
	unsigned int cmd, a0, a1, dl, check, magic;
	const char *data = (const char *)(p + 24);

	if (n < 24)
		return;
	cmd = adb_get32(p + 0);
	a0 = adb_get32(p + 4);
	a1 = adb_get32(p + 8);
	dl = adb_get32(p + 12);
	check = adb_get32(p + 16);
	magic = adb_get32(p + 20);
	(void)check;

	if (magic != (cmd ^ 0xffffffffu)) {
		c->io->log(c->io->ctx, "bad_magic", cmd);
		return;
	}
	if (dl > ADB_MAXDATA || (int)dl + 24 != n) {
		c->io->log(c->io->ctx, "bad_length", dl);
		return;
	}

	switch (cmd) {
	case ADB_CNXN:
		c->io->log(c->io->ctx, "cnxn_version", a0);
		c->io->log(c->io->ctx, "cnxn_maxdata", a1);
		c->saw_cnxn = 1;
		adb_reset_streams(c);
		/* No features on purpose: the host then uses the legacy
		 * "shell:<cmd>" service instead of shell protocol v2. */
		adb_send(c, ADB_CNXN, ADB_VERSION, ADB_MAXDATA, "device::", 9);
		break;

	case ADB_OPEN:
		c->io->log(c->io->ctx, "open_host_id", a0);
		adb_open(c, a0, data, (int)dl);
		break;

	case ADB_WRTE: {
		int idx = adb_find(c, a1);

		if (idx < 0) {
			c->io->log(c->io->ctx, "wrte_unknown_id", a1);
			break;
		}
		adb_send(c, ADB_OKAY, c->streams[idx].dev_id,
			 c->streams[idx].host_id, 0, 0);
		if (c->streams[idx].interactive)
			adb_interactive_input(c, idx, data, (int)dl);
		else
			c->io->log(c->io->ctx, "wrte_ignored", dl);
		break;
	}

	case ADB_CLSE: {
		int idx = adb_find(c, a1);

		if (idx >= 0) {
			struct adb_stream *s = &c->streams[idx];

			/* Echo CLSE once so a host-initiated Close() completes. */
			adb_send(c, ADB_CLSE, s->dev_id, s->host_id, 0, 0);
			s->used = 0;
			if (c->line_idx == idx)
				c->line_idx = -1;
		}
		break;
	}

	case ADB_OKAY:
		break;

	case ADB_AUTH:
		c->io->log(c->io->ctx, "auth_ignored", a0);
		break;

	default:
		c->io->log(c->io->ctx, "unknown_command", cmd);
		break;
	}
}

/* ===== phase2 ADB: FunctionFS gadget + server ===== */
/* Phase2 ADB device glue: FunctionFS gadget + ADB server over ep1/ep2.
 *
 * This fragment is inserted into the S2 freestanding init after
 * configure_acm_gadget(), so it may use the init helpers defined earlier
 * (klog, addstr, num2str, exists, nsleep, sc3/sc4/sc5, read_text_value,
 * str_eq, gadget_mount_configfs, GADGET_ROOT, SYS_mkdirat, SYS_symlinkat).
 *
 * Facts this code depends on (all confirmed in the S2 kernel):
 *  - CONFIG_USB_F_FS=y and CONFIG_USB_CONFIGFS_F_FS=y are built in, so
 *    mount -t functionfs and configfs "functions/ffs.<name>" exist.
 *  - f_fs assigns ep1 to the first endpoint descriptor (0x81 IN) and ep2
 *    to the second (0x02 OUT).
 *  - f_fs reaches FFS_ACTIVE only after BOTH descriptors and strings were
 *    written to ep0; only then are /dev/usb-ffs/<name>/epN created.
 *  - The 5.15 strings format is the modern one: header (magic 2, length,
 *    str_count, lang_count), then per language a le16 lang id followed by
 *    NUL-terminated UTF-8 strings (see include/uapi/linux/usb/functionfs.h).
 */

#ifndef SYS_unlinkat
#define SYS_unlinkat 35
#endif
#ifndef SYS_umount2
#define SYS_umount2 39
#endif
#ifndef SYS_ppoll
#define SYS_ppoll 73
#endif

#define ADB_GADGET GADGET_ROOT
#define ADB_FFS_DIR "/dev/usb-ffs/adb"
#define ADB_EP0 ADB_FFS_DIR "/ep0"
#define ADB_EP_IN ADB_FFS_DIR "/ep1"
#define ADB_EP_OUT ADB_FFS_DIR "/ep2"
#define ADB_UDC_NAME "a600000.dwc3"
#define ADB_WINDOW_SECONDS 60
#define ADB_O_NONBLOCK 0x800
#define ADB_EAGAIN 11
#define ADB_EBUSY 16
#define ADB_EEXIST 17
#define ADB_AT_REMOVEDIR 0x200
#define ADB_CLOCK_MONOTONIC 1
#ifndef SYS_clock_gettime
#define SYS_clock_gettime 113
#endif

/* One interface, two bulk endpoints, adb's interface fingerprint
 * (class 0xff / subclass 0x42 / protocol 0x01).  FS+HS only.
 * Header: magic 3, length 66, flags 3, fs_count 3, hs_count 3. */
static const unsigned char adb_descs[] = {
	3, 0, 0, 0, 66, 0, 0, 0, 3, 0, 0, 0,
	3, 0, 0, 0,
	3, 0, 0, 0,
	9, 4, 0, 0, 2, 0xff, 0x42, 0x01, 1,
	7, 5, 0x81, 2, 64, 0, 0,
	7, 5, 0x02, 2, 64, 0, 0,
	9, 4, 0, 0, 2, 0xff, 0x42, 0x01, 1,
	7, 5, 0x81, 2, 0, 2, 0,
	7, 5, 0x02, 2, 0, 2, 0,
};

/* magic 2, length 26, str_count 1, lang_count 1, lang 0x0409,
 * string 1 = "FX3 ADB" (iInterface=1). */
static const unsigned char adb_strs[] = {
	2, 0, 0, 0, 26, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0,
	0x09, 0x04,
	'F', 'X', '3', ' ', 'A', 'D', 'B', 0,
};

static int adb_fd_ep0 = -1;
static int adb_fd_in = -1;
static int adb_fd_out = -1;
static struct adb_ctx adb_ctx;

static void adb_log(const char *msg, unsigned int value)
{
	char line[200], nb[24];
	int p = 0;

	num2str((long)value, nb);
	p = addstr(line, p, sizeof(line), "FX3ADB: ");
	p = addstr(line, p, sizeof(line), msg);
	p = addstr(line, p, sizeof(line), " val=");
	p = addstr(line, p, sizeof(line), nb);
	p = addstr(line, p, sizeof(line), "\n");
	klog(line);
}

static void adb_step(const char *name, long rc)
{
	char line[200], nb[24];
	int p = 0;

	num2str(rc, nb);
	p = addstr(line, p, sizeof(line), "FX3ADB: step=");
	p = addstr(line, p, sizeof(line), name);
	p = addstr(line, p, sizeof(line), " rc=");
	p = addstr(line, p, sizeof(line), nb);
	p = addstr(line, p, sizeof(line), "\n");
	klog(line);
}

static long adb_write_raw(const char *path, const void *buf, int len)
{
	long fd = sc4(SYS_openat, AT_FDCWD, (long)path, 1, 0);
	long n;

	if (fd < 0)
		return fd;
	n = sc3(SYS_write, fd, (long)buf, len);
	sc3(SYS_close, fd, 0, 0);
	return n;
}

static long adb_write_str(const char *path, const char *value)
{
	int len = 0;

	while (value[len])
		len++;
	return adb_write_raw(path, value, len);
}

static int adb_write_step(const char *name, const char *path, const char *value)
{
	long rc = adb_write_str(path, value);

	adb_step(name, rc);
	return rc >= 0;
}

static int adb_mkdir_step(const char *name, const char *path)
{
	long rc = sc3(SYS_mkdirat, AT_FDCWD, (long)path, 0755);

	adb_step(name, rc);
	return rc == 0 || rc == -ADB_EEXIST;
}

static void adb_sleep_ms(int ms)
{
	struct timespec ts = { 0, (long)ms * 1000000L };

	sc3(SYS_nanosleep, (long)&ts, 0, 0);
}

/* f_fs IN writes can return -EAGAIN until the host selects the
 * configuration (endpoint not enabled yet).  Retry briefly; a partial
 * write would desynchronise the packet stream, so treat it as fatal. */
static int adb_io_write(void *ctx, const unsigned char *buf, int len)
{
	int tries = 0;

	(void)ctx;
	for (;;) {
		long w = sc3(SYS_write, adb_fd_in, (long)buf, len);

		if (w == len)
			return 0;
		if (w > 0 && w < len)
			return -1;
		if ((w == -ADB_EAGAIN || w == -ADB_EBUSY) && tries < 25) {
			adb_sleep_ms(20);
			tries++;
			continue;
		}
		adb_log("ep1_write_error", (unsigned int)(-w));
		return -1;
	}
}

static void adb_io_log(void *ctx, const char *msg, unsigned int value)
{
	(void)ctx;
	adb_log(msg, value);
}

/* ---- minimal read-only shell ------------------------------------------ */

struct adb_sbuf {
	char *p;
	int len;
	int cap;
};

static void sb_put(struct adb_sbuf *b, const char *s, int n)
{
	int i;

	for (i = 0; i < n && b->len < b->cap - 1; i++)
		b->p[b->len++] = s[i];
}

static void sb_str(struct adb_sbuf *b, const char *s)
{
	int n = 0;

	while (s[n])
		n++;
	sb_put(b, s, n);
}

static int adb_tok_is(const char *s, int n, const char *t)
{
	int i = 0;

	while (t[i]) {
		if (i >= n || s[i] != t[i])
			return 0;
		i++;
	}
	return i == n;
}

static int adb_cat(struct adb_sbuf *b, const char *path, int n)
{
	char buf[512];
	long fd;
	int i;

	for (i = 0; i < n; i++)
		if (path[i] == 0)
			n = i;
	if (n <= 0 || path[0] != '/') {
		sb_str(b, "cat: path must be absolute\n");
		return 0;
	}
	/* openat needs a NUL-terminated path; copy into a local buffer. */
	{
		char p[200];
		int k;

		if (n >= (int)sizeof(p))
			n = (int)sizeof(p) - 1;
		for (k = 0; k < n; k++)
			p[k] = path[k];
		p[n] = 0;
		fd = sc4(SYS_openat, AT_FDCWD, (long)p, O_RDONLY, 0);
	}
	if (fd < 0) {
		sb_str(b, "cat: open failed\n");
		return 0;
	}
	for (;;) {
		long r = sc3(SYS_read, fd, (long)buf, sizeof(buf));

		if (r <= 0)
			break;
		if (r > b->cap - 1 - b->len) {
			sb_str(b, "\n[truncated]\n");
			break;
		}
		sb_put(b, buf, (int)r);
	}
	sc3(SYS_close, fd, 0, 0);
	return 0;
}

static int adb_kmsg(struct adb_sbuf *b)
{
	char buf[1024];
	long fd = sc4(SYS_openat, AT_FDCWD, (long)"/dev/kmsg",
		      O_RDONLY | ADB_O_NONBLOCK, 0);
	int records = 0;

	if (fd < 0) {
		sb_str(b, "dmesg: /dev/kmsg open failed\n");
		return 0;
	}
	while (records < 40) {
		long r = sc3(SYS_read, fd, (long)buf, sizeof(buf));

		if (r == -ADB_EAGAIN || r == -ADB_EBUSY)
			break;
		if (r < 0) {
			/* -EPIPE: a record larger than the buffer was dropped;
			 * any other error would loop forever, so stop. */
			if (r == -32)
				continue;
			break;
		}
		if (r == 0)
			break;
		if (r > b->cap - 1 - b->len)
			break;
		sb_put(b, buf, (int)r);
		records++;
	}
	sc3(SYS_close, fd, 0, 0);
	return 0;
}

/* U-lite one-page probe. The generated page arrays are included from the
 * frozen same-boot stock capture. This code deliberately does not hash the
 * complete 64 MiB preimage and does not parse GPT sectors. */
#define UPROBE_PAGE_SIZE 4096
#define UPROBE_OFFSET 0x03fff000
#define UPROBE_IMAGE_SIZE 67108864ULL
#define UPROBE_BLKGETSIZE64 0x80081272UL
#define UPROBE_O_NOFOLLOW 0x20000
#define UPROBE_O_CLOEXEC 0x80000
#define UPROBE_SYS_mknodat 33
#define UPROBE_SYS_unlinkat 35
#define UPROBE_SYS_ioctl 29
#define UPROBE_SYS_pread64 67
#define UPROBE_SYS_pwrite64 68
#define UPROBE_SYS_fstat 80
#define UPROBE_SYS_fsync 82
#define UPROBE_S_IFMT 00170000
#define UPROBE_S_IFBLK 0060000
#define UPROBE_NODE "/dev/fx3uprobe"

struct uprobe_stat {
	unsigned long st_dev;
	unsigned long st_ino;
	unsigned int st_mode;
	unsigned int st_nlink;
	unsigned int st_uid;
	unsigned int st_gid;
	unsigned long st_rdev;
	unsigned long __pad1;
	long st_size;
	int st_blksize;
	int __pad2;
	long st_blocks;
	long st_atime_sec, st_atime_nsec;
	long st_mtime_sec, st_mtime_nsec;
	long st_ctime_sec, st_ctime_nsec;
	unsigned int __unused4, __unused5;
};

static const unsigned char uprobe_old_page[UPROBE_PAGE_SIZE] = {
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
};
static const unsigned char uprobe_new_page[UPROBE_PAGE_SIZE] = {
	0x46, 0x58, 0x33, 0x55, 0x46, 0x53, 0x55, 0x31, 0x01, 0x00, 0x00, 0x00, 0x44, 0x00, 0x00, 0x00,
	0x45, 0xdf, 0x11, 0x82, 0x89, 0x53, 0xc3, 0xfe, 0x23, 0x1d, 0xd4, 0xda, 0x63, 0x5a, 0xc6, 0x13,
	0x58, 0x2c, 0x8d, 0x11, 0x21, 0xfb, 0x83, 0xde, 0x0c, 0x63, 0x26, 0x19, 0xe6, 0xc1, 0x35, 0x27,
	0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0xf0, 0xff, 0x03, 0x00, 0x00, 0x00, 0x00,
	0xf2, 0xb2, 0x31, 0x5f, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
};

static int uprobe_parse_uevent(const char *buf, int len, const char *key,
			       char *out, int cap)
{
	int pos = 0, found = 0, keylen = 0;
	while (key[keylen]) keylen++;
	while (pos < len) {
		int end = pos, i;
		while (end < len && buf[end] != '\n') end++;
		if (end - pos > keylen && buf[pos + keylen] == '=') {
			for (i = 0; i < keylen && buf[pos + i] == key[i]; i++) {}
			if (i == keylen) {
				int vlen = end - pos - keylen - 1;
				if (found || vlen <= 0 || vlen >= cap) return -1;
				for (i = 0; i < vlen; i++) out[i] = buf[pos + keylen + 1 + i];
				out[vlen] = 0;
				found = 1;
			}
		}
		pos = end + 1;
	}
	return found ? 1 : -1;
}

static int uprobe_read_uevent(char *buf, int cap)
{
	long fd = sc4(SYS_openat, AT_FDCWD,
		      (long)"/sys/class/block/sdf17/uevent", O_RDONLY, 0);
	long n;
	if (fd < 0) return -1;
	n = sc3(SYS_read, fd, (long)buf, cap - 1);
	sc3(SYS_close, fd, 0, 0);
	if (n <= 0 || n >= cap - 1) return -1;
	buf[n] = 0;
	return (int)n;
}

static int uprobe_text_is(const char *path, const char *want)
{
	char got[64];
	return read_text_value(path, got, sizeof(got)) == 1 && str_eq(got, want);
}

static int uprobe_text_dev_is(const char *path, unsigned long major,
			      unsigned long minor)
{
	char got[64];
	int i = 0;
	unsigned long a = 0, b = 0;
	if (read_text_value(path, got, sizeof(got)) != 1) return 0;
	while (got[i] >= '0' && got[i] <= '9') { a = a * 10 + (unsigned long)(got[i] - '0'); i++; }
	if (got[i] != ':') return 0;
	i++;
	if (!(got[i] >= '0' && got[i] <= '9')) return 0;
	while (got[i] >= '0' && got[i] <= '9') { b = b * 10 + (unsigned long)(got[i] - '0'); i++; }
	return got[i] == 0 && a == major && b == minor;
}

static unsigned long uprobe_encode_dev(unsigned long major, unsigned long minor);

static unsigned long uprobe_decimal(const char *s)
{
	unsigned long v = 0;
	int i;
	if (!s[0]) return ~0UL;
	for (i = 0; s[i]; i++) {
		if (s[i] < '0' || s[i] > '9') return ~0UL;
		v = v * 10 + (unsigned long)(s[i] - '0');
	}
	return v;
}

static int uprobe_link_ends_with(const char *path, const char *suffix)
{
	char target[512];
	int rc = read_link_value(path, target, sizeof(target));
	int n = 0, m = 0;
	if (rc != 1) return 0;
	while (target[n]) n++;
	while (suffix[m]) m++;
	if (m > n) return 0;
	return str_eq(target + n - m, suffix);
}

static int uprobe_sysfs_identity(char *reason, int cap,
				 unsigned long *sysfs_rdev)
{
	char ev[1024], value[64];
	unsigned long major, minor;
	int n = uprobe_read_uevent(ev, sizeof(ev));
	if (n < 0) { addstr(reason, 0, cap, "uevent_read"); return 0; }
	if (uprobe_parse_uevent(ev, n, "DEVTYPE", value, sizeof(value)) != 1 ||
	    !str_eq(value, "partition")) {
		addstr(reason, 0, cap, "devtype"); return 0;
	}
	if (uprobe_parse_uevent(ev, n, "PARTN", value, sizeof(value)) != 1 ||
	    !str_eq(value, "17")) {
		addstr(reason, 0, cap, "partn"); return 0;
	}
	if (uprobe_parse_uevent(ev, n, "PARTNAME", value, sizeof(value)) != 1 ||
	    !(str_eq(value, "opporeserve5") || str_eq(value, "oplusreserve5"))) {
		addstr(reason, 0, cap, "partname"); return 0;
	}
	if (uprobe_parse_uevent(ev, n, "MAJOR", value, sizeof(value)) != 1) {
		addstr(reason, 0, cap, "major"); return 0;
	}
	major = uprobe_decimal(value);
	if (major == ~0UL) {
		addstr(reason, 0, cap, "major"); return 0;
	}
	if (uprobe_parse_uevent(ev, n, "MINOR", value, sizeof(value)) != 1) {
		addstr(reason, 0, cap, "minor"); return 0;
	}
	minor = uprobe_decimal(value);
	if (minor == ~0UL) {
		addstr(reason, 0, cap, "minor"); return 0;
	}
	if (!uprobe_text_dev_is("/sys/class/block/sdf17/dev", major, minor)) {
		addstr(reason, 0, cap, "child_dev"); return 0;
	}
	if (!uprobe_text_is("/sys/class/block/sdf17/partition", "17")) {
		addstr(reason, 0, cap, "partition_index"); return 0;
	}
	if (!uprobe_text_is("/sys/class/block/sdf17/start", "586248")) {
		addstr(reason, 0, cap, "start"); return 0;
	}
	if (!uprobe_text_is("/sys/class/block/sdf17/size", "131072")) {
		addstr(reason, 0, cap, "size"); return 0;
	}
	if (!uprobe_link_ends_with("/sys/class/block/sdf17", "/sdf/sdf17")) {
		addstr(reason, 0, cap, "parent_path"); return 0;
	}
	if (!uprobe_text_is("/sys/class/block/sdf17/../dev", "8:80")) {
		addstr(reason, 0, cap, "parent_dev"); return 0;
	}
	if (!uprobe_text_is("/sys/class/block/sdf17/../queue/logical_block_size", "4096")) {
		addstr(reason, 0, cap, "logical_block_size"); return 0;
	}
	*sysfs_rdev = uprobe_encode_dev(major, minor);
	return 1;
}

static unsigned long uprobe_encode_dev(unsigned long major, unsigned long minor)
{
	return ((major & 0xfffUL) << 8) | (minor & 0xffUL) |
	       ((minor & 0xffffff00UL) << 12) | ((major & 0xfffff000UL) << 32);
}

static int uprobe_stat_target(long fd, unsigned long expected_rdev)
{
	struct uprobe_stat st;
	long rc = sc3(UPROBE_SYS_fstat, fd, (long)&st, 0);
	if (rc < 0) return 0;
	return (st.st_mode & UPROBE_S_IFMT) == UPROBE_S_IFBLK &&
	       st.st_rdev == expected_rdev;
}

static int uprobe_result(char *out, int cap, const char *status)
{
	int p = addstr(out, 0, cap, status);
	if (p < cap - 1) out[p++] = '\n';
	out[p] = 0;
	klog(out);
	phase2_reboot_pending = 1;
	return p;
}

static int uprobe_identity_failure(char *out, int cap, const char *reason)
{
	int p = addstr(out, 0, cap, "UPROBE_FAIL reason=identity_");
	p = addstr(out, p, cap, reason);
	if (p < cap - 1) out[p++] = '\n';
	out[p] = 0;
	klog(out);
	phase2_reboot_pending = 1;
	return p;
}

static void uprobe_remove_node(void)
{
	sc3(UPROBE_SYS_unlinkat, AT_FDCWD, (long)UPROBE_NODE, 0);
}

static int uprobe_prepare_node(unsigned long rdev)
{
	uprobe_remove_node();
	return sc4(UPROBE_SYS_mknodat, AT_FDCWD, (long)UPROBE_NODE,
		   UPROBE_S_IFBLK | 0600, (long)rdev) >= 0;
}

static int uprobe_run(char *out, int cap)
{
	char reason[48];
	unsigned long long bytes = 0;
	unsigned long expected_rdev = 0;
	unsigned char old_page[UPROBE_PAGE_SIZE];
	unsigned char verify_page[UPROBE_PAGE_SIZE];
	long fd, n, rc;
	int i, different = 0;

	if (!uprobe_sysfs_identity(reason, sizeof(reason), &expected_rdev))
		return uprobe_identity_failure(out, cap, reason);
	if (!uprobe_prepare_node(expected_rdev))
		return uprobe_result(out, cap, "UPROBE_FAIL reason=mknod");
	fd = sc4(SYS_openat, AT_FDCWD, (long)UPROBE_NODE,
		 2 | UPROBE_O_NOFOLLOW | UPROBE_O_CLOEXEC, 0);
	if (fd < 0) {
		uprobe_remove_node();
		return uprobe_result(out, cap, "UPROBE_FAIL reason=open_rw");
	}
	if (!uprobe_stat_target(fd, expected_rdev)) {
		sc3(SYS_close, fd, 0, 0);
		uprobe_remove_node();
		return uprobe_result(out, cap, "UPROBE_FAIL reason=fstat_rw");
	}
	if (sc3(UPROBE_SYS_ioctl, fd, UPROBE_BLKGETSIZE64, (long)&bytes) < 0 ||
	    bytes != UPROBE_IMAGE_SIZE) {
		sc3(SYS_close, fd, 0, 0);
		uprobe_remove_node();
		return uprobe_result(out, cap, "UPROBE_FAIL reason=capacity");
	}
	n = sc4(UPROBE_SYS_pread64, fd, (long)old_page, UPROBE_PAGE_SIZE, UPROBE_OFFSET);
	if (n != UPROBE_PAGE_SIZE) {
		sc3(SYS_close, fd, 0, 0);
		uprobe_remove_node();
		return uprobe_result(out, cap, "UPROBE_FAIL reason=old_page_read");
	}
	for (i = 0; i < UPROBE_PAGE_SIZE; i++)
		if (old_page[i] != uprobe_old_page[i]) { different = 1; break; }
	if (different) {
		sc3(SYS_close, fd, 0, 0);
		uprobe_remove_node();
		return uprobe_result(out, cap, "UPROBE_FAIL reason=UPROBE_STALE");
	}
	/* The sole block-device write primitive in this added code. Never retry. */
	rc = sc4(UPROBE_SYS_pwrite64, fd, (long)uprobe_new_page,
		 UPROBE_PAGE_SIZE, UPROBE_OFFSET);
	if (rc != UPROBE_PAGE_SIZE) {
		sc3(SYS_close, fd, 0, 0);
		uprobe_remove_node();
		return uprobe_result(out, cap, "UPROBE_FAIL reason=pwrite");
	}
	if (sc3(UPROBE_SYS_fsync, fd, 0, 0) != 0) {
		sc3(SYS_close, fd, 0, 0);
		uprobe_remove_node();
		return uprobe_result(out, cap, "UPROBE_FAIL reason=fsync");
	}
	if (sc3(SYS_close, fd, 0, 0) != 0) {
		uprobe_remove_node();
		return uprobe_result(out, cap, "UPROBE_FAIL reason=close_rw");
	}
	fd = sc4(SYS_openat, AT_FDCWD, (long)UPROBE_NODE,
		 O_RDONLY | UPROBE_O_NOFOLLOW | UPROBE_O_CLOEXEC, 0);
	if (fd < 0) {
		uprobe_remove_node();
		return uprobe_result(out, cap, "UPROBE_FAIL reason=reopen_ro");
	}
	if (!uprobe_stat_target(fd, expected_rdev)) {
		sc3(SYS_close, fd, 0, 0);
		uprobe_remove_node();
		return uprobe_result(out, cap, "UPROBE_FAIL reason=fstat_ro");
	}
	n = sc4(UPROBE_SYS_pread64, fd, (long)verify_page, UPROBE_PAGE_SIZE, UPROBE_OFFSET);
	if (n != UPROBE_PAGE_SIZE) {
		sc3(SYS_close, fd, 0, 0);
		uprobe_remove_node();
		return uprobe_result(out, cap, "UPROBE_FAIL reason=readback");
	}
	different = 0;
	for (i = 0; i < UPROBE_PAGE_SIZE; i++)
		if (verify_page[i] != uprobe_new_page[i]) { different = 1; break; }
	if (sc3(SYS_close, fd, 0, 0) != 0) {
		uprobe_remove_node();
		return uprobe_result(out, cap, "UPROBE_FAIL reason=close_ro");
	}
	uprobe_remove_node();
	if (different)
		return uprobe_result(out, cap, "UPROBE_FAIL reason=readback_mismatch");
	return uprobe_result(out, cap, "UPROBE_OK");
}

static int adb_dev_exec(void *ctx, const char *cmd, int clen, char *out, int cap)
{
	struct adb_sbuf b;
	int n = 0;

	(void)ctx;
	for (n = 0; n < clen; n++)
		if (cmd[n] == 0) {
			clen = n;
			break;
		}
	/* strip leading blanks */
	while (clen > 0 && (cmd[0] == ' ' || cmd[0] == '\t')) {
		cmd++;
		clen--;
	}
	while (clen > 0 && (cmd[clen - 1] == ' ' || cmd[clen - 1] == '\t'))
		clen--;
	b.p = out;
	b.len = 0;
	b.cap = cap;
	if (clen == 0)
		return 0;

	if (adb_tok_is(cmd, clen, "uprobe")) {
		return uprobe_run(out, cap);
	} else if (adb_tok_is(cmd, clen, "phase2-reboot")) {
		klog("PHASE2_REBOOT\n");
		phase2_reboot_pending = 1;
		sb_str(&b, "PHASE2_REBOOT\n");
	} else if (adb_tok_is(cmd, clen, "echo")) {
		sb_str(&b, "\n");
	} else if (clen > 5 && cmd[0] == 'e' && cmd[1] == 'c' && cmd[2] == 'h' &&
		   cmd[3] == 'o' && cmd[4] == ' ') {
		sb_put(&b, cmd + 5, clen - 5);
		sb_str(&b, "\n");
	} else if (adb_tok_is(cmd, clen, "uname") ||
		   adb_tok_is(cmd, clen, "uname -a")) {
		sb_str(&b, "Linux 5.15.197-o-g5f6c469e916c-dirty aarch64\n");
	} else if (adb_tok_is(cmd, clen, "id")) {
		sb_str(&b, "uid=0(root) gid=0(root) groups=0(root)\n");
	} else if (adb_tok_is(cmd, clen, "cat")) {
		sb_str(&b, "cat: missing path\n");
	} else if (clen > 4 && cmd[0] == 'c' && cmd[1] == 'a' && cmd[2] == 't' &&
		   cmd[3] == ' ') {
		int off = 4;

		while (off < clen && cmd[off] == ' ')
			off++;
		adb_cat(&b, cmd + off, clen - off);
	} else if (adb_tok_is(cmd, clen, "dmesg") ||
		   adb_tok_is(cmd, clen, "dmesg -c")) {
		adb_kmsg(&b);
	} else if (adb_tok_is(cmd, clen, "help")) {
		sb_str(&b, "phase2-adb builtins: echo ARG | uname | id | cat PATH | "
			   "dmesg | uprobe | phase2-reboot | phase2-exit | help\n");
	} else if (adb_tok_is(cmd, clen, "phase2-exit")) {
		return -1;
	} else {
		int k = clen > 48 ? 48 : clen;

		sb_str(&b, "sh: ");
		sb_put(&b, cmd, k);
		sb_str(&b, ": not found\n");
	}
	return b.len;
}

static struct adb_io adb_io_dev = {
	0, adb_io_write, adb_io_log, adb_dev_exec
};

/* ---- FFS events and packet pump --------------------------------------- */

static void adb_drain_events(void)
{
	char buf[48];
	long r;

	for (;;) {
		int i;

		r = sc3(SYS_read, adb_fd_ep0, (long)buf, sizeof(buf));
		if (r <= 0)
			return;
		for (i = 0; i + 12 <= (int)r; i += 12) {
			unsigned char type = (unsigned char)buf[i + 8];

			if (type == 2)
				adb_log("ffs_enabled", 1);
			else if (type == 3)
				adb_log("ffs_disabled", 1);
			else if (type == 5)
				adb_log("ffs_suspend", 1);
			else if (type == 6)
				adb_log("ffs_resume", 1);
			else if (type == 4)
				adb_log("ffs_setup", 1);
		}
		if (r < (long)sizeof(buf))
			return;
	}
}

/* f_fs epfiles do not implement ->poll (only ep0 does); a ppoll on ep2 would
 * return the default mask immediately and turn the window into a busy loop.
 * Poll only ep0 and pump ep2 with non-blocking reads driven by a monotonic
 * deadline. */
static unsigned char adb_rx[24 + ADB_MAXDATA];
static int adb_rx_have;
static int adb_rx_need = 24;

static void adb_pump_rx(void)
{
	for (;;) {
		long r;

		if (adb_rx_have == 24) {
			unsigned int dl = adb_get32(adb_rx + 12);

			if (dl > ADB_MAXDATA) {
				adb_log("rx_bad_length", dl);
				adb_rx_have = 0;
				adb_rx_need = 24;
				return;
			}
			adb_rx_need = 24 + (int)dl;
		}
		if (adb_rx_have == adb_rx_need) {
			adb_feed(&adb_ctx, adb_rx, adb_rx_have);
			adb_rx_have = 0;
			adb_rx_need = 24;
			if (adb_ctx.want_exit)
				return;
			continue;
		}
		r = sc3(SYS_read, adb_fd_out, (long)(adb_rx + adb_rx_have),
			adb_rx_need - adb_rx_have);
		if (r > 0) {
			adb_rx_have += (int)r;
			continue;
		}
		return;
	}
}

static long adb_now_ms(void)
{
	struct timespec ts = { 0, 0 };

	sc3(SYS_clock_gettime, ADB_CLOCK_MONOTONIC, (long)&ts, 0);
	return ts.sec * 1000 + ts.nsec / 1000000;
}


#define ICC_DUMP_CAP 65536
#define ICC_LINE_CAP 4096
#define ICC_SUMMARY_PATH "/sys/kernel/debug/interconnect/interconnect_summary"
static unsigned char icc_dump_buf[ICC_DUMP_CAP];
static int icc_dump_done;

static int phase2_addnum(char *out, int p, int cap, long v)
{
	char nb[24];
	num2str(v, nb);
	return addstr(out, p, cap, nb);
}

static void phase2_copy_cstr(char *dst, int cap, const char *src)
{
	int i = 0;
	if (cap <= 0)
		return;
	while (src[i] && i < cap - 1) {
		dst[i] = src[i];
		i++;
	}
	dst[i] = 0;
}

static void phase2_lower_cstr(char *s)
{
	int i;
	for (i = 0; s[i]; i++)
		if (s[i] >= 'A' && s[i] <= 'Z')
			s[i] = s[i] - 'A' + 'a';
}

static void icc_dump_error(long rc)
{
	char line[128];
	int p = 0;
	p = addstr(line, p, sizeof(line), "FX3ICC: dump rc=");
	p = phase2_addnum(line, p, sizeof(line), rc);
	p = addstr(line, p, sizeof(line), "\n");
	klog(line);
}

static int icc_lower_char(int c)
{
	if (c >= 'A' && c <= 'Z')
		return c - 'A' + 'a';
	return c;
}

static int icc_has_token_ci(const unsigned char *s, int n, const char *tok)
{
	int i, j;
	for (i = 0; i < n; i++) {
		for (j = 0; tok[j] && i + j < n; j++)
			if (icc_lower_char(s[i + j]) != icc_lower_char(tok[j]))
				break;
		if (!tok[j])
			return 1;
	}
	return 0;
}

static int icc_line_relevant(const unsigned char *s, int n)
{
	static const char *const tokens[] = { "usb", "dwc3", "smmu", "mem", "ebi", "ipa" };
	int i;
	for (i = 0; i < (int)(sizeof(tokens) / sizeof(tokens[0])); i++)
		if (icc_has_token_ci(s, n, tokens[i]))
			return 1;
	return 0;
}

static void icc_emit_line(const unsigned char *s, int n, int *lines)
{
	char line[1100];
	int p = 0, i, trunc = 0;
	p = addstr(line, p, sizeof(line), "FX3ICC: ");
	for (i = 0; i < n; i++) {
		unsigned char c = s[i];
		if (c == '\r')
			continue;
		if (p >= (int)sizeof(line) - 6) {
			trunc = 1;
			break;
		}
		if (c == '\t')
			c = ' ';
		if (c >= 32 && c < 127)
			line[p++] = (char)c;
		else
			line[p++] = '?';
	}
	if (trunc)
		p = addstr(line, p, sizeof(line), "...");
	line[p++] = '\n';
	line[p] = 0;
	klog(line);
	(*lines)++;
}

static int icc_emit_buffer(long len, int filtered)
{
	long start = 0, i;
	int lines = 0;
	for (i = 0; i < len; i++) {
		if (icc_dump_buf[i] == '\n') {
			int n = (int)(i - start);
			if (!filtered || icc_line_relevant(icc_dump_buf + start, n))
				icc_emit_line(icc_dump_buf + start, n, &lines);
			start = i + 1;
		}
	}
	if (start < len) {
		int n = (int)(len - start);
		if (!filtered || icc_line_relevant(icc_dump_buf + start, n))
			icc_emit_line(icc_dump_buf + start, n, &lines);
	}
	return lines;
}

static long icc_read_summary(long *total, long *stored, int *total_lines)
{
	char chunk[2048];
	long fd, n, i;
	int last_nl = 1;

	fd = sc4(SYS_openat, AT_FDCWD, (long)ICC_SUMMARY_PATH, O_RDONLY, 0);
	if (fd < 0)
		return fd;
	*total = 0;
	*stored = 0;
	*total_lines = 0;
	for (;;) {
		n = sc3(SYS_read, fd, (long)chunk, sizeof(chunk));
		if (n < 0) {
			sc3(SYS_close, fd, 0, 0);
			return n;
		}
		if (n == 0)
			break;
		for (i = 0; i < n; i++) {
			unsigned char c = (unsigned char)chunk[i];
			if (c == '\n') {
				(*total_lines)++;
				last_nl = 1;
			} else {
				last_nl = 0;
			}
			if (*stored < ICC_DUMP_CAP)
				icc_dump_buf[(*stored)++] = c;
		}
		*total += n;
	}
	sc3(SYS_close, fd, 0, 0);
	if (*total > 0 && !last_nl)
		(*total_lines)++;
	return 0;
}

static long icc_emit_filtered_stream(int *lines)
{
	char chunk[2048];
	unsigned char linebuf[ICC_LINE_CAP];
	long fd, n, i;
	int ll = 0;

	fd = sc4(SYS_openat, AT_FDCWD, (long)ICC_SUMMARY_PATH, O_RDONLY, 0);
	if (fd < 0)
		return fd;
	for (;;) {
		n = sc3(SYS_read, fd, (long)chunk, sizeof(chunk));
		if (n < 0) {
			sc3(SYS_close, fd, 0, 0);
			return n;
		}
		if (n == 0)
			break;
		for (i = 0; i < n; i++) {
			unsigned char c = (unsigned char)chunk[i];
			if (c == '\n') {
				if (icc_line_relevant(linebuf, ll))
					icc_emit_line(linebuf, ll, lines);
				ll = 0;
			} else if (ll < ICC_LINE_CAP) {
				linebuf[ll++] = c;
			}
		}
	}
	sc3(SYS_close, fd, 0, 0);
	if (ll && icc_line_relevant(linebuf, ll))
		icc_emit_line(linebuf, ll, lines);
	return 0;
}

static void phase2_icc_dump_summary(void)
{
	long total = 0, stored = 0, rc;
	int total_lines = 0, emitted = 0, filtered;
	char line[192];
	int p;

	if (icc_dump_done)
		return;
	icc_dump_done = 1;
	if (!exists(ICC_SUMMARY_PATH))
		sc5(SYS_mount, (long)"debugfs", (long)"/sys/kernel/debug", (long)"debugfs", 0, 0);
	rc = icc_read_summary(&total, &stored, &total_lines);
	if (rc < 0) {
		icc_dump_error(rc);
		return;
	}
	filtered = total > ICC_DUMP_CAP;
	p = addstr(line, 0, sizeof(line), "FX3ICC: dump mode=");
	p = addstr(line, p, sizeof(line), filtered ? "filtered" : "full");
	p = addstr(line, p, sizeof(line), " bytes=");
	p = phase2_addnum(line, p, sizeof(line), total);
	p = addstr(line, p, sizeof(line), " total_lines=");
	p = phase2_addnum(line, p, sizeof(line), total_lines);
	p = addstr(line, p, sizeof(line), "\n");
	klog(line);
	if (!filtered) {
		emitted = icc_emit_buffer(stored, 0);
	} else {
		rc = icc_emit_filtered_stream(&emitted);
		if (rc < 0)
			icc_dump_error(rc);
	}
	p = addstr(line, 0, sizeof(line), "FX3ICC: lines=");
	p = phase2_addnum(line, p, sizeof(line), emitted);
	p = addstr(line, p, sizeof(line), " total_lines=");
	p = phase2_addnum(line, p, sizeof(line), total_lines);
	p = addstr(line, p, sizeof(line), " bytes=");
	p = phase2_addnum(line, p, sizeof(line), total);
	p = addstr(line, p, sizeof(line), "\n");
	klog(line);
}

static void adb_serve(int seconds)
{
	struct adb_pollfd {
		int fd;
		short events;
		short revents;
	} pfd;
	long deadline;
	long cnxn_ms = -1;
	int guard = seconds * 10 + 600;

	adb_init(&adb_ctx, &adb_io_dev);
	adb_rx_have = 0;
	adb_rx_need = 24;
	deadline = adb_now_ms() + (long)seconds * 1000;
	klog("FX3ADB: serve start\n");
	while (adb_now_ms() < deadline && guard-- > 0) {
		struct timespec ts = { 0, 100000000 };
		long r;

		pfd.fd = adb_fd_ep0;
		pfd.events = 1;
		pfd.revents = 0;
		r = sc5(SYS_ppoll, (long)&pfd, 1, (long)&ts, 0, 0);
		if (r > 0 && (pfd.revents & 1))
			adb_drain_events();
		adb_pump_rx();
		if (adb_ctx.saw_cnxn && cnxn_ms < 0)
			cnxn_ms = adb_now_ms();
		if (adb_ctx.saw_cnxn && cnxn_ms >= 0 && adb_now_ms() - cnxn_ms >= 2000)
			phase2_icc_dump_summary();
		if (adb_ctx.want_exit) {
			if (adb_ctx.saw_cnxn)
				phase2_icc_dump_summary();
			klog("FX3ADB: window exit=requested\n");
			break;
		}
	}
	klog("FX3ADB: window result=closed\n");
}

/* ---- gadget setup / cleanup ------------------------------------------- */

static void adb_cleanup(void)
{
	if (adb_fd_ep0 >= 0) {
		sc3(SYS_close, adb_fd_ep0, 0, 0);
		adb_fd_ep0 = -1;
	}
	if (adb_fd_in >= 0) {
		sc3(SYS_close, adb_fd_in, 0, 0);
		adb_fd_in = -1;
	}
	if (adb_fd_out >= 0) {
		sc3(SYS_close, adb_fd_out, 0, 0);
		adb_fd_out = -1;
	}
	adb_write_str(ADB_GADGET "/UDC", "\n");
	sc3(SYS_unlinkat, AT_FDCWD, (long)ADB_GADGET "/configs/c.1/ffs.adb", 0);
	sc3(SYS_umount2, (long)ADB_FFS_DIR, 0, 0);
	sc3(SYS_unlinkat, AT_FDCWD, (long)ADB_GADGET "/functions/ffs.adb",
	     ADB_AT_REMOVEDIR);
}

static int adb_setup_gadget(void)
{
	int ok = 1;
	long rc;

	if (!gadget_mount_configfs())
		ok = 0;
	if (!adb_mkdir_step("mkdir_g1", ADB_GADGET))
		ok = 0;
	/* Force HS: the ffs function has no super-speed descriptors and the
	 * USB3/SSPHY link is not part of this milestone. */
	if (!adb_write_step("write_max_speed", ADB_GADGET "/max_speed",
			    "high-speed\n"))
		ok = 0;
	if (!adb_write_step("write_idVendor", ADB_GADGET "/idVendor", "0x18d1\n"))
		ok = 0;
	if (!adb_write_step("write_idProduct", ADB_GADGET "/idProduct", "0x4ee7\n"))
		ok = 0;
	if (!adb_write_step("write_bcdDevice", ADB_GADGET "/bcdDevice", "0x0100\n"))
		ok = 0;
	if (!adb_write_step("write_bcdUSB", ADB_GADGET "/bcdUSB", "0x0200\n"))
		ok = 0;
	if (!adb_mkdir_step("mkdir_strings", ADB_GADGET "/strings/0x409"))
		ok = 0;
	if (!adb_write_step("write_serial", ADB_GADGET "/strings/0x409/serialnumber",
			    "FX3ADB0001\n"))
		ok = 0;
	if (!adb_write_step("write_manufacturer", ADB_GADGET "/strings/0x409/manufacturer",
			    "fx3\n"))
		ok = 0;
	if (!adb_write_step("write_product", ADB_GADGET "/strings/0x409/product",
			    "FX3 Phase2 ADB\n"))
		ok = 0;
	if (!adb_mkdir_step("mkdir_config", ADB_GADGET "/configs/c.1"))
		ok = 0;
	if (!adb_write_step("write_MaxPower", ADB_GADGET "/configs/c.1/MaxPower",
			    "500\n"))
		ok = 0;
	if (!adb_mkdir_step("mkdir_ffs_adb", ADB_GADGET "/functions/ffs.adb"))
		ok = 0;
	if (!ok) {
		adb_log("setup_failed", 1);
		return 0;
	}

	adb_mkdir_step("mkdir_dev_usb_ffs", "/dev/usb-ffs");
	adb_mkdir_step("mkdir_ffs_mount", ADB_FFS_DIR);
	rc = sc5(SYS_mount, (long)"adb", (long)ADB_FFS_DIR, (long)"functionfs", 0, 0);
	adb_step("mount_functionfs", rc);
	if (rc < 0 && rc != -ADB_EBUSY) {
		adb_log("setup_failed", 2);
		return 0;
	}

	adb_fd_ep0 = (int)sc4(SYS_openat, AT_FDCWD, (long)ADB_EP0, 2 | ADB_O_NONBLOCK, 0);
	adb_step("open_ep0", adb_fd_ep0);
	if (adb_fd_ep0 < 0) {
		adb_log("setup_failed", 3);
		return 0;
	}
	rc = sc3(SYS_write, adb_fd_ep0, (long)adb_descs, sizeof(adb_descs));
	adb_step("write_descs", rc);
	if (rc != (long)sizeof(adb_descs)) {
		adb_log("setup_failed", 4);
		return 0;
	}
	rc = sc3(SYS_write, adb_fd_ep0, (long)adb_strs, sizeof(adb_strs));
	adb_step("write_strings", rc);
	if (rc != (long)sizeof(adb_strs)) {
		adb_log("setup_failed", 5);
		return 0;
	}

	adb_fd_in = (int)sc4(SYS_openat, AT_FDCWD, (long)ADB_EP_IN, 2 | ADB_O_NONBLOCK, 0);
	adb_step("open_ep1_in", adb_fd_in);
	adb_fd_out = (int)sc4(SYS_openat, AT_FDCWD, (long)ADB_EP_OUT, 2 | ADB_O_NONBLOCK, 0);
	adb_step("open_ep2_out", adb_fd_out);
	if (adb_fd_in < 0 || adb_fd_out < 0) {
		adb_log("setup_failed", 6);
		return 0;
	}

	rc = sc3(SYS_symlinkat, (long)ADB_GADGET "/functions/ffs.adb", AT_FDCWD,
		 (long)ADB_GADGET "/configs/c.1/ffs.adb");
	adb_step("link_ffs_adb", rc);
	if (rc < 0 && rc != -ADB_EEXIST) {
		adb_log("setup_failed", 7);
		return 0;
	}

	rc = adb_write_str(ADB_GADGET "/UDC", ADB_UDC_NAME "\n");
	adb_step("write_UDC", rc);
	if (rc < 0) {
		adb_log("setup_failed", 8);
		return 0;
	}
	{
		char udc[64];

		if (read_text_value(ADB_GADGET "/UDC", udc, sizeof(udc)) == 1 &&
		    str_eq(udc, ADB_UDC_NAME))
			adb_step("verify_UDC", 0);
		else
			adb_step("verify_UDC", -2);
	}
	return 1;
}

static void phase2_icc_udc_sample(char *speed, int spcap, char *maximum, int mxcap, char *state, int stcap)
{
	int rr;
	rr = read_text_value("/sys/class/udc/a600000.dwc3/current_speed", speed, spcap);
	if (rr != 1 || !speed[0])
		phase2_copy_cstr(speed, spcap, "unknown");
	rr = read_text_value("/sys/class/udc/a600000.dwc3/maximum_speed", maximum, mxcap);
	if (rr != 1 || !maximum[0])
		phase2_copy_cstr(maximum, mxcap, "unknown");
	rr = read_text_value("/sys/class/udc/a600000.dwc3/state", state, stcap);
	if (rr != 1 || !state[0])
		phase2_copy_cstr(state, stcap, "unknown");
	phase2_lower_cstr(speed);
	phase2_lower_cstr(maximum);
	phase2_lower_cstr(state);
}

static void phase2_icc_log_udc_speed_after(void)
{
	char speed[64], maximum[64], state[64];
	char sl[256];
	int poll, sp = 0;
	int detached, attached = 0;

	for (poll = 0; poll < 40; poll++) {
		phase2_icc_udc_sample(speed, sizeof(speed), maximum, sizeof(maximum), state, sizeof(state));
		detached = str_eq(state, "not attached") || str_eq(state, "not-attached") || str_eq(state, "unknown");
		attached = !detached;
		if (attached && (str_eq(state, "configured") || !str_eq(speed, "unknown")))
			break;
		adb_sleep_ms(250);
	}
	phase2_icc_udc_sample(speed, sizeof(speed), maximum, sizeof(maximum), state, sizeof(state));
	detached = str_eq(state, "not attached") || str_eq(state, "not-attached") || str_eq(state, "unknown");
	attached = !detached;
	if (!attached)
		phase2_copy_cstr(speed, sizeof(speed), "unknown");
	sl[0] = 0;
	sp = addstr(sl, sp, sizeof(sl), "FX3P2: udc_speed_after current=");
	sp = addstr(sl, sp, sizeof(sl), speed);
	sp = addstr(sl, sp, sizeof(sl), " maximum=");
	sp = addstr(sl, sp, sizeof(sl), maximum);
	sp = addstr(sl, sp, sizeof(sl), " state=");
	sp = addstr(sl, sp, sizeof(sl), state);
	sp = addstr(sl, sp, sizeof(sl), "\n");
	klog(sl);
}

static void phase2_adb_start(void)
{
	if (adb_setup_gadget()) {
		klog("FX3ADB: gadget result=BOUND\n");
		phase2_icc_log_udc_speed_after();
		adb_serve(ADB_WINDOW_SECONDS);
	} else {
		klog("FX3ADB: gadget result=FAIL fallback=configfs-acm\n");
		adb_cleanup();
		configure_acm_gadget();
	}
}

/* Shared by the freestanding init and host fixture harness. */
static const char *const pdphy_iio_names[] = {
 "pd_active", "typec_cc_orientation", "connector_type", "typec_power_role",
 "pd_usb_suspend_supported", "typec_src_rp", "pd_in_hard_reset", "pr_current_max",
 "pr_swap", "pd_voltage_min", "pd_voltage_max", "real_type", "typec_mode", "pe_start"
};
static const unsigned int pdphy_iio_ids[] = {4,3,13,2,31,29,30,0,32,12,11,10,1,7};
static unsigned long pdphy_be32(const unsigned char *p) {
 return ((unsigned long)p[0]<<24)|((unsigned long)p[1]<<16)|((unsigned long)p[2]<<8)|p[3];
}
/* Distinguish shape, provider and name errors. Never accept a prefix match. */
static int pdphy_validate_iio(const unsigned char *refs, long nr,
 const char *names, long nn, const unsigned char *ph, long np,
 const unsigned char *cells, long nc) {
 long at=0; unsigned long handle; int i,j;
 if(nr!=112||np!=4||nc!=4||nn<=0) return 1;
 handle=pdphy_be32(ph);
 if(!handle||handle==0xffffffffUL||pdphy_be32(cells)!=1) return 2;
 for(i=0;i<14;i++) {
  if(pdphy_be32(refs+8*i)!=handle||pdphy_be32(refs+8*i+4)!=pdphy_iio_ids[i]) return 3;
  for(j=0;pdphy_iio_names[i][j];j++)
   if(at>=nn||names[at++]!=pdphy_iio_names[i][j]) return 4;
  if(at>=nn||names[at++]!=0) return 4;
 }
 return at==nn?0:4;
}

static int pdphy_live_iio_gate(void) {
 static const char *const pp="/sys/firmware/devicetree/base/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,usb-pdphy@1700/";
 static const char *const sp="/sys/firmware/devicetree/base/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,qpnp-smb5/";
 char path[320],names[512],line[1600],nb[32]; unsigned char refs[113],ph[5],cells[5];
 long nr,nn,np,nc; int p,base,rc,i;
 base=addstr(path,0,sizeof(path),pp);addstr(path,base,sizeof(path),"io-channels");
 nr=readprop(path,refs,sizeof(refs));
 line[0]=0;p=addstr(line,0,sizeof(line),"FX3DIAG: PDPHY-IIO-LIVE refs_hex=");p=addfile(line,p,sizeof(line),"",path,2);
 addstr(path,base,sizeof(path),"io-channel-names");nn=readprop(path,(unsigned char *)names,sizeof(names));
 p=addfile(line,p,sizeof(line)," names=",path,1);p=addstr(line,p,sizeof(line),"\n");klog(line);
 base=addstr(path,0,sizeof(path),sp);addstr(path,base,sizeof(path),"phandle");
 np=readprop(path,ph,sizeof(ph));line[0]=0;p=addstr(line,0,sizeof(line),"FX3DIAG: SMB5-IIO-PROVIDER-LIVE phandle_hex=");p=addfile(line,p,sizeof(line),"",path,2);
 addstr(path,base,sizeof(path),"#io-channel-cells");nc=readprop(path,cells,sizeof(cells));
 p=addfile(line,p,sizeof(line)," cells_hex=",path,2);p=addstr(line,p,sizeof(line),"\n");klog(line);
 rc=pdphy_validate_iio(refs,nr,names,nn,ph,np,cells,nc);
 if(!exists("/sys/bus/platform/devices/c440000.qcom,spmi:qcom,pm8150b@2:qcom,qpnp-smb5/driver"))rc=5;
 line[0]=0;p=addstr(line,0,sizeof(line),"FX3DIAG: PDPHY-IIO-GATE result=");p=addstr(line,p,sizeof(line),rc?"FAIL":"PASS");
 num2str(rc,nb);p=addstr(line,p,sizeof(line)," code=");p=addstr(line,p,sizeof(line),nb);
 p=addstr(line,p,sizeof(line)," expected_channels=14\n");klog(line);
 if(rc)return 0;
 for(i=0;i<14;i++) {
  line[0]=0;p=addstr(line,0,sizeof(line),"FX3DIAG: PDPHY-IIO-CHANNEL name=");p=addstr(line,p,sizeof(line),pdphy_iio_names[i]);
  num2str(pdphy_be32(refs+8*i),nb);p=addstr(line,p,sizeof(line)," provider_phandle=");p=addstr(line,p,sizeof(line),nb);
  num2str(pdphy_be32(refs+8*i+4),nb);p=addstr(line,p,sizeof(line)," channel_id=");p=addstr(line,p,sizeof(line),nb);
  p=addstr(line,p,sizeof(line)," verified=1\n");klog(line);
 }
 return 1;
}

static void diag_pdphy_live(void){
 char line[1800];int p=0;
 line[0]=0;p=addstr(line,0,sizeof(line),"FX3DIAG: PDPHY-DT-LIVE path=/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,usb-pdphy@1700 compatible=");
 p=addfile(line,p,sizeof(line),"","/sys/firmware/devicetree/base/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,usb-pdphy@1700/compatible",1);
 p=addfile(line,p,sizeof(line)," status=","/sys/firmware/devicetree/base/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,usb-pdphy@1700/status",0);
 p=addfile(line,p,sizeof(line)," reg_hex=","/sys/firmware/devicetree/base/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,usb-pdphy@1700/reg",2);
 p=addfile(line,p,sizeof(line)," vdd_pdphy_ref_hex=","/sys/firmware/devicetree/base/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,usb-pdphy@1700/vdd-pdphy-supply",2);
 p=addfile(line,p,sizeof(line)," vbus_ref_hex=","/sys/firmware/devicetree/base/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,usb-pdphy@1700/vbus-supply",2);
 p=addfile(line,p,sizeof(line)," vconn_ref_hex=","/sys/firmware/devicetree/base/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,usb-pdphy@1700/vconn-supply",2);
 p=addfile(line,p,sizeof(line)," irq_names=","/sys/firmware/devicetree/base/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,usb-pdphy@1700/interrupt-names",1);
 if(p<sizeof(line)-2){line[p++]='\n';line[p]=0;}klog(line);
 line[0]=0;p=addstr(line,0,sizeof(line),"FX3DIAG: PDPHY-DEVICE-LIVE device=c440000.qcom,spmi:qcom,pm8150b@2:qcom,usb-pdphy@1700 compatible=");
 p=addfile(line,p,sizeof(line),"","/sys/bus/platform/devices/c440000.qcom,spmi:qcom,pm8150b@2:qcom,usb-pdphy@1700/of_node/compatible",1);
 p=addfile(line,p,sizeof(line)," modalias=","/sys/bus/platform/devices/c440000.qcom,spmi:qcom,pm8150b@2:qcom,usb-pdphy@1700/modalias",0);
 p=addfile(line,p,sizeof(line)," uevent=","/sys/bus/platform/devices/c440000.qcom,spmi:qcom,pm8150b@2:qcom,usb-pdphy@1700/uevent",0);
 p=addstr(line,p,sizeof(line)," driver_bound=");p=addstr(line,p,sizeof(line),exists("/sys/bus/platform/devices/c440000.qcom,spmi:qcom,pm8150b@2:qcom,usb-pdphy@1700/driver")?"1":"0");
 p=addstr(line,p,sizeof(line)," driver_registered=");p=addstr(line,p,sizeof(line),exists("/sys/bus/platform/drivers/qpnp-pdphy")?"1":"0");
 if(p<sizeof(line)-2){line[p++]='\n';line[p]=0;}klog(line);
}
static int token_eq(const char *s,int n,const char *t){int i=0;while(t[i]&&i<n&&s[i]==t[i])i++;return !t[i]&&i==n;}
static void diag_pdphy_irq_actions(void){
 static const char *want[]={"sig-tx","sig-rx","msg-tx","msg-rx","msg-tx-failed","msg-tx-discarded","msg-rx-discarded"};
 char buf[16384],line[512];long fd=sc4(SYS_openat,AT_FDCWD,(long)"/proc/interrupts",O_RDONLY,0);int seen[7]={0},i,n,j,start,len,found=0;
 if(fd<0){klog("FX3DIAG: PDPHY-IRQ-ACTIONS source=/proc/interrupts status=OPENFAIL\n");return;}
 long got=sc3(SYS_read,fd,(long)buf,sizeof(buf));sc3(SYS_close,fd,0,0);
 if(got<0){klog("FX3DIAG: PDPHY-IRQ-ACTIONS source=/proc/interrupts status=READFAIL\n");return;}
 n=(int)got;start=0;while(start<n){j=start;while(j<n&&buf[j]!='\n')j++;len=j-start;for(i=0;i<7;i++){
  int k=start,hit=0;while(k<j){while(k<j&&(buf[k]==' '||buf[k]=='\t'||buf[k]==':'))k++;int a=k;while(k<j&&buf[k]!=' '&&buf[k]!='\t'&&buf[k]!=':'&&buf[k]!='\r')k++;if(token_eq(buf+a,k-a,want[i])){hit=1;break;}}
  if(hit){seen[i]++;found=1;int take=len<(int)sizeof(line)-1?len:(int)sizeof(line)-1;for(k=0;k<take;k++)line[k]=buf[start+k];line[take]=0;klog("FX3DIAG: PDPHY-IRQ-ACTION ");klog(line);klog("\n");}
 }start=j+1;}
 for(i=0;i<7;i++){char nb[24];num2str(seen[i],nb);klog("FX3DIAG: PDPHY-IRQ-COUNT action=");klog(want[i]);klog(" count=");klog(nb);klog("\n");}
 if(n==(int)sizeof(buf))klog("FX3DIAG: PDPHY-IRQ-ACTIONS truncated=1 limit_bytes=16384\n");else if(!found)klog("FX3DIAG: PDPHY-IRQ-ACTIONS status=NO-MATCH\n");
}
static void diag_usbpd_and_extcon(void){
 char buf[2048],path[512],link[512],line[1024];long fd;int p;
 klog(exists("/sys/module/usbpd")?"FX3DIAG: USBPD-CORE module_loaded=1 class_registered=":"FX3DIAG: USBPD-CORE module_loaded=0 class_registered=");
 klog(exists("/sys/class/usbpd")?"1\n":"0\n");
 fd=sc4(SYS_openat,AT_FDCWD,(long)"/sys/class/usbpd",O_RDONLY,0);
 if(fd>=0){for(;;){long n=sc3(SYS_getdents64,fd,(long)buf,sizeof(buf));long pos=0;if(n<=0)break;while(pos+19<n){unsigned short reclen=(unsigned short)((unsigned char)buf[pos+16]|((unsigned char)buf[pos+17]<<8));char *name=buf+pos+19;int z=0;if(reclen<20||pos+reclen>n)break;while(name[z]&&z<80)z++;if(z>0&&name[0]!='.'){p=addstr(path,0,sizeof(path),"/sys/class/usbpd/");for(int q=0;q<z;q++)path[p++]=name[q];path[p]=0;p=addstr(path,p,sizeof(path),"/device");int r=read_link_value(path,link,sizeof(link));line[0]=0;p=addstr(line,0,sizeof(line),"FX3DIAG: USBPD-CLASS-DEVICE name=");for(int q=0;q<z;q++)line[p++]=name[q];line[p]=0;p=addstr(line,p,sizeof(line)," parent=");p=addstr(line,p,sizeof(line),r==1?link:(r==0?"<empty>":"<readlink-fail>"));p=addstr(line,p,sizeof(line)," parent_read=");p=addstr(line,p,sizeof(line),r==1?"OK":"FAIL");if(p<sizeof(line)-2){line[p++]='\n';line[p]=0;}klog(line);}pos+=reclen;}}sc3(SYS_close,fd,0,0);}
 fd=sc4(SYS_openat,AT_FDCWD,(long)"/sys/class/extcon",O_RDONLY,0);
 if(fd<0){klog("FX3DIAG: PDPHY-EXTCON class_scan=UNAVAILABLE\n");return;}
 for(;;){long n=sc3(SYS_getdents64,fd,(long)buf,sizeof(buf));long pos=0;if(n<=0)break;while(pos+19<n){unsigned short reclen=(unsigned short)((unsigned char)buf[pos+16]|((unsigned char)buf[pos+17]<<8));char *name=buf+pos+19;int z=0;if(reclen<20||pos+reclen>n)break;while(name[z]&&z<80)z++;if(z>0&&name[0]!='.'){p=addstr(path,0,sizeof(path),"/sys/class/extcon/");for(int q=0;q<z;q++)path[p++]=name[q];path[p]=0;int end=p;p=addstr(path,p,sizeof(path),"/device");int r=read_link_value(path,link,sizeof(link));line[0]=0;p=addstr(line,0,sizeof(line),"FX3DIAG: PDPHY-EXTCON name=");for(int q=0;q<z;q++)line[p++]=name[q];line[p]=0;p=addstr(line,p,sizeof(line)," parent=");p=addstr(line,p,sizeof(line),r==1?link:(r==0?"<empty>":"<readlink-fail>"));p=addstr(line,p,sizeof(line)," parent_read=");p=addstr(line,p,sizeof(line),r==1?"OK":"FAIL");if(p<sizeof(line)-2){line[p++]='\n';line[p]=0;}klog(line);path[end]=0;}pos+=reclen;}}
 sc3(SYS_close,fd,0,0);
}
static void diag_pdphy_regulators(void){
 char dent[4096],path[512],attr[256],link[512],line[1200];long fd;int matched=0;
 static const char *targets[]={"pm8150_l2","smb5-vbus","smb5-vconn"};
 fd=sc4(SYS_openat,AT_FDCWD,(long)"/sys/class/regulator",O_RDONLY,0);
 if(fd<0){klog("FX3DIAG: PDPHY-REGULATORS class_scan=OPENFAIL\n");return;}
 for(;;){long n=sc3(SYS_getdents64,fd,(long)dent,sizeof(dent));long pos=0;if(n<=0)break;while(pos+19<n){unsigned short reclen=(unsigned short)((unsigned char)dent[pos+16]|((unsigned char)dent[pos+17]<<8));char *name=dent+pos+19;int z=0;if(reclen<20||pos+reclen>n)break;while(name[z]&&z<80)z++;if(z>9){int p=addstr(path,0,sizeof(path),"/sys/class/regulator/");for(int q=0;q<z;q++)path[p++]=name[q];path[p]=0;int base=p;p=addstr(path,p,sizeof(path),"/name");int rr=read_text_value(path,attr,sizeof(attr));if(rr==1){for(int t=0;t<3;t++)if(str_eq(attr,targets[t])){matched++;path[base]=0;p=addstr(path,base,sizeof(path),"/of_node");int orc=read_link_value(path,link,sizeof(link));line[0]=0;p=addstr(line,0,sizeof(line),"FX3DIAG: PDPHY-REGULATOR object=");for(int q=0;q<z;q++)line[p++]=name[q];line[p]=0;p=addstr(line,p,sizeof(line)," name=");p=addstr(line,p,sizeof(line),attr);p=addstr(line,p,sizeof(line)," of_node=");p=addstr(line,p,sizeof(line),orc==1?link:(orc==0?"<empty>":"<readlink-fail>"));p=addstr(line,p,sizeof(line)," of_node_read=");p=addstr(line,p,sizeof(line),orc==1?"OK":"FAIL");p=addstr(path,base,sizeof(path),"/device");int prc=read_link_value(path,link,sizeof(link));p=addstr(line,p,sizeof(line)," parent=");p=addstr(line,p,sizeof(line),prc==1?link:(prc==0?"<empty>":"<readlink-fail>"));p=addstr(line,p,sizeof(line)," parent_read=");p=addstr(line,p,sizeof(line),prc==1?"OK":"FAIL");if(p<sizeof(line)-2){line[p++]='\n';line[p]=0;}klog(line);}}}pos+=reclen;}}
 sc3(SYS_close,fd,0,0);if(!matched)klog("FX3DIAG: PDPHY-REGULATORS class_scan=OK objects=NOT-FOUND\n");
}

/* Shared exact C gate core: freestanding-init and host-fixture compatible. */
#define DT_KIND_NONE 0
#define DT_KIND_GCC 1
#define DT_KIND_RPMH 2
#define DT_KIND_FIXED_PIPE 3
#define DT_KIND_SLEEP 4
struct dt_provider_desc {
	unsigned long phandle;
	unsigned int kind;
	unsigned int cells;
};
struct dt_expected_spec {
	unsigned int kind;
	unsigned int nargs;
	unsigned long arg0;
};
static unsigned long dt_be32_core(const unsigned char *p){
	return ((unsigned long)p[0]<<24)|((unsigned long)p[1]<<16)|((unsigned long)p[2]<<8)|p[3];
}
/* Validate a NUL-separated property with exact count, exact contents and no
 * missing terminator/trailing bytes.  Never copies past the measured input. */
static int dt_validate_names_core(const char *names,long len,const char *const *want,int count){
	long pos=0;int i,j;
	if(len<=0||!names||!want)return 101;
	for(i=0;i<count;i++){
		for(j=0;want[i][j];j++){
			if(pos>=len||names[pos]!=want[i][j])return 102;
			pos++;
		}
		if(pos>=len||names[pos]!=0)return 103;
		pos++;
	}
	return pos==len?0:104;
}
/* Parse a variable-length phandle+args property. Provider shape comes from the
 * live provider descriptor (including a zero-cell fixed clock).  All consumed
 * bytes must exactly match the expected ordered list; bad provider, truncated
 * tuple, wrong id or trailing data are fail-closed. */
static int dt_parse_validate_specs_core(const unsigned char *blob,long len,
	const struct dt_provider_desc *providers,int nproviders,
	const struct dt_expected_spec *want,int count){
	long pos=0;int i,j,k;
	if(len<=0||len&3||!blob||!providers||!want)return 111;
	for(i=0;i<count;i++){
		unsigned long ph;const struct dt_provider_desc *provider=0;
		if(pos+4>len)return 112;
		ph=dt_be32_core(blob+pos);pos+=4;
		for(j=0;j<nproviders;j++)if(providers[j].phandle==ph){provider=&providers[j];break;}
		if(!provider)return 113;
		if(provider->kind!=want[i].kind)return 114;
		if(provider->cells>4)return 115;
		if(provider->cells!=want[i].nargs)return 116;
		if(pos+(long)provider->cells*4>len)return 117;
		for(k=0;k<(int)provider->cells;k++){
			unsigned long arg=dt_be32_core(blob+pos);pos+=4;
			if(k==0&&arg!=want[i].arg0)return 118;
		}
	}
	return pos==len?0:119;
}
static int dt_status_disabled_valid_core(const char *status){
	static const char d[]="disabled";int i;
	for(i=0;d[i];i++)if(status[i]!=d[i])return 0;
	return status[i]==0;
}

/* SSPHY0 QMP register/init contract validation.  The register table is
 * positional for the 5.15 phy-msm-ssusb-qmp enum.  Thirteen entries are the
 * exact Kona 5.15 reference shape; entry 6 is the 0xffff optional placeholder
 * that is unreachable for this USB3_AND_DP target.  A fourteenth entry is
 * accepted only by the generic checker when it is the hardware-defined
 * USB3_DP_COM_TYPEC_STATUS offset 0x24; the candidate runtime checker still
 * requires the exact thirteen-entry target table. */
static int dt_validate_qmp_reg_offsets_core(const unsigned char *blob,long len,int exact13){
	static const unsigned long want[13]={0x1c14,0x1f08,0x1f14,0x1c40,0x1c00,0x1c44,0xffff,0x08,0x04,0x1c,0x00,0x10,0x1c8c};
	long n,i;
	if(!blob||len<=0||(len&3))return 410;
	n=len/4;
	if(n>14)return 411;
	if(n<13)return 412;
	for(i=0;i<n;i++){
		unsigned long v=dt_be32_core(blob+i*4);
		if(i==6){if(v!=0xffff)return 413;}
		else if((v&3)||v>=0x3000)return 416;
		if(i<13&&v!=want[i])return 413;
		if(i==13&&v!=0x24)return 414;
	}
	if(exact13&&n!=13)return 415;
	return 0;
}
/* Validate the 5.15 two-u32 qmp_reg_val sequence shape.  There is no sentinel
 * terminator in the 5.15 driver, so a 0xffffffff pair is always an unsafe
 * address/value pair here rather than a stop marker.  exact_len/expected are
 * the byte-exact repaired target sequence; no MMIO access is performed. */
static int dt_validate_qmp_init_seq_core(const unsigned char *blob,long len,const unsigned char *expected,long expected_len){
	long i,pos;
	if(!blob||len<=0||(len&7))return 420;
	for(pos=0,i=0;pos+8<=len;pos+=8,i++){
		unsigned long off=dt_be32_core(blob+pos),val=dt_be32_core(blob+pos+4);
		if(off==0xffffffffUL||val==0xffffffffUL)return 421;
		if(off&3)return 422;
		if(off>=0x3000)return 423;
	}
	if(len!=expected_len)return 424;
	if(!expected)return 425;
	for(pos=0;pos<len;pos++)if(blob[pos]!=expected[pos])return 426;
	return 0;
}
/* Generic bounded checker for an optional override sequence.  It has the
 * same two-u32 shape and no sentinel semantics.  Length zero means absent. */
static int dt_validate_qmp_override_seq_core(const unsigned char *blob,long len){
	long pos;
	if(len==0)return 0;
	if(!blob||len<0||(len&7))return 430;
	for(pos=0;pos+8<=len;pos+=8){
		unsigned long off=dt_be32_core(blob+pos),val=dt_be32_core(blob+pos+4);
		if(off==0xffffffffUL||val==0xffffffffUL)return 431;
		if(off&3)return 432;
		if(off>=0x3000)return 433;
	}
	return 0;
}

/* Exact repaired SSPHY0 init sequence, big-endian DT cells; generated from the local 5.15 Kona reference. */
#define SSPHY_QMP_INIT_EXPECTED_LEN 1152
static const unsigned char ssphy_qmp_init_expected_be[SSPHY_QMP_INIT_EXPECTED_LEN]={
	0x00,0x00,0x10,0x10,0x00,0x00,0x00,0x01,0x00,0x00,0x10,0x1c,
	0x00,0x00,0x00,0x31,0x00,0x00,0x10,0x20,0x00,0x00,0x00,0x01,
	0x00,0x00,0x10,0x24,0x00,0x00,0x00,0xde,0x00,0x00,0x10,0x28,
	0x00,0x00,0x00,0x07,0x00,0x00,0x10,0x30,0x00,0x00,0x00,0xde,
	0x00,0x00,0x10,0x34,0x00,0x00,0x00,0x07,0x00,0x00,0x10,0x50,
	0x00,0x00,0x00,0x0a,0x00,0x00,0x10,0x60,0x00,0x00,0x00,0x20,
	0x00,0x00,0x10,0x74,0x00,0x00,0x00,0x06,0x00,0x00,0x10,0x78,
	0x00,0x00,0x00,0x06,0x00,0x00,0x10,0x7c,0x00,0x00,0x00,0x16,
	0x00,0x00,0x10,0x80,0x00,0x00,0x00,0x16,0x00,0x00,0x10,0x84,
	0x00,0x00,0x00,0x36,0x00,0x00,0x10,0x88,0x00,0x00,0x00,0x36,
	0x00,0x00,0x10,0x94,0x00,0x00,0x00,0x1a,0x00,0x00,0x10,0xa4,
	0x00,0x00,0x00,0x04,0x00,0x00,0x10,0xac,0x00,0x00,0x00,0x14,
	0x00,0x00,0x10,0xb0,0x00,0x00,0x00,0x34,0x00,0x00,0x10,0xb4,
	0x00,0x00,0x00,0x34,0x00,0x00,0x10,0xb8,0x00,0x00,0x00,0x82,
	0x00,0x00,0x10,0xbc,0x00,0x00,0x00,0x82,0x00,0x00,0x10,0xc4,
	0x00,0x00,0x00,0x82,0x00,0x00,0x10,0xcc,0x00,0x00,0x00,0xab,
	0x00,0x00,0x10,0xd0,0x00,0x00,0x00,0xea,0x00,0x00,0x10,0xd4,
	0x00,0x00,0x00,0x02,0x00,0x00,0x10,0xd8,0x00,0x00,0x00,0xab,
	0x00,0x00,0x10,0xdc,0x00,0x00,0x00,0xea,0x00,0x00,0x10,0xe0,
	0x00,0x00,0x00,0x02,0x00,0x00,0x11,0x0c,0x00,0x00,0x00,0x02,
	0x00,0x00,0x11,0x10,0x00,0x00,0x00,0x24,0x00,0x00,0x11,0x18,
	0x00,0x00,0x00,0x24,0x00,0x00,0x11,0x1c,0x00,0x00,0x00,0x02,
	0x00,0x00,0x11,0x58,0x00,0x00,0x00,0x01,0x00,0x00,0x11,0x6c,
	0x00,0x00,0x00,0x08,0x00,0x00,0x11,0xac,0x00,0x00,0x00,0xca,
	0x00,0x00,0x11,0xb0,0x00,0x00,0x00,0x1e,0x00,0x00,0x11,0xb4,
	0x00,0x00,0x00,0xca,0x00,0x00,0x11,0xb8,0x00,0x00,0x00,0x1e,
	0x00,0x00,0x11,0xbc,0x00,0x00,0x00,0x11,0x00,0x00,0x12,0x34,
	0x00,0x00,0x00,0x60,0x00,0x00,0x12,0x38,0x00,0x00,0x00,0x60,
	0x00,0x00,0x12,0x3c,0x00,0x00,0x00,0x11,0x00,0x00,0x12,0x40,
	0x00,0x00,0x00,0x02,0x00,0x00,0x12,0x84,0x00,0x00,0x00,0xd5,
	0x00,0x00,0x12,0x88,0x00,0x00,0x00,0x00,0x00,0x00,0x12,0x9c,
	0x00,0x00,0x00,0x12,0x00,0x00,0x13,0x04,0x00,0x00,0x00,0x40,
	0x00,0x00,0x14,0x08,0x00,0x00,0x00,0x09,0x00,0x00,0x14,0x14,
	0x00,0x00,0x00,0x05,0x00,0x00,0x14,0x30,0x00,0x00,0x00,0x2f,
	0x00,0x00,0x14,0x34,0x00,0x00,0x00,0x7f,0x00,0x00,0x14,0x3c,
	0x00,0x00,0x00,0xff,0x00,0x00,0x14,0x40,0x00,0x00,0x00,0x0f,
	0x00,0x00,0x14,0x44,0x00,0x00,0x00,0x99,0x00,0x00,0x14,0x4c,
	0x00,0x00,0x00,0x08,0x00,0x00,0x14,0x50,0x00,0x00,0x00,0x08,
	0x00,0x00,0x14,0x54,0x00,0x00,0x00,0x00,0x00,0x00,0x14,0x58,
	0x00,0x00,0x00,0x04,0x00,0x00,0x14,0xd4,0x00,0x00,0x00,0x54,
	0x00,0x00,0x14,0xd8,0x00,0x00,0x00,0x0c,0x00,0x00,0x14,0xec,
	0x00,0x00,0x00,0x0f,0x00,0x00,0x14,0xf0,0x00,0x00,0x00,0x4a,
	0x00,0x00,0x14,0xf4,0x00,0x00,0x00,0x0a,0x00,0x00,0x14,0xf8,
	0x00,0x00,0x00,0xc0,0x00,0x00,0x14,0xfc,0x00,0x00,0x00,0x00,
	0x00,0x00,0x15,0x10,0x00,0x00,0x00,0x77,0x00,0x00,0x15,0x1c,
	0x00,0x00,0x00,0x04,0x00,0x00,0x15,0x24,0x00,0x00,0x00,0x0e,
	0x00,0x00,0x15,0x70,0x00,0x00,0x00,0xff,0x00,0x00,0x15,0x74,
	0x00,0x00,0x00,0x7f,0x00,0x00,0x15,0x78,0x00,0x00,0x00,0x7f,
	0x00,0x00,0x15,0x7c,0x00,0x00,0x00,0x7f,0x00,0x00,0x15,0x80,
	0x00,0x00,0x00,0x97,0x00,0x00,0x15,0x84,0x00,0x00,0x00,0xdc,
	0x00,0x00,0x15,0x88,0x00,0x00,0x00,0xdc,0x00,0x00,0x15,0x8c,
	0x00,0x00,0x00,0x5c,0x00,0x00,0x15,0x90,0x00,0x00,0x00,0x7b,
	0x00,0x00,0x15,0x94,0x00,0x00,0x00,0xb4,0x00,0x00,0x15,0xb4,
	0x00,0x00,0x00,0x04,0x00,0x00,0x15,0xb8,0x00,0x00,0x00,0x38,
	0x00,0x00,0x14,0x60,0x00,0x00,0x00,0xa0,0x00,0x00,0x15,0xbc,
	0x00,0x00,0x00,0x0c,0x00,0x00,0x14,0xdc,0x00,0x00,0x00,0x1f,
	0x00,0x00,0x15,0xc4,0x00,0x00,0x00,0x10,0x00,0x00,0x16,0x34,
	0x00,0x00,0x00,0x60,0x00,0x00,0x16,0x38,0x00,0x00,0x00,0x60,
	0x00,0x00,0x16,0x3c,0x00,0x00,0x00,0x11,0x00,0x00,0x16,0x40,
	0x00,0x00,0x00,0x02,0x00,0x00,0x16,0x84,0x00,0x00,0x00,0xd5,
	0x00,0x00,0x16,0x88,0x00,0x00,0x00,0x00,0x00,0x00,0x16,0x9c,
	0x00,0x00,0x00,0x12,0x00,0x00,0x17,0x04,0x00,0x00,0x00,0x54,
	0x00,0x00,0x18,0x08,0x00,0x00,0x00,0x09,0x00,0x00,0x18,0x14,
	0x00,0x00,0x00,0x05,0x00,0x00,0x18,0x30,0x00,0x00,0x00,0x2f,
	0x00,0x00,0x18,0x34,0x00,0x00,0x00,0x7f,0x00,0x00,0x18,0x3c,
	0x00,0x00,0x00,0xff,0x00,0x00,0x18,0x40,0x00,0x00,0x00,0x0f,
	0x00,0x00,0x18,0x44,0x00,0x00,0x00,0x99,0x00,0x00,0x18,0x4c,
	0x00,0x00,0x00,0x08,0x00,0x00,0x18,0x50,0x00,0x00,0x00,0x08,
	0x00,0x00,0x18,0x54,0x00,0x00,0x00,0x00,0x00,0x00,0x18,0x58,
	0x00,0x00,0x00,0x04,0x00,0x00,0x18,0xd4,0x00,0x00,0x00,0x54,
	0x00,0x00,0x18,0xd8,0x00,0x00,0x00,0x0c,0x00,0x00,0x18,0xec,
	0x00,0x00,0x00,0x0f,0x00,0x00,0x18,0xf0,0x00,0x00,0x00,0x4a,
	0x00,0x00,0x18,0xf4,0x00,0x00,0x00,0x0a,0x00,0x00,0x18,0xf8,
	0x00,0x00,0x00,0xc0,0x00,0x00,0x18,0xfc,0x00,0x00,0x00,0x00,
	0x00,0x00,0x19,0x10,0x00,0x00,0x00,0x77,0x00,0x00,0x19,0x1c,
	0x00,0x00,0x00,0x04,0x00,0x00,0x19,0x24,0x00,0x00,0x00,0x0e,
	0x00,0x00,0x19,0x70,0x00,0x00,0x00,0x7f,0x00,0x00,0x19,0x74,
	0x00,0x00,0x00,0xff,0x00,0x00,0x19,0x78,0x00,0x00,0x00,0x3f,
	0x00,0x00,0x19,0x7c,0x00,0x00,0x00,0x7f,0x00,0x00,0x19,0x80,
	0x00,0x00,0x00,0xa6,0x00,0x00,0x19,0x84,0x00,0x00,0x00,0xdc,
	0x00,0x00,0x19,0x88,0x00,0x00,0x00,0xdc,0x00,0x00,0x19,0x8c,
	0x00,0x00,0x00,0x5c,0x00,0x00,0x19,0x90,0x00,0x00,0x00,0x7b,
	0x00,0x00,0x19,0x94,0x00,0x00,0x00,0xb4,0x00,0x00,0x19,0xb4,
	0x00,0x00,0x00,0x04,0x00,0x00,0x19,0xb8,0x00,0x00,0x00,0x38,
	0x00,0x00,0x18,0x60,0x00,0x00,0x00,0xa0,0x00,0x00,0x19,0xbc,
	0x00,0x00,0x00,0x0c,0x00,0x00,0x18,0xdc,0x00,0x00,0x00,0x1f,
	0x00,0x00,0x19,0xc4,0x00,0x00,0x00,0x10,0x00,0x00,0x1c,0xc4,
	0x00,0x00,0x00,0xd0,0x00,0x00,0x1c,0xc8,0x00,0x00,0x00,0x07,
	0x00,0x00,0x1c,0xcc,0x00,0x00,0x00,0x20,0x00,0x00,0x1c,0xd8,
	0x00,0x00,0x00,0x13,0x00,0x00,0x1c,0xdc,0x00,0x00,0x00,0x21,
	0x00,0x00,0x1d,0x88,0x00,0x00,0x00,0xa9,0x00,0x00,0x1d,0xb0,
	0x00,0x00,0x00,0x0a,0x00,0x00,0x1d,0xc0,0x00,0x00,0x00,0x88,
	0x00,0x00,0x1d,0xc4,0x00,0x00,0x00,0x13,0x00,0x00,0x1d,0xd0,
	0x00,0x00,0x00,0x0c,0x00,0x00,0x1d,0xdc,0x00,0x00,0x00,0x4b,
	0x00,0x00,0x1d,0xec,0x00,0x00,0x00,0x10,0x00,0x00,0x1f,0x18,
	0x00,0x00,0x00,0xf8,0x00,0x00,0x1f,0x38,0x00,0x00,0x00,0x07,
};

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

static void diag(void){
	klog("FX3DIAG: begin\n");
	if(exists("/sys/bus/platform/devices/a600000.dwc3/driver"))klog("FX3DIAG: a600000.dwc3 BOUND\n");else klog("FX3DIAG: a600000.dwc3 not-bound\n");
	if(exists("/sys/bus/platform/devices/a600000.ssusb/driver"))klog("FX3DIAG: a600000.ssusb BOUND\n");else klog("FX3DIAG: a600000.ssusb not-bound\n");
	{char device[192] = "", driver[512] = "";ssphy_platform_match("/soc/ssphy@88e8000", device, driver);}
	if(exists("/sys/bus/platform/devices/100000.qcom,gcc/driver"))klog("FX3DIAG: gcc BOUND\n");else klog("FX3DIAG: gcc not-bound\n");
	diag_spmi();
	diag_tlmm_reserved_ranges_live();
	diag_adc5_nodes();
	diag_rtc_adc();
	diag_pmic_gpio();
	diag_tlmm_live();
	if(exists("/sys/bus/platform/devices/c440000.qcom,spmi:qcom,pm8150b@2:qcom,qpnp-smb5/driver"))klog("FX3DIAG: SMB5 BOUND\n");else klog("FX3DIAG: SMB5 not-bound\n");
	diag_smb5_live();
	if(exists("/sys/bus/platform/devices/c440000.qcom,spmi:qcom,pm8150b@2:qcom,usb-pdphy@1700/driver"))klog("FX3DIAG: PDPHY BOUND\n");else klog("FX3DIAG: PDPHY not-bound\n");
	if(exists("/sys/class/udc/a600000.dwc3"))klog("FX3DIAG: UDC registered\n");else klog("FX3DIAG: UDC absent\n");
	/* mount debugfs and dump deferred list */
	sc5(SYS_mount,(long)"debugfs",(long)"/sys/kernel/debug",(long)"debugfs",0,0);
	{
		long fd=sc4(SYS_openat,AT_FDCWD,(long)"/sys/kernel/debug/devices_deferred",O_RDONLY,0);
		if(fd>=0){
			long n=sc3(SYS_read,fd,(long)db,4000);
			sc3(SYS_close,fd,0,0);
			if(n>0){
				db[n]=0;
				klog("FX3DIAG: deferred-list status=DATA\n");
				klog(db);
				klog("\n");
			}else if(n==0)klog("FX3DIAG: deferred-list status=EMPTY\n");
			else klog("FX3DIAG: deferred-list status=READFAIL\n");
		}else klog("FX3DIAG: deferred-list status=OPENFAIL\n");
	}
	if(exists("/sys/bus/platform/devices/a600000.ssusb/modalias"))klog("FX3DIAG: ssusb modalias-exists\n");
	if(exists("/sys/bus/platform/drivers/msm-dwc3/a600000.ssusb"))klog("FX3DIAG: ssusb BOUND-msm-dwc3\n");else klog("FX3DIAG: ssusb unbound\n");
	if(exists("/sys/bus/platform/drivers/msm-dwc3"))klog("FX3DIAG: driver msm-dwc3 registered\n");else klog("FX3DIAG: driver msm-dwc3 NOT-registered\n");
	if(exists("/sys/bus/platform/drivers/dwc3"))klog("FX3DIAG: driver dwc3 registered\n");else klog("FX3DIAG: driver dwc3 NOT-registered\n");
	diag_hsphy_live();
	diag_dpdm_regulator();
	diag_pdphy_live();
	diag_pdphy_irq_actions();
	diag_usbpd_and_extcon();
	diag_pdphy_regulators();
	klog("FX3DIAG: PDPHY-IRQ-INTERPRETATION bind_is_not_irq_success; require seven exact action tokens and no Unable_to_get/request errors\n");
	klog("FX3DIAG: end\n");
}
static void log_iso_num(const char *tag,long value){char nb[24],line[256];int p=0;num2str(value,nb);p=addstr(line,p,sizeof(line),tag);p=addstr(line,p,sizeof(line),nb);p=addstr(line,p,sizeof(line),"\n");klog(line);}
static void log_iso_kexec(const char *phase,long kfd,long ifd,long cmdbytes){char nb[24],line[256];int p=0;p=addstr(line,p,sizeof(line),"FX3ISO: ");p=addstr(line,p,sizeof(line),phase);p=addstr(line,p,sizeof(line)," kernel_fd=");num2str(kfd,nb);p=addstr(line,p,sizeof(line),nb);p=addstr(line,p,sizeof(line)," initrd_fd=");num2str(ifd,nb);p=addstr(line,p,sizeof(line),nb);p=addstr(line,p,sizeof(line)," cmdline_bytes=");num2str(cmdbytes,nb);p=addstr(line,p,sizeof(line),nb);p=addstr(line,p,sizeof(line),"\n");klog(line);}
static void log_iso_inputs(long kfd,long ifd){char nb[24],line[256];int p=0;p=addstr(line,p,sizeof(line),"FX3ISO: kexec_file_load_inputs kernel_fd_open=");num2str(kfd>=0?1:0,nb);p=addstr(line,p,sizeof(line),nb);p=addstr(line,p,sizeof(line)," initrd_fd_open=");num2str(ifd>=0?1:0,nb);p=addstr(line,p,sizeof(line),nb);p=addstr(line,p,sizeof(line)," cmdline_len_pending=1\n");klog(line);}

/* UFS first-stage observability is deliberately read-only and non-fatal.  The
 * platform driver name in ufs-qcom.c is ufshcd-qcom; keep the user-visible
 * ufs_qcom alias path as a compatibility observation as well. */
static void ufs_append_block_name(char *names,int cap,const char *name,int len)
{
	int used=0,q;
	if(cap<=0)return;
	while(used<cap-1&&names[used])used++;
	if(used>=cap-2)return;
	if(used)names[used++]='|';
	for(q=0;q<len&&used<cap-1;q++)names[used++]=name[q];
	names[used]=0;
}

static void ufs_scan_block_class(char *names,int cap,int *count,int *scan_rc)
{
	char dent[2048];
	long fd,n;
	if(cap>0)names[0]=0;
	*count=0;
	*scan_rc=0;
	fd=sc4(SYS_openat,AT_FDCWD,(long)"/sys/class/block",O_RDONLY,0);
	if(fd<0){*scan_rc=(int)fd;return;}
	for(;;){
		long pos=0;
		n=sc3(SYS_getdents64,fd,(long)dent,sizeof(dent));
		if(n<0){*scan_rc=(int)n;break;}
		if(n==0)break;
		while(pos+19<n){
			unsigned short reclen=(unsigned short)((unsigned char)dent[pos+16]|((unsigned char)dent[pos+17]<<8));
			char *name=dent+pos+19;
			int z=0,maxlen;
			if(reclen<20||pos+reclen>n)break;
			maxlen=reclen-20;
			while(z<maxlen&&name[z])z++;
			if(z>=3&&name[0]=='s'&&name[1]=='d'&&name[2]>='a'&&name[2]<='z'){
				(*count)++;
				ufs_append_block_name(names,cap,name,z);
			}
			pos+=reclen;
		}
	}
	sc3(SYS_close,fd,0,0);
}

static void phase2_ufs_probe_wait(void)
{
	int retry,user_link=0,driver_link=0,device_link=0,driver_registered=0,blocks=0,scan_rc=0;
	char names[160],line[512],nb[24];
	int p;
	for(retry=0;retry<4;retry++){
		user_link=exists("/sys/bus/platform/drivers/ufs_qcom/1d84000.ufshc");
		driver_link=exists("/sys/bus/platform/drivers/ufshcd-qcom/1d84000.ufshc");
		device_link=exists("/sys/bus/platform/devices/1d84000.ufshc/driver");
		driver_registered=exists("/sys/bus/platform/drivers/ufshcd-qcom")||exists("/sys/bus/platform/drivers/ufs_qcom");
		ufs_scan_block_class(names,sizeof(names),&blocks,&scan_rc);
		if(user_link||driver_link||device_link||blocks)break;
		if(retry<3)nsleep(1);
	}
	p=addstr(line,0,sizeof(line),"FX3UFS: wait result=");
	p=addstr(line,p,sizeof(line),(user_link||driver_link||device_link||blocks)?"OBSERVED":"TIMEOUT");
	p=addstr(line,p,sizeof(line)," driver_registered=");p=addstr(line,p,sizeof(line),driver_registered?"1":"0");
	p=addstr(line,p,sizeof(line)," ufs_qcom_link=");p=addstr(line,p,sizeof(line),user_link?"1":"0");
	p=addstr(line,p,sizeof(line)," ufshcd_qcom_link=");p=addstr(line,p,sizeof(line),driver_link?"1":"0");
	p=addstr(line,p,sizeof(line)," device_driver_link=");p=addstr(line,p,sizeof(line),device_link?"1":"0");
	p=addstr(line,p,sizeof(line)," block_count=");num2str(blocks,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," blocks=");p=addstr(line,p,sizeof(line),names[0]?names:"<none>");
	p=addstr(line,p,sizeof(line)," scan_rc=");num2str(scan_rc,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," wait_limit_s=3 nonfatal=1\n");
	klog(line);
}


/* UFS E2/E3 partition-header observability.  This helper is read-only with
 * respect to every block device: it reads only sysfs major:minor numbers,
 * creates temporary block nodes inside the initramfs /dev, opens them
 * O_RDONLY, reads at most the first 8192 bytes, closes and unlinks the nodes.
 * It never mounts, formats, opens for write, or writes to a block device. */
#ifndef SYS_mknodat
#define SYS_mknodat 33
#endif
#ifndef SYS_unlinkat
#define SYS_unlinkat 35
#endif
#define FX3E2_BLK_NODE_MODE 060600
#define FX3E2_READ_LEN 8192

static int ufs_e2_addhex(char *out,int p,int cap,const unsigned char *buf,long off,int len)
{
	const char *hex="0123456789abcdef";
	int i;
	for(i=0;i<len&&p<cap-2;i++){
		unsigned char c=buf[off+i];
		out[p++]=hex[c>>4];
		out[p++]=hex[c&15];
	}
	out[p]=0;
	return p;
}

static int ufs_e2_addascii(char *out,int p,int cap,const unsigned char *buf,long off,int len)
{
	int i;
	for(i=0;i<len&&p<cap-1;i++){
		unsigned char c=buf[off+i];
		out[p++]=(c>=32&&c<127)?(char)c:'.';
	}
	out[p]=0;
	return p;
}

static long ufs_e2_encode_dev(long major,long minor)
{
	return ((major&0xfff)<<8)|(minor&0xff)|((minor&0xfff00)<<12);
}

static int ufs_e2_parse_devtxt(const char *s,long n,long *maj,long *min)
{
	long a=0,b=0;
	int i=0,start;
	if(n<=0)return -1;
	while(i<n&&s[i]>='0'&&s[i]<='9'){a=a*10+s[i]-'0';i++;}
	if(i==0||i>=n||s[i]!=':')return -2;
	i++;
	start=i;
	while(i<n&&s[i]>='0'&&s[i]<='9'){b=b*10+s[i]-'0';i++;}
	if(i==start)return -3;
	*maj=a;
	*min=b;
	return 0;
}

static int ufs_e2_target_spec(const char *role,int *off,unsigned char *exp,int *len,const char **field)
{
	if(str_eq(role,"metadata")){
		*off=1024+56;exp[0]=0x53;exp[1]=0xef;*len=2;*field="ext4_magic@1080";return 1;
	}
	if(str_eq(role,"super")){
		*off=4096;exp[0]=0x67;exp[1]=0x44;exp[2]=0x6c;exp[3]=0x61;*len=4;*field="lp_geometry_magic@4096";return 1;
	}
	if(str_eq(role,"boot")){
		*off=0;exp[0]='A';exp[1]='N';exp[2]='D';exp[3]='R';exp[4]='O';exp[5]='I';exp[6]='D';exp[7]='!';*len=8;*field="android_boot_magic@0";return 1;
	}
	if(str_eq(role,"vbmeta_system")||str_eq(role,"vbmeta_vendor")||str_eq(role,"vbmeta")){
		*off=0;exp[0]='A';exp[1]='V';exp[2]='B';exp[3]='0';*len=4;*field="avb_magic@0";return 1;
	}
	if(str_eq(role,"dtbo")){
		*off=0;exp[0]=0xd7;exp[1]=0xb7;exp[2]=0xab;exp[3]=0x1e;*len=4;*field="dtbo_table_magic@0";return 1;
	}
	return 0;
}

static void ufs_e2_probe_one(const char *name,const char *role)
{
	char syspath[128],devtxt[64],node[128],line[1024],nb[32];
	static unsigned char buf[FX3E2_READ_LEN];
	unsigned char exp[8]={0,0,0,0,0,0,0,0};
	const char *field="unknown_magic";
	const char *result="UNREAD";
	long fd,n=-999,maj=-1,min=-1,mkrc=-999,openfd=-999,unlinkrc=-999,devread=-999;
	int p,q,parseok=0,specok,off=0,mlen=0,valid=0,enough=0,i,m0len;

	p=addstr(syspath,0,sizeof(syspath),"/sys/class/block/");
	p=addstr(syspath,p,sizeof(syspath),name);
	p=addstr(syspath,p,sizeof(syspath),"/dev");
	fd=sc4(SYS_openat,AT_FDCWD,(long)syspath,O_RDONLY,0);
	if(fd>=0){
		devread=sc3(SYS_read,fd,(long)devtxt,sizeof(devtxt)-1);
		sc3(SYS_close,fd,0,0);
		if(devread>0){
			devtxt[devread]=0;
			parseok=ufs_e2_parse_devtxt(devtxt,devread,&maj,&min)==0;
		}
	}else devread=fd;

	if(parseok){
		p=addstr(node,0,sizeof(node),"/dev/fx3e2-");
		p=addstr(node,p,sizeof(node),name);
		sc3(SYS_unlinkat,AT_FDCWD,(long)node,0);
		mkrc=sc4(SYS_mknodat,AT_FDCWD,(long)node,FX3E2_BLK_NODE_MODE,ufs_e2_encode_dev(maj,min));
		if(mkrc>=0){
			openfd=sc4(SYS_openat,AT_FDCWD,(long)node,O_RDONLY,0);
			if(openfd>=0){
				long got=0,rr;
				while(got<FX3E2_READ_LEN){
					rr=sc3(SYS_read,openfd,(long)(buf+got),FX3E2_READ_LEN-got);
					if(rr<=0){if(got==0)got=rr;break;}
					got+=rr;
				}
				n=got;
				sc3(SYS_close,openfd,0,0);
			}
			unlinkrc=sc3(SYS_unlinkat,AT_FDCWD,(long)node,0);
		}
	}

	specok=ufs_e2_target_spec(role,&off,exp,&mlen,&field);
	if(specok&&n>=off+mlen){
		enough=1;
		valid=1;
		for(i=0;i<mlen;i++)if(buf[off+i]!=exp[i])valid=0;
	}
	if(valid)result="PASS";
	else if(enough)result="MISMATCH";
	else if(n>=0)result="SHORT_READ";

	line[0]=0;
	p=addstr(line,0,sizeof(line),"FX3UFS-E2: name=");
	p=addstr(line,p,sizeof(line),name);
	p=addstr(line,p,sizeof(line)," role=");
	p=addstr(line,p,sizeof(line),role);
	p=addstr(line,p,sizeof(line)," major_minor=");
	if(parseok){
		num2str(maj,nb);p=addstr(line,p,sizeof(line),nb);
		p=addstr(line,p,sizeof(line),":");
		num2str(min,nb);p=addstr(line,p,sizeof(line),nb);
	}else p=addstr(line,p,sizeof(line),"unknown");
	p=addstr(line,p,sizeof(line)," sysfs_dev_rc=");
	num2str(devread,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," mknod_rc=");
	num2str(mkrc,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," open_fd=");
	num2str(openfd,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," read_bytes=");
	num2str(n,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," unlink_rc=");
	num2str(unlinkrc,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," first16=");
	if(n>=16)p=ufs_e2_addhex(line,p,sizeof(line),buf,0,16);
	else p=addstr(line,p,sizeof(line),"<unavailable>");
	m0len=n>=8?8:(n>0?(int)n:0);
	p=addstr(line,p,sizeof(line)," magic0_hex=");
	if(m0len)p=ufs_e2_addhex(line,p,sizeof(line),buf,0,m0len);
	else p=addstr(line,p,sizeof(line),"<unavailable>");
	p=addstr(line,p,sizeof(line)," magic0_ascii=");
	if(m0len)p=ufs_e2_addascii(line,p,sizeof(line),buf,0,m0len);
	else p=addstr(line,p,sizeof(line),"<unavailable>");
	if(specok){
		p=addstr(line,p,sizeof(line)," ");
		p=addstr(line,p,sizeof(line),field);
		p=addstr(line,p,sizeof(line),"=");
		p=addstr(line,p,sizeof(line),valid?"OK":(enough?"MISMATCH":"UNREAD"));
		p=addstr(line,p,sizeof(line)," expect_hex=");
		p=ufs_e2_addhex(line,p,sizeof(line),exp,0,mlen);
		p=addstr(line,p,sizeof(line)," actual_hex=");
		if(enough)p=ufs_e2_addhex(line,p,sizeof(line),buf,off,mlen);
		else p=addstr(line,p,sizeof(line),"<unavailable>");
	}
	p=addstr(line,p,sizeof(line)," result=");
	p=addstr(line,p,sizeof(line),result);
	p=addstr(line,p,sizeof(line)," readonly=1 mount=0 format=0\n");
	klog(line);
}

static void phase2_ufs_e2_probe(void)
{
	static const char *names[7]={"sda7","sda10","sde11","sde16","sde17","sde18","sde19"};
	static const char *roles[7]={"metadata","super","boot","vbmeta_system","vbmeta_vendor","vbmeta","dtbo"};
	char line[256],nb[24];
	int retry,ready=0,p,i;
	for(retry=0;retry<21;retry++){
		if(exists("/sys/class/block/sda10/dev")){ready=1;break;}
		if(retry<20)nsleep(1);
	}
	line[0]=0;
	p=addstr(line,0,sizeof(line),"FX3UFS-E2: sda10_wait result=");
	p=addstr(line,p,sizeof(line),ready?"OBSERVED":"TIMEOUT");
	p=addstr(line,p,sizeof(line)," wait_limit_s=20 elapsed_max_s=");
	num2str(ready?retry:10,nb);
	p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," nonfatal=1\n");
	klog(line);
	for(i=0;i<7;i++)ufs_e2_probe_one(names[i],roles[i]);
}

void _start(void){
	long pid=sc5(SYS_clone,SIGCHLD,0,0,0,0);if(pid==0)wdchild();
	sc5(SYS_mount,(long)"sysfs",(long)"/sys",(long)"sysfs",0,0);
	klog("FX3DIAG: init-alive\n");
	klog("FX3DIAG: DIAGNOSTIC_ONLY standard-mask baseline; read-only TLMM direction trace; no GPIO direction writes\n");
	/* let boot logs accumulate, then load chain - all probe errors go to console=>ramoops */
	{int i;for(i=0;i<8;i++)nsleep(1);}
	loadrep("/modules/qcom_ipc_logging.ko");
	loadrep("/modules/regmap-spmi.ko");
	loadrep("/modules/spmi-pmic-arb.ko");
	loadrep("/modules/qti-regmap-debugfs.ko");
	loadrep("/modules/qcom-spmi-pmic.ko");
	loadrep("/modules/rtc-pm8xxx.ko");
	loadrep("/modules/qcom-vadc-common.ko");
	loadrep("/modules/qcom-spmi-adc5.ko");
	loadrep("/modules/pinctrl-spmi-gpio.ko");
	klog("FX3ISO: smb5_stage_preload=0\n");
	loadrep("/modules/qcom_hwspinlock.ko");
	loadrep("/modules/smem.ko");
	loadrep("/modules/cmd-db.ko");
	loadrep("/modules/qcom_rpmh.ko");
	loadrep("/modules/clk-rpmh.ko");
	loadrep("/modules/gdsc-regulator.ko");
	loadrep("/modules/rpmh-regulator.ko");
	loadrep("/modules/clk-qcom.ko");
	loadrep_params("/modules/qcom-scm.ko","download_mode=0 diag_skip_dload_query=1 diag_skip_kexec_poweroff_actions=1");
	loadrep("/modules/secure_buffer.ko");
	loadrep("/modules/iommu-logger.ko");
	loadrep("/modules/qcom_iommu_util.ko");
	loadrep_params("/modules/arm_smmu.ko","disable_bypass=0");
	klog("FX3S1: early_arm_smmu before_gcc=1");
	loadrep("/modules/gcc-sm8250.ko");
	if(!scm_runtime_dt_gate()){
		klog("FX3SCM: SCM-EXPERIMENT result=SKIP_DEPENDENT_CHAIN reason=runtime_dt_gate_failed capture_preserved=1\n");
		scm_failure_prepare_capture();
		goto scm_capture_and_handoff;
	}
	{
		long scm_rc=exists("/sys/module/qcom_scm")?0:loadrep_scm_once("/modules/qcom-scm.ko","download_mode=0 diag_skip_dload_query=1 diag_skip_kexec_poweroff_actions=1");
		if(scm_rc<0){
			klog("FX3SCM: SCM-EXPERIMENT result=SKIP_DEPENDENT_CHAIN reason=module_load_negative capture_preserved=1\n");
			scm_failure_prepare_capture();
			goto scm_capture_and_handoff;
		}
		if(!scm_postload_gate()){
			klog("FX3SCM: SCM-EXPERIMENT result=SKIP_DEPENDENT_CHAIN reason=postload_binding_or_params_failed capture_preserved=1\n");
			scm_failure_prepare_capture();
			goto scm_capture_and_handoff;
		}
		diag_scm_live("postload");
	}
	klog("FX3SCM: SCM-EXPERIMENT result=PROVIDER_ONLY_OK combined_package=1 dependent_chain=preserved\n");
	sc5(SYS_mount,(long)"proc",(long)"/proc",(long)"proc",0,0);
	{long pf=sc4(SYS_openat,AT_FDCWD,(long)"/proc/sys/kernel/panic_on_oops",1,0);if(pf>=0){sc3(SYS_write,pf,(long)"0",1);sc3(SYS_close,pf,0,0);}}
	{
		klog("FX3ISO: pdc_before load_rc=-999\n");
		long cpid=sc5(SYS_clone,SIGCHLD,0,0,0,0);
		if(cpid==0){
			klog("FX3ISO: pdc_load_before rc=-999\n");
			long pr=load1("/modules/qcom-pdc.ko");char pnb[24];num2str(pr,pnb);
			log_iso_num("FX3ISO: pdc_after load_rc=",pr);
			log_iso_num("FX3DIAG: load /modules/qcom-pdc.ko rc=",pr);
			sc3(93,0,0,0);
			for(;;){}
		}
		{int w;for(w=0;w<6;w++)nsleep(1);}
		{int pb=exists("/sys/bus/platform/devices/b220000.interrupt-controller/driver")?1:0;char pnb[24];num2str(pb,pnb);
			log_iso_num("FX3ISO: pdc_after bound=",pb);
			if(pb)klog("FX3DIAG: pdc-BOUND\n");else klog("FX3DIAG: pdc-not-bound\n");}
	}

	/*pdc now builtin*/
	loadrep("/modules/secure_buffer.ko");
	stagea_iommu_load_sequence();
	/*loadrep("/modules/qcom_iommu_util.ko");*/
	/*loadrep("/modules/iommu-logger.ko");*/
	/*loadrep("/modules/arm_smmu.ko");*/
	/* UFS first-stage test insertion: qcom_ipc_logging/smem/clk-qcom/qcom-scm/
	 * secure_buffer and gcc-sm8250 are already loaded above, while qnoc, DWC3
	 * and the ADB/ACM gadget chain remain downstream in their original order.
	 * Every UFS result is logged but never gates the diagnostic USB path. */
	klog("FX3UFS: begin chain=core9 boot_mode=excluded order=dependency\n");
	klog("FX3UFS: load 1/9 path=/modules/device_info.ko\n");
	loadrep("/modules/device_info.ko");
	klog("FX3UFS: load 2/9 path=/modules/minidump.ko\n");
	loadrep("/modules/minidump.ko");
	klog("FX3UFS: load 3/9 path=/modules/crypto-qti-tz.ko\n");
	loadrep("/modules/crypto-qti-tz.ko");
	klog("FX3UFS: load 4/9 path=/modules/crypto-qti-common.ko\n");
	loadrep("/modules/crypto-qti-common.ko");
	klog("FX3UFS: load 5/9 path=/modules/ufshcd-crypto-qti.ko\n");
	loadrep("/modules/ufshcd-crypto-qti.ko");
	klog("FX3UFS: load 6/9 path=/modules/phy-qcom-ufs.ko\n");
	loadrep("/modules/phy-qcom-ufs.ko");
	klog("FX3UFS: load 7/9 path=/modules/phy-qcom-ufs-qmp-v4.ko\n");
	loadrep("/modules/phy-qcom-ufs-qmp-v4.ko");
	klog("FX3UFS: load 8/9 path=/modules/phy-qcom-ufs-qmp-v4-kona.ko\n");
	loadrep("/modules/phy-qcom-ufs-qmp-v4-kona.ko");
	klog("FX3UFS: load 9/9 path=/modules/ufs_qcom.ko\n");
	loadrep("/modules/ufs_qcom.ko");
	phase2_ufs_probe_wait();
	klog("FX3UFS: end chain=core9 result=nonblocking\n");
	loadrep("/modules/socinfo.ko");
	loadrep("/modules/icc-debug.ko");
	loadrep("/modules/icc-bcm-voter.ko");
	loadrep("/modules/icc-rpmh.ko");
	/* Phase2 ICC R2: real qnoc providers after GCC/icc-rpmh and before DWC3.
	 * qnoc-qos must precede qnoc-kona because it exports the qnoc ops. */
	loadrep("/modules/qnoc-qos.ko");
	loadrep("/modules/qnoc-kona.ko");
	{int retry,up=0;char nb[24],cl[384];int p=0;int sb=0;
	 for(retry=0;retry<8;retry++){up=0;
	   if(exists("/sys/bus/platform/drivers/qnoc-kona/16e0000.interconnect"))up++;
	   if(exists("/sys/bus/platform/drivers/qnoc-kona/1620000.interconnect"))up++;
	   if(exists("/sys/bus/platform/drivers/qnoc-kona/9100000.interconnect"))up++;
	   if(exists("/sys/bus/platform/drivers/qnoc-kona/1500000.interconnect"))up++;
	   if(exists("/sys/bus/platform/drivers/qnoc-kona/soc:interconnect@2"))up++;
	   sb=exists("/sys/bus/platform/drivers/arm-smmu/15000000.apps-smmu")?1:0;
	   if(up==5&&sb)break;nsleep(1);}
	 cl[0]=0;p=addstr(cl,p,sizeof(cl),"FX3P2: icc_providers_bound=");num2str(up,nb);p=addstr(cl,p,sizeof(cl),nb);
	 p=addstr(cl,p,sizeof(cl)," of=5 qnoc_driver=");p=addstr(cl,p,sizeof(cl),exists("/sys/bus/platform/drivers/qnoc-kona")?"1":"0");
	 p=addstr(cl,p,sizeof(cl)," apps_smmu_bound=");p=addstr(cl,p,sizeof(cl),sb?"1":"0");
	 p=addstr(cl,p,sizeof(cl),"\n");klog(cl);}
	loadrep_params("/modules/pinctrl-msm.ko", "fx3_diag_skip_direction=-1 fx3_diag_real_direction_first=0 fx3_diag_real_direction_last=1000000 fx3_diag_force_input_first=0 fx3_diag_force_input_last=-1 fx3_diag_skip_range_first=0 fx3_diag_skip_range_last=-1 fx3_diag_trace_direction=1");
	loadrep("/modules/pinctrl-kona.ko");
	/* Bounded RTC/ADC and TLMM settle, then register the HS-PHY supplier. */
	{int retry;char rp[512],ap[512];for(retry=0;retry<12;retry++){if(rtc_alarmtimer_selected(rp,sizeof(rp))&&adc5_find(ap,sizeof(ap)))break;nsleep(1);}}
	loadrep("/modules/phy-msm-snps-hs.ko");
	/* Wait at most 12 seconds for HS-PHY probe and deferred supplier retries. */
	{int retry,bound=0;for(retry=0;retry<12;retry++){if(exists("/sys/bus/platform/devices/88e3000.hsphy/driver")){bound=1;break;}nsleep(1);}if(bound)klog("FX3DIAG: HSPHY-WAIT result=BOUND wait_limit_s=12\n");else klog("FX3DIAG: HSPHY-WAIT result=TIMEOUT wait_limit_s=12\n");}
	loadrep("/modules/qpnp-smb5-main.ko");	/* Preserve the proven HS-PHY then SMB5 order; wait for SMB5 provider binding. */
	{int retry,bound=0;for(retry=0;retry<12;retry++){if(exists("/sys/bus/platform/devices/c440000.qcom,spmi:qcom,pm8150b@2:qcom,qpnp-smb5/driver")){bound=1;break;}nsleep(1);}if(bound)klog("FX3DIAG: SMB5-WAIT result=BOUND wait_limit_s=12\n");else klog("FX3DIAG: SMB5-WAIT result=TIMEOUT wait_limit_s=12\n");}
	if(pdphy_live_iio_gate()){
	/* usbpd registers the USB-PD class; qpnp-pdphy then creates its child. */
	loadrep("/modules/usbpd.ko");
	{int retry,ready=0;for(retry=0;retry<4;retry++){if(exists("/sys/class/usbpd")){ready=1;break;}nsleep(1);}if(ready)klog("FX3DIAG: USBPD-CLASS-CORE result=REGISTERED wait_limit_s=4\n");else klog("FX3DIAG: USBPD-CLASS-CORE result=NOT-REGISTERED wait_limit_s=4\n");}
	loadrep("/modules/qpnp-pdphy.ko");
	{int retry,bound=0;for(retry=0;retry<12;retry++){if(exists("/sys/bus/platform/devices/c440000.qcom,spmi:qcom,pm8150b@2:qcom,usb-pdphy@1700/driver")){bound=1;break;}nsleep(1);}if(bound)klog("FX3DIAG: PDPHY-WAIT result=BOUND wait_limit_s=12\n");else klog("FX3DIAG: PDPHY-WAIT result=TIMEOUT wait_limit_s=12\n");}

	}else klog("FX3DIAG: USBPD-PDPHY SKIPPED reason=live_iio_gate_failed\n");

	{
		char pdphy_device[192] = "", pdphy_driver[512] = "";
		char ssphy_device[192] = "", ssphy_driver[512] = "";
		int pdphy_match = pdphy_platform_match(pdphy_device, pdphy_driver);
		int pdphy_bound = pdphy_match == 1 &&
			!str_eq(pdphy_driver, "<unbound>");
		int dt_ready, regcontract_ready, platform_match;
		char pdline[800], nb[24];
		int p = 0;
		diag_pdphy_live();
		diag_pdphy_irq_actions();
		p = addstr(pdline, 0, sizeof(pdline),
			   "FX3DIAG: PDPHY-PLATFORM match_result=");
		num2str(pdphy_match, nb);
		p = addstr(pdline, p, sizeof(pdline), nb);
		p = addstr(pdline, p, sizeof(pdline), " device=");
		p = addstr(pdline, p, sizeof(pdline),
			   pdphy_device[0] ? pdphy_device : "<not-unique>");
		p = addstr(pdline, p, sizeof(pdline), " driver=");
		p = addstr(pdline, p, sizeof(pdline),
			   pdphy_driver[0] ? pdphy_driver : "<unbound>");
		p = addstr(pdline, p, sizeof(pdline), " bound=");
		p = addstr(pdline, p, sizeof(pdline), pdphy_bound ? "1" : "0");
		p = addstr(pdline, p, sizeof(pdline), "\n");
		klog(pdline);
		dt_ready = ssphy_target_dt_ready();
		regcontract_ready = ssphy_target_regcontract_ready();
		platform_match = ssphy_platform_match(
			"/soc/ssphy@88e8000", ssphy_device, ssphy_driver);
		if (!pdphy_bound) {
			klog("FX3DIAG: SSPHY-LOAD skipped=1 reason=pdphy_not_bound\n");
		} else if (!dt_ready) {
			klog("FX3DIAG: SSPHY-LOAD skipped=1 reason=runtime_dt_mismatch\n");
		} else if (!regcontract_ready) {
			klog("FX3DIAG: SSPHY-LOAD skipped=1 reason=runtime_regcontract_mismatch\n");
		} else if (platform_match != 1) {
			klog("FX3DIAG: SSPHY-LOAD skipped=1 reason=platform_of_match_not_unique\n");
		} else {
			loadrep("/modules/phy-msm-ssusb-qmp.ko");
			{
				int retry, bound = 0;
				for (retry = 0; retry < 12; retry++) {
					ssphy_device[0] = 0;
					ssphy_driver[0] = 0;
					platform_match = ssphy_platform_match(
						"/soc/ssphy@88e8000", ssphy_device,
						ssphy_driver);
					if (platform_match == 1 &&
					    !str_eq(ssphy_driver, "<unbound>")) {
						bound = 1;
						break;
					}
					nsleep(1);
				}
				klog(bound ?
				     "FX3DIAG: SSPHY-WAIT result=BOUND wait_limit_s=12\n" :
				     "FX3DIAG: SSPHY-WAIT result=NOT-BOUND wait_limit_s=12\n");
			}
		}
	}
	/* D3: keep the D2 normal PHY init path, wait for the DWC3 UDC itself,
	 * then compose a minimal configfs ACM gadget and bind it to that UDC.
	 * No kernel module is changed by this variant. */
	/* S2: prove at runtime which DT the bootloader handed us before any USB
	 * consumer loads.  expect iommus=000000470000000000000000 (phandle 0x47
	 * = apps-smmu, #iommu-cells=2, args stream-id 0 / SID 0). */
	{
		char sline[600];
		int p = 0;
		sline[0] = 0;
		p = addstr(sline, p, sizeof(sline), "FX3S2: dt_ssusb_iommus=");
		p = addfile(sline, p, sizeof(sline), "",
		            "/sys/firmware/devicetree/base/soc/ssusb@a600000/iommus", 2);
		p = addstr(sline, p, sizeof(sline), " expect_hex=000000470000000000000000 apps_smmu_skip_init=");
		p = addstr(sline, p, sizeof(sline),
		           exists("/sys/firmware/devicetree/base/soc/apps-smmu@15000000/qcom,skip-init") ? "1" : "0");
		p = addstr(sline, p, sizeof(sline), " arm_smmu_module=");
		p = addstr(sline, p, sizeof(sline), exists("/sys/module/arm_smmu") ? "PRESENT" : "ABSENT");
		p = addstr(sline, p, sizeof(sline), " pullup=real\n");
		klog(sline);
	}
	klog("FX3UFS-E2: begin probe=partition-headers readonly=1 mount=0 format=0 max_wait_s=20\n");
	phase2_ufs_e2_probe();
	klog("FX3UFS-E2: end probe=partition-headers result=nonblocking\n");
	loadrep("/modules/phy-generic.ko");
	loadrep("/modules/redriver.ko");
	loadrep("/modules/eud.ko");
	loadrep("/modules/dwc3-msm.ko");
	{
		int retry, reg = 0, bound = 0, udc = 0;
		char dline[1000];
		int p;
		for (retry = 0; retry < 12; retry++) {
			reg = exists("/sys/bus/platform/drivers/msm-dwc3");
			bound = exists("/sys/bus/platform/drivers/msm-dwc3/a600000.ssusb");
			udc = exists("/sys/class/udc/a600000.dwc3");
			if (udc) break;
			nsleep(1);
		}
		p = addstr(dline, 0, sizeof(dline), "FX3DIAG: DWC3-PROBE driver_registered=");
		p = addstr(dline, p, sizeof(dline), reg ? "1" : "0");
		p = addstr(dline, p, sizeof(dline), " ssusb_driver_symlink=");
		p = addstr(dline, p, sizeof(dline), bound ? "BOUND" : "NOT-BOUND");
		p = addstr(dline, p, sizeof(dline), " ssusb_device=");
		p = addstr(dline, p, sizeof(dline), exists("/sys/bus/platform/devices/a600000.ssusb") ? "1" : "0");
		p = addstr(dline, p, sizeof(dline), " gdsc_only_param=0 udc=");
		p = addstr(dline, p, sizeof(dline), udc ? "PRESENT" : "absent");
		p = addstr(dline, p, sizeof(dline), " wait_target=udc wait_limit_s=12\n");
		klog(dline);
	}
	{
		int i, found = 0, sr = 0, ur = 0;
		char base[256], path[300], name[64], state[32], users[32], gline[800], nb[24];
		int p, q;
		nsleep(2);
		for (i = 0; i < 200; i++) {
			q = addstr(path, 0, sizeof(path), "/sys/class/regulator/regulator.");
			num2str(i, nb);
			q = addstr(path, q, sizeof(path), nb);
			q = addstr(path, q, sizeof(path), "/name");
			if (read_text_value(path, name, sizeof(name)) == 1 && str_eq(name, "usb30_prim_gdsc")) {
				found = 1;
				break;
			}
		}
		p = addstr(gline, 0, sizeof(gline), "FX3DIAG: GDSC-GATE result=");
		if (!found) {
			p = addstr(gline, p, sizeof(gline), "NOT-FOUND\n");
		} else {
			q = addstr(base, 0, sizeof(base), "/sys/class/regulator/regulator.");
			num2str(i, nb);
			q = addstr(base, q, sizeof(base), nb);
			q = addstr(path, 0, sizeof(path), base);
			q = addstr(path, q, sizeof(path), "/state");
			sr = read_text_value(path, state, sizeof(state));
			q = addstr(path, 0, sizeof(path), base);
			q = addstr(path, q, sizeof(path), "/num_users");
			ur = read_text_value(path, users, sizeof(users));
			p = addstr(gline, p, sizeof(gline), "FOUND state=");
			p = addstr(gline, p, sizeof(gline), sr == 1 ? state : "<unavailable>");
			p = addstr(gline, p, sizeof(gline), " num_users=");
			p = addstr(gline, p, sizeof(gline), ur == 1 ? users : "<unavailable>");
			q = addstr(path, 0, sizeof(path), base);
			q = addstr(path, q, sizeof(path), "/a600000.ssusb-USB3_GDSC");
			p = addstr(gline, p, sizeof(gline), " consumer_link=");
			p = addstr(gline, p, sizeof(gline), exists(path) ? "1" : "0");
			p = addstr(gline, p, sizeof(gline), "\n");
		}
		klog(gline);
	}
	{
		char uline[400];
		int p = 0;
		p = addstr(uline, 0, sizeof(uline), "FX3DIAG: UDC-STATE a600000=");
		p = addstr(uline, p, sizeof(uline), exists("/sys/class/udc/a600000.dwc3") ? "PRESENT" : "absent");
		p = addstr(uline, p, sizeof(uline), " class_dir=");
		p = addstr(uline, p, sizeof(uline), exists("/sys/class/udc") ? "1" : "0");
		p = addstr(uline, p, sizeof(uline), "\n");
		klog(uline);
	}
	if (exists("/sys/class/udc/a600000.dwc3")) {
		gadget_log_step("udc_present",0);
		phase2_adb_start();
	} else {
		gadget_log_step("udc_present",-2);
		klog("FX3DIAG: GADGET result=FAIL\n");
	}
	klog("FX3ISO: phase=msm-dwc3-phase2-adb; ssphy_load=1 arm_smmu_load=early-skip-init dwc3_load=1 gdsc_only=0 phy_init=allowed dt_ssusb_iommus=present iommu_dma=atomic gadget_pullup=real udc=observed gadget=functionfs-adb+icc-r3 window_s=60\n");


scm_capture_and_handoff:
	klog("FX3SCM: phase=capture_and_handoff reader_handoff_not_smc_health_proof=1\n");
	/* wait for deferred probe retries + all error output to hit console */
	{int i;for(i=0;i<15;i++)nsleep(1);}
	/* dump full kmsg to DDR 0xB0800000 before jumping - fx3kmsg does it at insmod time */
	diag();
	if(exists("/modules/fx3kmsg.ko"))loadrep("/modules/fx3kmsg.ko");
	else klog("FX3DIAG: fx3kmsg omitted (no compatible rebuilt module)\n");
	nsleep(1);
	long kfd=sc4(SYS_openat,AT_FDCWD,(long)"/rkernel",O_RDONLY,0);
	long ifd=sc4(SYS_openat,AT_FDCWD,(long)"/rinitrd",O_RDONLY,0);
	int extra;
	log_iso_inputs(kfd,ifd);
	if(kfd<0||ifd<0){log_iso_num("FX3ISO: kexec_file_load_failed rc=",-2);extra=90;goto out;}
	{
		static char cmdl[]="cgroup_disable=pressure rcupdate.rcu_expedited=1 rcu_nocbs=0-7 console=ttyMSM0,115200n8 earlycon=msm_geni_serial,0xa90000 androidboot.hardware=qcom androidboot.console=ttyMSM0 androidboot.memcg=1 lpm_levels.sleep_disabled=1 video=vfb:640x400,bpp=32,memsize=3072000 msm_rtb.filter=0x237 service_locator.enable=1 androidboot.usbcontroller=a600000.dwc3 swiotlb=2048 loop.max_part=7 cgroup.memory=nokmem,nosocket reboot=panic_warm panic=5 kpti=off buildvariant=user ignore_loglevel printk.disable_uart=1";
		log_iso_kexec("kexec_file_load_before",kfd,ifd,sizeof(cmdl)-1);
		long r=sc5(SYS_kexec_file_load,kfd,ifd,sizeof(cmdl),(long)cmdl,0);
		if(r<0){log_iso_num("FX3ISO: kexec_file_load_failed rc=",r);extra=40+(int)(-r>45?45:-r);goto out;}
		log_iso_num("FX3ISO: kexec_file_load_rc=",r);
	}
	sc4(SYS_reboot,LINUX_REBOOT_MAGIC1,LINUX_REBOOT_MAGIC2,LINUX_REBOOT_CMD_KEXEC,0);
	extra=100;
out:
	{int i;for(i=0;i<extra;i++)nsleep(1);}
	sc4(SYS_reboot,LINUX_REBOOT_MAGIC1,LINUX_REBOOT_MAGIC2,LINUX_REBOOT_CMD_RESTART,0);
	for(;;){}
}

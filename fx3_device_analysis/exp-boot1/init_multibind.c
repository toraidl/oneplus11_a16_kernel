/* init_multibind - rpmhreg/gcc bind gcc failure-mode probe.
 * Loads full clock chain incl rpmh-regulator, then:
 * bit0(1): a platform device whose name contains "gcc" exists
 * bit1(2): devices_deferred contains "gcc"
 * bit2(4): gcc-sm8250 driver has a bound device
 * bit3(8): debugfs mount ok (sanity)
 * extra = 10 + 5*bitmap ; decode vs control baseline
 */
typedef unsigned long u64;
#define AT_FDCWD (-100)
#define O_RDONLY 0
#define SYS_mount 40
#define SYS_openat 56
#define SYS_close 57
#define SYS_getdents64 61
#define SYS_read 63
#define SYS_nanosleep 101
#define SYS_reboot 142
#define SYS_clone 220
#define SYS_finit_module 273
#define SIGCHLD 17
#define LINUX_REBOOT_MAGIC1 0xfee1dead
#define LINUX_REBOOT_MAGIC2 672274793
#define LINUX_REBOOT_CMD_RESTART 0x1234567
struct timespec { long sec; long nsec; };
static inline long sc3(long n,long a,long b,long c){register long x0 asm("x0")=a;register long x1 asm("x1")=b;register long x2 asm("x2")=c;register long x8 asm("x8")=n;asm volatile("svc #0":"+r"(x0):"r"(x1),"r"(x2),"r"(x8):"memory");return x0;}
static inline long sc4(long n,long a,long b,long c,long d){register long x0 asm("x0")=a;register long x1 asm("x1")=b;register long x2 asm("x2")=c;register long x3 asm("x3")=d;register long x8 asm("x8")=n;asm volatile("svc #0":"+r"(x0):"r"(x1),"r"(x2),"r"(x3),"r"(x8):"memory");return x0;}
static inline long sc5(long n,long a,long b,long c,long d,long e){register long x0 asm("x0")=a;register long x1 asm("x1")=b;register long x2 asm("x2")=c;register long x3 asm("x3")=d;register long x4 asm("x4")=e;register long x8 asm("x8")=n;asm volatile("svc #0":"+r"(x0):"r"(x1),"r"(x2),"r"(x3),"r"(x4),"r"(x8):"memory");return x0;}
static void nsleep(int s){struct timespec ts={s,0};sc3(SYS_nanosleep,(long)&ts,0,0);}
static void wdchild(void){struct timespec ts={170,0};sc3(SYS_nanosleep,(long)&ts,0,0);sc4(SYS_reboot,LINUX_REBOOT_MAGIC1,LINUX_REBOOT_MAGIC2,LINUX_REBOOT_CMD_RESTART,0);for(;;){}}
static long load1(const char*p){long fd=sc4(SYS_openat,AT_FDCWD,(long)p,O_RDONLY,0);if(fd<0)return -2;long r=sc3(SYS_finit_module,fd,(long)"",0);sc3(SYS_close,fd,0,0);return r;}
static int contains(const char*hay,int hn,const char*ndl){int i,j;for(i=0;i<hn;i++){for(j=0;ndl[j];j++){if(hay[i+j]!=ndl[j])break;}if(!ndl[j])return 1;}return 0;}
static int isctl(const char*n){
	if(n[0]=='.')return 1;
	if(n[0]=='u'&&n[1]=='e')return 1;
	if(n[0]=='b'&&n[1]=='i')return 1;
	if(n[0]=='u'&&n[1]=='n')return 1;
	if(n[0]=='m'&&n[1]=='o'&&n[2]=='d')return 1;
	return 0;
}
static int dirscan_substr(const char*path,const char*sub){
	char buf[2048];
	long fd=sc4(SYS_openat,AT_FDCWD,(long)path,O_RDONLY|040000,0);
	if(fd<0)return 0;
	int found=0;
	for(;;){
		long n=sc3(SYS_getdents64,fd,(long)buf,sizeof(buf));
		if(n<=0)break;
		long p=0;
		while(p<n){
			unsigned short rl=*(unsigned short*)(buf+p+16);
			char*nm=buf+p+19;
			if(!isctl(nm)&&contains(nm,64,sub)){found=1;break;}
			p+=rl?rl:1;
		}
		if(found)break;
	}
	sc3(SYS_close,fd,0,0);
	return found;
}
static int drv_bound(const char*path){
	char buf[1536];
	long fd=sc4(SYS_openat,AT_FDCWD,(long)path,O_RDONLY|040000,0);
	if(fd<0)return 0;
	int found=0;
	for(;;){
		long n=sc3(SYS_getdents64,fd,(long)buf,sizeof(buf));
		if(n<=0)break;
		long p=0;
		while(p<n){
			unsigned short rl=*(unsigned short*)(buf+p+16);
			char*nm=buf+p+19;
			if(nm[0]&&!isctl(nm)){found=1;break;}
			p+=rl?rl:1;
		}
		if(found)break;
	}
	sc3(SYS_close,fd,0,0);
	return found;
}
static int filescan_substr(const char*path,const char*sub){
	static char fb[8192];
	long fd=sc4(SYS_openat,AT_FDCWD,(long)path,O_RDONLY,0);
	if(fd<0)return 0;
	long n=sc3(SYS_read,fd,(long)fb,sizeof(fb)-1);
	sc3(SYS_close,fd,0,0);
	if(n<=0)return 0;
	return contains(fb,n,sub);
}
static int dopen_flag(void){long fd=sc4(SYS_openat,AT_FDCWD,(long)"/sys/kernel/debug/devices_deferred",O_RDONLY,0);if(fd>=0){sc3(SYS_close,fd,0,0);return 1;}return 0;}
void _start(void){
	long pid=sc5(SYS_clone,SIGCHLD,0,0,0,0);if(pid==0)wdchild();
	int bitmap=0;
	sc5(SYS_mount,(long)"sysfs",(long)"/sys",(long)"sysfs",0,0);
	sc5(SYS_mount,(long)"debugfs",(long)"/sys/kernel/debug",(long)"debugfs",0,0);
	load1("/modules/qcom_ipc_logging.ko");
	load1("/modules/cmd-db.ko");
	load1("/modules/qcom_rpmh.ko");
	load1("/modules/clk-rpmh.ko");
	load1("/modules/gdsc-regulator.ko");
	load1("/modules/rpmh-regulator.ko");
	load1("/modules/clk-qcom.ko");
	load1("/modules/gcc-sm8250.ko");
	{int i;for(i=0;i<15;i++)nsleep(1);}
	if(dopen_flag())bitmap|=8;
	if(drv_bound("/sys/bus/platform/drivers/qcom,rpmh-regulator"))bitmap|=1;
	if(drv_bound("/sys/bus/platform/drivers/gcc-sm8250"))bitmap|=2;
	if(filescan_substr("/sys/kernel/debug/devices_deferred","gcc"))bitmap|=4;
	{int extra=10+5*(bitmap&7),i;for(i=0;i<extra;i++)nsleep(1);}
	sc4(SYS_reboot,LINUX_REBOOT_MAGIC1,LINUX_REBOOT_MAGIC2,LINUX_REBOOT_CMD_RESTART,0);
	for(;;){}
}

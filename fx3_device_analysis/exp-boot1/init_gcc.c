/* init_gcc3 - gcc with rpmh-regulator load+bind verification on ORIGINAL dist kernel.
 * Encodes outcome categorically in extra sleep before cold reboot:
 *   10      => finit_module ok AND driver bound
 *   20      => finit_module ok but /sys/module/cmd_db missing (anomaly)
 *   30      => module loaded but driver NOT bound
 *   40+errno=> finit_module failed with -errno (errno<60)
 *   100     => sysfs mount failed (probe invalid)
 */
typedef unsigned long u64;
#define AT_FDCWD (-100)
#define O_RDONLY 0
#define O_WRONLY 1
#define SYS_mount 40
#define SYS_openat 56
#define SYS_close 57
#define SYS_getdents64 61
#define SYS_write 64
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
static int dopen(const char*p){long fd=sc4(SYS_openat,AT_FDCWD,(long)p,O_RDONLY|040000,0);if(fd>=0){sc3(SYS_close,fd,0,0);return 1;}return 0;}
static int isctl(const char*n){
	if(n[0]=='.')return 1;
	if(n[0]=='u'&&n[1]=='e')return 1;
	if(n[0]=='b'&&n[1]=='i')return 1;
	if(n[0]=='u'&&n[1]=='n')return 1;
	if(n[0]=='m'&&n[1]=='o'&&n[2]=='d')return 1;
	return 0;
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
static long load1(const char*p){long fd=sc4(SYS_openat,AT_FDCWD,(long)p,O_RDONLY,0);if(fd<0)return -2;long r=sc3(SYS_finit_module,fd,(long)"",0);sc3(SYS_close,fd,0,0);return r;}
void _start(void){
	long pid=sc5(SYS_clone,SIGCHLD,0,0,0,0);if(pid==0)wdchild();
	int extra=100;
	long mr=sc5(SYS_mount,(long)"sysfs",(long)"/sys",(long)"sysfs",0,0);
	if(mr==0||mr==-16){
		long r1=load1("/modules/qcom_ipc_logging.ko");
		long r2=load1("/modules/cmd-db.ko");
		if((r1!=0&&r1!=-17)||(r2!=0&&r2!=-17)){extra=110;}
		else{
			long r0=load1("/modules/qcom_rpmh.ko");long rx=load1("/modules/clk-rpmh.ko");long rg=load1("/modules/gdsc-regulator.ko");long rr=load1("/modules/rpmh-regulator.ko");(void)rr;long ry=load1("/modules/clk-qcom.ko");long r=load1("/modules/gcc-sm8250.ko");(void)r0;(void)rx;(void)rg;(void)ry;
			if(r==0||r==-17){
				{int i;for(i=0;i<15;i++)nsleep(1);}
				if(!dopen("/sys/module/gcc_sm8250"))extra=20;
				else if(drv_bound("/sys/bus/platform/drivers/gcc-sm8250"))extra=10;
				else extra=30;
			}else{
				long e=-r;
				if(e>0&&e<59)extra=40+(int)e;
				else extra=99;
			}
		}
	}
	{int i;for(i=0;i<extra;i++)nsleep(1);}
	sc4(SYS_reboot,LINUX_REBOOT_MAGIC1,LINUX_REBOOT_MAGIC2,LINUX_REBOOT_CMD_RESTART,0);
	for(;;){}
}

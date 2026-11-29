/* P1 stock-kernel positive control init.
 * Goal: verify ramoops/pstore survival across a WARM reset on stock 4.19.
 * Flow:
 *  1. fork watchdog child: force plain RESTART (cold) at deadline if main stalls.
 *  2. mount procfs, parse /proc/misc for pmsg minor, mknod /dev/pmsg0.
 *  3. write unique markers to /dev/kmsg and /dev/pmsg0.
 *  4. reboot(RESTART2, "recovery") -> stock msm-poweroff sees non-empty cmd
 *     -> PON_POWER_OFF_WARM_RESET.
 *  5. fallback: if RESTART2 fails, plain RESTART (still returns device safely).
 */
typedef unsigned long u64;
#define AT_FDCWD (-100)
#define O_RDONLY 0
#define O_WRONLY 1
#define SYS_openat 56
#define SYS_close 57
#define SYS_write 64
#define SYS_read 63
#define SYS_nanosleep 101
#define SYS_reboot 142
#define SYS_clone 220
#define SYS_mount 40
#define SYS_mknodat 33
#define LINUX_REBOOT_MAGIC1 0xfee1dead
#define LINUX_REBOOT_MAGIC2 672274793
#define LINUX_REBOOT_CMD_RESTART 0x1234567
#define LINUX_REBOOT_CMD_RESTART2 0xa1b2c3d4
#define SIGCHLD 17
#define S_IFCHR 0020000
struct timespec { long sec; long nsec; };
static inline long sc3(long n,long a,long b,long c){register long x0 asm("x0")=a;register long x1 asm("x1")=b;register long x2 asm("x2")=c;register long x8 asm("x8")=n;asm volatile("svc #0":"+r"(x0):"r"(x1),"r"(x2),"r"(x8):"memory");return x0;}
static inline long sc4(long n,long a,long b,long c,long d){register long x0 asm("x0")=a;register long x1 asm("x1")=b;register long x2 asm("x2")=c;register long x3 asm("x3")=d;register long x8 asm("x8")=n;asm volatile("svc #0":"+r"(x0):"r"(x1),"r"(x2),"r"(x3),"r"(x8):"memory");return x0;}
static inline long sc5(long n,long a,long b,long c,long d,long e){register long x0 asm("x0")=a;register long x1 asm("x1")=b;register long x2 asm("x2")=c;register long x3 asm("x3")=d;register long x4 asm("x4")=e;register long x8 asm("x8")=n;asm volatile("svc #0":"+r"(x0):"r"(x1),"r"(x2),"r"(x3),"r"(x4),"r"(x8):"memory");return x0;}
static u64 len(const char*s){u64 n=0;while(s[n])n++;return n;}
static void wfd(long fd,const char*s){if(fd>=0){sc3(SYS_write,fd,(long)s,len(s));sc3(SYS_write,fd,(long)"\n",1);}}
static long kmsg_open(void){return sc4(SYS_openat,AT_FDCWD,(long)"/dev/kmsg",O_WRONLY,0);}
static void kmsg(long fd,const char*s){wfd(fd,s);}
static void nsleep(int s){struct timespec ts={s,0};sc3(SYS_nanosleep,(long)&ts,0,0);}
static void reboot_plain(void){sc4(SYS_reboot,LINUX_REBOOT_MAGIC1,LINUX_REBOOT_MAGIC2,LINUX_REBOOT_CMD_RESTART,0);}
static void reboot_recovery(void){
	static char cmd[16]="recovery";
	sc4(SYS_reboot,LINUX_REBOOT_MAGIC1,LINUX_REBOOT_MAGIC2,LINUX_REBOOT_CMD_RESTART2,(long)cmd);
}

/* parse /proc/misc buffer for the pmsg minor; returns minor or -1 */
static int parse_pmsg_minor(char*buf,long n){
	long i=0;
	while(i<n){
		while(i<n&&(buf[i]==' '||buf[i]=='\n'||buf[i]=='\t'))i++;
		int num=-1,v=0;
		while(i<n&&buf[i]>='0'&&buf[i]<='9'){v=v*10+(buf[i]-'0');num=1;i++;}
		while(i<n&&buf[i]==' ')i++;
		/* compare token with "pmsg" */
		if(num==1&&i+4<=n&&buf[i]=='p'&&buf[i+1]=='m'&&buf[i+2]=='s'&&buf[i+3]=='g')
			return v;
		while(i<n&&buf[i]!='\n')i++;
	}
	return -1;
}

void _start(void){
	/* watchdog child: unconditional cold restart at deadline */
	long pid=sc5(SYS_clone,SIGCHLD,0,0,0,0);
	if(pid==0){nsleep(100);reboot_plain();for(;;){}}

	long kf=kmsg_open();
	kmsg(kf,"6,0,0,-;FX3_P1CTRL_START");
	kmsg(kf,"6,0,0,-;FX3_P1CTRL_KMSG_LINE2");
	kmsg(kf,"6,0,0,-;FX3_P1CTRL_KMSG_LINE3");

	/* mount procfs so we can resolve the dynamic pmsg misc minor */
	sc5(SYS_mount,(long)"proc",(long)"/proc",(long)"proc",0,0);
	long pf=sc4(SYS_openat,AT_FDCWD,(long)"/proc/misc",O_RDONLY,0);
	int minor=-1;
	if(pf>=0){
		char buf[1024];
		long n=sc3(SYS_read,pf,(long)buf,1000);
		sc3(SYS_close,pf,0,0);
		if(n>0)minor=parse_pmsg_minor(buf,n);
	}
	if(minor>=0){
		long dev=(10<<8)|(minor&0xff);
		sc4(SYS_mknodat,AT_FDCWD,(long)"/dev/pmsg0",S_IFCHR|0600,dev);
		long mf=sc4(SYS_openat,AT_FDCWD,(long)"/dev/pmsg0",O_WRONLY,0);
		if(mf>=0){
			wfd(mf,"FX3_P1CTRL_PMSG_MARK");
			wfd(mf,"FX3_P1CTRL_PMSG_LINE2");
			sc3(SYS_close,mf,0,0);
			kmsg(kf,"6,0,0,-;FX3_P1CTRL_PMSG_WRITTEN");
		}else{
			kmsg(kf,"6,0,0,-;FX3_P1CTRL_PMSG_OPENFAIL");
		}
	}else{
		kmsg(kf,"6,0,0,-;FX3_P1CTRL_PMSG_NOMINOR");
	}

	nsleep(3);
	kmsg(kf,"6,0,0,-;FX3_P1CTRL_RESTART2_RECOVERY");
	reboot_recovery();
	/* only reached if RESTART2 failed */
	kmsg(kf,"6,0,0,-;FX3_P1CTRL_RESTART2_FAIL_COLD");
	nsleep(1);
	reboot_plain();
	for(;;){}
}

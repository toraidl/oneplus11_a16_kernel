/* DDR survival probe under stock kernel.
 * Writes unique marker to /dev/pmsg0 (ramoops DDR), verifies write() return,
 * encodes outcome in reboot timing:
 *   40s loop = pmsg write OK
 *   60s loop = write failed/short
 *   90s loop = no pmsg device at all (ramoops not probing)
 * Then RESTART2 "recovery" (hard reset on this device). If pstore in recovery
 * contains FX3_PMSG_DDRPROBE => DDR survives hard reset => log channel solved.
 * Watchdog child: cold restart at 150s deadline regardless.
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
#define SIGCHLD 17
#define S_IFCHR 0020000
#define LINUX_REBOOT_MAGIC1 0xfee1dead
#define LINUX_REBOOT_MAGIC2 672274793
#define LINUX_REBOOT_CMD_RESTART 0x1234567
#define LINUX_REBOOT_CMD_RESTART2 0xa1b2c3d4
struct timespec { long sec; long nsec; };
static inline long sc3(long n,long a,long b,long c){register long x0 asm("x0")=a;register long x1 asm("x1")=b;register long x2 asm("x2")=c;register long x8 asm("x8")=n;asm volatile("svc #0":"+r"(x0):"r"(x1),"r"(x2),"r"(x8):"memory");return x0;}
static inline long sc4(long n,long a,long b,long c,long d){register long x0 asm("x0")=a;register long x1 asm("x1")=b;register long x2 asm("x2")=c;register long x3 asm("x3")=d;register long x8 asm("x8")=n;asm volatile("svc #0":"+r"(x0):"r"(x1),"r"(x2),"r"(x3),"r"(x8):"memory");return x0;}
static inline long sc5(long n,long a,long b,long c,long d,long e){register long x0 asm("x0")=a;register long x1 asm("x1")=b;register long x2 asm("x2")=c;register long x3 asm("x3")=d;register long x4 asm("x4")=e;register long x8 asm("x8")=n;asm volatile("svc #0":"+r"(x0):"r"(x1),"r"(x2),"r"(x3),"r"(x4),"r"(x8):"memory");return x0;}
static u64 len(const char*s){u64 n=0;while(s[n])n++;return n;}
static void kmsg(const char*s){long fd=sc4(SYS_openat,AT_FDCWD,(long)"/dev/kmsg",O_WRONLY,0);if(fd>=0){sc3(SYS_write,fd,(long)s,len(s));sc3(SYS_close,fd,0,0);}}
static void nsleep(int s){struct timespec ts={s,0};sc3(SYS_nanosleep,(long)&ts,0,0);}
static int parse_pmsg_minor(char*buf,long n){
	long i=0;
	while(i<n){
		while(i<n&&(buf[i]==' '||buf[i]=='\n'||buf[i]=='\t'))i++;
		int num=-1,v=0;
		while(i<n&&buf[i]>='0'&&buf[i]<='9'){v=v*10+(buf[i]-'0');num=1;i++;}
		while(i<n&&buf[i]==' ')i++;
		if(num==1&&i+4<=n&&buf[i]=='p'&&buf[i+1]=='m'&&buf[i+2]=='s'&&buf[i+3]=='g')
			return v;
		while(i<n&&buf[i]!='\n')i++;
	}
	return -1;
}
static void wdchild(void){struct timespec ts={150,0};sc3(SYS_nanosleep,(long)&ts,0,0);sc4(SYS_reboot,LINUX_REBOOT_MAGIC1,LINUX_REBOOT_MAGIC2,LINUX_REBOOT_CMD_RESTART,0);for(;;){}}
void _start(void){
	long pid=sc5(SYS_clone,SIGCHLD,0,0,0,0);if(pid==0)wdchild();
	kmsg("6,0,0,-;FX3_DDRPROBE_START");
	sc5(SYS_mount,(long)"proc",(long)"/proc",(long)"proc",0,0);
	int loops=90;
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
			const char*m1="FX3_PMSG_DDRPROBE_LINE1_UNIQUE7f3a";
			const char*m2="FX3_PMSG_DDRPROBE_LINE2_WRITE_OK_CONFIRM";
			long w1=sc3(SYS_write,mf,(long)m1,len(m1));
			sc3(SYS_write,mf,(long)"\n",1);
			long w2=sc3(SYS_write,mf,(long)m2,len(m2));
			sc3(SYS_close,mf,0,0);
			if(w1==len(m1)&&w2==len(m2)){loops=40;kmsg("6,0,0,-;FX3_DDRPROBE_WRITE_OK");}
			else{loops=60;kmsg("6,0,0,-;FX3_DDRPROBE_WRITE_SHORT");}
		}else loops=60;
	}else kmsg("6,0,0,-;FX3_DDRPROBE_NOPMSG");
	/* timing oracle loop FIRST: total test-boot time encodes write outcome */
	{int i;for(i=0;i<loops;i++)nsleep(1);}
	kmsg("6,0,0,-;FX3_DDRPROBE_RESTART2");
	{static char cmd[16]="recovery";sc4(SYS_reboot,LINUX_REBOOT_MAGIC1,LINUX_REBOOT_MAGIC2,LINUX_REBOOT_CMD_RESTART2,(long)cmd);}
	nsleep(2);
	sc4(SYS_reboot,LINUX_REBOOT_MAGIC1,LINUX_REBOOT_MAGIC2,LINUX_REBOOT_CMD_RESTART,0);
	for(;;){}
}

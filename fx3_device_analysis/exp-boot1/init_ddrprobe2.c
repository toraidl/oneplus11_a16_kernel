/* DDR survival probe v2 under stock kernel.
 * Resolves /dev/pmsg0 major:minor from sysfs (dynamic major 252 on this
 * kernel, NOT a misc device). Writes unique markers to ramoops DDR via pmsg,
 * encodes outcome in reboot timing loop:
 *   40s = pmsg write OK (both lines full length)
 *   60s = write failed/short/open failed
 *   90s = no pmsg device in sysfs (ramoops not probing)
 * Then RESTART2 "recovery" (HARD reset on this device).
 * If pstore in recovery shows FX3_PMSG_DDRPROBE2 => DDR survives hard reset.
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
static void wdchild(void){struct timespec ts={150,0};sc3(SYS_nanosleep,(long)&ts,0,0);sc4(SYS_reboot,LINUX_REBOOT_MAGIC1,LINUX_REBOOT_MAGIC2,LINUX_REBOOT_CMD_RESTART,0);for(;;){}}
void _start(void){
	long pid=sc5(SYS_clone,SIGCHLD,0,0,0,0);if(pid==0)wdchild();
	kmsg("6,0,0,-;FX3_DDRPROBE2_START");
	sc5(SYS_mount,(long)"sysfs",(long)"/sys",(long)"sysfs",0,0);
	nsleep(3);
	int loops=90;
	char db[32];int ma=0,mi=0,di=0;
	db[0]=0;
	{long fd=sc4(SYS_openat,AT_FDCWD,(long)"/sys/class/pmsg/pmsg0/dev",O_RDONLY,0);
	if(fd>=0){long n=sc3(SYS_read,fd,(long)db,30);sc3(SYS_close,fd,0,0);if(n>0&&n<31)db[n]=0;}}
	if(db[0]){while(db[di]>='0'&&db[di]<='9')ma=ma*10+db[di++]-'0';if(db[di]==':')di++;while(db[di]>='0'&&db[di]<='9')mi=mi*10+db[di++]-'0';}
	if(ma){
		u64 dev=((u64)(ma&0xfff)<<8)|(mi&0xff)|((u64)(mi&~0xff)<<12)|(((u64)ma&~0xfff)<<32);
		sc4(SYS_mknodat,AT_FDCWD,(long)"/dev/pmsg0",S_IFCHR|0600,(long)dev);
		long mf=sc4(SYS_openat,AT_FDCWD,(long)"/dev/pmsg0",O_WRONLY,0);
		if(mf>=0){
			const char*m1="FX3_PMSG_DDRPROBE2_LINE1_UNIQUE9b2e";
			const char*m2="FX3_PMSG_DDRPROBE2_LINE2_WRITE_OK_CONFIRM";
			long w1=sc3(SYS_write,mf,(long)m1,len(m1));
			sc3(SYS_write,mf,(long)"\n",1);
			long w2=sc3(SYS_write,mf,(long)m2,len(m2));
			sc3(SYS_close,mf,0,0);
			if(w1==(long)len(m1)&&w2==(long)len(m2)){loops=40;kmsg("6,0,0,-;FX3_DDRPROBE2_WRITE_OK");}
			else{loops=60;kmsg("6,0,0,-;FX3_DDRPROBE2_WRITE_SHORT");}
		}else{loops=60;kmsg("6,0,0,-;FX3_DDRPROBE2_OPENFAIL");}
	}else kmsg("6,0,0,-;FX3_DDRPROBE2_NOPMSG");
	/* timing oracle loop FIRST: total test-boot time encodes outcome */
	{int i;for(i=0;i<loops;i++)nsleep(1);}
	kmsg("6,0,0,-;FX3_DDRPROBE2_RESTART2");
	{static char cmd[16]="recovery";sc4(SYS_reboot,LINUX_REBOOT_MAGIC1,LINUX_REBOOT_MAGIC2,LINUX_REBOOT_CMD_RESTART2,(long)cmd);}
	nsleep(2);
	sc4(SYS_reboot,LINUX_REBOOT_MAGIC1,LINUX_REBOOT_MAGIC2,LINUX_REBOOT_CMD_RESTART,0);
	for(;;){}
}

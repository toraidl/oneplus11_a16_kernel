/* init_kexecjump - load /rkernel+/rinitrd then JUMP. If jump fails encode errno timing.
 * success: never returns (second kernel controls). fail: extra=40+errno cold reboot. */
typedef unsigned long u64;
#define AT_FDCWD (-100)
#define O_RDONLY 0
#define SYS_openat 56
#define SYS_close 57
#define SYS_nanosleep 101
#define SYS_reboot 142
#define SYS_clone 220
#define SYS_kexec_file_load 294
#define SIGCHLD 17
#define LINUX_REBOOT_MAGIC1 0xfee1dead
#define LINUX_REBOOT_MAGIC2 672274793
#define LINUX_REBOOT_CMD_RESTART 0x1234567
#define LINUX_REBOOT_CMD_KEXEC 0x45584543
struct timespec { long sec; long nsec; };
static inline long sc3(long n,long a,long b,long c){register long x0 asm("x0")=a;register long x1 asm("x1")=b;register long x2 asm("x2")=c;register long x8 asm("x8")=n;asm volatile("svc #0":"+r"(x0):"r"(x1),"r"(x2),"r"(x8):"memory");return x0;}
static inline long sc4(long n,long a,long b,long c,long d){register long x0 asm("x0")=a;register long x1 asm("x1")=b;register long x2 asm("x2")=c;register long x3 asm("x3")=d;register long x8 asm("x8")=n;asm volatile("svc #0":"+r"(x0):"r"(x1),"r"(x2),"r"(x3),"r"(x8):"memory");return x0;}
static inline long sc5(long n,long a,long b,long c,long d,long e){register long x0 asm("x0")=a;register long x1 asm("x1")=b;register long x2 asm("x2")=c;register long x3 asm("x3")=d;register long x4 asm("x4")=e;register long x8 asm("x8")=n;asm volatile("svc #0":"+r"(x0):"r"(x1),"r"(x2),"r"(x3),"r"(x4),"r"(x8):"memory");return x0;}
static void nsleep(int s){struct timespec ts={s,0};sc3(SYS_nanosleep,(long)&ts,0,0);}
static void wdchild(void){struct timespec ts={170,0};sc3(SYS_nanosleep,(long)&ts,0,0);sc4(SYS_reboot,LINUX_REBOOT_MAGIC1,LINUX_REBOOT_MAGIC2,LINUX_REBOOT_CMD_RESTART,0);for(;;){}}
static long openf(const char*p){return sc4(SYS_openat,AT_FDCWD,(long)p,O_RDONLY,0);}
void _start(void){
	long pid=sc5(SYS_clone,SIGCHLD,0,0,0,0);if(pid==0)wdchild();
	{int i;for(i=0;i<20;i++)nsleep(1);}
	int extra;
	long kfd=openf("/rkernel");
	long ifd=openf("/rinitrd");
	if(kfd<0||ifd<0){extra=90;goto out;}
	{
		static char cmdl[]="console=ttyMSM0,115200n8 androidboot.hardware=qcom androidboot.console=ttyMSM0 lpm_levels.sleep_disabled=1 service_locator.enable=1 swiotlb=2048 loop.max_part=7 reboot=panic_cold panic=5 kpti=off buildvariant=user ignore_loglevel nokaslr";
		long r=sc5(SYS_kexec_file_load,kfd,ifd,sizeof(cmdl),(long)cmdl,0);
		if(r<0){extra=40+(int)(-r>45?45:-r);goto out;}
	}
	/* jump - never returns if successful */
	sc4(SYS_reboot,LINUX_REBOOT_MAGIC1,LINUX_REBOOT_MAGIC2,LINUX_REBOOT_CMD_KEXEC,0);
	extra=100; /* jump syscall returned = failure */
out:
	{int i;for(i=0;i<extra;i++)nsleep(1);}
	sc4(SYS_reboot,LINUX_REBOOT_MAGIC1,LINUX_REBOOT_MAGIC2,LINUX_REBOOT_CMD_RESTART,0);
	for(;;){}
}

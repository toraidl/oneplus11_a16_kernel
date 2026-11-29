/* tail-write DDR survival probe: insmod fx3pmem.ko, write unique marker to
 * unmanaged reserved tail 0xB0300000, timing-encode outcome, hard reboot.
 * 40s loop = write+verify OK; 90s = module/proc/write fail. */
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
#define SYS_finit_module 273
#define SIGCHLD 17
#define LINUX_REBOOT_MAGIC1 0xfee1dead
#define LINUX_REBOOT_MAGIC2 672274793
#define LINUX_REBOOT_CMD_RESTART 0x1234567
struct timespec { long sec; long nsec; };
static inline long sc3(long n,long a,long b,long c){register long x0 asm("x0")=a;register long x1 asm("x1")=b;register long x2 asm("x2")=c;register long x8 asm("x8")=n;asm volatile("svc #0":"+r"(x0):"r"(x1),"r"(x2),"r"(x8):"memory");return x0;}
static inline long sc4(long n,long a,long b,long c,long d){register long x0 asm("x0")=a;register long x1 asm("x1")=b;register long x2 asm("x2")=c;register long x3 asm("x3")=d;register long x8 asm("x8")=n;asm volatile("svc #0":"+r"(x0):"r"(x1),"r"(x2),"r"(x3),"r"(x8):"memory");return x0;}
static inline long sc5(long n,long a,long b,long c,long d,long e){register long x0 asm("x0")=a;register long x1 asm("x1")=b;register long x2 asm("x2")=c;register long x3 asm("x3")=d;register long x4 asm("x4")=e;register long x8 asm("x8")=n;asm volatile("svc #0":"+r"(x0):"r"(x1),"r"(x2),"r"(x3),"r"(x4),"r"(x8):"memory");return x0;}
static u64 len(const char*s){u64 n=0;while(s[n])n++;return n;}
static void kmsg(const char*s){long fd=sc4(SYS_openat,AT_FDCWD,(long)"/dev/kmsg",O_WRONLY,0);if(fd>=0){sc3(SYS_write,fd,(long)s,len(s));sc3(SYS_close,fd,0,0);}}
static void nsleep(int s){struct timespec ts={s,0};sc3(SYS_nanosleep,(long)&ts,0,0);}
static void wdchild(void){struct timespec ts={150,0};sc3(SYS_nanosleep,(long)&ts,0,0);sc4(SYS_reboot,LINUX_REBOOT_MAGIC1,LINUX_REBOOT_MAGIC2,LINUX_REBOOT_CMD_RESTART,0);for(;;){}}
static int wrstr(const char*p,const char*s){long fd=sc4(SYS_openat,AT_FDCWD,(long)p,O_WRONLY,0);long r=fd;if(fd>=0){r=sc3(SYS_write,fd,(long)s,len(s));sc3(SYS_close,fd,0,0);}return r;}
void _start(void){
	long pid=sc5(SYS_clone,SIGCHLD,0,0,0,0);if(pid==0)wdchild();
	kmsg("6,0,0,-;FX3_TAILWRITE_START");
	sc5(SYS_mount,(long)"proc",(long)"/proc",(long)"proc",0,0);
	int loops=90;
	long fd=sc4(SYS_openat,AT_FDCWD,(long)"/fx3pmem.ko",O_RDONLY,0);
	if(fd>=0){
		long r=sc3(SYS_finit_module,fd,(long)"",0);
		sc3(SYS_close,fd,0,0);
		if(r==0||r==-17){
			kmsg("6,0,0,-;FX3_TAILWRITE_MODOK");
			/* write unique marker: FX3TAIL + counter-ish bytes */
			long w=wrstr("/proc/fx3pmem","W 0xb0300000 4658355441494cAAA5BBB5CCC5DDD5");
			if(w>0){
				/* verify readback */
				wrstr("/proc/fx3pmem","R 0xb0300000 16");
				char rb[64];long rf=sc4(SYS_openat,AT_FDCWD,(long)"/proc/fx3pmem",O_RDONLY,0);
				long n=rf>=0?sc3(SYS_read,rf,(long)rb,63):0;
				if(rf>=0)sc3(SYS_close,rf,0,0);
				if(n>0)rb[n]=0;else rb[0]=0;
				int i,ok=1;const char*exp="4658355441494caaa5bbb5ccc5ddd5";
				for(i=0;exp[i]&&rb[i];i++)if(exp[i]!=rb[i]){ok=0;break;}
				if(ok&&i>=32){loops=40;kmsg("6,0,0,-;FX3_TAILWRITE_VERIFIED");}
				else{loops=60;kmsg("6,0,0,-;FX3_TAILWRITE_VERIFYFAIL");}
			}else loops=70;
		}else loops=80;
	}
	{int i;for(i=0;i<loops;i++)nsleep(1);}
	sc4(SYS_reboot,LINUX_REBOOT_MAGIC1,LINUX_REBOOT_MAGIC2,LINUX_REBOOT_CMD_RESTART,0);
	for(;;){}
}

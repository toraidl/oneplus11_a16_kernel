/* init_kexec - minimal kexec chain validator.
 * 1. mount proc/sys, wait 20s (kernel boot log accumulates in ramoops DDR)
 * 2. insmod fx3dtb.ko (sets dtb override to stock dtb)
 * 3. kexec_file_load(stock kernel + reader initramfs)
 * 4. reboot(LINUX_REBOOT_CMD_KEXEC) - soft jump, DDR preserved
 * fallback: if anything fails, sleep pattern then cold reboot (never hang)
 * timing oracle: total sleep before kexec encodes stage reached:
 *  20=full chain attempted, 40=modload fail, 50=kexecload fail, 60=missing files
 */
typedef unsigned long u64;
#define AT_FDCWD (-100)
#define O_RDONLY 0
#define O_WRONLY 1
#define SYS_openat 56
#define SYS_close 57
#define SYS_write 64
#define SYS_nanosleep 101
#define SYS_reboot 142
#define SYS_clone 220
#define SYS_mount 40
#define SYS_finit_module 273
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
static u64 len(const char*s){u64 n=0;while(s[n])n++;return n;}
static void kmsg(const char*s){long fd=sc4(SYS_openat,AT_FDCWD,(long)"/dev/kmsg",O_WRONLY,0);if(fd>=0){sc3(SYS_write,fd,(long)s,len(s));sc3(SYS_close,fd,0,0);}}
static void nsleep(int s){struct timespec ts={s,0};sc3(SYS_nanosleep,(long)&ts,0,0);}
static void wdchild(void){struct timespec ts={180,0};sc3(SYS_nanosleep,(long)&ts,0,0);sc4(SYS_reboot,LINUX_REBOOT_MAGIC1,LINUX_REBOOT_MAGIC2,LINUX_REBOOT_CMD_RESTART,0);for(;;){}}
static long openf(const char*p){return sc4(SYS_openat,AT_FDCWD,(long)p,O_RDONLY,0);}
void _start(void){
	long pid=sc5(SYS_clone,SIGCHLD,0,0,0,0);if(pid==0)wdchild();
	int stage=60;
	kmsg("6,0,0,-;FX3_KEXECNO_START");
	sc5(SYS_mount,(long)"proc",(long)"/proc",(long)"proc",0,0);
	/* let kernel boot/probe logs accumulate */
	{int i;for(i=0;i<20;i++)nsleep(1);}
	/* insmod fx3dtb.ko */
	long mf=openf("/nonexistent.ko");
	if(mf>=0){
		long r=sc3(SYS_finit_module,mf,(long)"",0);
		sc3(SYS_close,mf,0,0);
		if(r==0||r==-17){
			stage=50;
			kmsg("6,0,0,-;FX3_KEXEC_MODOK");
			long kf=openf("/rkernel");
			long iff=openf("/rinitrd");
			if(kf>=0&&iff>=0){
				static const char cmdl[]="console=ttyMSM0,115200n8 androidboot.hardware=qcom androidboot.console=ttyMSM0 androidboot.memcg=1 lpm_levels.sleep_disabled=1 service_locator.enable=1 swiotlb=2048 loop.max_part=7 cgroup.memory=nokmem,nosocket reboot=panic_cold kpti=off buildvariant=user androidboot.mode=normal";
				long kr=sc5(SYS_kexec_file_load,kf,iff,(long)sizeof(cmdl)-1,(long)cmdl,0);
				sc3(SYS_close,kf,0,0);sc3(SYS_close,iff,0,0);
				if(kr==0){
					stage=20;
					kmsg("6,0,0,-;FX3_KEXEC_LOADED_JUMPING");
					sc4(SYS_reboot,LINUX_REBOOT_MAGIC1,LINUX_REBOOT_MAGIC2,LINUX_REBOOT_CMD_KEXEC,0);
					/* if we return, kexec jump failed */
					kmsg("6,0,0,-;FX3_KEXEC_JUMP_FAILED");
					stage=25;
				}else{
					kmsg("6,0,0,-;FX3_KEXEC_LOADFAIL");
				}
			}
		}else kmsg("6,0,0,-;FX3_KEXEC_MODFAIL");
	}
	/* failure path: encode stage in extra sleep then cold reboot */
	{int extra=stage,i;for(i=0;i<extra;i++)nsleep(1);}
	sc4(SYS_reboot,LINUX_REBOOT_MAGIC1,LINUX_REBOOT_MAGIC2,LINUX_REBOOT_CMD_RESTART,0);
	for(;;){}
}

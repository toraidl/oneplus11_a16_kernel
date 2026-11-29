/* init_usbgadget - reader-side USB ACM gadget test. Sets up configfs acm gadget on a600000.dwc3.
 * If setup+bind OK: sleep 120 (signature = enumeration window). If any step fails: shorter sleeps encode stage. */
typedef unsigned long u64;
#define AT_FDCWD (-100)
#define O_RDONLY 0
#define O_WRONLY 1
#define SYS_mkdirat 34
#define SYS_mount 40
#define SYS_openat 56
#define SYS_close 57
#define SYS_write 64
#define SYS_symlinkat 36
#define SYS_nanosleep 101
#define SYS_reboot 142
#define SYS_clone 220
#define SIGCHLD 17
#define LINUX_REBOOT_MAGIC1 0xfee1dead
#define LINUX_REBOOT_MAGIC2 672274793
#define LINUX_REBOOT_CMD_RESTART 0x1234567
struct timespec { long sec; long nsec; };
static inline long sc3(long n,long a,long b,long c){register long x0 asm("x0")=a;register long x1 asm("x1")=b;register long x2 asm("x2")=c;register long x8 asm("x8")=n;asm volatile("svc #0":"+r"(x0):"r"(x1),"r"(x2),"r"(x8):"memory");return x0;}
static inline long sc4(long n,long a,long b,long c,long d){register long x0 asm("x0")=a;register long x1 asm("x1")=b;register long x2 asm("x2")=c;register long x3 asm("x3")=d;register long x8 asm("x8")=n;asm volatile("svc #0":"+r"(x0):"r"(x1),"r"(x2),"r"(x3),"r"(x8):"memory");return x0;}
static inline long sc5(long n,long a,long b,long c,long d,long e){register long x0 asm("x0")=a;register long x1 asm("x1")=b;register long x2 asm("x2")=c;register long x3 asm("x3")=d;register long x4 asm("x4")=e;register long x8 asm("x8")=n;asm volatile("svc #0":"+r"(x0):"r"(x1),"r"(x2),"r"(x3),"r"(x4),"r"(x8):"memory");return x0;}
static void nsleep(int s){struct timespec ts={s,0};sc3(SYS_nanosleep,(long)&ts,0,0);}
static void wdchild(void){struct timespec ts={150,0};sc3(SYS_nanosleep,(long)&ts,0,0);sc4(SYS_reboot,LINUX_REBOOT_MAGIC1,LINUX_REBOOT_MAGIC2,LINUX_REBOOT_CMD_RESTART,0);for(;;){}}
static void mkdirp(const char*p){sc4(SYS_mkdirat,AT_FDCWD,(long)p,0755,0);}
static int wr(const char*p,const char*v){
	long fd=sc4(SYS_openat,AT_FDCWD,(long)p,O_WRONLY,0);
	if(fd<0)return -1;
	int l=0;while(v[l])l++;
	long r=sc3(SYS_write,fd,(long)v,l);
	sc3(SYS_close,fd,0,0);
	return r<0?-1:0;
}
void _start(void){
	long pid=sc5(SYS_clone,SIGCHLD,0,0,0,0);if(pid==0)wdchild();
	int stage=0;
	sc5(SYS_mount,(long)"proc",(long)"/proc",(long)"proc",0,0);
	sc5(SYS_mount,(long)"sysfs",(long)"/sys",(long)"sysfs",0,0);
	mkdirp("/config");
	if(sc5(SYS_mount,(long)"configfs",(long)"/config",(long)"configfs",0,0)<0){stage=1;goto done;}
	mkdirp("/config/usb_gadget");
	mkdirp("/config/usb_gadget/g1");
	if(wr("/config/usb_gadget/g1/idVendor","0x22d9")<0){stage=2;goto done;}
	wr("/config/usb_gadget/g1/idProduct","0x9999");
	mkdirp("/config/usb_gadget/g1/functions");
	mkdirp("/config/usb_gadget/g1/functions/mass_storage.0");
	mkdirp("/config/usb_gadget/g1/configs");
	mkdirp("/config/usb_gadget/g1/configs/c.1");
	wr("/config/usb_gadget/g1/configs/c.1/MaxPower","500");
	if(sc4(SYS_symlinkat,(long)"/config/usb_gadget/g1/functions/mass_storage.0",AT_FDCWD,(long)"/config/usb_gadget/g1/configs/c.1/mass_storage.0",0)<0){stage=3;goto done;}
	if(wr("/config/usb_gadget/g1/UDC","a600000.dwc3")<0){stage=4;goto done;}
	/* success - long signature: enumeration window */
	{int i;for(i=0;i<120;i++)nsleep(1);}
	goto reboot;
done:
	/* encode stage: 20+stage*10 sec */
	{int e=20+stage*10,i;for(i=0;i<e;i++)nsleep(1);}
reboot:
	sc4(SYS_reboot,LINUX_REBOOT_MAGIC1,LINUX_REBOOT_MAGIC2,LINUX_REBOOT_CMD_RESTART,0);
	for(;;){}
}

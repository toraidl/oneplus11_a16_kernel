/* init_ffsdiag2 - ffs post-setup diagnostics. encodes ep1-open/write results in exfil window length.
 * decode: window(W) measured from UDC bind:
 *   open-fail:      W=30s
 *   write errno N:  W=40+N seconds (N small positive errno)
 *   write success:  continue normal full capture stream, W=120s
 * uses O_NONBLOCK ep1: EAGAIN(11)=not-configured-yet => W=51; other errnos distinct. */
typedef unsigned long u64;
#define AT_FDCWD (-100)
#define O_RDONLY 0
#define O_WRONLY 1
#define O_RDWR 2
#define O_NONBLOCK 04000
#define SYS_mkdirat 34
#define SYS_mount 40
#define SYS_mknodat 33
#define SYS_openat 56
#define SYS_close 57
#define SYS_read 63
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
static void wdchild(void){struct timespec ts={200,0};sc3(SYS_nanosleep,(long)&ts,0,0);sc4(SYS_reboot,LINUX_REBOOT_MAGIC1,LINUX_REBOOT_MAGIC2,LINUX_REBOOT_CMD_RESTART,0);for(;;){}}
static void mkdirp(const char*p){sc4(SYS_mkdirat,AT_FDCWD,(long)p,0755,0);}
static int wr(const char*p,const char*v){
	long fd=sc4(SYS_openat,AT_FDCWD,(long)p,O_WRONLY,0);
	if(fd<0)return -1;
	int l=0;while(v[l])l++;
	long r=sc3(SYS_write,fd,(long)v,l);
	sc3(SYS_close,fd,0,0);
	return r<0?-1:0;
}
#include "ffs_blobs.h"
static char io[256];
static void finish(int w){
	int i;for(i=0;i<w;i++)nsleep(1);
	sc4(SYS_reboot,LINUX_REBOOT_MAGIC1,LINUX_REBOOT_MAGIC2,LINUX_REBOOT_CMD_RESTART,0);
	for(;;){}
}
void _start(void){
	long pid=sc5(SYS_clone,SIGCHLD,0,0,0,0);if(pid==0)wdchild();
	sc5(SYS_mount,(long)"proc",(long)"/proc",(long)"proc",0,0);
	sc5(SYS_mount,(long)"sysfs",(long)"/sys",(long)"sysfs",0,0);
	mkdirp("/dev/ffs");
	mkdirp("/config");
	sc5(SYS_mount,(long)"configfs",(long)"/config",(long)"configfs",0,0);
	mkdirp("/config/usb_gadget");
	mkdirp("/config/usb_gadget/g1");
	wr("/config/usb_gadget/g1/idVendor","0x22d9");
	wr("/config/usb_gadget/g1/idProduct","0x2767");
	mkdirp("/config/usb_gadget/g1/functions");
	mkdirp("/config/usb_gadget/g1/functions/ffs.fx3");
	sc5(SYS_mount,(long)"fx3",(long)"/dev/ffs",(long)"functionfs",0,0);
	long e0=sc4(SYS_openat,AT_FDCWD,(long)"/dev/ffs/ep0",O_RDWR,0);
	if(e0>=0){
		sc3(SYS_write,e0,(long)descs,sizeof(descs));
		sc3(SYS_write,e0,(long)strs,sizeof(strs));
	}
	mkdirp("/config/usb_gadget/g1/configs");
	mkdirp("/config/usb_gadget/g1/configs/c.1");
	wr("/config/usb_gadget/g1/configs/c.1/MaxPower","500");
	sc4(SYS_symlinkat,(long)"/config/usb_gadget/g1/functions/ffs.fx3",AT_FDCWD,(long)"/config/usb_gadget/g1/configs/c.1/ffs.fx3",0);
	wr("/config/usb_gadget/g1/UDC","a600000.dwc3");
	/* wait for host enumerate+configure */
	int i;for(i=0;i<10;i++)nsleep(1);
	/* try open ep1 nonblock */
	long e1=sc4(SYS_openat,AT_FDCWD,(long)"/dev/ffs/ep1",O_RDWR|O_NONBLOCK,0);
	if(e1<0)finish(30);
	io[0]='D';io[1]='I';io[2]='A';io[3]='G';
	long w=sc3(SYS_write,e1,(long)io,64);
	if(w>0)finish(120);   /* write accepted - configured! */
	if(w<0){
		long e=-w;
		if(e>60)e=60;
		finish(40+(int)e);  /* encode errno */
	}
	finish(35); /* w==0 weird */
}

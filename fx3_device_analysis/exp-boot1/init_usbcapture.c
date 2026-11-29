/* init_usbcapture v2 - FAT-image mass_storage exfil:
 * backing file = FAT template (/fatbase.img), capture data written at CAPOFF in CAP.BIN region.
 * capture source: /dev/mem pread64 at 0xB0000000 (ramoops 4MB). host automounts usb drive. */
typedef unsigned long u64;
#define AT_FDCWD (-100)
#define O_RDONLY 0
#define O_WRONLY 1
#define O_CREAT 0100
#define O_TRUNC 01000
#define SYS_mkdirat 34
#define SYS_mount 40
#define SYS_mknodat 33
#define SYS_openat 56
#define SYS_close 57
#define SYS_read 63
#define SYS_write 64
#define SYS_pread64 67
#define SYS_pwrite64 68
#define SYS_symlinkat 36
#define SYS_nanosleep 101
#define SYS_reboot 142
#define SYS_clone 220
#define SIGCHLD 17
#define LINUX_REBOOT_MAGIC1 0xfee1dead
#define LINUX_REBOOT_MAGIC2 672274793
#define LINUX_REBOOT_CMD_RESTART 0x1234567
#define CAPOFF 0x14800
#define RAMOOPS_PHYS 0xb0000000ULL
#define RAMOOPS_SIZE (4*1024*1024)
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
static char io[65536];
void _start(void){
	long pid=sc5(SYS_clone,SIGCHLD,0,0,0,0);if(pid==0)wdchild();
	sc5(SYS_mount,(long)"proc",(long)"/proc",(long)"proc",0,0);
	sc5(SYS_mount,(long)"sysfs",(long)"/sys",(long)"sysfs",0,0);
	sc5(SYS_mount,(long)"tmpfs",(long)"/tmp",(long)"tmpfs",0,0);
	/* copy fat template into backing file */
	long ff=sc4(SYS_openat,AT_FDCWD,(long)"/fatbase.img",O_RDONLY,0);
	long bf=sc4(SYS_openat,AT_FDCWD,(long)"/tmp/ms.bin",O_WRONLY|O_CREAT|O_TRUNC,0644);
	if(ff>=0&&bf>=0){
		long n;
		while((n=sc3(SYS_read,ff,(long)io,65536))>0)sc3(SYS_write,bf,(long)io,n);
	}
	if(ff>=0)sc3(SYS_close,ff,0,0);
	/* write magic header at CAPOFF */
	if(bf>=0){
		io[0]='F';io[1]='X';io[2]='3';io[3]='C';io[4]='A';io[5]='P';io[6]='0';io[7]='2';
		sc5(SYS_pwrite64,bf,(long)io,16,CAPOFF,0);
	}
	/* capture ramoops via /dev/mem */
	sc4(SYS_mknodat,AT_FDCWD,(long)"/dev/mem",0600,0x101);
	long mf=sc4(SYS_openat,AT_FDCWD,(long)"/dev/mem",O_RDONLY,0);
	unsigned long got=0;
	if(mf>=0&&bf>=0){
		unsigned long off=0;
		while(off<RAMOOPS_SIZE){
			long r=sc5(SYS_pread64,mf,(long)io,65536,RAMOOPS_PHYS+off,0);
			if(r<=0)break;
			sc5(SYS_pwrite64,bf,(long)io,r,CAPOFF+16+off,0);
			off+=r;got+=r;
		}
		sc3(SYS_close,mf,0,0);
	}
	/* record capture length in header bytes 8-11 */
	if(bf>=0){
		io[8]=got&0xff;io[9]=(got>>8)&0xff;io[10]=(got>>16)&0xff;io[11]=(got>>24)&0xff;
		sc5(SYS_pwrite64,bf,(long)io,16,CAPOFF,0);
		sc3(SYS_close,bf,0,0);
	}
	/* gadget setup */
	mkdirp("/config");
	sc5(SYS_mount,(long)"configfs",(long)"/config",(long)"configfs",0,0);
	mkdirp("/config/usb_gadget");
	mkdirp("/config/usb_gadget/g1");
	wr("/config/usb_gadget/g1/idVendor","0x22d9");
	wr("/config/usb_gadget/g1/idProduct","0x2767");
	mkdirp("/config/usb_gadget/g1/functions");
	mkdirp("/config/usb_gadget/g1/functions/mass_storage.0");
	wr("/config/usb_gadget/g1/functions/mass_storage.0/lun.0/file","/tmp/ms.bin");
	wr("/config/usb_gadget/g1/functions/mass_storage.0/lun.0/ro","1");
	mkdirp("/config/usb_gadget/g1/configs");
	mkdirp("/config/usb_gadget/g1/configs/c.1");
	wr("/config/usb_gadget/g1/configs/c.1/MaxPower","500");
	sc4(SYS_symlinkat,(long)"/config/usb_gadget/g1/functions/mass_storage.0",AT_FDCWD,(long)"/config/usb_gadget/g1/configs/c.1/mass_storage.0",0);
	wr("/config/usb_gadget/g1/UDC","a600000.dwc3");
	{int i;for(i=0;i<120;i++)nsleep(1);}
	sc4(SYS_reboot,LINUX_REBOOT_MAGIC1,LINUX_REBOOT_MAGIC2,LINUX_REBOOT_CMD_RESTART,0);
	for(;;){}
}

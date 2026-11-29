/* init_ffsexfil - functionfs vendor-bulk exfil channel.
 * streams ramoops capture over bulk IN ep1 to host. no kernel driver conflicts. */
typedef unsigned long u64;
#define AT_FDCWD (-100)
#define O_RDONLY 0
#define O_WRONLY 1
#define SYS_mkdirat 34
#define SYS_mount 40
#define SYS_mknodat 33
#define SYS_openat 56
#define SYS_close 57
#define SYS_read 63
#define SYS_write 64
#define SYS_pread64 67
#define SYS_symlinkat 36
#define SYS_nanosleep 101
#define SYS_reboot 142
#define SYS_clone 220
#define SIGCHLD 17
#define LINUX_REBOOT_MAGIC1 0xfee1dead
#define LINUX_REBOOT_MAGIC2 672274793
#define LINUX_REBOOT_CMD_RESTART 0x1234567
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
/* descriptors blob: v2 head + fs_count + fs descs + hs_count + hs descs (fs/hs identical) */
static unsigned char descs[] = {
	3,0,0,0,66,0,0,0,3,0,0,0,3,0,0,0,3,0,0,0,9,4,0,0,2,255,66,1,1,7,5,129,2,64,0,0,7,5,2,2,64,0,0,9,4,0,0,2,255,66,1,1,7,5,129,2,0,2,0,7,5,2,2,0,2,0,
};
static unsigned char strs[] = {
	2,0,0,0,22,0,0,0,1,0,0,0,1,0,0,0,9,4,102,120,51,0,
};
static char io[65536];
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
	long e0=sc4(SYS_openat,AT_FDCWD,(long)"/dev/ffs/ep0",O_WRONLY,0);
	if(e0>=0){
		sc3(SYS_write,e0,(long)descs,sizeof(descs));
		sc3(SYS_write,e0,(long)strs,sizeof(strs));
	}
	mkdirp("/config/usb_gadget/g1/configs");
	mkdirp("/config/usb_gadget/g1/configs/c.1");
	wr("/config/usb_gadget/g1/configs/c.1/MaxPower","500");
	sc4(SYS_symlinkat,(long)"/config/usb_gadget/g1/functions/ffs.fx3",AT_FDCWD,(long)"/config/usb_gadget/g1/configs/c.1/ffs.fx3",0);
	wr("/config/usb_gadget/g1/UDC","a600000.dwc3");
	/* load fx3roops module and open its proc file as ramoops source */
	long mf=-1;
	{
		long kf=sc4(SYS_openat,AT_FDCWD,(long)"/fx3roops.ko",O_RDONLY,0);
		if(kf>=0){
			sc4(273,kf,(long)"",0,0); /* finit_module */
			sc3(SYS_close,kf,0,0);
		}
		int ti;for(ti=0;ti<20;ti++){
			mf=sc4(SYS_openat,AT_FDCWD,(long)"/proc/fx3roops",O_RDONLY,0);
			if(mf>=0)break;
			nsleep(1);
		}
	}
	/* open ep1 (bulk IN, device writes) */
	long ep1=-1;
	{int i;for(i=0;i<20;i++){
		ep1=sc4(SYS_openat,AT_FDCWD,(long)"/dev/ffs/ep1",O_WRONLY,0);
		if(ep1>=0)break;
		nsleep(1);
	}}
	/* header FX3C then stream: retry writes - ENODEV(19)/EAGAIN(11) mean not-configured-yet */
	long epw=ep1;
	io[0]='F';io[1]='X';io[2]='3';io[3]='C';io[4]='A';io[5]='P';io[6]='0';io[7]='3';
	if(epw>=0){
		int rt;
		for(rt=0;rt<600;rt++){
			long w=sc3(SYS_write,epw,(long)io,16);
			if(w>0)break;
			if(w!=-19&&w!=-11)break;
			struct timespec ts={0,50000000};sc3(SYS_nanosleep,(long)&ts,0,0);
		}
	}
	unsigned long off=0;
	while(off<RAMOOPS_SIZE){
		long r=-1;
		if(mf>=0)r=sc3(SYS_read,mf,(long)io,65536);
		if(r<=0){
			int z;for(z=0;z<64;z++)io[z]=0;
			r=65536;
		}
		if(epw>=0){
			int rt,ok=0;
			for(rt=0;rt<600;rt++){
				long w=sc3(SYS_write,epw,(long)io,r);
				if(w>0){ok=1;break;}
				if(w!=-19&&w!=-11)break;
				struct timespec ts={0,50000000};sc3(SYS_nanosleep,(long)&ts,0,0);
			}
			if(!ok)break;
		}
		off+=r;
	}
	/* stay up for exfil window */
	{int i;for(i=0;i<110;i++)nsleep(1);}
	sc4(SYS_reboot,LINUX_REBOOT_MAGIC1,LINUX_REBOOT_MAGIC2,LINUX_REBOOT_CMD_RESTART,0);
	for(;;){}
}

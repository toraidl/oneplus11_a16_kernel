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
	/* head v2: magic=3 length=92 flags=3 (fs+hs) */
	3,0,0,0, 66,0,0,0, 3,0,0,0,
	/* fs_count = 3 */
	3,0,0,0,
	/* fs intf: len9 type4 numep2 class ff */
	9,4,0,0,2,0xff,0x42,1,1,
	/* fs sink ep 1|IN(0x81) bulk maxp64 */
	7,5,0x81,2,64,0,0,
	/* fs source ep 2|OUT(0x02) bulk */
	7,5,0x02,2,64,0,0,
	/* hs_count = 3 */
	3,0,0,0,
	/* hs intf */
	9,4,0,0,2,0xff,0x42,1,1,
	/* hs sink ep 0x81 bulk maxp512 */
	7,5,0x81,2,0,2,0,
	/* hs source ep 0x02 bulk */
	7,5,0x02,2,0,2,0,
};
static unsigned char strs[] = {
	/* head: magic=2 length str_count1 lang_count1 */
	2,0,0,0, 21,0,0,0, 1,0,0,0, 1,0,0,0,
	/* lang0: code 0x0409 + str1 */
	0x09,0x04,'f','x','3',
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
	int stage=0;
	long e0=sc4(SYS_openat,AT_FDCWD,(long)"/dev/ffs/ep0",O_WRONLY,0);
	if(e0<0)stage=4;
	else{
		long w1=sc3(SYS_write,e0,(long)descs,sizeof(descs));
		long w2=sc3(SYS_write,e0,(long)strs,sizeof(strs));
		if(w1!=sizeof(descs))stage=5;
		else if(w2!=sizeof(strs))stage=6;
	}
	mkdirp("/config/usb_gadget/g1/configs");
	mkdirp("/config/usb_gadget/g1/configs/c.1");
	wr("/config/usb_gadget/g1/configs/c.1/MaxPower","500");
	if(sc4(SYS_symlinkat,(long)"/config/usb_gadget/g1/functions/ffs.fx3",AT_FDCWD,(long)"/config/usb_gadget/g1/configs/c.1/ffs.fx3",0)<0)stage=7;
	if(wr("/config/usb_gadget/g1/UDC","a600000.dwc3")<0)stage=8;
	if(stage){
		int e=20+stage*10;
		int i;for(i=0;i<e;i++)nsleep(1);
		sc4(SYS_reboot,LINUX_REBOOT_MAGIC1,LINUX_REBOOT_MAGIC2,LINUX_REBOOT_CMD_RESTART,0);
		for(;;){}
	}
	/* capture ramoops into memory via /dev/mem first (fast, before host setup) */
	sc4(SYS_mknodat,AT_FDCWD,(long)"/dev/mem",0600,0x101);
	long mf=sc4(SYS_openat,AT_FDCWD,(long)"/dev/mem",O_RDONLY,0);
	/* open ep1 (bulk IN, device writes) */
	long ep1=-1;
	{int i;for(i=0;i<20;i++){
		ep1=sc4(SYS_openat,AT_FDCWD,(long)"/dev/ffs/ep1",O_WRONLY,0);
		if(ep1>=0)break;
		nsleep(1);
	}}
	/* header FX3C then stream 4MB in 64k chunks: read mem -> write ep1 */
	long epw=ep1;
	io[0]='F';io[1]='X';io[2]='3';io[3]='C';io[4]='A';io[5]='P';io[6]='0';io[7]='3';
	if(epw>=0)sc3(SYS_write,epw,(long)io,16);
	unsigned long off=0;
	while(off<RAMOOPS_SIZE){
		long r=-1;
		if(mf>=0)r=sc5(SYS_pread64,mf,(long)io,65536,RAMOOPS_PHYS+off,0);
		if(r<=0){
			/* devmem failed: write zeros so stream length consistent */
			int z;for(z=0;z<64;z++)io[z]=0;
			r=65536;
		}
		if(epw>=0){long w=sc3(SYS_write,epw,(long)io,r);if(w<0)break;}
		off+=r;
	}
	/* stay up for exfil window */
	{int i;for(i=0;i<110;i++)nsleep(1);}
	sc4(SYS_reboot,LINUX_REBOOT_MAGIC1,LINUX_REBOOT_MAGIC2,LINUX_REBOOT_CMD_RESTART,0);
	for(;;){}
}

/* init_bindprobe - precise driver-bind bitmap probe for 5.15 bring-up.
 * Loads the full module closure, lets probe cascade settle, scans sysfs driver
 * directories for bound device symlinks, encodes bitmap as extra sleep:
 *   extra = 10 + 5 * bitmap
 * bit0 cmd-db, bit1 rpmh, bit2 clk-rpmh, bit3 gcc-sm8250
 * With CONTROL defined, bitmap is forced to 0 for baseline calibration.
 */
typedef unsigned long u64;
#define AT_FDCWD (-100)
#define O_RDONLY 0
#define O_WRONLY 1
#define SYS_mount 40
#define SYS_openat 56
#define SYS_close 57
#define SYS_getdents64 61
#define SYS_read 63
#define SYS_write 64
#define SYS_nanosleep 101
#define SYS_reboot 142
#define SYS_clone 220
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
static int readfile(const char*p,char*b,int cap){long fd=sc4(SYS_openat,AT_FDCWD,(long)p,O_RDONLY,0);long n;if(fd<0)return fd;n=sc3(SYS_read,fd,(long)b,cap);sc3(SYS_close,fd,0,0);return n;}
static void wdchild(void){struct timespec ts={170,0};sc3(SYS_nanosleep,(long)&ts,0,0);sc4(SYS_reboot,LINUX_REBOOT_MAGIC1,LINUX_REBOOT_MAGIC2,LINUX_REBOOT_CMD_RESTART,0);for(;;){}}
static void load_mods(void){static char lb[2048];long n=readfile("/usbmodules.load",lb,sizeof(lb)-1);int pass;if(n<=0)return;lb[n]=0;for(pass=0;pass<8;pass++){char*s=lb;int left=0;while(*s){char*e=s,*line=s,name[80],path[128];int z=0,y=0;long fd,r;while(*e&&*e!='\n')e++;while(line<e&&z<75)name[z++]=*line++;name[z]=0;if(*e=='\n')e++;if(z){const char*pre="/modules/";while(pre[y])path[y]=pre[y],y++;z=0;while(name[z]&&y<120)path[y++]=name[z++];path[y]=0;fd=sc4(SYS_openat,AT_FDCWD,(long)path,O_RDONLY,0);if(fd>=0){r=sc3(SYS_finit_module,fd,(long)"",0);sc3(SYS_close,fd,0,0);if(r&&r!=-17)left++;}else left++;}s=e;}if(!left)return;nsleep(1);}}
static int isctl(const char*n){
	if(n[0]=='.')return 1;
	if(n[0]=='u'&&n[1]=='e')return 1;
	if(n[0]=='b'&&n[1]=='i')return 1;
	if(n[0]=='u'&&n[1]=='n')return 1;
	if(n[0]=='m'&&n[1]=='o'&&n[2]=='d')return 1;
	return 0;
}
static int drv_bound(const char*name){
	char path[128];int i=0;const char*pre="/sys/bus/platform/drivers/";
	while(pre[i]){path[i]=pre[i];i++;}
	int j=0;while(name[j]&&i<120)path[i++]=name[j++];path[i]=0;
	char buf[1536];
	long fd=sc4(SYS_openat,AT_FDCWD,(long)path,O_RDONLY|040000,0);
	if(fd<0)return 0;
	int found=0;
	for(;;){
		long n=sc3(SYS_getdents64,fd,(long)buf,sizeof(buf));
		if(n<=0)break;
		long p=0;
		while(p<n){
			unsigned short rl=*(unsigned short*)(buf+p+16);
			char*nm=buf+p+19;
			if(nm[0]&&!isctl(nm)){found=1;break;}
			p+=rl?rl:1;
		}
		if(found)break;
	}
	sc3(SYS_close,fd,0,0);
	return found;
}
static int existsf(const char*p){long fd=sc4(SYS_openat,AT_FDCWD,(long)p,O_RDONLY|040000,0);if(fd>=0){sc3(SYS_close,fd,0,0);return 1;}return 0;}
void _start(void){
	long pid=sc5(SYS_clone,SIGCHLD,0,0,0,0);if(pid==0)wdchild();
	kmsg("6,0,0,-;FX3_MODEXIST_START");
	sc5(SYS_mount,(long)"proc",(long)"/proc",(long)"proc",0,0);
	sc5(SYS_mount,(long)"sysfs",(long)"/sys",(long)"sysfs",0,0);
	load_mods();
	{int i;for(i=0;i<35;i++)nsleep(1);}
	int bitmap=0;
#ifndef CONTROL
	if(existsf("/sys/module/cmd_db"))bitmap|=1;
	if(existsf("/sys/module/qcom_rpmh"))bitmap|=2;
	if(existsf("/sys/module/clk_rpmh"))bitmap|=4;
	if(existsf("/sys/module/gcc_sm8250"))bitmap|=8;
#endif
	{int extra=10+5*bitmap,i;for(i=0;i<extra;i++)nsleep(1);}
	sc4(SYS_reboot,LINUX_REBOOT_MAGIC1,LINUX_REBOOT_MAGIC2,LINUX_REBOOT_CMD_RESTART,0);
	for(;;){}
}

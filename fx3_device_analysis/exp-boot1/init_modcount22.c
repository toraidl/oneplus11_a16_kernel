/* deferred-probe bitmap oracle: load modules, wait, scan devices_deferred,
 * encode bitmap in reboot delay. cold-reset+watchdog safe. */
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
#define SYS_finit_module 273
#define SYS_clone 220
#define SYS_mount 40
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
static void load_mods(void){static char lb[2048];long n=readfile("/usbmodules.load",lb,sizeof(lb)-1);int pass;if(n<=0)return;lb[n]=0;for(pass=0;pass<6;pass++){char*s=lb;int left=0;while(*s){char*e=s,*line=s,name[80],path[128];int z=0,y=0;long fd,r;while(*e&&*e!='\n')e++;while(line<e&&z<75)name[z++]=*line++;name[z]=0;if(*e=='\n')e++;if(z){const char*pre="/modules/";while(pre[y])path[y]=pre[y],y++;z=0;while(name[z]&&y<120)path[y++]=name[z++];path[y]=0;fd=sc4(SYS_openat,AT_FDCWD,(long)path,O_RDONLY,0);if(fd>=0){r=sc3(SYS_finit_module,fd,(long)"",0);sc3(SYS_close,fd,0,0);if(r&&r!=-17)left++;}else left++;}s=e;}if(!left)return;nsleep(1);}}
static int has_substr(char*b,long n,const char*sub){long i;int j;for(i=0;i<n;i++){for(j=0;sub[j];j++){if(i+j>=n||b[i+j]!=sub[j])break;}if(sub[j]==0)return 1;}return 0;}
static void wdchild(void){struct timespec ts={200,0};sc3(SYS_nanosleep,(long)&ts,0,0);sc4(SYS_reboot,LINUX_REBOOT_MAGIC1,LINUX_REBOOT_MAGIC2,LINUX_REBOOT_CMD_RESTART,0);for(;;){}}
void _start(void){
	long pid=sc5(SYS_clone,SIGCHLD,0,0,0,0);if(pid==0)wdchild();
	kmsg("FX3_MODCOUNT22_START\n");
	/* count successful module loads: finit_module r==0 or -EEXIST(-17) */
	static char lb[2048];
	long n=readfile("/usbmodules.load",lb,sizeof(lb)-1);
	int cnt=0;
	if(n>0){
		lb[n]=0;
		int pass;
		for(pass=0;pass<8;pass++){
			char*s=lb;int left=0;
			while(*s){
				char*e=s,*line=s,name[80],path[128];int z=0,y=0;long fd,r;
				while(*e&&*e!='\n')e++;
				while(line<e&&z<75)name[z++]=*line++;
				name[z]=0;if(*e=='\n')e++;
				if(z){
					const char*pre="/modules/";while(pre[y])path[y]=pre[y],y++;z=0;
					while(name[z]&&y<120)path[y++]=name[z++];path[y]=0;
					fd=sc4(SYS_openat,AT_FDCWD,(long)path,O_RDONLY,0);
					if(fd>=0){
						r=sc3(SYS_finit_module,fd,(long)"",0);
						sc3(SYS_close,fd,0,0);
						if(r==0||r==-17)cnt++;
						else left++;
					}else left++;
				}
				s=e;
			}
			if(!left)break;
			nsleep(1);
		}
	}
	/* cnt counts each success PER PASS - wrong: recount once cleanly */
	/* simpler: after retries, do a final single pass counting -EEXIST as loaded */
	cnt=0;
	{char*s=lb;
	while(*s){
		char*e=s,*line=s,name[80],path[128];int z=0,y=0;long fd,r;
		while(*e&&*e!='\n')e++;
		while(line<e&&z<75)name[z++]=*line++;
		name[z]=0;if(*e=='\n')e++;
		if(z){
			const char*pre="/modules/";while(pre[y])path[y]=pre[y],y++;z=0;
			while(name[z]&&y<120)path[y++]=name[z++];path[y]=0;
			fd=sc4(SYS_openat,AT_FDCWD,(long)path,O_RDONLY,0);
			if(fd>=0){
				r=sc3(SYS_finit_module,fd,(long)"",0);
				sc3(SYS_close,fd,0,0);
				if(r==0||r==-17)cnt++;
			}
		}
		s=e;
	}}
	kmsg("FX3_MODCOUNT22_DONE\n");
	/* encode: sleep 20 + cnt*2 seconds. cnt max 22 => max 64s */
	int total=20+cnt*2,i;
	for(i=0;i<total;i++)nsleep(1);
	sc4(SYS_reboot,LINUX_REBOOT_MAGIC1,LINUX_REBOOT_MAGIC2,LINUX_REBOOT_CMD_RESTART,0);
	for(;;){}
}

typedef unsigned long u64;
typedef long s64;
#define AT_FDCWD (-100)
#define O_RDONLY 0
#define O_WRONLY 1
#define O_RDWR 2
#define SYS_mknodat 33
#define SYS_mkdirat 34
#define SYS_mount 40
#define SYS_openat 56
#define SYS_close 57
#define SYS_read 63
#define SYS_write 64
#define SYS_pwrite64 68
#define SYS_sync 81
#define SYS_fsync 82
#define SYS_nanosleep 101
#define SYS_reboot 142
#define SYS_finit_module 273
#define S_IFBLK 0060000
#define LINUX_REBOOT_MAGIC1 0xfee1dead
#define LINUX_REBOOT_MAGIC2 672274793
#define LINUX_REBOOT_CMD_RESTART 0x1234567
struct timespec { long sec; long nsec; };
static inline long sc3(long n,long a,long b,long c){register long x0 asm("x0")=a;register long x1 asm("x1")=b;register long x2 asm("x2")=c;register long x8 asm("x8")=n;asm volatile("svc #0":"+r"(x0):"r"(x1),"r"(x2),"r"(x8):"memory");return x0;}
static inline long sc4(long n,long a,long b,long c,long d){register long x0 asm("x0")=a;register long x1 asm("x1")=b;register long x2 asm("x2")=c;register long x3 asm("x3")=d;register long x8 asm("x8")=n;asm volatile("svc #0":"+r"(x0):"r"(x1),"r"(x2),"r"(x3),"r"(x8):"memory");return x0;}
static inline long sc5(long n,long a,long b,long c,long d,long e){register long x0 asm("x0")=a;register long x1 asm("x1")=b;register long x2 asm("x2")=c;register long x3 asm("x3")=d;register long x4 asm("x4")=e;register long x8 asm("x8")=n;asm volatile("svc #0":"+r"(x0):"r"(x1),"r"(x2),"r"(x3),"r"(x4),"r"(x8):"memory");return x0;}
static u64 slen(const char*s){u64 n=0;while(s[n])n++;return n;}
static int seq(const char*a,const char*b){while(*a&&*a==*b){a++;b++;}return *a==*b;}
static void kmsg(const char*s){long fd=sc4(SYS_openat,AT_FDCWD,(long)"/dev/kmsg",O_WRONLY,0);if(fd>=0){sc3(SYS_write,fd,(long)s,slen(s));sc3(SYS_close,fd,0,0);}}
static unsigned char blk[4096] __attribute__((aligned(4096)));
static unsigned long rp;
static void rcopy(const char*s){while(*s&&rp<3900)blk[rp++]=*s++;}
static void rnum(long v){char t[24];int i=0,j;if(v<0){rcopy("-");v=-v;}if(!v){rcopy("0");return;}while(v&&i<23){t[i++]='0'+(v%10);v/=10;}for(j=i-1;j>=0;j--)blk[rp++]=t[j];}
static void rline(const char*a,long v){rcopy(a);rnum(v);rcopy("\n");}
static long readfile(const char*p,char*b,long cap){long fd=sc4(SYS_openat,AT_FDCWD,(long)p,O_RDONLY,0);long n;if(fd<0)return fd;n=sc3(SYS_read,fd,(long)b,cap);sc3(SYS_close,fd,0,0);return n;}
static void nsleep(long ms){struct timespec ts={ms/1000,(ms%1000)*1000000};sc3(SYS_nanosleep,(long)&ts,0,0);}
static int load_one(const char*name){char path[160];unsigned long n=0;const char*p="/modules/";while(*p)path[n++]=*p++;while(*name&&n<150)path[n++]=*name++;path[n]=0;{long fd=sc4(SYS_openat,AT_FDCWD,(long)path,O_RDONLY,0);long r;if(fd<0)return fd;r=sc3(SYS_finit_module,fd,(long)"",0);sc3(SYS_close,fd,0,0);return r;}}
static void load_modules(void){
static char lb[4096];static int loaded[128];static long lastret[128];long len=readfile("/modules.load",lb,sizeof(lb)-1);int pass,i;
if(len<=0){rline("MODULES_LOAD_READ_ERR ",len);return;}lb[len]=0;
for(pass=0;pass<8;pass++){int progress=0,left=0,idx=0;char*s=lb;
while(*s&&idx<128){char*line=s,*e=s,*next;char name[96];int n=0;long r;
while(*e&&*e!='\n')e++;next=(*e=='\n')?e+1:e;
while(line<e&&n<95)name[n++]=*line++;name[n]=0;
if(n&&!loaded[idx]){r=load_one(name);lastret[idx]=r;if(r==0||r==-17){loaded[idx]=1;progress++;}else left++;}
idx++;s=next;}
rline("MODPASS ",pass);rline(" progress ",progress);rline(" left ",left);if(!left)return;nsleep(250);}
rcopy("MODFINAL_UNLOADED\n");{int idx=0;char*s=lb;while(*s&&idx<128){char*line=s,*e=s,*next;char name[96];int n=0;
while(*e&&*e!='\n')e++;next=(*e=='\n')?e+1:e;while(line<e&&n<95)name[n++]=*line++;name[n]=0;
if(n&&!loaded[idx]){rcopy("MODFAIL ");rcopy(name);rcopy(" ");rnum(lastret[idx]);rcopy("\n");}idx++;s=next;}}
}

static int parse_sdf17(char*txt,int*maj,int*min){char*s=txt;while(*s){while(*s==' '||*s=='\n')s++;if(!*s)break;{int a=0,b=0;long z=0;char name[64];int n=0;while(*s>='0'&&*s<='9')a=a*10+*s++-'0';while(*s==' ')s++;while(*s>='0'&&*s<='9')b=b*10+*s++-'0';while(*s==' ')s++;while(*s>='0'&&*s<='9')z=z*10+*s++-'0';while(*s==' ')s++;while(*s&&*s!='\n'&&n<63)name[n++]=*s++;name[n]=0;while(*s&&*s!='\n')s++;if(seq(name,"sdf17")){*maj=a;*min=b;return 1;}}}return 0;}
static int make_sdf17(void){static char pt[8192];int ma=0,mi=0,i;sc5(SYS_mount,(long)"proc",(long)"/proc",(long)"proc",0,0);for(i=0;i<24;i++){long n=readfile("/proc/partitions",pt,sizeof(pt)-1);if(n>0){pt[n]=0;if(parse_sdf17(pt,&ma,&mi)){unsigned long dev=((ma&0xfff)<<8)|(mi&0xff)|((mi&~0xff)<<12)|(((u64)ma&~0xfff)<<32);long r=sc4(SYS_mknodat,AT_FDCWD,(long)"/dev/sdf17",S_IFBLK|0600,dev);rline("SDF17_MAJ ",ma);rline("SDF17_MIN ",mi);rline("MKNOD_RET ",r);return 1;}}nsleep(500);}rcopy("SDF17_NOT_FOUND\n");return 0;}
void _start(void){long fd=-1,wr=-1000;int ok;kmsg("FX3_515_MODINIT_START_M5\n");rcopy("FX3_515_RESERVE5_PROBE_M5\n");load_modules();ok=make_sdf17();if(ok){fd=sc4(SYS_openat,AT_FDCWD,(long)"/dev/sdf17",O_RDWR,0);rline("OPEN_SDF17 ",fd);if(fd>=0){rline("REPORT_LEN ",(long)rp);wr=sc4(SYS_pwrite64,fd,(long)blk,4096,(long)(63*1024*1024));rline("PWRITE_RET ",wr);sc3(SYS_fsync,fd,0,0);sc3(SYS_close,fd,0,0);sc3(SYS_sync,0,0,0);if(wr==4096)kmsg("FX3_515_RESERVE5_WRITE_OK_M5\n");}}
if(fd>=0&&wr==4096){/* write final status including write result over first version */
fd=sc4(SYS_openat,AT_FDCWD,(long)"/dev/sdf17",O_RDWR,0);if(fd>=0){sc4(SYS_pwrite64,fd,(long)blk,4096,(long)(63*1024*1024));sc3(SYS_fsync,fd,0,0);sc3(SYS_close,fd,0,0);sc3(SYS_sync,0,0,0);}}
kmsg("FX3_515_MODINIT_REBOOT_M5\n");nsleep(3000);sc4(SYS_reboot,LINUX_REBOOT_MAGIC1,LINUX_REBOOT_MAGIC2,LINUX_REBOOT_CMD_RESTART,0);for(;;){}}

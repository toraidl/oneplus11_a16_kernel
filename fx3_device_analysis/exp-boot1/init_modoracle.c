typedef unsigned long u64;
#define AT_FDCWD (-100)
#define O_RDONLY 0
#define O_WRONLY 1
#define SYS_openat 56
#define SYS_close 57
#define SYS_write 64
#define SYS_nanosleep 101
#define SYS_reboot 142
#define SYS_finit_module 273
#define LINUX_REBOOT_MAGIC1 0xfee1dead
#define LINUX_REBOOT_MAGIC2 672274793
#define LINUX_REBOOT_CMD_RESTART 0x1234567
#ifndef COUNT_MODE
#define COUNT_MODE 0
#endif
struct timespec { long sec; long nsec; };
static inline long sc3(long n,long a,long b,long c){register long x0 asm("x0")=a;register long x1 asm("x1")=b;register long x2 asm("x2")=c;register long x8 asm("x8")=n;asm volatile("svc #0":"+r"(x0):"r"(x1),"r"(x2),"r"(x8):"memory");return x0;}
static inline long sc4(long n,long a,long b,long c,long d){register long x0 asm("x0")=a;register long x1 asm("x1")=b;register long x2 asm("x2")=c;register long x3 asm("x3")=d;register long x8 asm("x8")=n;asm volatile("svc #0":"+r"(x0):"r"(x1),"r"(x2),"r"(x3),"r"(x8):"memory");return x0;}
static u64 len(const char*s){u64 n=0;while(s[n])n++;return n;}
static void kmsg(const char*s){long fd=sc4(SYS_openat,AT_FDCWD,(long)"/dev/kmsg",O_WRONLY,0);if(fd>=0){sc3(SYS_write,fd,(long)s,len(s));sc3(SYS_close,fd,0,0);}}
static void nsleep(int s){struct timespec ts={s,0};sc3(SYS_nanosleep,(long)&ts,0,0);}
static const char*paths[]={
"/modules/qcom_ipc_logging.ko",
"/modules/gdsc-regulator.ko",
"/modules/clk-qcom.ko",
"/modules/redriver.ko",
"/modules/sps_drv.ko",
"/modules/usb_bam.ko",
"/modules/phy-msm-ssusb-qmp.ko",
"/modules/dwc3-msm.ko"};
static int load_count(void){int loaded[8]={0};int pass,i,count=0;for(pass=0;pass<6;pass++){int left=0;for(i=0;i<8;i++){long fd,r;if(loaded[i])continue;fd=sc4(SYS_openat,AT_FDCWD,(long)paths[i],O_RDONLY,0);if(fd<0){left++;continue;}r=sc3(SYS_finit_module,fd,(long)"",0);sc3(SYS_close,fd,0,0);if(r==0||r==-17)loaded[i]=1;else left++;}if(!left)break;nsleep(1);}for(i=0;i<8;i++)count+=loaded[i];return count;}
void _start(void){int c=load_count();int loops=10+(COUNT_MODE?c*5:0);int i;kmsg(COUNT_MODE?"FX3_MODCOUNT_START\n":"FX3_MODCTRL_START\n");for(i=0;i<loops;i++)nsleep(1);sc4(SYS_reboot,LINUX_REBOOT_MAGIC1,LINUX_REBOOT_MAGIC2,LINUX_REBOOT_CMD_RESTART,0);for(;;){}}

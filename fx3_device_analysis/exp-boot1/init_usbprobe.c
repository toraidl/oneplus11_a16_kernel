typedef unsigned long u64;
#define AT_FDCWD (-100)
#define O_RDONLY 0
#define O_WRONLY 1
#define O_NONBLOCK 04000
#define SYS_mknodat 33
#define SYS_mkdirat 34
#define SYS_symlinkat 36
#define SYS_mount 40
#define SYS_openat 56
#define SYS_close 57
#define SYS_getdents64 61
#define SYS_read 63
#define SYS_write 64
#define SYS_nanosleep 101
#define SYS_reboot 142
#define SYS_finit_module 273
#define SYS_clone 220
#define SIGCHLD 17
#define S_IFCHR 0020000
#define LINUX_REBOOT_MAGIC1 0xfee1dead
#define LINUX_REBOOT_MAGIC2 672274793
#define LINUX_REBOOT_CMD_RESTART 0x1234567
struct timespec { long sec; long nsec; };
static inline long sc3(long n,long a,long b,long c){register long x0 asm("x0")=a;register long x1 asm("x1")=b;register long x2 asm("x2")=c;register long x8 asm("x8")=n;asm volatile("svc #0":"+r"(x0):"r"(x1),"r"(x2),"r"(x8):"memory");return x0;}
static inline long sc4(long n,long a,long b,long c,long d){register long x0 asm("x0")=a;register long x1 asm("x1")=b;register long x2 asm("x2")=c;register long x3 asm("x3")=d;register long x8 asm("x8")=n;asm volatile("svc #0":"+r"(x0):"r"(x1),"r"(x2),"r"(x3),"r"(x8):"memory");return x0;}
static inline long sc5(long n,long a,long b,long c,long d,long e){register long x0 asm("x0")=a;register long x1 asm("x1")=b;register long x2 asm("x2")=c;register long x3 asm("x3")=d;register long x4 asm("x4")=e;register long x8 asm("x8")=n;asm volatile("svc #0":"+r"(x0):"r"(x1),"r"(x2),"r"(x3),"r"(x4),"r"(x8):"memory");return x0;}
static u64 len(const char*s){u64 n=0;while(s[n])n++;return n;}
static long wrret(const char*p,const char*s){long fd=sc4(SYS_openat,AT_FDCWD,(long)p,O_WRONLY,0);long r=fd;if(fd>=0){r=sc3(SYS_write,fd,(long)s,len(s));sc3(SYS_close,fd,0,0);}return r;}
static void wr(const char*p,const char*s){wrret(p,s);}
static int exists(const char*p){long fd=sc4(SYS_openat,AT_FDCWD,(long)p,O_RDONLY,0);if(fd>=0){sc3(SYS_close,fd,0,0);return 1;}return 0;}
static void mkdirp(const char*p){sc4(SYS_mkdirat,AT_FDCWD,(long)p,0755,0);}
static void kmsg(const char*s){long fd=sc4(SYS_openat,AT_FDCWD,(long)"/dev/kmsg",O_WRONLY,0);if(fd>=0){sc3(SYS_write,fd,(long)s,len(s));sc3(SYS_close,fd,0,0);}}
static void nsleep(int s){struct timespec ts={s,0};sc3(SYS_nanosleep,(long)&ts,0,0);}
static int readfile(const char*p,char*b,int cap){long fd=sc4(SYS_openat,AT_FDCWD,(long)p,O_RDONLY,0);long n;if(fd<0)return fd;n=sc3(SYS_read,fd,(long)b,cap);sc3(SYS_close,fd,0,0);return n;}
static int first_udc(char*out,int cap){char buf[1024];long fd=sc4(SYS_openat,AT_FDCWD,(long)"/sys/class/udc",O_RDONLY,0);long n;int i=0;if(fd<0)return fd;for(;;){n=sc3(SYS_getdents64,fd,(long)buf,sizeof(buf));if(n<=0)break;{long p=0;while(p<n&&i<cap-1){unsigned short len=*(unsigned short*)(buf+p+16);char*name=buf+p+19;if(name[0]!='.'&&name[0]){while(*name&&i<cap-1)out[i++]=*name++;out[i]=0;sc3(SYS_close,fd,0,0);return 1;}p+=len?len:1;}}}sc3(SYS_close,fd,0,0);return 0;}

static void load_mods(void){static char lb[2048];long n=readfile("/usbmodules.load",lb,sizeof(lb)-1);int pass;if(n<=0)return;lb[n]=0;for(pass=0;pass<6;pass++){char*s=lb;int left=0;while(*s){char*e=s,*line=s,name[80],path[128];int z=0,y=0;long fd,r;while(*e&&*e!='\n')e++;while(line<e&&z<75)name[z++]=*line++;name[z]=0;if(*e=='\n')e++;if(z){const char*pre="/modules/";while(pre[y])path[y]=pre[y],y++;z=0;while(name[z]&&y<120)path[y++]=name[z++];path[y]=0;fd=sc4(SYS_openat,AT_FDCWD,(long)path,O_RDONLY,0);if(fd>=0){r=sc3(SYS_finit_module,fd,(long)"",0);sc3(SYS_close,fd,0,0);if(r&&r!=-17)left++;}else left++;}s=e;}if(!left)return;nsleep(1);}}

static unsigned long makedev2(int ma,int mi){return ((ma&0xfff)<<8)|(mi&0xff)|((mi&~0xff)<<12)|(((u64)ma&~0xfff)<<32);}
static int make_ttygs(void){char b[64];int n=readfile("/sys/class/tty/ttyGS0/dev",b,sizeof(b)-1);int ma=0,mi=0,i=0;if(n<=0)return -1000;b[n]=0;while(b[i]>='0'&&b[i]<='9')ma=ma*10+b[i++]-'0';if(b[i]==':')i++;while(b[i]>='0'&&b[i]<='9')mi=mi*10+b[i++]-'0';if(!ma)return -1001;return sc4(SYS_mknodat,AT_FDCWD,(long)"/dev/ttyGS0",S_IFCHR|0600,makedev2(ma,mi));}
static void wdchild(void){struct timespec ts={150,0};sc3(SYS_nanosleep,(long)&ts,0,0);sc4(SYS_reboot,LINUX_REBOOT_MAGIC1,LINUX_REBOOT_MAGIC2,LINUX_REBOOT_CMD_RESTART,0);for(;;){}}
void _start(void){int stage=0,i;long r,gs=-1;const char*msg="FX3_USBDIAG_ACM_ALIVE\n";
long pid=sc5(SYS_clone,SIGCHLD,0,0,0,0);if(pid==0)wdchild();
kmsg("FX3_USBPROBE_START\n");load_mods();
r=sc5(SYS_mount,(long)"sysfs",(long)"/sys",(long)"sysfs",0,0);if(r==0||r==-16)stage=1;
r=sc5(SYS_mount,(long)"configfs",(long)"/config",(long)"configfs",0,0);if((stage==1)&&(r==0||r==-16))stage=2;
mkdirp("/config/usb_gadget");
r=sc4(SYS_mkdirat,AT_FDCWD,(long)"/config/usb_gadget/g1",0755,0);if(stage==2&&r==0)stage=3;
mkdirp("/config/usb_gadget/g1/strings");mkdirp("/config/usb_gadget/g1/strings/0x409");mkdirp("/config/usb_gadget/g1/configs");
r=sc4(SYS_mkdirat,AT_FDCWD,(long)"/config/usb_gadget/g1/configs/c.1",0755,0);mkdirp("/config/usb_gadget/g1/configs/c.1/strings");mkdirp("/config/usb_gadget/g1/configs/c.1/strings/0x409");
r=sc4(SYS_mkdirat,AT_FDCWD,(long)"/config/usb_gadget/g1/functions/acm.usb0",0755,0);if(stage==3&&r==0)stage=4;
wr("/config/usb_gadget/g1/idVendor","0x1209");wr("/config/usb_gadget/g1/idProduct","0x0001");wr("/config/usb_gadget/g1/strings/0x409/serialnumber","FX3515");wr("/config/usb_gadget/g1/strings/0x409/manufacturer","FX3EXP");wr("/config/usb_gadget/g1/strings/0x409/product","FX3 USB DIAG");wr("/config/usb_gadget/g1/configs/c.1/strings/0x409/configuration","FX3ACM");wr("/config/usb_gadget/g1/configs/c.1/MaxPower","250");
r=sc3(SYS_symlinkat,(long)"/config/usb_gadget/g1/functions/acm.usb0",AT_FDCWD,(long)"/config/usb_gadget/g1/configs/c.1/acm.usb0");if(stage==4&&(r==0||r==-17))stage=5;
if(stage==5){for(i=0;i<25;i++){if(exists("/sys/class/udc/a600000.dwc3")){if(stage==5)stage=6;r=wrret("/config/usb_gadget/g1/UDC","a600000.dwc3");if(r>=0){stage=7;kmsg("FX3_USBSTAGE_UDC_WRITTEN\n");break;}}nsleep(1);}}
if(stage>=7){for(i=0;i<12;i++){{long rr=make_ttygs();if(rr>=0||rr==-17){stage=8;break;}}nsleep(1);}}
if(stage==8){gs=sc4(SYS_openat,AT_FDCWD,(long)"/dev/ttyGS0",O_WRONLY|O_NONBLOCK,0);if(gs>=0)stage=9;}
{int loops=10+stage*5;for(i=0;i<loops;i++){if(gs>=0)sc3(SYS_write,gs,(long)msg,len(msg));kmsg("FX3_USBSTAGE_LOOP\n");nsleep(1);}}
sc4(SYS_reboot,LINUX_REBOOT_MAGIC1,LINUX_REBOOT_MAGIC2,LINUX_REBOOT_CMD_RESTART,0);for(;;){}}

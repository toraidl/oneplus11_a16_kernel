/* Test-only /init.stock fixture. PID1 remains alive while the child logger drains. */
typedef unsigned long usize;
typedef long s64;
typedef unsigned long u64;
typedef unsigned int u32;
#define AT_FDCWD (-100)
#define O_WRONLY 1
#define O_NONBLOCK 00004000
#define SYS_openat 56
#define SYS_close 57
#define SYS_write 64
#define SYS_getpid 172
#define SYS_nanosleep 101
#define SYS_exit 93
struct timespec { s64 sec; s64 nsec; };
static inline s64 sc1(s64 n,s64 a){register s64 x8 __asm__("x8")=n;register s64 x0 __asm__("x0")=a;__asm__ volatile("svc #0":"+r"(x0):"r"(x8):"memory");return x0;}
static inline s64 sc3(s64 n,s64 a,s64 b,s64 c){register s64 x8 __asm__("x8")=n;register s64 x0 __asm__("x0")=a;register s64 x1 __asm__("x1")=b;register s64 x2 __asm__("x2")=c;__asm__ volatile("svc #0":"+r"(x0):"r"(x8),"r"(x1),"r"(x2):"memory");return x0;}
static inline s64 sc4(s64 n,s64 a,s64 b,s64 c,s64 d){register s64 x8 __asm__("x8")=n;register s64 x0 __asm__("x0")=a;register s64 x1 __asm__("x1")=b;register s64 x2 __asm__("x2")=c;register s64 x3 __asm__("x3")=d;__asm__ volatile("svc #0":"+r"(x0):"r"(x8),"r"(x1),"r"(x2),"r"(x3):"memory");return x0;}
static void say(const char *s){usize n=0;while(s[n])n++;s64 fd=sc4(SYS_openat,AT_FDCWD,(s64)"/dev/ttyAMA0",O_WRONLY,0);if(fd>=0){(void)sc3(SYS_write,fd,(s64)s,n);(void)sc1(SYS_close,fd);}}
static void sleep_ms(u32 ms){struct timespec t={(s64)(ms/1000),(s64)(ms%1000)*1000000};(void)sc3(SYS_nanosleep,(s64)&t,0,0);}
static void put_u32(char *b,u32 n){char t[12];u32 i=0,j;do{t[i++]=(char)('0'+n%10);n/=10;}while(n);for(j=0;j<i;j++)b[j]=t[i-j-1];b[i]=0;}
void _start(void){
#ifdef H2_RING_MODE
 s64 kfd=sc4(SYS_openat,AT_FDCWD,(s64)"/dev/kmsg",O_WRONLY,0);char msg[500];u32 i,j; if(kfd<0){say("H2_STOCK_KMSG_OPEN_FAIL\n");for(;;)sleep_ms(1000);}for(j=0;j<sizeof(msg);j++)msg[j]='R';for(i=0;i<4200;i++){char num[12];put_u32(num,i);msg[0]='<';msg[1]='7';msg[2]='>';msg[3]='H';msg[4]='2';msg[5]='_';msg[6]='R';msg[7]='I';msg[8]='N';msg[9]='G';msg[10]='_';{u32 p=11;for(j=0;num[j];j++)msg[p++]=num[j];msg[499]='\n';}s64 wr=sc3(SYS_write,kfd,(s64)msg,sizeof(msg));if(wr<0){if(wr==-22)say("H2_RING_WRITE_ERR_EINVAL\n");else if(wr==-11)say("H2_RING_WRITE_ERR_EAGAIN\n");else if(wr==-28)say("H2_RING_WRITE_ERR_ENOSPC\n");else say("H2_RING_WRITE_ERR_OTHER\n");break;}sleep_ms(4);} (void)sc1(SYS_close,kfd);say("H2_RING_PRODUCER_DONE\n");sleep_ms(5000);
#else
 say("H2_STOCK_FIXTURE pid1=1\n");sleep_ms(30000);
#endif
 for(;;)sleep_ms(1000);
}

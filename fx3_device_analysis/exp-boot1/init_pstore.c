typedef unsigned long u64;
#define SYS_openat 56
#define SYS_write 64
#define SYS_nanosleep 101
#define SYS_exit_group 94
#define AT_FDCWD (-100)
#define O_WRONLY 1
struct timespec { long sec; long nsec; };
static inline long sc3(long n,long a,long b,long c){register long x0 asm("x0")=a;register long x1 asm("x1")=b;register long x2 asm("x2")=c;register long x8 asm("x8")=n;asm volatile("svc #0":"+r"(x0):"r"(x1),"r"(x2),"r"(x8):"memory");return x0;}
static inline long sc4(long n,long a,long b,long c,long d){register long x0 asm("x0")=a;register long x1 asm("x1")=b;register long x2 asm("x2")=c;register long x3 asm("x3")=d;register long x8 asm("x8")=n;asm volatile("svc #0":"+r"(x0):"r"(x1),"r"(x2),"r"(x3),"r"(x8):"memory");return x0;}
static u64 len(const char*s){u64 n=0;while(s[n])n++;return n;}
static void kmsg(const char*s){long fd=sc4(SYS_openat,AT_FDCWD,(long)"/dev/kmsg",O_WRONLY,0);if(fd>=0){sc3(SYS_write,fd,(long)s,len(s));sc3(SYS_write,fd,(long)"\n",1);}}
void _start(void){struct timespec ts={1,0};kmsg("6,0,0,-;FX3_PSTORE_M1_START");sc3(SYS_nanosleep,(long)&ts,0,0);kmsg("6,0,0,-;FX3_PSTORE_M1_BEFORE_EXIT");sc3(SYS_nanosleep,(long)&ts,0,0);sc3(SYS_exit_group,1,0,0);for(;;){}}

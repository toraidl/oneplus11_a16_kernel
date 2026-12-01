/* H2 PID1 bootstrap: keep the fake /proc/partitions regular file unmounted. */
typedef unsigned long usize;
typedef long s64;
typedef unsigned long u64;
#define AT_FDCWD (-100)
#define O_WRONLY 1
#define O_RDWR 2
#define SYS_openat 56
#define SYS_close 57
#define SYS_write 64
#define SYS_dup3 24
#define SYS_execve 221
#define SYS_exit 93
static inline s64 sc1(s64 n,s64 a){register s64 x8 __asm__("x8")=n;register s64 x0 __asm__("x0")=a;__asm__ volatile("svc #0":"+r"(x0):"r"(x8):"memory");return x0;}
static inline s64 sc3(s64 n,s64 a,s64 b,s64 c){register s64 x8 __asm__("x8")=n;register s64 x0 __asm__("x0")=a;register s64 x1 __asm__("x1")=b;register s64 x2 __asm__("x2")=c;__asm__ volatile("svc #0":"+r"(x0):"r"(x8),"r"(x1),"r"(x2):"memory");return x0;}
static inline s64 sc4(s64 n,s64 a,s64 b,s64 c,s64 d){register s64 x8 __asm__("x8")=n;register s64 x0 __asm__("x0")=a;register s64 x1 __asm__("x1")=b;register s64 x2 __asm__("x2")=c;register s64 x3 __asm__("x3")=d;__asm__ volatile("svc #0":"+r"(x0):"r"(x8),"r"(x1),"r"(x2),"r"(x3):"memory");return x0;}
static void say(const char *s){s64 fd=sc4(SYS_openat,AT_FDCWD,(s64)"/dev/ttyAMA0",O_WRONLY,0);if(fd>=0){usize n=0;while(s[n])n++;(void)sc3(SYS_write,fd,(s64)s,n);(void)sc1(SYS_close,fd);}}
void _start(void){s64 fd=sc4(SYS_openat,AT_FDCWD,(s64)"/dev/null",O_RDWR,0);int i;if(fd<0){say("H2_BOOT_NULL_OPEN_FAIL\n");sc1(SYS_exit,111);for(;;){}}for(i=0;i<3;i++)if(fd!=i)(void)sc3(SYS_dup3,fd,i,0);if(fd>2)(void)sc1(SYS_close,fd);say("H2_BOOTSTRAP_NO_PROC_MOUNT\n");{char *argv[2]={(char*)"/init.wrapper",0};char *envp[2]={(char*)"PATH=/sbin:/system/bin",0};(void)sc3(SYS_execve,(s64)"/init.wrapper",(s64)argv,(s64)envp);}say("H2_BOOT_EXEC_WRAPPER_FAIL\n");sc1(SYS_exit,112);for(;;){}}

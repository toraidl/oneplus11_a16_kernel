/* freestanding ep0 write tester with errno reporting */
typedef unsigned long u64;
#define O_RDONLY 0
#define O_RDWR 2
#define SYS_openat 56
#define SYS_close 57
#define SYS_read 63
#define SYS_write 64
#define AT_FDCWD (-100)
static inline long sc3(long n,long a,long b,long c){register long x0 asm("x0")=a;register long x1 asm("x1")=b;register long x2 asm("x2")=c;register long x8 asm("x8")=n;asm volatile("svc #0":"+r"(x0):"r"(x1),"r"(x2),"r"(x8):"memory");return x0;}
static inline long sc4(long n,long a,long b,long c,long d){register long x0 asm("x0")=a;register long x1 asm("x1")=b;register long x2 asm("x2")=c;register long x3 asm("x3")=d;register long x8 asm("x8")=n;asm volatile("svc #0":"+r"(x0):"r"(x1),"r"(x2),"r"(x3),"r"(x8):"memory");return x0;}
static void out(const char*s){int l=0;while(s[l])l++;sc3(SYS_write,1,(long)s,l);}
static void num(long v){char b[24];int i=23;b[i]=0;if(v<0){out("-");v=-v;}if(!v){out("0");return;}while(v&&i>0){b[--i]='0'+(v%10);v/=10;}out(b+i);}
static char buf[512];
void _start(void){
	long fd=sc4(SYS_openat,AT_FDCWD,(long)"/dev/ffstest/ep0",O_RDWR,0);
	out("open=");num(fd);out("\n");
	if(fd<0)goto end;
	long bf=sc4(SYS_openat,AT_FDCWD,(long)"/data/local/tmp/descs.bin",O_RDONLY,0);
	out("binfile=");num(bf);out("\n");
	long n=sc3(SYS_read,bf,(long)buf,512);
	out("read=");num(n);out("\n");
	sc3(SYS_close,bf,0,0);
	long r=sc3(SYS_write,fd,(long)buf,n);
	out("descwrite=");num(r);out("\n");  /* negative = -errno */
	/* strings */
	bf=sc4(SYS_openat,AT_FDCWD,(long)"/data/local/tmp/strs.bin",O_RDONLY,0);
	n=sc3(SYS_read,bf,(long)buf,512);
	sc3(SYS_close,bf,0,0);
	r=sc3(SYS_write,fd,(long)buf,n);
	out("strwrite=");num(r);out("\n");
	{long e1=sc4(SYS_openat,AT_FDCWD,(long)"/dev/ffstest/ep1",2,0);
	out("ep1open=");num(e1);out("\n");
	long e2=sc4(SYS_openat,AT_FDCWD,(long)"/dev/ffstest/ep2",2,0);
	out("ep2open=");num(e2);out("\n");}
end:
	sc3(93,0,0,0); /* exit */
	for(;;){}
}

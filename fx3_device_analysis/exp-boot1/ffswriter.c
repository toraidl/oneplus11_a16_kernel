/* ffswriter - write test pattern stream to ffs ep1 for data path validation */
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
	long bf=sc4(SYS_openat,AT_FDCWD,(long)"/data/local/tmp/descs.bin",O_RDONLY,0);
	long n=sc3(SYS_read,bf,(long)buf,512);
	sc3(SYS_close,bf,0,0);
	long r=sc3(SYS_write,fd,(long)buf,n);
	out("descwrite=");num(r);out("\n");
	bf=sc4(SYS_openat,AT_FDCWD,(long)"/data/local/tmp/strs.bin",O_RDONLY,0);
	n=sc3(SYS_read,bf,(long)buf,512);
	sc3(SYS_close,bf,0,0);
	r=sc3(SYS_write,fd,(long)buf,n);
	out("strwrite=");num(r);out("\n");
	long e1=sc4(SYS_openat,AT_FDCWD,(long)"/dev/ffstest/ep1",O_RDWR,0);
	out("ep1open=");num(e1);out("\n");
	if(e1>=0){
		int i,j;
		int ok=0,retry=0;
		for(i=0;i<200000;i++){
			for(j=0;j<64;j++)buf[j]='A'+(i%26);
			buf[0]='P';buf[1]='0'+(i/100)%10;buf[2]='0'+(i/10)%10;buf[3]='0'+i%10;
			long w;
			for(retry=0;retry<600;retry++){
				w=sc3(SYS_write,e1,(long)buf,64);
				if(w>0){if(i==0&&retry>0){out("firstok-after-retries=");num(retry);out("\n");}break;}
				if(w!=-19&&w!=-11){out("wrerr=");num(w);out("\n");}
				if(w!=-19&&w!=-11)goto done;
				/* busy-wait small */
				int z;for(z=0;z<50000;z++);
			}
			if(w<0){out("giveup-write\n");break;}
			ok++;
		}
		done:
		out("streamdone ok=");num(ok);out("\n");
	}
	sc3(93,0,0,0);
	for(;;){}
}

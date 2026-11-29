/* init_reader - runs on STOCK kernel after kexec jump from 5.15 test boot.
 * DDR preserved => ramoops prz records from 5.15 boot present.
 * Job: wait for /dev/sdf17 (reserve5), mount pstore, write magic header +
 * all pstore files + kmsg snapshot into reserve5 at fixed offset, sync, reboot.
 * Layout at offset 0 of sdf17: "FX3RDR01" magic, u32 total_len, then payload:
 *   for each file: "FILE <name> <len>\n" + raw bytes
 * Host reads back with dd + parse.
 */
typedef unsigned long u64;
#define AT_FDCWD (-100)
#define O_RDONLY 0
#define O_WRONLY 1
#define SYS_openat 56
#define SYS_close 57
#define SYS_write 64
#define SYS_read 63
#define SYS_lseek 62
#define SYS_nanosleep 101
#define SYS_reboot 142
#define SYS_clone 220
#define SYS_finit_module 273
#define SYS_mount 40
#define SYS_mkdirat 34
#define SYS_mknodat 33
#define SYS_getdents64 61
#define SYS_sync 81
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
static void wdchild(void){struct timespec ts={120,0};sc3(SYS_nanosleep,(long)&ts,0,0);sc4(SYS_reboot,LINUX_REBOOT_MAGIC1,LINUX_REBOOT_MAGIC2,LINUX_REBOOT_CMD_RESTART,0);for(;;){}}
static void mkd(const char*p){sc4(SYS_mkdirat,AT_FDCWD,(long)p,0755,0);}
static long outfd;
static void outwr(const char*b,long n){
	while(n>0){long w=sc3(SYS_write,outfd,(long)b,n);if(w<=0)break;b+=w;n-=w;}
}
static void outstr(const char*s){outwr(s,len(s));}
static void outdec(long v){char b[20];int i=18;b[19]=0;if(v<=0)b[i--]='0';while(v>0&&i>0){b[i--]='0'+v%10;v/=10;}outstr(b+i+1);}
/* copy whole file content to output with header */
static void dumpfile(const char*dir,const char*name){
	char path[128];int i=0,j;
	for(j=0;dir[j];j++)path[i++]=dir[j];
	path[i++]='/';
	for(j=0;name[j];j++)path[i++]=name[j];
	path[i]=0;
	long fd=sc4(SYS_openat,AT_FDCWD,(long)path,O_RDONLY,0);
	if(fd<0)return;
	outstr("FILE ");outstr(name);outstr(" ");
	char buf[4096];long total=0;long pos=outfd?0:0;
	static char fbuf[262144];long fn=0;
	for(;;){
		long r=sc3(SYS_read,fd,(long)fbuf+fn,4096);
		if(r<=0)break;
		fn+=r;
		if(fn>=(long)sizeof(fbuf)-4096)break;
	}
	sc3(SYS_close,fd,0,0);
	if(fn<=0){return;}
	outdec(fn);outstr("\n");
	outwr(fbuf,fn);
	(void)total;(void)pos;
}
void _start(void){
	long pid=sc5(SYS_clone,SIGCHLD,0,0,0,0);if(pid==0)wdchild();
	kmsg("6,0,0,-;FX3_READER7_START");
	sc5(SYS_mount,(long)"proc",(long)"/proc",(long)"proc",0,0);
	sc5(SYS_mount,(long)"sysfs",(long)"/sys",(long)"sysfs",0,0);
	/* wait for reserve5 device (UFS chain on stock kernel) */
	int i;long df=-1;
	for(i=0;i<60;i++){
		/* parse /proc/partitions for sdf17 major/minor, mknod, open */
		long pf=sc4(SYS_openat,AT_FDCWD,(long)"/proc/partitions",O_RDONLY,0);
		if(pf>=0){
			char pb[2048];long n=sc3(SYS_read,pf,(long)pb,2047);sc3(SYS_close,pf,0,0);
			if(n>0){
				pb[n]=0;
				char*p=pb;
				while(*p){
					/* find line ending in sdf17 */
					char*e=p;while(*e&&*e!='\n')e++;
					char*l=e-1;
					while(l>p&&*l!=' ')l--;
					/* crude: check if line ends with "sdf17" */
					if(e-p>5&&e[-1]=='7'&&e[-2]=='1'&&e[-3]=='f'&&e[-4]=='d'&&e[-5]=='s'){
						int mj=0,mn=0;char*q=p;
						while(*q==' ')q++;
						while(*q>='0'&&*q<='9'){mj=mj*10+*q-'0';q++;}
						while(*q==' ')q++;
						while(*q>='0'&&*q<='9'){mn=mn*10+*q-'0';q++;}
						if(mj){
							unsigned long dev=((unsigned)mj<<8)|(unsigned)mn;
							sc4(SYS_mknodat,AT_FDCWD,(long)"/dev/sdfx",24960,dev);
							df=sc4(SYS_openat,AT_FDCWD,(long)"/dev/sdfx",O_WRONLY,0);
						}
						break;
					}
					if(*e=='\n')e++;
					p=e;
				}
			}
		}
		if(df>=0)break;
		nsleep(1);
	}
	if(df<0){kmsg("6,0,0,-;FX3_READER_NODEV");
		{int z;for(z=0;z<40;z++)nsleep(1);}
		goto reboot;}
	outfd=df;
	/* header magic */
	outstr("FX3RDR01");
	{char z[4]={0,0,0,0};outwr(z,4);} /* len placeholder */
	sc3(SYS_sync,0,0,0);
	/* mount pstore and dump */
	mkd("/ps");
	long mr=sc5(SYS_mount,(long)"pstore",(long)"/ps",(long)"pstore",0,0);
	outstr("MOUNTRC");outdec(mr);outstr("\n");
	sc3(SYS_sync,0,0,0);
	{char db[2048];long dfd=sc4(SYS_openat,AT_FDCWD,(long)"/ps",O_RDONLY|040000,0);
	if(dfd>=0){
		for(;;){
			long n=sc3(SYS_getdents64,dfd,(long)db,sizeof(db));
			if(n<=0)break;
			long b=0;
			while(b<n){
				unsigned short rl=*(unsigned short*)(db+b+16);
				char*nm=db+b+18+1; /* skip d_type byte? name at offset 18? layout: ino8 off8 len2 type1 name */
				/* correct: struct linux_dirent64 {ino64,off64,reclen u16,type u8,name[]} */
				nm=db+b+19;
				if(nm[0]!='.'&&nm[0]){
					dumpfile("/ps",nm);
				}
				b+=rl;
			}
		}
		sc3(SYS_close,dfd,0,0);
	}}
	outstr("END\n");
	sc3(SYS_sync,0,0,0);
	kmsg("6,0,0,-;FX3_READER_WROTE");
	sc3(SYS_close,outfd,0,0);
reboot:
	{int k;for(k=0;k<5;k++)nsleep(1);}
	sc4(SYS_reboot,LINUX_REBOOT_MAGIC1,LINUX_REBOOT_MAGIC2,LINUX_REBOOT_CMD_RESTART,0);
	for(;;){}
}

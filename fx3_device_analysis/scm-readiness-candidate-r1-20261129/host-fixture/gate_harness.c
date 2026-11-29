#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/types.h>
#include <unistd.h>

typedef unsigned long u64;
#ifndef AT_FDCWD
#define AT_FDCWD (-100)
#endif
#ifndef O_RDONLY
#define O_RDONLY 0
#endif
enum { HOST_SYS_GETDENTS64 = SYS_getdents64 };
#undef SYS_mount
#undef SYS_openat
#undef SYS_close
#undef SYS_read
#undef SYS_write
#undef SYS_getdents64
#undef SYS_readlinkat
#undef SYS_nanosleep
#undef SYS_finit_module
#define SYS_mount 40
#define SYS_openat 56
#define SYS_close 57
#define SYS_read 63
#define SYS_write 64
#define SYS_getdents64 61
#define SYS_readlinkat 78
#define SYS_nanosleep 101
#define SYS_finit_module 273

static const char *fixture_root;
static char db[4096];

static const char *fixture_path(const char *path,char *buf,size_t cap){
    if(!strcmp(path,"/sys")||!strncmp(path,"/sys/",5)){
        snprintf(buf,cap,"%s%s",fixture_root,path);
        return buf;
    }
    return path;
}

static long sc3(long n,long a,long b,long c){
    if(n==SYS_read)return read((int)a,(void *)b,(size_t)c);
    if(n==SYS_write)return write((int)a,(const void *)b,(size_t)c);
    if(n==SYS_close)return close((int)a);
    if(n==SYS_getdents64)return syscall(HOST_SYS_GETDENTS64,(int)a,(void *)b,(size_t)c);
    errno=ENOSYS;return -ENOSYS;
}

static long sc4(long n,long a,long b,long c,long d){
    char relocated[4096];
    if(n==SYS_openat)return openat((int)a,fixture_path((const char *)b,relocated,sizeof(relocated)),(int)c,(mode_t)d);
    if(n==SYS_readlinkat)return readlinkat((int)a,fixture_path((const char *)b,relocated,sizeof(relocated)),(char *)c,(size_t)d);
    errno=ENOSYS;return -ENOSYS;
}

static void nsleep(int s){(void)s;}
static void klog(const char *m){fputs(m,stdout);}

/* exact extracted function: num2str */
static void num2str(long v,char*b){int i=0;if(v<0){b[i++]=45;v=-v;}if(!v){b[i++]=48;b[i]=0;return;}char t[20];int j=0;while(v){t[j++]=48+v%10;v/=10;}while(j)b[i++]=t[--j];b[i]=0;}

/* exact extracted function: addstr */
static int addstr(char*out,int p,int cap,const char*s){int i=0;while(s[i]&&p<cap-1)out[p++]=s[i++];out[p]=0;return p;}

/* exact extracted function: exists */
static int exists(const char*p){long fd=sc4(SYS_openat,AT_FDCWD,(long)p,O_RDONLY,0);if(fd<0)return 0;sc3(SYS_close,fd,0,0);return 1;}

/* exact extracted function: readprop */
static int readprop(const char *path, unsigned char *out, int cap){
 long fd=sc4(SYS_openat,AT_FDCWD,(long)path,O_RDONLY,0);long n;if(fd<0)return (int)fd;
 n=sc3(SYS_read,fd,(long)out,cap);sc3(SYS_close,fd,0,0);return (int)n;
}

/* exact extracted function: read_text_value */
static int read_text_value(const char *path,char *out,int cap){
	long fd=sc4(SYS_openat,AT_FDCWD,(long)path,O_RDONLY,0);long n;int i,j=0;
	if(fd<0)return -1;n=sc3(SYS_read,fd,(long)db,255);sc3(SYS_close,fd,0,0);
	if(n<0)return -2;if(n==0)return 0;if(n>255)n=255;
	for(i=0;i<n&&j<cap-1;i++){unsigned char c=(unsigned char)db[i];if(!c)break;if(c=='\n'||c=='\r')continue;if(c>=32&&c<127)out[j++]=c;else out[j++]='?';}
	while(j>0&&out[j-1]==' ')j--;out[j]=0;return j?1:0;
}

/* exact extracted function: read_link_value */
static int read_link_value(const char *path,char *out,int cap){
	long n=sc4(SYS_readlinkat,AT_FDCWD,(long)path,(long)out,cap-1);if(n<0)return -1;if(n==0)return 0;if(n>=cap)n=cap-1;out[n]=0;return 1;
}

/* exact extracted function: str_eq */
static int str_eq(const char *a,const char *b){int i=0;while(a[i]&&b[i]&&a[i]==b[i])i++;return !a[i]&&!b[i];}

/* exact extracted function: scm_exact_generic_compat */
static int scm_exact_generic_compat(const char *b,long n){
	static const char want[]="qcom,scm";int i;
	if(n!=9)return 0;
	for(i=0;i<8;i++)if(b[i]!=want[i])return 0;
	return b[8]==0;
}

/* exact extracted function: scm_bool_true */
static int scm_bool_true(const char *s){return str_eq(s,"Y")||str_eq(s,"y")||str_eq(s,"1")||str_eq(s,"true");}

/* exact extracted function: scm_bool_false */
static int scm_bool_false(const char *s){return str_eq(s,"N")||str_eq(s,"n")||str_eq(s,"0")||str_eq(s,"false");}

/* exact extracted function: scm_platform_scan */
static int scm_platform_scan(char *device,int device_cap,char *driver,int driver_cap,int *bound){
	char dent[4096],entry[192],base[512],path[768],compat[256],link[512];
	long fd;int count=0,scanerr=0;
	if(device_cap)device[0]=0;if(driver_cap)driver[0]=0;if(bound)*bound=0;
	fd=sc4(SYS_openat,AT_FDCWD,(long)"/sys/bus/platform/devices",O_RDONLY,0);
	if(fd<0)return -1;
	for(;;){
		long n=sc3(SYS_getdents64,fd,(long)dent,sizeof(dent)),pos=0;
		if(n<0){scanerr=1;break;}if(n==0)break;
		while(pos+19<n){
			unsigned short reclen=(unsigned short)((unsigned char)dent[pos+16]|((unsigned char)dent[pos+17]<<8));
			char *name=dent+pos+19;int i=0,p;long nc;
			if(reclen<20||pos+reclen>n)break;
			while(name[i]&&i<(int)sizeof(entry)-1){entry[i]=name[i];i++;}entry[i]=0;
			if(i&&entry[0]!='.'){
				p=addstr(base,0,sizeof(base),"/sys/bus/platform/devices/");addstr(base,p,sizeof(base),entry);
				p=addstr(path,0,sizeof(path),base);addstr(path,p,sizeof(path),"/of_node/compatible");
				nc=readprop(path,(unsigned char *)compat,sizeof(compat));
				if(scm_exact_generic_compat(compat,nc)){
					count++;
					if(count==1){
						int lr;
						addstr(device,0,device_cap,entry);
						p=addstr(path,0,sizeof(path),base);addstr(path,p,sizeof(path),"/driver");
						lr=read_link_value(path,link,sizeof(link));
						addstr(driver,0,driver_cap,lr==1?link:"<unbound>");
						if(bound)*bound=(lr==1);
					}
				}
			}
			pos+=reclen;
		}
	}
	sc3(SYS_close,fd,0,0);
	if(scanerr)return -1;
	if(count==1)return 1;
	if(count>1)return -2;
	return 0;
}

/* exact extracted function: scm_module_params_valid */
static int scm_module_params_valid(int logline){
	char dm[32],dq[32],kp[32],line[900],nb[24];int r1,r2,r3,p,ok,dm_absent,dm_ok;
	r1=read_text_value("/sys/module/qcom_scm/parameters/download_mode",dm,sizeof(dm));
	r2=read_text_value("/sys/module/qcom_scm/parameters/diag_skip_dload_query",dq,sizeof(dq));
	r3=read_text_value("/sys/module/qcom_scm/parameters/diag_skip_kexec_poweroff_actions",kp,sizeof(kp));
	dm_absent=(r1==-1);
	dm_ok=(dm_absent||(r1==1&&scm_bool_false(dm)));
	ok=(dm_ok&&r2==1&&scm_bool_true(dq)&&r3==1&&scm_bool_true(kp));
	if(logline){
		line[0]=0;p=addstr(line,0,sizeof(line),"FX3SCM: SCM-MODULE-PARAMS result=");
		p=addstr(line,p,sizeof(line),ok?"PASS":"FAIL");p=addstr(line,p,sizeof(line)," download_mode=");
		p=addstr(line,p,sizeof(line),r1==1?dm:(dm_absent?"<absent:perm0>":"<unavailable>"));p=addstr(line,p,sizeof(line)," diag_skip_dload_query=");
		p=addstr(line,p,sizeof(line),r2==1?dq:"<unavailable>");p=addstr(line,p,sizeof(line)," diag_skip_kexec_poweroff_actions=");
		p=addstr(line,p,sizeof(line),r3==1?kp:"<unavailable>");
		if(dm_absent)p=addstr(line,p,sizeof(line)," download_mode_false_basis=probe_rejects_skip_query_with_download_mode");
		p=addstr(line,p,sizeof(line)," accepted_bool_encoding=Y/N/1/0/true/false\n");klog(line);
	}
	num2str(ok,nb);return ok;
}

/* exact extracted function: scm_postload_gate */
static int scm_postload_gate(void){
	char device[192],driver[512],line[900],nb[32];int retry,bound=0,match=0,params_ok=0,ready=0,p;
	params_ok=scm_module_params_valid(1);
	for(retry=0;retry<12;retry++){
		bound=0;match=scm_platform_scan(device,sizeof(device),driver,sizeof(driver),&bound);
		if(match==1&&bound&&exists("/sys/bus/platform/drivers/qcom_scm")){ready=1;break;}
		nsleep(1);
	}
	line[0]=0;p=addstr(line,0,sizeof(line),"FX3SCM: SCM-POSTLOAD-GATE result=");
	p=addstr(line,p,sizeof(line),(ready&&params_ok)?"PASS":"FAIL");p=addstr(line,p,sizeof(line)," wait_limit_s=12 platform_match=");
	num2str(match,nb);p=addstr(line,p,sizeof(line),nb);p=addstr(line,p,sizeof(line)," device=");p=addstr(line,p,sizeof(line),device[0]?device:"<not-unique>");
	p=addstr(line,p,sizeof(line)," driver=");p=addstr(line,p,sizeof(line),driver[0]?driver:"<unbound>");
	p=addstr(line,p,sizeof(line)," bound=");num2str(bound,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," params_ok=");num2str(params_ok,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," unique_of_binding_required=1\n");klog(line);
	return ready&&params_ok;
}

int main(int argc,char **argv){
    int rc;
    if(argc!=2){fprintf(stderr,"usage: %s FIXTURE_ROOT\n",argv[0]);return 2;}
    fixture_root=argv[1];
    rc=scm_postload_gate();
    printf("GATE-RESULT rc=%d\n",rc);
    return rc?0:1;
}

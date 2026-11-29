
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <sys/syscall.h>
#include <errno.h>
enum { ARM_openat=56, ARM_close=57, ARM_getdents64=61, ARM_read=63 };
static const char *fixture;
static long sc4(long nr,long a,long b,long c,long d) {
 char path[4096];
 if(nr!=ARM_openat) abort();
 snprintf(path,sizeof(path),"%s%s",fixture,(const char *)b);
 int fd=openat((int)a,path,(int)c,(mode_t)d);
 return fd<0?-errno:fd;
}
static long sc3(long nr,long a,long b,long c) {
 long rc;
 if(nr==ARM_close) rc=close((int)a);
 else if(nr==ARM_read) rc=read((int)a,(void *)b,(size_t)c);
 else if(nr==ARM_getdents64) rc=syscall(SYS_getdents64,(int)a,(void *)b,(size_t)c);
 else abort();
 return rc<0?-errno:rc;
}
static int exists(const char *p) {
 long fd=sc4(ARM_openat,AT_FDCWD,(long)p,O_RDONLY,0);
 if(fd<0)return 0;
 sc3(ARM_close,fd,0,0);return 1;
}
static int addstr(char *out,int p,int cap,const char *s) {
 while(*s&&p<cap-1)out[p++]=*s++;
 out[p]=0;return p;
}
static int readprop(const char *path, unsigned char *out, int cap){
 long fd=sc4(ARM_openat,AT_FDCWD,(long)path,O_RDONLY,0);long n;if(fd<0)return (int)fd;
 n=sc3(ARM_read,fd,(long)out,cap);sc3(ARM_close,fd,0,0);return (int)n;
}
static unsigned long prop_be32(const unsigned char *b){return ((unsigned long)b[0]<<24)|((unsigned long)b[1]<<16)|((unsigned long)b[2]<<8)|b[3];}
static int prop_has_token(const char *b,long n,const char *word){long i=0;int j;while(i<n){j=0;while(word[j]&&i+j<n&&b[i+j]==word[j])j++;if(!word[j]&&(i+j==n||b[i+j]==0))return 1;while(i<n&&b[i])i++;i++;}return 0;}
static int prop_has_line(const char *b,long n,const char *word){long i=0;int j;while(i<n){j=0;while(word[j]&&i+j<n&&b[i+j]==word[j])j++;if(!word[j]&&(i+j==n||b[i+j]=='\n'||b[i+j]=='\r'))return 1;while(i<n&&b[i]!='\n')i++;i++;}return 0;}
static int adc5_find(char *out,int cap){
 char buf[2048],entry[192],path[512],ofc[256],pc[256],uev[512];unsigned char reg[16],sid[8];long fd;int i;
 fd=sc4(ARM_openat,AT_FDCWD,(long)"/sys/bus/iio/devices",O_RDONLY,0);if(fd<0)return 0;
 for(;;){long n=sc3(ARM_getdents64,fd,(long)buf,sizeof(buf));long pos=0;if(n<=0)break;
  while(pos+19<n){unsigned short reclen=(unsigned short)((unsigned char)buf[pos+16]|((unsigned char)buf[pos+17]<<8));char *name=buf+pos+19;int len=0,p;long cc,pn,rr,sn,un;
   if(reclen<20||pos+reclen>n)break;while(name[len]&&len<(int)sizeof(entry)-1)len++;
   if(len>10&&name[0]=='i'&&name[1]=='i'&&name[2]=='o'&&name[3]==':'){
    for(i=0;i<len;i++)entry[i]=name[i];entry[len]=0;
    p=addstr(path,0,sizeof(path),"/sys/bus/iio/devices/");p=addstr(path,p,sizeof(path),entry);p=addstr(path,p,sizeof(path),"/device/of_node/compatible");cc=readprop(path,(unsigned char *)ofc,sizeof(ofc));
    p=addstr(path,0,sizeof(path),"/sys/bus/iio/devices/");p=addstr(path,p,sizeof(path),entry);p=addstr(path,p,sizeof(path),"/device/of_node/reg");rr=readprop(path,reg,sizeof(reg));
    p=addstr(path,0,sizeof(path),"/sys/bus/iio/devices/");p=addstr(path,p,sizeof(path),entry);p=addstr(path,p,sizeof(path),"/device/of_node/../compatible");pn=readprop(path,(unsigned char *)pc,sizeof(pc));
    p=addstr(path,0,sizeof(path),"/sys/bus/iio/devices/");p=addstr(path,p,sizeof(path),entry);p=addstr(path,p,sizeof(path),"/device/of_node/../reg");sn=readprop(path,sid,sizeof(sid));
    p=addstr(path,0,sizeof(path),"/sys/bus/iio/devices/");p=addstr(path,p,sizeof(path),entry);p=addstr(path,p,sizeof(path),"/device/driver");int driver_link_bound=exists(path);
    p=addstr(path,0,sizeof(path),"/sys/bus/iio/devices/");p=addstr(path,p,sizeof(path),entry);p=addstr(path,p,sizeof(path),"/device/uevent");un=readprop(path,(unsigned char *)uev,sizeof(uev));
    if(cc>0&&rr>=4&&pn>0&&sn>=4&&un>0&&prop_has_token(ofc,cc,"qcom,spmi-adc5")&&prop_has_token(pc,pn,"qcom,spmi-pmic")&&prop_has_line(uev,un,"DRIVER=qcom-spmi-adc5")&&prop_has_line(uev,un,"OF_FULLNAME=/soc/qcom,spmi@c440000/qcom,pm8150b@2/vadc@3100")&&prop_be32(reg)==0x3100&&prop_be32(sid)==2&&driver_link_bound&&exists("/sys/bus/platform/drivers/qcom-spmi-adc5")){
     p=addstr(out,0,cap,"/sys/bus/iio/devices/");addstr(out,p,cap,entry);sc3(ARM_close,fd,0,0);return 1;
    }
   }pos+=reclen;
  }
 }sc3(ARM_close,fd,0,0);if(cap)out[0]=0;return 0;
}

int main(int argc,char **argv){char out[512]={0};if(argc!=2)return 2;fixture=argv[1];int found=adc5_find(out,sizeof(out));printf("%d %s\n",found,out);return 0;}

/* D3 configfs ACM gadget helpers.  These use raw aarch64 syscalls only;
 * every configfs operation is reported as FX3DIAG: GADGET step=<name> rc=<n>. */
#define SYS_mkdirat 34
#define SYS_symlinkat 36
#define GADGET_O_WRONLY 1
#define GADGET_EEXIST 17
#define GADGET_EBUSY 16
#define GADGET_ROOT "/sys/kernel/config/usb_gadget/g1"

static int gadget_cstr_len(const char *s){int n=0;while(s[n])n++;return n;}

static void gadget_log_step(const char *step,long rc){
	char line[240],nb[24];int p=0;
	num2str(rc,nb);
	p=addstr(line,p,sizeof(line),"FX3DIAG: GADGET step=");
	p=addstr(line,p,sizeof(line),step);
	p=addstr(line,p,sizeof(line)," rc=");
	p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line),"\n");
	klog(line);
}

static long gadget_write_raw(const char *path,const char *value){
	long fd,n;int len;
	fd=sc4(SYS_openat,AT_FDCWD,(long)path,GADGET_O_WRONLY,0);
	if(fd<0)return fd;
	len=gadget_cstr_len(value);
	n=sc3(SYS_write,fd,(long)value,len);
	sc3(SYS_close,fd,0,0);
	return n;
}

static int gadget_write_step(const char *step,const char *path,const char *value){
	long rc=gadget_write_raw(path,value);
	gadget_log_step(step,rc);
	return rc==gadget_cstr_len(value);
}

static int gadget_mkdir_step(const char *step,const char *path){
	long rc=sc3(SYS_mkdirat,AT_FDCWD,(long)path,0755);
	gadget_log_step(step,rc);
	return rc==0||rc==-GADGET_EEXIST;
}

static int gadget_symlink_step(const char *step,const char *target,const char *linkpath){
	long rc=sc3(SYS_symlinkat,(long)target,AT_FDCWD,(long)linkpath);
	gadget_log_step(step,rc);
	return rc==0||rc==-GADGET_EEXIST;
}

static int gadget_mount_configfs(void){
	long rc;
	if(exists("/sys/kernel/config/usb_gadget")){
		gadget_log_step("mount_configfs",0);
		gadget_log_step("verify_configfs",0);
		return 1;
	}
	rc=sc5(SYS_mount,(long)"configfs",(long)"/sys/kernel/config",(long)"configfs",0,0);
	gadget_log_step("mount_configfs",rc);
	if(rc<0&&rc!=-GADGET_EBUSY)return 0;
	if(exists("/sys/kernel/config/usb_gadget")){
		gadget_log_step("verify_configfs",0);
		return 1;
	}
	gadget_log_step("verify_configfs",-2);
	return 0;
}

static int gadget_verify_udc(void){
	char udc[80];
	int rr=read_text_value(GADGET_ROOT "/UDC",udc,sizeof(udc));
	if(rr==1&&str_eq(udc,"a600000.dwc3")){
		gadget_log_step("verify_UDC",0);
		return 1;
	}
	gadget_log_step("verify_UDC",-2);
	return 0;
}


/* PM8150 SDAM persistent marker.  QG uses 0x40..0xBD; 0xBE/0xBF are free.
 * Reads the previous marker, prints it, then writes magic/counter. */
#define FX3_SYS_lseek 62
#define FX3_O_RDWR 2
static void diag_sdam_rw(void){
	static const char *paths[] = {
		"/sys/bus/nvmem/devices/spmi_sdam0/nvmem",
		"/sys/bus/nvmem/devices/spmi_sdam/nvmem",
	};
	unsigned char tail[16], m[2], w[2];
	char line[320], nb[24];
	int i, k, p = 0;
	long fd = -1, n;
	for (k = 0; k < 2; k++) {
		fd = sc4(SYS_openat, AT_FDCWD, (long)paths[k], FX3_O_RDWR, 0);
		if (fd >= 0)
			break;
	}
	if (fd < 0) {
		klog("FX3SDAM: open-failed\n");
		return;
	}
	sc4(FX3_SYS_lseek, fd, 0x70, 0, 0);
	n = sc3(SYS_read, fd, (long)tail, sizeof(tail));
	p = addstr(line, p, sizeof(line), "FX3SDAM: tail_rc=");
	num2str(n, nb); p = addstr(line, p, sizeof(line), nb);
	p = addstr(line, p, sizeof(line), " tail=");
	for (i = 0; i < (int)sizeof(tail) && i < n; i++) {
		const char *hex = "0123456789abcdef";
		line[p++] = hex[(tail[i] >> 4) & 0xf];
		line[p++] = hex[tail[i] & 0xf];
	}
	line[p++] = '\n'; line[p] = 0; klog(line);

	sc4(FX3_SYS_lseek, fd, 0x7f, 0, 0);
	n = sc3(SYS_read, fd, (long)m, 1);
	p = 0;
	p = addstr(line, p, sizeof(line), "FX3SDAM: prev_rc=");
	num2str(n, nb); p = addstr(line, p, sizeof(line), nb);
	p = addstr(line, p, sizeof(line), " prev=");
	for (i = 0; i < 1; i++) {
		const char *hex = "0123456789abcdef";
		line[p++] = hex[(m[i] >> 4) & 0xf];
		line[p++] = hex[m[i] & 0xf];
	}
	line[p++] = '\n'; line[p] = 0; klog(line);

	w[0] = 0xA5;
	sc4(FX3_SYS_lseek, fd, 0x7f, 0, 0);
	n = sc3(SYS_write, fd, (long)w, 1);
	p = 0;
	p = addstr(line, p, sizeof(line), "FX3SDAM: write_rc=");
	num2str(n, nb); p = addstr(line, p, sizeof(line), nb);
	p = addstr(line, p, sizeof(line), " wrote=");
	for (i = 0; i < 1; i++) {
		const char *hex = "0123456789abcdef";
		line[p++] = hex[(w[i] >> 4) & 0xf];
		line[p++] = hex[w[i] & 0xf];
	}
	line[p++] = '\n'; line[p] = 0; klog(line);

	sc4(FX3_SYS_lseek, fd, 0x7f, 0, 0);
	n = sc3(SYS_read, fd, (long)m, 1);
	p = 0;
	p = addstr(line, p, sizeof(line), "FX3SDAM: readback_rc=");
	num2str(n, nb); p = addstr(line, p, sizeof(line), nb);
	p = addstr(line, p, sizeof(line), " readback=");
	for (i = 0; i < 1; i++) {
		const char *hex = "0123456789abcdef";
		line[p++] = hex[(m[i] >> 4) & 0xf];
		line[p++] = hex[m[i] & 0xf];
	}
	line[p++] = '\n'; line[p] = 0; klog(line);
	sc3(SYS_close, fd, 0, 0);
}
/* M5: device-side ACM ttyGS0 echo + IOMMU/SMMU observation.
 *
 * This block is spliced into the D3 configfs gadget helpers by
 * build_m5_acm.py.  It runs in the freestanding init (PID 1) and adds:
 *
 *   - an early devtmpfs mount attempt (the controlled Arm-B kernel has
 *     CONFIG_DEVTMPFS=n, so /dev/ttyGS0 is created with mknodat() from
 *     /sys/class/tty/ttyGS0/dev);
 *   - a bounded (<=10 s) ttyGS0 wait after write_UDC;
 *   - one echo child (30 s) plus a 30 s parent observation window;
 *   - dmesg/sysfs IOMMU snapshots around the window, so an ACM data
 *     failure can be classified as tty/ACM-layer vs SMMU DMA fault.
 *
 * No S2 SMMU/DT/pullup/SCM/SSPHY behaviour is changed here.  The parent
 * wait replaces the old 6 s enumeration sleep, so the ACM block adds at
 * most 10 s + 30 s = 40 s before the original kexec handoff.
 */

#define M5_SYS_mknodat 33
#define M5_SYS_mmap 222
#define M5_SYS_ppoll 73
#define M5_SYS_ioctl 29
#define M5_SYS_exit_group 94
#define M5_SYS_wait4 260
#define M5_SYS_syslog 116
#define M5_O_RDWR 2
#define M5_O_NOCTTY 256
#define M5_O_NONBLOCK 2048
#define M5_TCGETS 0x5401
#define M5_TCSETS 0x5402
#define M5_POLLIN 1
#define M5_PROT_READ 1
#define M5_PROT_WRITE 2
#define M5_MAP_SHARED 1
#define M5_MAP_ANONYMOUS 0x20
#define M5_WNOHANG 1
#define M5_TTY_WAIT_S 10
#define M5_ACM_SECONDS 120
#define M5_SYSLOG_ACTION_READ_ALL 3
#define M5_DMESG_CAP 131072

struct m5_termios {
	unsigned int c_iflag;
	unsigned int c_oflag;
	unsigned int c_cflag;
	unsigned int c_lflag;
	unsigned char c_line;
	unsigned char c_cc[19];
};

struct m5_pollfd { int fd; short events; short revents; };

struct m5_acm_stats {
	unsigned long rx_bytes;
	unsigned long tx_bytes;
	unsigned long reads;
	unsigned long writes;
	unsigned long errors;
};

struct m5_iommu_scan {
	int dmesg_bytes;
	int smmu_lines;
	int faults;
	int anchor_group0;
	int anchor_domain_missing;
};

static inline long sc6(long n,long a,long b,long c,long d,long e,long f){
	register long x0 asm("x0")=a;register long x1 asm("x1")=b;register long x2 asm("x2")=c;
	register long x3 asm("x3")=d;register long x4 asm("x4")=e;register long x5 asm("x5")=f;
	register long x8 asm("x8")=n;
	asm volatile("svc #0":"+r"(x0):"r"(x1),"r"(x2),"r"(x3),"r"(x4),"r"(x5),"r"(x8):"memory");
	return x0;
}

static unsigned long m5_makedev(unsigned int major,unsigned int minor){
	return (unsigned long)(minor&0xffu)|((unsigned long)major<<8)|
	       (((unsigned long)minor&~0xffUL)<<12);
}

static long m5_mknod_chr(const char *path,unsigned int major,unsigned int minor,unsigned int perm){
	return sc4(M5_SYS_mknodat,AT_FDCWD,(long)path,
	           (long)(0020000u|perm),(long)m5_makedev(major,minor));
}

/* CONFIG_DEVTMPFS is not set in the controlled kernel.  Try the mount
 * anyway (a future kernel may enable it) but never depend on it: if the
 * mount replaced /dev and /dev/kmsg is missing, create the static kmsg
 * node (1,11) so that klog() stays usable for the rest of init. */
static void m5_dev_early(void){
	char line[256];char nb[24];int p=0;long rc;
	rc=sc5(SYS_mount,(long)"devtmpfs",(long)"/dev",(long)"devtmpfs",0,0);
	p=addstr(line,0,sizeof(line),"FX3DIAG: DEV mount_devtmpfs rc=");
	num2str(rc,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," kmsg=");
	p=addstr(line,p,sizeof(line),exists("/dev/kmsg")?"1":"0");
	p=addstr(line,p,sizeof(line)," fallback=mknodat\n");
	klog(line);
	if(!exists("/dev/kmsg")){
		rc=m5_mknod_chr("/dev/kmsg",1,11,0644);
		p=addstr(line,0,sizeof(line),"FX3DIAG: DEV kmsg_mknod rc=");
		num2str(rc,nb);p=addstr(line,p,sizeof(line),nb);
		p=addstr(line,p,sizeof(line)," kmsg=");
		p=addstr(line,p,sizeof(line),exists("/dev/kmsg")?"1":"0");
		p=addstr(line,p,sizeof(line),"\n");klog(line);
	}
}

static int m5_parse_major_minor(const char *s,unsigned int *maj,unsigned int *min){
	unsigned int a=0,b=0;int i=0,seen=0;
	while(s[i]>='0'&&s[i]<='9'){a=a*10u+(unsigned int)(s[i]-'0');i++;}
	if(s[i]!=':')return 0;
	i++;
	while(s[i]>='0'&&s[i]<='9'){b=b*10u+(unsigned int)(s[i]-'0');i++;seen=1;}
	if(!seen)return 0;
	*maj=a;*min=b;return 1;
}

/* Wait up to 10 s for the gserial tty (created when acm.usb0 is made) and
 * materialise /dev/ttyGS0 from its sysfs dev_t.  devtmpfs, if present in a
 * future kernel, would already have created the node; mknod then simply
 * returns -EEXIST. */
static int m5_ttygs_node(void){
	char dev[64],line[320],nb[24];
	unsigned int maj=0,min=0;
	int i,p;long rc;
	for(i=0;i<M5_TTY_WAIT_S;i++){
		if(read_text_value("/sys/class/tty/ttyGS0/dev",dev,sizeof(dev))==1&&
		   m5_parse_major_minor(dev,&maj,&min)){
			rc=m5_mknod_chr("/dev/ttyGS0",maj,min,0666);
			p=addstr(line,0,sizeof(line),"FX3DIAG: ACM-TTY wait_s=");
			num2str(i,nb);p=addstr(line,p,sizeof(line),nb);
			p=addstr(line,p,sizeof(line)," dev=");p=addstr(line,p,sizeof(line),dev);
			p=addstr(line,p,sizeof(line)," mknod_rc=");num2str(rc,nb);p=addstr(line,p,sizeof(line),nb);
			p=addstr(line,p,sizeof(line)," node=");p=addstr(line,p,sizeof(line),exists("/dev/ttyGS0")?"1":"0");
			p=addstr(line,p,sizeof(line),"\n");klog(line);
			if(exists("/dev/ttyGS0"))return 1;
		}
		nsleep(1);
	}
	klog("FX3DIAG: ACM-TTY result=TIMEOUT wait_limit_s=10 node=0\n");
	return 0;
}

/* raw 115200 8N1 with VMIN=1/VTIME=0: the host ping is delivered to the
 * echo child immediately, and OPOST cannot rewrite the echoed bytes. */
static long m5_tty_raw(int fd){
	struct m5_termios t;
	long rc=sc4(M5_SYS_ioctl,(long)fd,(long)M5_TCGETS,(long)&t,0);
	if(rc<0)return rc;
	t.c_iflag=0;t.c_oflag=0;t.c_lflag=0;
	t.c_cflag=(unsigned int)(0x1002u|0x30u|0x80u|0x800u); /* B115200|CS8|CREAD|CLOCAL */
	t.c_cc[5]=0;t.c_cc[6]=1; /* VTIME, VMIN */
	return sc4(M5_SYS_ioctl,(long)fd,(long)M5_TCSETS,(long)&t,0);
}

static char m5_lower(char c){return (c>='A'&&c<='Z')?(char)(c-'A'+'a'):c;}

static int m5_contains(const char *h,const char *n){
	int i,j;
	for(i=0;h[i];i++){
		for(j=0;n[j]&&h[i+j]==n[j];j++){}
		if(!n[j])return 1;
	}
	return 0;
}

static int m5_contains_ci(const char *h,const char *n){
	int i,j;
	for(i=0;h[i];i++){
		for(j=0;n[j]&&m5_lower(h[i+j])==m5_lower(n[j]);j++){}
		if(!n[j])return 1;
	}
	return 0;
}

/* Word-boundary match: avoids counting "default" as "fault". */
static int m5_word_ci(const char *h,const char *w){
	int i,j;
	for(i=0;h[i];i++){
		for(j=0;w[j]&&m5_lower(h[i+j])==m5_lower(w[j]);j++){}
		if(!w[j]){
			char before=(i==0)?' ':h[i-1];
			char after=h[i+j];
			int ba=((before>='a'&&before<='z')||(before>='A'&&before<='Z'));
			int aa=((after>='a'&&after<='z')||(after>='A'&&after<='Z'));
			if(!ba&&!aa)return 1;
		}
	}
	return 0;
}

static char m5_dmesg_buf[M5_DMESG_CAP];

/* Scan the syslog READ_ALL snapshot.  A fault line is an arm-smmu/iommu
 * line containing the whole word "fault" or "unhandled"; the newest such
 * line is kept for the report.  The two S2 log anchors are counted so the
 * M5 capture proves they are still present. */
static void m5_scan_dmesg(struct m5_iommu_scan *s,char *fault_line,int cap){
	int i=0,n=s->dmesg_bytes,j;
	s->smmu_lines=0;s->faults=0;s->anchor_group0=0;s->anchor_domain_missing=0;
	if(fault_line!=0&&cap>0)fault_line[0]=0;
	while(i<n){
		int start=i,len;
		while(i<n&&m5_dmesg_buf[i]!='\n')i++;
		len=i-start;
		if(i<n){m5_dmesg_buf[i]=0;i++;}
		if(len<=0)continue;
		{
			char *line=&m5_dmesg_buf[start];
			if(m5_contains_ci(line,"smmu")||m5_contains_ci(line,"iommu")){
				s->smmu_lines++;
				if(m5_word_ci(line,"fault")||m5_contains_ci(line,"unhandled")){
					s->faults++;
					if(fault_line!=0&&cap>0){
						for(j=0;j<len&&j<cap-1;j++){
							unsigned char c=(unsigned char)line[j];
							fault_line[j]=(c>=32&&c<127)?(char)c:'?';
						}
						fault_line[j]=0;
					}
				}
			}
			if(m5_contains(line,"Adding to iommu group 0"))s->anchor_group0++;
			if(m5_contains(line,"dwc3 msm iommu domain not available"))s->anchor_domain_missing++;
		}
	}
}

static int m5_smmu_bound(void){
	return exists("/sys/bus/platform/drivers/arm-smmu/15000000.apps-smmu")||
	       exists("/sys/bus/platform/drivers/arm_smmu/15000000.apps-smmu");
}

static void m5_iommu_snapshot(const char *phase,struct m5_iommu_scan *out){
	char line[640],nb[24],fault_line[200];int p=0;
	long n=sc4(M5_SYS_syslog,(long)M5_SYSLOG_ACTION_READ_ALL,(long)m5_dmesg_buf,(long)sizeof(m5_dmesg_buf),0);
	fault_line[0]=0;
	if(n<0){
		out->dmesg_bytes=0;out->smmu_lines=0;out->faults=0;
		out->anchor_group0=0;out->anchor_domain_missing=0;
		p=addstr(line,0,sizeof(line),"FX3DIAG: ACM-IOMMU phase=");
		p=addstr(line,p,sizeof(line),phase);
		p=addstr(line,p,sizeof(line)," dmesg_rc=");num2str(n,nb);p=addstr(line,p,sizeof(line),nb);
		p=addstr(line,p,sizeof(line)," result=DMESG-UNAVAILABLE\n");klog(line);
		return;
	}
	if(n>=(long)sizeof(m5_dmesg_buf))n=(long)sizeof(m5_dmesg_buf)-1;
	m5_dmesg_buf[n]=0;
	out->dmesg_bytes=(int)n;
	m5_scan_dmesg(out,fault_line,sizeof(fault_line));
	p=addstr(line,0,sizeof(line),"FX3DIAG: ACM-IOMMU phase=");
	p=addstr(line,p,sizeof(line),phase);
	p=addstr(line,p,sizeof(line)," dmesg_bytes=");num2str(n,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," faults=");num2str(out->faults,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," smmu_lines=");num2str(out->smmu_lines,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," anchor_group0=");num2str(out->anchor_group0,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," anchor_dwc3_domain_missing=");num2str(out->anchor_domain_missing,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," smmu_bound=");p=addstr(line,p,sizeof(line),m5_smmu_bound()?"1":"0");
	p=addstr(line,p,sizeof(line),"\n");klog(line);
	if(fault_line[0]){
		p=addstr(line,0,sizeof(line),"FX3DIAG: ACM-IOMMU fault_line=");
		p=addstr(line,p,sizeof(line),fault_line);
		p=addstr(line,p,sizeof(line),"\n");klog(line);
	}
}

static void m5_iommu_prepare(void){
	char line[640],nb[24];int p=0;long rc;
	rc=sc5(SYS_mount,(long)"debugfs",(long)"/sys/kernel/debug",(long)"debugfs",0,0);
	p=addstr(line,0,sizeof(line),"FX3DIAG: ACM-DEBUGFS mount_rc=");
	num2str(rc,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," debug_root=");
	p=addstr(line,p,sizeof(line),exists("/sys/kernel/debug")?"1":"0");
	p=addstr(line,p,sizeof(line)," iommu_dir=");
	p=addstr(line,p,sizeof(line),exists("/sys/kernel/debug/iommu")?"1":"0");
	p=addstr(line,p,sizeof(line)," devices_deferred=");
	p=addfile(line,p,sizeof(line),"","/sys/kernel/debug/devices_deferred",0);
	p=addstr(line,p,sizeof(line),"\n");klog(line);
	p=addstr(line,0,sizeof(line),"FX3DIAG: ACM-IOMMU group0_devices=");
	p=addfile(line,p,sizeof(line),"","/sys/kernel/iommu_groups/0/devices",0);
	p=addstr(line,p,sizeof(line),"\n");klog(line);
}

static struct m5_acm_stats m5_acm_fallback;
static struct m5_acm_stats *m5_acm_stats;

static struct m5_acm_stats *m5_acm_stats_alloc(void){
	long p=sc6(M5_SYS_mmap,0,4096,
	           (long)(M5_PROT_READ|M5_PROT_WRITE),
	           (long)(M5_MAP_SHARED|M5_MAP_ANONYMOUS),-1,0);
	if(p<0){
		klog("FX3DIAG: ACM-ECHO shared=static reason=mmap_failed\n");
		return &m5_acm_fallback;
	}
	klog("FX3DIAG: ACM-ECHO shared=mmap\n");
	return (struct m5_acm_stats*)p;
}

static void m5_acm_verdict(int fault_delta,int syslog_ok){
	char line[420],nb[24];int p=0;
	p=addstr(line,0,sizeof(line),"FX3DIAG: ACM-ECHO verdict=");
	if(m5_acm_stats->rx_bytes>0&&m5_acm_stats->tx_bytes>0){
		p=addstr(line,p,sizeof(line),"ECHO-DATA-SEEN");
	}else if(!syslog_ok){
		p=addstr(line,p,sizeof(line),"UNKNOWN syslog_unavailable");
	}else if(m5_acm_stats->rx_bytes==0&&fault_delta>0){
		p=addstr(line,p,sizeof(line),"NO-HOST-DATA-SMMU-FAULT-DURING-WINDOW");
	}else if(m5_acm_stats->rx_bytes==0){
		p=addstr(line,p,sizeof(line),"NO-HOST-DATA no_smmu_fault layer=host_or_tty");
	}else if(m5_acm_stats->tx_bytes==0){
		p=addstr(line,p,sizeof(line),"RX-ONLY no_tx layer=tty_or_in_dma");
	}else{
		p=addstr(line,p,sizeof(line),"ECHO-DATA-SEEN");
	}
	p=addstr(line,p,sizeof(line)," rx=");num2str((long)m5_acm_stats->rx_bytes,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," tx=");num2str((long)m5_acm_stats->tx_bytes,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," errors=");num2str((long)m5_acm_stats->errors,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," fault_delta=");num2str((long)fault_delta,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line),"\n");klog(line);
}

static void m5_acm_child(int fd){
	char buf[128],out[200],line[320],nb[24];
	int i,p,n,k;long rc;
	klog("FX3DIAG: ACM-ECHO child=start duration_s=120\n");
	rc=m5_tty_raw(fd);
	{
		p=addstr(line,0,sizeof(line),"FX3DIAG: ACM-ECHO child=termios rc=");
		num2str(rc,nb);p=addstr(line,p,sizeof(line),nb);
		p=addstr(line,p,sizeof(line),"\n");klog(line);
	}
	for(i=0;i<M5_ACM_SECONDS;i++){
		struct m5_pollfd pfd;
		pfd.fd=fd;pfd.events=M5_POLLIN;pfd.revents=0;
		struct timespec ts={1,0};
		rc=sc4(M5_SYS_ppoll,(long)&pfd,1,(long)&ts,0);
		if(rc<=0)continue;
		if(!(pfd.revents&M5_POLLIN))continue;
		n=(int)sc3(SYS_read,(long)fd,(long)buf,sizeof(buf));
		if(n<=0){if(n<0)m5_acm_stats->errors++;continue;}
		m5_acm_stats->rx_bytes+=(unsigned long)n;
		m5_acm_stats->reads++;
		p=addstr(out,0,sizeof(out),"FX3ACM:");
		for(k=0;k<n&&p<(int)sizeof(out)-1;k++){
			unsigned char c=(unsigned char)buf[k];
			out[p++]=(c==0)?'?':(char)c;
		}
		out[p]=0;
		rc=-1;
		for(k=0;k<3;k++){
			rc=sc3(SYS_write,(long)fd,(long)out,p);
			if(rc==p)break;
		}
		if(rc==p){
			m5_acm_stats->tx_bytes+=(unsigned long)p;
			m5_acm_stats->writes++;
		}else{
			m5_acm_stats->errors++;
		}
		p=addstr(line,0,sizeof(line),"FX3DIAG: ACM-ECHO bytes=");
		num2str((long)m5_acm_stats->rx_bytes,nb);p=addstr(line,p,sizeof(line),nb);
		p=addstr(line,p,sizeof(line)," tx=");num2str((long)m5_acm_stats->tx_bytes,nb);p=addstr(line,p,sizeof(line),nb);
		p=addstr(line,p,sizeof(line)," write_rc=");num2str(rc,nb);p=addstr(line,p,sizeof(line),nb);
		p=addstr(line,p,sizeof(line),"\n");klog(line);
	}
	p=addstr(line,0,sizeof(line),"FX3DIAG: ACM-ECHO child=exit rx=");
	num2str((long)m5_acm_stats->rx_bytes,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," tx=");num2str((long)m5_acm_stats->tx_bytes,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," errors=");num2str((long)m5_acm_stats->errors,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line),"\n");klog(line);
	sc3(M5_SYS_exit_group,0,0,0);
	for(;;){}
}

/* Called immediately after a successful write_UDC.  Waits <=10 s for the
 * ttyGS0 dev_t, creates the node, forks the echo child and waits exactly
 * 30 s in the parent (printing shared byte counters every 5 s).  Returns
 * only after the child has had its full window. */
static void m5_acm_run(void){
	struct m5_iommu_scan start,end;
	char line[420],nb[24];
	int fd,i,p;long rc,pid,status=0;
	if(!m5_ttygs_node()){
		klog("FX3DIAG: ACM-ECHO result=NO-TTYGS0\n");
		return;
	}
	/* Snapshot before opening ttyGS0: gs_open() queues the first DMA
	 * requests, so any SMMU fault from the queue must land inside the
	 * end-start delta, not in the baseline. */
	m5_iommu_prepare();
	m5_iommu_snapshot("start",&start);
	fd=(int)sc4(SYS_openat,AT_FDCWD,(long)"/dev/ttyGS0",
	            (long)(M5_O_RDWR|M5_O_NOCTTY|M5_O_NONBLOCK),0);
	if(fd<0){
		p=addstr(line,0,sizeof(line),"FX3DIAG: ACM-ECHO result=OPEN-FAIL open_rc=");
		num2str(fd,nb);p=addstr(line,p,sizeof(line),nb);
		p=addstr(line,p,sizeof(line),"\n");klog(line);
		return;
	}
	m5_acm_stats=m5_acm_stats_alloc();
	p=addstr(line,0,sizeof(line),"FX3DIAG: ACM-ECHO ready tty=/dev/ttyGS0 duration_s=");
	num2str(M5_ACM_SECONDS,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line)," tty_wait_limit_s=");num2str(M5_TTY_WAIT_S,nb);p=addstr(line,p,sizeof(line),nb);
	p=addstr(line,p,sizeof(line),"\n");klog(line);
	pid=sc5(SYS_clone,SIGCHLD,0,0,0,0);
	if(pid==0){
		m5_acm_child(fd);
		for(;;){}
	}
	if(pid<0){
		p=addstr(line,0,sizeof(line),"FX3DIAG: ACM-ECHO result=FORK-FAIL fork_rc=");
		num2str(pid,nb);p=addstr(line,p,sizeof(line),nb);
		p=addstr(line,p,sizeof(line),"\n");klog(line);
		sc3(SYS_close,fd,0,0);
		return;
	}
	sc3(SYS_close,fd,0,0);
	for(i=1;i<=M5_ACM_SECONDS;i++){
		nsleep(1);
		if(i%5==0||i==M5_ACM_SECONDS){
			p=addstr(line,0,sizeof(line),"FX3DIAG: ACM-ECHO bytes=");
			num2str((long)m5_acm_stats->rx_bytes,nb);p=addstr(line,p,sizeof(line),nb);
			p=addstr(line,p,sizeof(line)," tx=");num2str((long)m5_acm_stats->tx_bytes,nb);p=addstr(line,p,sizeof(line),nb);
			p=addstr(line,p,sizeof(line)," wait_s=");num2str(i,nb);p=addstr(line,p,sizeof(line),nb);
			p=addstr(line,p,sizeof(line),"\n");klog(line);
		}
	}
	m5_iommu_snapshot("end",&end);
	{
		int delta=end.faults-start.faults;
		if(delta<0)delta=0;
		m5_acm_verdict(delta,start.dmesg_bytes>0&&end.dmesg_bytes>0);
	}
	sc4(M5_SYS_wait4,pid,(long)&status,M5_WNOHANG,0);
	klog("FX3DIAG: ACM-ECHO parent=done wait_s=120\n");
}

static void configure_acm_gadget(void){
	int ok=1,bind_ok;
	if(!gadget_mount_configfs())ok=0;
	if(!gadget_mkdir_step("mkdir_g1",GADGET_ROOT))ok=0;
	if(!gadget_write_step("write_idVendor",GADGET_ROOT "/idVendor","0x1d6b\n"))ok=0;
	if(!gadget_write_step("write_idProduct",GADGET_ROOT "/idProduct","0x0104\n"))ok=0;
	if(!gadget_write_step("write_bcdDevice",GADGET_ROOT "/bcdDevice","0x0100\n"))ok=0;
	if(!gadget_write_step("write_bcdUSB",GADGET_ROOT "/bcdUSB","0x0200\n"))ok=0;
	if(!gadget_mkdir_step("mkdir_strings_0x409",GADGET_ROOT "/strings/0x409"))ok=0;
	if(!gadget_write_step("write_serialnumber",GADGET_ROOT "/strings/0x409/serialnumber","fx3d3acm0001\n"))ok=0;
	if(!gadget_write_step("write_manufacturer",GADGET_ROOT "/strings/0x409/manufacturer","Linux\n"))ok=0;
	if(!gadget_write_step("write_product",GADGET_ROOT "/strings/0x409/product","FX3 D3 ACM Gadget\n"))ok=0;
	if(!gadget_mkdir_step("mkdir_configs_c1",GADGET_ROOT "/configs/c.1"))ok=0;
	if(!gadget_write_step("write_MaxPower",GADGET_ROOT "/configs/c.1/MaxPower","250\n"))ok=0;
	if(!gadget_mkdir_step("mkdir_functions_acm_usb0",GADGET_ROOT "/functions/acm.usb0"))ok=0;
	if(!gadget_symlink_step("symlink_acm_usb0",GADGET_ROOT "/functions/acm.usb0",GADGET_ROOT "/configs/c.1/acm.usb0"))ok=0;
	bind_ok=gadget_write_step("write_UDC",GADGET_ROOT "/UDC","a600000.dwc3\n");
	if(bind_ok)m5_acm_run();
	else klog("FX3DIAG: ACM-ECHO skipped reason=write_UDC_failed\n");
	if(!gadget_verify_udc())ok=0;
	if(ok&&bind_ok)klog("FX3DIAG: GADGET result=BOUND\n");
	else klog("FX3DIAG: GADGET result=FAIL\n");
}

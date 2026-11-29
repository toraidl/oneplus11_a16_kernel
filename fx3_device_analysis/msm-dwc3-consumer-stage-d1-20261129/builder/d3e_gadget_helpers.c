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
	/* D3-E: bind UDC in a child so a hang cannot block kexec.
	 * The parent waits a bounded 4 s, then continues to capture. */
	klog("FX3DIAG: GADGET parent about to fork bind child\n");
	{
		long cpid=sc5(SYS_clone,17,0,0,0,0);
		if(cpid==0){
			gadget_write_step("write_UDC",GADGET_ROOT "/UDC","a600000.dwc3\n");
			klog("FX3DIAG: GADGET child write_UDC returned\n");
			sc3(93,0,0,0);
			for(;;){}
		}
		if(cpid<0){
			klog("FX3DIAG: GADGET result=FAIL reason=fork_failed\n");
			return;
		}
		klog("FX3DIAG: GADGET bind child started\n");
		nsleep(4);
		klog("FX3DIAG: GADGET parent continuing after bounded wait\n");
	}
	bind_ok=1;
	if(ok&&bind_ok)klog("FX3DIAG: GADGET result=FORKED\n");
	else klog("FX3DIAG: GADGET result=FAIL\n");
}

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


/* D3-DM deadman: separate processes keep the normal kexec handoff available
 * even if the gadget bind path stops making progress. */
#define DM_O_CREAT 64
#define DM_O_TRUNC 512
static void dm_touch(const char *path){
	long fd=sc4(SYS_openat,AT_FDCWD,(long)path,1|DM_O_CREAT|DM_O_TRUNC,0644);
	if(fd>=0)sc3(SYS_close,fd,0,0);
}
static void dm_kexec_now(const char *why){
	klog(why);
	nsleep(1);
	{
		long kfd=sc4(SYS_openat,AT_FDCWD,(long)"/rkernel",O_RDONLY,0);
		long ifd=sc4(SYS_openat,AT_FDCWD,(long)"/rinitrd",O_RDONLY,0);
		if(kfd<0||ifd<0){
			klog("FX3DM: kexec inputs unavailable\n");
		}else{
			static char cmdl[]="cgroup_disable=pressure rcupdate.rcu_expedited=1 rcu_nocbs=0-7 console=ttyMSM0,115200n8 earlycon=msm_geni_serial,0xa90000 androidboot.hardware=qcom androidboot.console=ttyMSM0 androidboot.memcg=1 lpm_levels.sleep_disabled=1 video=vfb:640x400,bpp=32,memsize=3072000 msm_rtb.filter=0x237 service_locator.enable=1 androidboot.usbcontroller=a600000.dwc3 swiotlb=2048 loop.max_part=7 cgroup.memory=nokmem,nosocket reboot=panic_warm panic=5 kpti=off buildvariant=user ignore_loglevel printk.disable_uart=1";
			long r=sc5(SYS_kexec_file_load,kfd,ifd,sizeof(cmdl)-1,(long)cmdl,0);
			if(r<0){
				char line[256],nb[24];int p2=0;
				num2str(r,nb);
				p2=addstr(line,p2,sizeof(line),"FX3DM: kexec_file_load_failed rc=");
				p2=addstr(line,p2,sizeof(line),nb);
				p2=addstr(line,p2,sizeof(line),"\n");
				klog(line);
			}else{
				klog("FX3DM: kexec loaded, rebooting into reader\n");
				sc4(SYS_reboot,LINUX_REBOOT_MAGIC1,LINUX_REBOOT_MAGIC2,LINUX_REBOOT_CMD_KEXEC,0);
			}
		}
	}
	sc4(SYS_reboot,LINUX_REBOOT_MAGIC1,LINUX_REBOOT_MAGIC2,LINUX_REBOOT_CMD_RESTART,0);
	for(;;){}
}
static void dm_child(void){
	int i;
	for(i=0;i<300;i++){if(exists("/dm_arm"))break;nsleep(1);}
	if(!exists("/dm_arm"))return;
	for(i=0;i<10;i++){if(exists("/dm_done"))return;nsleep(1);}
	dm_kexec_now("FX3DM: DEADMAN fired: gadget path did not complete within 10s\n");
}
static void dm_child_early(void){
	nsleep(5);
	dm_kexec_now("FX3DM: EARLY child kexec after 5s\n");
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
	dm_touch("/dm_arm");
	bind_ok=gadget_write_step("write_UDC",GADGET_ROOT "/UDC","a600000.dwc3\n");
	nsleep(6);
	{int vok=gadget_verify_udc();dm_touch("/dm_done");if(!vok)ok=0;}
	if(ok&&bind_ok)klog("FX3DIAG: GADGET result=BOUND\n");
	else klog("FX3DIAG: GADGET result=FAIL\n");
}

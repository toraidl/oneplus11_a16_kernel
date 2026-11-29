	/* D3: keep the D2 normal PHY init path, wait for the DWC3 UDC itself,
	 * then compose a minimal configfs ACM gadget and bind it to that UDC.
	 * No kernel module is changed by this variant. */
	loadrep("/modules/phy-generic.ko");
	loadrep("/modules/redriver.ko");
	loadrep("/modules/eud.ko");
	loadrep("/modules/dwc3-msm.ko");
	{
		int retry, reg = 0, bound = 0, udc = 0;
		char dline[1000];
		int p;
		for (retry = 0; retry < 12; retry++) {
			reg = exists("/sys/bus/platform/drivers/msm-dwc3");
			bound = exists("/sys/bus/platform/drivers/msm-dwc3/a600000.ssusb");
			udc = exists("/sys/class/udc/a600000.dwc3");
			if (udc) break;
			nsleep(1);
		}
		p = addstr(dline, 0, sizeof(dline), "FX3DIAG: DWC3-PROBE driver_registered=");
		p = addstr(dline, p, sizeof(dline), reg ? "1" : "0");
		p = addstr(dline, p, sizeof(dline), " ssusb_driver_symlink=");
		p = addstr(dline, p, sizeof(dline), bound ? "BOUND" : "NOT-BOUND");
		p = addstr(dline, p, sizeof(dline), " ssusb_device=");
		p = addstr(dline, p, sizeof(dline), exists("/sys/bus/platform/devices/a600000.ssusb") ? "1" : "0");
		p = addstr(dline, p, sizeof(dline), " gdsc_only_param=0 udc=");
		p = addstr(dline, p, sizeof(dline), udc ? "PRESENT" : "absent");
		p = addstr(dline, p, sizeof(dline), " wait_target=udc wait_limit_s=12\n");
		klog(dline);
	}
	{
		int i, found = 0, sr = 0, ur = 0;
		char base[256], path[300], name[64], state[32], users[32], gline[800], nb[24];
		int p, q;
		nsleep(2);
		for (i = 0; i < 200; i++) {
			q = addstr(path, 0, sizeof(path), "/sys/class/regulator/regulator.");
			num2str(i, nb);
			q = addstr(path, q, sizeof(path), nb);
			q = addstr(path, q, sizeof(path), "/name");
			if (read_text_value(path, name, sizeof(name)) == 1 && str_eq(name, "usb30_prim_gdsc")) {
				found = 1;
				break;
			}
		}
		p = addstr(gline, 0, sizeof(gline), "FX3DIAG: GDSC-GATE result=");
		if (!found) {
			p = addstr(gline, p, sizeof(gline), "NOT-FOUND\n");
		} else {
			q = addstr(base, 0, sizeof(base), "/sys/class/regulator/regulator.");
			num2str(i, nb);
			q = addstr(base, q, sizeof(base), nb);
			q = addstr(path, 0, sizeof(path), base);
			q = addstr(path, q, sizeof(path), "/state");
			sr = read_text_value(path, state, sizeof(state));
			q = addstr(path, 0, sizeof(path), base);
			q = addstr(path, q, sizeof(path), "/num_users");
			ur = read_text_value(path, users, sizeof(users));
			p = addstr(gline, p, sizeof(gline), "FOUND state=");
			p = addstr(gline, p, sizeof(gline), sr == 1 ? state : "<unavailable>");
			p = addstr(gline, p, sizeof(gline), " num_users=");
			p = addstr(gline, p, sizeof(gline), ur == 1 ? users : "<unavailable>");
			q = addstr(path, 0, sizeof(path), base);
			q = addstr(path, q, sizeof(path), "/a600000.ssusb-USB3_GDSC");
			p = addstr(gline, p, sizeof(gline), " consumer_link=");
			p = addstr(gline, p, sizeof(gline), exists(path) ? "1" : "0");
			p = addstr(gline, p, sizeof(gline), "\n");
		}
		klog(gline);
	}
	{
		char uline[400];
		int p = 0;
		p = addstr(uline, 0, sizeof(uline), "FX3DIAG: UDC-STATE a600000=");
		p = addstr(uline, p, sizeof(uline), exists("/sys/class/udc/a600000.dwc3") ? "PRESENT" : "absent");
		p = addstr(uline, p, sizeof(uline), " class_dir=");
		p = addstr(uline, p, sizeof(uline), exists("/sys/class/udc") ? "1" : "0");
		p = addstr(uline, p, sizeof(uline), "\n");
		klog(uline);
	}
	if (exists("/sys/class/udc/a600000.dwc3")) {
		static char dm_stk[32768] __attribute__((aligned(16)));
		long dmpid=sc5(SYS_clone,SIGCHLD,(long)(dm_stk+sizeof(dm_stk)),0,0,0);
		if(dmpid==0){dm_child();for(;;){}}
		gadget_log_step("udc_present",0);
		dm_touch("/dm_arm");
		klog("FX3DM: POSITIVE-CONTROL arm=1 sleep=30 no_UDC_write=1\n");
		diag();
		{int i;for(i=0;i<30;i++)nsleep(1);}
		klog("FX3DM: POSITIVE-CONTROL parent woke unexpectedly\n");
	} else {
		gadget_log_step("udc_present",-2);
		klog("FX3DIAG: GADGET result=FAIL\n");
	}
	klog("FX3ISO: phase=msm-dwc3-d3; ssphy_load=1 arm_smmu_load=0 dwc3_load=1 gdsc_only=0 phy_init=allowed dt_ssusb_iommus=removed udc=observed gadget=configfs-acm\n");

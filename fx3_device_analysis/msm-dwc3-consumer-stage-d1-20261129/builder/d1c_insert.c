	/* D1-C: controlled bypass slice.
	 * The DT removed ssusb's iommus, so dwc3-msm no longer defers on
	 * apps-smmu.  arm_smmu is NOT loaded.  gdsc_only=1 keeps the GDSC vote
	 * and controller clocks but skips PHY init, core populate, gadget, UDC. */
	loadrep("/modules/phy-generic.ko");
	loadrep("/modules/redriver.ko");
	loadrep("/modules/eud.ko");
	loadrep_params("/modules/dwc3-msm.ko", "gdsc_only=1");
	{
		int retry, reg = 0, bound = 0;
		char dline[1000];
		int p;
		for (retry = 0; retry < 12; retry++) {
			reg = exists("/sys/bus/platform/drivers/msm-dwc3");
			bound = exists("/sys/bus/platform/drivers/msm-dwc3/a600000.ssusb");
			if (bound) break;
			nsleep(1);
		}
		p = addstr(dline, 0, sizeof(dline), "FX3DIAG: DWC3-PROBE driver_registered=");
		p = addstr(dline, p, sizeof(dline), reg ? "1" : "0");
		p = addstr(dline, p, sizeof(dline), " ssusb_driver_symlink=");
		p = addstr(dline, p, sizeof(dline), bound ? "BOUND" : "NOT-BOUND");
		p = addstr(dline, p, sizeof(dline), " ssusb_device=");
		p = addstr(dline, p, sizeof(dline), exists("/sys/bus/platform/devices/a600000.ssusb") ? "1" : "0");
		p = addstr(dline, p, sizeof(dline), " gdsc_only_param=1 udc=");
		p = addstr(dline, p, sizeof(dline), exists("/sys/class/udc/a600000.dwc3") ? "PRESENT-UNEXPECTED" : "absent-expected");
		p = addstr(dline, p, sizeof(dline), " wait_limit_s=12\n");
		klog(dline);
	}
	{
		int i, found = 0, sr = 0, ur = 0;
		char base[256], path[300], name[64], state[32], users[32], gline[800], nb[24];
		int p, q;
		nsleep(2);
		for (i = 0; i < 120; i++) {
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
	klog("FX3ISO: phase=msm-dwc3-consumer-d1c; scm_provider=1 iommu_cma_provider=1 ssphy_load=1 arm_smmu_load=0 dwc3_load=1 dwc3_gdsc_only=1 dt_ssusb_iommus=removed udc=0 usb_phy_init=0 peripheral_dma=0\n");

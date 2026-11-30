	/* D3: keep the D2 normal PHY init path, wait for the DWC3 UDC itself,
	 * then compose a minimal configfs ACM gadget and bind it to that UDC.
	 * No kernel module is changed by this variant. */
	/* S2: prove at runtime which DT the bootloader handed us before any USB
	 * consumer loads.  expect iommus=000000470000000000000000 (phandle 0x47
	 * = apps-smmu, #iommu-cells=2, args stream-id 0 / SID 0). */
	{
		char sline[600];
		int p = 0;
		sline[0] = 0;
		p = addstr(sline, p, sizeof(sline), "FX3S2: dt_ssusb_iommus=");
		p = addfile(sline, p, sizeof(sline), "",
		            "/sys/firmware/devicetree/base/soc/ssusb@a600000/iommus", 2);
		p = addstr(sline, p, sizeof(sline), " expect_hex=000000470000000000000000 apps_smmu_skip_init=");
		p = addstr(sline, p, sizeof(sline),
		           exists("/sys/firmware/devicetree/base/soc/apps-smmu@15000000/qcom,skip-init") ? "1" : "0");
		p = addstr(sline, p, sizeof(sline), " arm_smmu_module=");
		p = addstr(sline, p, sizeof(sline), exists("/sys/module/arm_smmu") ? "PRESENT" : "ABSENT");
		p = addstr(sline, p, sizeof(sline), " pullup=real\n");
		klog(sline);
	}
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
		gadget_log_step("udc_present",0);
		configure_acm_gadget();
	} else {
		gadget_log_step("udc_present",-2);
		klog("FX3DIAG: GADGET result=FAIL\n");
	}
	klog("FX3ISO: phase=msm-dwc3-m5-acm; ssphy_load=1 arm_smmu_load=early-skip-init dwc3_load=1 gdsc_only=0 phy_init=allowed dt_ssusb_iommus=present iommu_dma=atomic gadget_pullup=real udc=observed gadget=configfs-acm acm_echo=ttygs0 acm_window_s=30\n");

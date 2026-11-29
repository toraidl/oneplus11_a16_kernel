	/* D1: arm_smmu -> apps-smmu -> msm-dwc3 consumer, disable_bypass=0.
	 * 53 DT nodes carry iommus but have no driver in this minimal init, and
	 * the SMMU reset rewrites every S2CR.  Unmatched streams must bypass,
	 * not fault, while we only want the ssusb DMA domain. */
	loadrep_params("/modules/arm_smmu.ko", "disable_bypass=0");
	{
		int retry, smmub = 0;
		char sline[700];
		int p;
		for (retry = 0; retry < 12; retry++) {
			smmub = exists("/sys/bus/platform/drivers/arm-smmu/15000000.apps-smmu");
			if (smmub) break;
			nsleep(1);
		}
		p = addstr(sline, 0, sizeof(sline), "FX3DIAG: SMMU-PROBE driver_registered=");
		p = addstr(sline, p, sizeof(sline), exists("/sys/bus/platform/drivers/arm-smmu") ? "1" : "0");
		p = addstr(sline, p, sizeof(sline), " apps_smmu_bound=");
		p = addstr(sline, p, sizeof(sline), smmub ? "1" : "0");
		p = addstr(sline, p, sizeof(sline), " disable_bypass_param=0 wait_limit_s=12\n");
		klog(sline);
		if (!smmub) {
			klog("FX3DIAG: DWC3-CHAIN skipped=1 reason=apps_smmu_not_bound\n");
		}
	}
	if (exists("/sys/bus/platform/drivers/arm-smmu/15000000.apps-smmu")) {
		loadrep("/modules/phy-generic.ko");
		loadrep("/modules/redriver.ko");
		loadrep("/modules/eud.ko");
		loadrep("/modules/dwc3-msm.ko");
		{
			int retry, reg = 0, bound = 0, grp = 0;
			char dline[1000], link[256], tpath[320], typ[32];
			int p, q, last = -1, w;
			for (retry = 0; retry < 12; retry++) {
				reg = exists("/sys/bus/platform/drivers/msm-dwc3");
				bound = exists("/sys/bus/platform/drivers/msm-dwc3/a600000.ssusb");
				grp = exists("/sys/bus/platform/devices/a600000.ssusb/iommu_group");
				if (bound) break;
				nsleep(1);
			}
			p = addstr(dline, 0, sizeof(dline), "FX3DIAG: DWC3-PROBE driver_registered=");
			p = addstr(dline, p, sizeof(dline), reg ? "1" : "0");
			p = addstr(dline, p, sizeof(dline), " ssusb_driver_symlink=");
			p = addstr(dline, p, sizeof(dline), bound ? "BOUND" : "NOT-BOUND");
			p = addstr(dline, p, sizeof(dline), " ssusb_device=");
			p = addstr(dline, p, sizeof(dline), exists("/sys/bus/platform/devices/a600000.ssusb") ? "1" : "0");
			p = addstr(dline, p, sizeof(dline), " iommu_group=");
			p = addstr(dline, p, sizeof(dline), grp ? "1" : "0");
			typ[0] = 0;
			if (read_link_value("/sys/bus/platform/devices/a600000.ssusb/iommu_group", link, sizeof(link)) == 1) {
				for (q = 0; link[q]; q++) if (link[q] == '/') last = q;
				w = addstr(tpath, 0, sizeof(tpath), "/sys/kernel/iommu_groups/");
				for (q = last + 1; link[q] && w < (int)sizeof(tpath) - 8; q++) tpath[w++] = link[q];
				tpath[w] = 0;
				addstr(tpath, w, sizeof(tpath), "/type");
				if (read_text_value(tpath, typ, sizeof(typ)) != 1) typ[0] = 0;
			}
			p = addstr(dline, p, sizeof(dline), " iommu_group_type=");
			p = addstr(dline, p, sizeof(dline), typ[0] ? typ : "<unavailable>");
			p = addstr(dline, p, sizeof(dline), " udc=");
			p = addstr(dline, p, sizeof(dline), exists("/sys/class/udc/a600000.dwc3") ? "PRESENT-UNEXPECTED" : "absent-expected");
			p = addstr(dline, p, sizeof(dline), " wait_limit_s=12\n");
			klog(dline);
		}
		{
			int i, found = 0, sr = 0, ur = 0;
			char base[256], path[300], name[64], state[32], users[32], gline[800], nb[24];
			int p, q;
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
	}
	klog("FX3ISO: phase=msm-dwc3-consumer-d1; scm_provider=1 iommu_cma_provider=1 ssphy_load=1 arm_smmu_load=1 arm_smmu_disable_bypass=0 dwc3_load=1 udc=0 usb_phy_init=0 peripheral_dma=0\n");

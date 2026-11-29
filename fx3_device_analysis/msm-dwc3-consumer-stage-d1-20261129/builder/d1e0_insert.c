	/* D1-E0: hold MMNOC TBU GDSC votes, then probe arm_smmu only.
	 * No dwc3, no PHY, no UDC.  Single variable versus D1. */
	loadrep("/modules/tbu-gdsc-vote.ko");
	{
		int retry, shown = 0;
		char tline[300], path[256], name[80], state[32], users[32], rline[400], nb[24];
		int p;
		for (retry = 0; retry < 4; retry++) {
			if (exists("/sys/module/tbu_gdsc_vote")) break;
			nsleep(1);
		}
		p = addstr(tline, 0, sizeof(tline), "FX3DIAG: TBU-VOTE module=");
		p = addstr(tline, p, sizeof(tline), exists("/sys/module/tbu_gdsc_vote") ? "LOADED" : "MISSING");
		p = addstr(tline, p, sizeof(tline), "\n");
		klog(tline);
		for (int i = 0; i < 200; i++) {
			int q = addstr(path, 0, sizeof(path), "/sys/class/regulator/regulator.");
			int nl = 0;
			num2str(i, nb);
			q = addstr(path, q, sizeof(path), nb);
			q = addstr(path, q, sizeof(path), "/name");
			if (read_text_value(path, name, sizeof(name)) != 1) continue;
			while (name[nl]) nl++;
			if (!byte_contains(name, nl, "mmnoc")) continue;
			p = addstr(rline, 0, sizeof(rline), "FX3DIAG: TBU-GDSC name=");
			p = addstr(rline, p, sizeof(rline), name);
			q = addstr(path, 0, sizeof(path), "/sys/class/regulator/regulator.");
			num2str(i, nb);
			q = addstr(path, q, sizeof(path), nb);
			q = addstr(path, q, sizeof(path), "/state");
			if (read_text_value(path, state, sizeof(state)) == 1) {
				p = addstr(rline, p, sizeof(rline), " state=");
				p = addstr(rline, p, sizeof(rline), state);
			} else {
				p = addstr(rline, p, sizeof(rline), " state=<unavailable>");
			}
			q = addstr(path, 0, sizeof(path), "/sys/class/regulator/regulator.");
			num2str(i, nb);
			q = addstr(path, q, sizeof(path), nb);
			q = addstr(path, q, sizeof(path), "/num_users");
			if (read_text_value(path, users, sizeof(users)) == 1) {
				p = addstr(rline, p, sizeof(rline), " num_users=");
				p = addstr(rline, p, sizeof(rline), users);
			} else {
				p = addstr(rline, p, sizeof(rline), " num_users=<unavailable>");
			}
			p = addstr(rline, p, sizeof(rline), "\n");
			klog(rline);
			shown++;
		}
		if (!shown) klog("FX3DIAG: TBU-GDSC result=NONE-MATCHED\n");
	}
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
	}
	klog("FX3ISO: phase=msm-dwc3-d1e0; tbu_vote=1 arm_smmu_load=1 dwc3_load=0 udc=0 usb_phy_init=0 mmio=0\n");

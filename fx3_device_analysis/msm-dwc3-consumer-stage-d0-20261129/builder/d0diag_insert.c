	/* D0-DIAG: read-only regulator/GDSC state after the base chain,
	 * before any SMMU or dwc3 load.  No MMIO, no writes. */
	klog("FX3DIAG: DWC3-LOAD skipped=1 reason=d0diag_regulator_probe\n");
	{
		int i, shown = 0;
		char path[256], name[80], state[32], users[32], rline[400], nb[24];
		int p;
		for (i = 0; i < 200; i++) {
			int q = addstr(path, 0, sizeof(path), "/sys/class/regulator/regulator.");
			int nl = 0;
			num2str(i, nb);
			q = addstr(path, q, sizeof(path), nb);
			q = addstr(path, q, sizeof(path), "/name");
			if (read_text_value(path, name, sizeof(name)) != 1) continue;
			while (name[nl]) nl++;
			if (!byte_contains(name, nl, "mmnoc") && !byte_contains(name, nl, "tbu")) continue;
			p = addstr(rline, 0, sizeof(rline), "FX3DIAG: GDSC-STATE name=");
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
		if (!shown) klog("FX3DIAG: GDSC-STATE result=NONE-MATCHED\n");
	}
	klog("FX3ISO: phase=d0-diag-regulator; arm_smmu_load=0 dwc3_load=0 usb_phy_init=0 mmio=0\n");

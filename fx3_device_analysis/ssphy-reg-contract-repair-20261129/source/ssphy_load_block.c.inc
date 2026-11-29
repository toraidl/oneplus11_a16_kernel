	/* Observe the PDPHY binding and all seven original IRQ rows before SSPHY. */
	{
		char pdphy_device[192] = "", pdphy_driver[512] = "";
		char ssphy_device[192] = "", ssphy_driver[512] = "";
		int pdphy_match = pdphy_platform_match(pdphy_device, pdphy_driver);
		int pdphy_bound = pdphy_match == 1 &&
			!str_eq(pdphy_driver, "<unbound>");
		int dt_ready, regcontract_ready, platform_match;
		char pdline[800], nb[24];
		int p = 0;
		diag_pdphy_live();
		diag_pdphy_irq_actions();
		p = addstr(pdline, 0, sizeof(pdline),
			   "FX3DIAG: PDPHY-PLATFORM match_result=");
		num2str(pdphy_match, nb);
		p = addstr(pdline, p, sizeof(pdline), nb);
		p = addstr(pdline, p, sizeof(pdline), " device=");
		p = addstr(pdline, p, sizeof(pdline),
			   pdphy_device[0] ? pdphy_device : "<not-unique>");
		p = addstr(pdline, p, sizeof(pdline), " driver=");
		p = addstr(pdline, p, sizeof(pdline),
			   pdphy_driver[0] ? pdphy_driver : "<unbound>");
		p = addstr(pdline, p, sizeof(pdline), " bound=");
		p = addstr(pdline, p, sizeof(pdline), pdphy_bound ? "1" : "0");
		p = addstr(pdline, p, sizeof(pdline), "\n");
		klog(pdline);
		dt_ready = ssphy_target_dt_ready();
		regcontract_ready = ssphy_target_regcontract_ready();
		platform_match = ssphy_platform_match(
			"/soc/ssphy@88e8000", ssphy_device, ssphy_driver);
		if (!pdphy_bound) {
			klog("FX3DIAG: SSPHY-LOAD skipped=1 reason=pdphy_not_bound\n");
		} else if (!dt_ready) {
			klog("FX3DIAG: SSPHY-LOAD skipped=1 reason=runtime_dt_mismatch\n");
		} else if (!regcontract_ready) {
			klog("FX3DIAG: SSPHY-LOAD skipped=1 reason=runtime_regcontract_mismatch\n");
		} else if (platform_match != 1) {
			klog("FX3DIAG: SSPHY-LOAD skipped=1 reason=platform_of_match_not_unique\n");
		} else {
			loadrep("/modules/phy-msm-ssusb-qmp.ko");
			{
				int retry, bound = 0;
				for (retry = 0; retry < 12; retry++) {
					ssphy_device[0] = 0;
					ssphy_driver[0] = 0;
					platform_match = ssphy_platform_match(
						"/soc/ssphy@88e8000", ssphy_device,
						ssphy_driver);
					if (platform_match == 1 &&
					    !str_eq(ssphy_driver, "<unbound>")) {
						bound = 1;
						break;
					}
					nsleep(1);
				}
				klog(bound ?
				     "FX3DIAG: SSPHY-WAIT result=BOUND wait_limit_s=12\n" :
				     "FX3DIAG: SSPHY-WAIT result=NOT-BOUND wait_limit_s=12\n");
			}
		}
	}
	klog("FX3ISO: phase=ssphy-reg-contract-repaired-after-pdphy-irq-observation; pdphy_iio_gate_preserved=1 eud_dwc3_redriver_generic_phy_iommu_ufs_loads=0 usb_phy_init=0\n");

#!/usr/bin/env python3
"""Apply r7 (s2idle link handling + link recovery) on top of fx3-sdx55m-r6 pci_generic.c."""
from pathlib import Path
import sys
p = Path(sys.argv[1] if len(sys.argv) > 1 else "pci_generic.c")
s = p.read_text()

def rep(old, new, cnt=1):
    global s
    assert s.count(old) == cnt, (old[:70], s.count(old))
    s = s.replace(old, new)

rep('#define FX3_MHI_BUILD_ID "fx3-sdx55m-r6-esoc-ssr"', '''#define FX3_MHI_BUILD_ID "fx3-sdx55m-r7-s2idle-link"

/*
 * r7: system-sleep link handling for the esoc-managed SDX55M.
 *   sys_link_mode: 0 = upstream (M3 + pci_disable_device, PCI core picks D-state)
 *                  1 = M3 only, keep EP in D0 / link in L1ss
 *                  2 = M3 + D3hot + msm_pcie_pm_control(SUSPEND), mirrors 4.19
 *                      mhi_arch_link_suspend (default)
 * A failed resume no longer leaves MHI silently DISABLEd: link_recover_work
 * retrains RC2 and powers MHI back up (bounded by max_link_recover per boot).
 */
static unsigned int sys_link_mode = 2;
module_param(sys_link_mode, uint, 0644);
MODULE_PARM_DESC(sys_link_mode, "System sleep link mode: 0 upstream, 1 M3+D0, 2 M3+RC suspend");
static unsigned int max_link_recover = 5;
module_param(max_link_recover, uint, 0644);
MODULE_PARM_DESC(max_link_recover, "Max automatic MHI/PCIe link recoveries per boot");''')
rep('MODULE_VERSION("fx3-sdx55m-r6");', 'MODULE_VERSION("fx3-sdx55m-r7");')
rep('''	MHI_PCI_DEV_LINK_SUSPENDED,
};''', '''	MHI_PCI_DEV_LINK_SUSPENDED,
	MHI_PCI_DEV_SYS_LINK_OFF,
};''')
rep('''	bool esoc_hook_registered;
	unsigned long status;
};''', '''	bool esoc_hook_registered;
	unsigned long status;
	struct work_struct link_recover_work;
	atomic_t link_recover_cnt;
	struct pci_saved_state *sys_pci_state;
};''')
rep('''			dev_err(mhi_cntrl->cntrl_dev,
				"FX3 %s: link dead, deferring recovery to qcom_esoc\\n",
				FX3_MHI_BUILD_ID);
			return;''', '''			dev_err(mhi_cntrl->cntrl_dev,
				"FX3 %s: link dead, scheduling link recovery\\n",
				FX3_MHI_BUILD_ID);
			queue_work(system_long_wq, &mhi_pdev->link_recover_work);
			return;''')
rep('''static void mhi_pci_bringup_work(struct work_struct *work)
{''', '''static void fx3_link_recover_work(struct work_struct *work)
{
	struct mhi_pci_device *mhi_pdev = container_of(work, struct mhi_pci_device,
						       link_recover_work);
	struct pci_dev *pdev = to_pci_dev(mhi_pdev->mhi_cntrl.cntrl_dev);
	int n, err;

	if (system_state != SYSTEM_RUNNING || !mhi_pdev->esoc_hook_registered)
		return;

	n = atomic_inc_return(&mhi_pdev->link_recover_cnt);
	if (n > max_link_recover) {
		dev_err_once(&pdev->dev, "FX3 %s: link recovery budget exhausted (%u)\\n",
			     FX3_MHI_BUILD_ID, max_link_recover);
		return;
	}

	dev_warn(&pdev->dev, "FX3 %s: link recovery attempt %d/%u\\n",
		 FX3_MHI_BUILD_ID, n, max_link_recover);

	/* Tear down MHI and force RC2 down as link-down, then retrain and power MHI up. */
	mhi_pci_esoc_power_off(mhi_pdev, ESOC_HOOK_MDM_CRASH);
	msleep(100);
	err = mhi_pci_esoc_power_on(mhi_pdev, 0);
	if (err)
		dev_err(&pdev->dev, "FX3 %s: link recovery attempt %d failed: %d\\n",
			FX3_MHI_BUILD_ID, n, err);
	else
		dev_info(&pdev->dev, "FX3 %s: link recovery attempt %d: MHI power-up issued\\n",
			 FX3_MHI_BUILD_ID, n);
}

static void mhi_pci_bringup_work(struct work_struct *work)
{''')
rep('''	INIT_WORK(&mhi_pdev->recovery_work, mhi_pci_recovery_work);''', '''	INIT_WORK(&mhi_pdev->recovery_work, mhi_pci_recovery_work);
	INIT_WORK(&mhi_pdev->link_recover_work, fx3_link_recover_work);
	atomic_set(&mhi_pdev->link_recover_cnt, 0);''')
# cancel link_recover_work only in remove() and shutdown() (NOT in the esoc power_off hook,
# which link_recover_work itself calls).
idx = s.index("static void mhi_pci_remove(")
head, tail = s[:idx], s[idx:]
old = "\tcancel_work_sync(&mhi_pdev->recovery_work);\n\n\tmutex_lock(&mhi_pdev->pm_mutex);\n"
assert tail.count(old) == 2, tail.count(old)
tail = tail.replace(old, "\tcancel_work_sync(&mhi_pdev->recovery_work);\n\tcancel_work_sync(&mhi_pdev->link_recover_work);\n\n\tmutex_lock(&mhi_pdev->pm_mutex);\n")
s = head + tail
rep('''static int  __maybe_unused mhi_pci_suspend(struct device *dev)
{
	pm_runtime_disable(dev);
	return mhi_pci_runtime_suspend(dev);
}

static int __maybe_unused mhi_pci_resume(struct device *dev)
{
	int ret;

	/* Depending the platform, device may have lost power (d3cold), we need
	 * to resume it now to check its state and recover when necessary.
	 */
	ret = mhi_pci_runtime_resume(dev);
	pm_runtime_enable(dev);

	return ret;
}''', Path("sys_pm.c.in").read_text().rstrip("\n"))
p.write_text(s)
print("r7 applied")

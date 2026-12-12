// SPDX-License-Identifier: GPL-2.0-only
#include <linux/module.h>
#include <linux/pci.h>

extern int cnss_wlan_pm_control(struct device *dev, bool vote);

static struct pci_dev *g_pdev;

static int __init kebab_cnss_no_pc_init(void)
{
	int ret;

	g_pdev = pci_get_domain_bus_and_slot(0, 1, PCI_DEVFN(0, 0));
	if (!g_pdev) {
		pr_err("kebab_cnss_no_pc: PCI device 0000:01:00.0 not found\n");
		return -ENODEV;
	}

	ret = cnss_wlan_pm_control(&g_pdev->dev, true);
	pr_info("kebab_cnss_no_pc: cnss_wlan_pm_control(%s, true) ret=%d\n",
		pci_name(g_pdev), ret);
	if (ret) {
		pci_dev_put(g_pdev);
		g_pdev = NULL;
		return ret;
	}
	return 0;
}

static void __exit kebab_cnss_no_pc_exit(void)
{
	if (g_pdev) {
		int ret = cnss_wlan_pm_control(&g_pdev->dev, false);
		pr_info("kebab_cnss_no_pc: cnss_wlan_pm_control(%s, false) ret=%d\n",
			pci_name(g_pdev), ret);
		pci_dev_put(g_pdev);
		g_pdev = NULL;
	}
}

module_init(kebab_cnss_no_pc_init);
module_exit(kebab_cnss_no_pc_exit);
MODULE_LICENSE("GPL v2");
MODULE_DESCRIPTION("Disable cnss2 PCIe bus power collapse during s2idle on kebab");

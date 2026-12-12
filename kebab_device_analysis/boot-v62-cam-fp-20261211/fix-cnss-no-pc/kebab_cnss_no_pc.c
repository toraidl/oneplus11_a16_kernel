// SPDX-License-Identifier: GPL-2.0-only
#include <linux/module.h>
#include <linux/pci.h>

extern int cnss_wlan_pm_control(struct device *dev, bool vote);

static struct pci_dev *g_pdev;

#define QCOM_PCI_VENDOR_ID	0x17cb
#define QCA6390_PCI_DEVICE_ID	0x1101

static int __init kebab_cnss_no_pc_init(void)
{
	int ret;

	g_pdev = pci_get_device(QCOM_PCI_VENDOR_ID, QCA6390_PCI_DEVICE_ID, NULL);
	if (!g_pdev) {
		pr_err("kebab_cnss_no_pc: QCA6390 PCI device %04x:%04x not found\n",
		       QCOM_PCI_VENDOR_ID, QCA6390_PCI_DEVICE_ID);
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
MODULE_DESCRIPTION("Disable cnss2 PCIe bus power collapse during s2idle on SM8250 (QCA6390)");

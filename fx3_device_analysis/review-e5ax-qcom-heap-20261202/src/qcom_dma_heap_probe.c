// SPDX-License-Identifier: GPL-2.0-only
/*
 * One-shot platform-device trigger for the vendor qcom-dma-heap driver.
 *
 * The vendor qcom_dma_heaps.ko matches its platform driver by name
 * ("qcom-dma-heap") and creates qcom,system/qcom,system-uncached in the
 * probe before parsing the (optional) qcom,dma-heaps DT node.  The E5aw
 * DTB has no such node, so this module registers a DT-less platform
 * device to run the probe once per boot.
 */
#include <linux/err.h>
#include <linux/module.h>
#include <linux/platform_device.h>

static struct platform_device *qcom_dma_heap_pdev;

static int __init qcom_dma_heap_probe_init(void)
{
	qcom_dma_heap_pdev = platform_device_register_simple("qcom-dma-heap",
							     -1, NULL, 0);
	if (IS_ERR(qcom_dma_heap_pdev))
		return PTR_ERR(qcom_dma_heap_pdev);

	pr_info("qcom_dma_heap_probe: registered %s\n",
		qcom_dma_heap_pdev->name);
	return 0;
}

static void __exit qcom_dma_heap_probe_exit(void)
{
	platform_device_unregister(qcom_dma_heap_pdev);
}

module_init(qcom_dma_heap_probe_init);
module_exit(qcom_dma_heap_probe_exit);

MODULE_LICENSE("GPL v2");
MODULE_DESCRIPTION("Trigger the vendor qcom-dma-heap platform driver");

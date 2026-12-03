// SPDX-License-Identifier: GPL-2.0-only
/*
 * FX3 stub provider for the MHI bus symbols imported by q6_dlkm (voice_mhi.o).
 *
 * The E5 kernel has CONFIG_MHI_BUS unset and the Find X3 has no PCIe MHI
 * device (no MDM modem). With no MHI device, the stock bus accepts a driver
 * registration and never calls its probe. This stub reproduces exactly that:
 * registration succeeds, no device ever matches, so mhi_device_get_sync() and
 * mhi_device_put() are unreachable from voice_mhi (mhi_dev is only set by the
 * never-called probe). get_sync still fails safe with -ENODEV.
 */
#include <linux/module.h>
#include <linux/mhi.h>

int __mhi_driver_register(struct mhi_driver *mhi_drv, struct module *owner)
{
	return 0;
}
EXPORT_SYMBOL_GPL(__mhi_driver_register);

void mhi_driver_unregister(struct mhi_driver *mhi_drv)
{
}
EXPORT_SYMBOL_GPL(mhi_driver_unregister);

int mhi_device_get_sync(struct mhi_device *mhi_dev)
{
	return -ENODEV;
}
EXPORT_SYMBOL_GPL(mhi_device_get_sync);

void mhi_device_put(struct mhi_device *mhi_dev)
{
}
EXPORT_SYMBOL_GPL(mhi_device_put);

MODULE_DESCRIPTION("FX3 MHI bus symbol stub (no MHI device present)");
MODULE_LICENSE("GPL v2");

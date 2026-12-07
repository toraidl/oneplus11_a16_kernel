#!/usr/bin/env python3
"""Port drivers/bus/mhi/devices/mhi_uci.c (msm-kernel) to the upstream 5.15 GKI
MHI client ABI used by the deployed mhi.ko, so the SDX55M SAHARA/EFS/QMI pipes
appear as the stock 4.19 device nodes /dev/mhi_<dev>_<dom>.<bus>.<slot>_pipe_N
without replacing mhi.ko (which would break cnss2/qrtr_mhi/q6_dlkm).

Changes:
 1. mhi_prepare_for_transfer(dev, flags) -> mhi_prepare_for_transfer(dev)
 2. mhi_device_ioctl()/mhi_dev->tiocm/MHI_CB_DTR_SIGNAL are msm MISC-only:
    TIOCMGET keeps returning the cached value, other ioctls are not forwarded,
    and the status callback only exists to satisfy the ABI.
 3. The device node name is derived from the PCI endpoint (device id, domain,
    bus, slot) exactly like msm misc.c does, because the upstream core names
    the controller "mhiN".
"""
import sys

src, dst = sys.argv[1:3]
code = open(src).read()

# 1. prepare-for-transfer signature
old = 'ret = mhi_prepare_for_transfer(uci_dev->mhi_dev, 0);'
assert code.count(old) == 1
code = code.replace(old, 'ret = mhi_prepare_for_transfer(uci_dev->mhi_dev);')

# 2. MHI_MAX_MTU is msm-only
old = '#include <linux/ipc_logging.h>'
assert code.count(old) == 1
code = code.replace(old, old + '''
#ifndef MHI_MAX_MTU
#define MHI_MAX_MTU 0xffff
#endif''')

# 3. ioctl forwarding and DTR/TIOCM are msm MISC features
old = '''	struct mhi_device *mhi_dev = uci_dev->mhi_dev;
	struct uci_chan *uci_chan = &uci_dev->dl_chan;
	long ret = -ENOIOCTLCMD;'''
new = '''	struct uci_chan *uci_chan = &uci_dev->dl_chan;
	long ret = -ENOIOCTLCMD;'''
assert code.count(old) >= 1
code = code.replace(old, new)

old = '''	if (cmd == TIOCMGET) {
		spin_lock_bh(&uci_chan->lock);
		ret = uci_dev->tiocm;
		spin_unlock_bh(&uci_chan->lock);
	} else if (uci_dev->enabled) {
		ret = mhi_device_ioctl(mhi_dev, cmd, arg);
		if (!ret) {
			spin_lock_bh(&uci_chan->lock);
			uci_dev->tiocm = mhi_dev->tiocm;
			spin_unlock_bh(&uci_chan->lock);
		}
	}'''
new = '''	if (cmd == TIOCMGET) {
		spin_lock_bh(&uci_chan->lock);
		ret = uci_dev->tiocm;
		spin_unlock_bh(&uci_chan->lock);
	}'''
assert code.count(old) == 1
code = code.replace(old, new)

old = '''	if (reason == MHI_CB_DTR_SIGNAL) {
		spin_lock_irqsave(&uci_chan->lock, flags);
		uci_dev->tiocm = mhi_dev->tiocm;
		spin_unlock_irqrestore(&uci_chan->lock, flags);
		wake_up(&uci_chan->wq);
	}'''
new = '''	/* MHI_CB_DTR_SIGNAL and mhi_dev->tiocm are msm MISC-only; the
	 * upstream core never reports DTR, so there is nothing to cache.
	 */
	(void)uci_dev;
	(void)uci_chan;
	(void)flags;'''
assert code.count(old) == 1
code = code.replace(old, new)

# 4. node name from the PCI endpoint, msm misc.c naming
old = '''	snprintf(node_name, sizeof(node_name), "%s_pipe_%d",
		 dev_name(mhi_dev->dev.parent), mhi_dev->ul_chan_id);'''
new = '''	{
		struct pci_dev *pdev = NULL;

		if (mhi_dev->mhi_cntrl && mhi_dev->mhi_cntrl->cntrl_dev)
			pdev = to_pci_dev(mhi_dev->mhi_cntrl->cntrl_dev);
		if (pdev)
			snprintf(node_name, sizeof(node_name),
				 "mhi_%04x_%02u.%02u.%02u_pipe_%d",
				 pdev->device, pci_domain_nr(pdev->bus),
				 pdev->bus->number, PCI_SLOT(pdev->devfn),
				 mhi_dev->ul_chan_id);
		else
			snprintf(node_name, sizeof(node_name), "%s_pipe_%d",
				 dev_name(mhi_dev->dev.parent),
				 mhi_dev->ul_chan_id);
	}'''
assert code.count(old) == 1
code = code.replace(old, new)
if '#include <linux/pci.h>' not in code:
    code = code.replace('#include <linux/mhi.h>',
                        '#include <linux/mhi.h>\n#include <linux/pci.h>')
open(dst, 'w').write(code)
print('patched', dst)

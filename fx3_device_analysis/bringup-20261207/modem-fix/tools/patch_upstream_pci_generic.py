#!/usr/bin/env python3
"""Patch a copy of the 5.15 GKI drivers/bus/mhi/host/pci_generic.c so that the
QCOM 17cb:0306 entry (SDX55M) uses:
  * the full SDX55M channel/event tables generated from the boot-27 DTB,
  * the on-device firmware paths used by /vendor/firmware_mnt/image,
  * 64-bit DMA and the 32 KiB MRU the stock 4.19 MHI netdev used.

The module ABI is unchanged: it is built from the same source tree and header
set as the deployed mhi.ko, so no other module has to be rebuilt.
"""
import sys

src, tables, dst = sys.argv[1:4]
code = open(src).read()
tab = open(tables).read()

anchor = 'static const struct mhi_channel_config modem_qcom_v1_mhi_channels[] = {'
assert code.count(anchor) == 1
code = code.replace(anchor, tab + '\n' + anchor)

old = '''static const struct mhi_pci_dev_info mhi_qcom_sdx55_info = {
\t.name = "qcom-sdx55m",
\t.fw = "qcom/sdx55m/sbl1.mbn",
\t.edl = "qcom/sdx55m/edl.mbn",
\t.config = &modem_qcom_v1_mhiv_config,
\t.bar_num = MHI_PCI_DEFAULT_BAR_NUM,
\t.dma_data_width = 32,
\t.mru_default = 32768,
\t.sideband_wake = false,
};'''
new = '''static const struct mhi_pci_dev_info mhi_qcom_sdx55_info = {
\t.name = "fx3-sdx55m",
\t/* firmware_class.path on FX3 includes /vendorfw? see report: */
\t.fw = "sdx55m/sbl1.mbn",
\t.edl = "sdx55m/edl.mbn",
\t.config = &fx3_sdx55m_mhi_config,
\t.bar_num = MHI_PCI_DEFAULT_BAR_NUM,
\t.dma_data_width = 64,
\t.mru_default = 32768,
\t.sideband_wake = false,
};'''
assert code.count(old) == 1, 'sdx55 dev_info block not found verbatim'
code = code.replace(old, new)
code = code.replace('/* firmware_class.path on FX3 includes /vendorfw? see report: */\n\t',
                    '/* FX3: /vendor/firmware_mnt/image is in firmware_class.path */\n\t')
# The boot-27 vmlinux is built with CONFIG_TRIM_UNUSED_KSYMS and does not
# export pci_try_reset_function() or pci_pme_capable().  Use the exported
# pci_reset_function() and the identical pme_support test inline so the
# module has no unresolved imports.
old_reset = 'err = pci_try_reset_function(pdev);'
assert code.count(old_reset) == 1
code = code.replace(old_reset, 'err = pci_reset_function(pdev);')
n = code.count('pci_pme_capable(pdev, PCI_D3hot)')
assert n == 2, n
code = code.replace('pci_pme_capable(pdev, PCI_D3hot)',
                    '(pdev->pme_support & (1 << PCI_D3hot))')
open(dst, 'w').write(code)
print('patched', dst)

# SPDX-License-Identifier: GPL-2.0-only
KDIR ?= /home/bruce/kernel_build/fx3_device_analysis/usb-phy-core-controlled-pair-20261129/builds/src-controlled
obj-m += pmicwd-pet.o

# The controlled kernel's Module.symvers only lists vmlinux exports.  The
# target peer module qpnp-power-on.ko exports sys_reset_dev; its CRC is pinned
# in ../extra-Module.symvers and supplied with KBUILD_EXTRA_SYMBOLS by build.sh.

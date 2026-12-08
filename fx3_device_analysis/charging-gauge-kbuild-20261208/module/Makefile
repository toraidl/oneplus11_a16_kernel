# SPDX-License-Identifier: GPL-2.0
obj-m += fx3_oplus_gauge.o
fx3_oplus_gauge-y := oplus_gauge.o gauge_ic/oplus_bq27541.o \
	gauge_ic/oplus_sh366002.o fx3_gauge_registry.o

ccflags-y += -I$(src) -I$(src)/include
# Select the 4.19 SM8250/Kona platform declarations for this PEDM00 slice.
ccflags-y += -DCONFIG_OPLUS_SM8250_CHARGER
ccflags-y += -I/home/bruce/android_kernel_oneplus_sm8250/drivers/power/oplus
ccflags-y += -I/home/bruce/android_kernel_oneplus_sm8250/drivers/power/oplus/v1
ccflags-y += -I/home/bruce/android_kernel_oneplus_sm8250/drivers/power/oplus/charger_ic
ccflags-y += -I/home/bruce/android_kernel_oneplus_sm8250/drivers/power/oplus/gauge_ic
ccflags-y += -I/home/bruce/android_kernel_oneplus_sm8250/drivers/power/oplus/voocphy
ccflags-y += -I/home/bruce/android_kernel_oneplus_sm8250/include

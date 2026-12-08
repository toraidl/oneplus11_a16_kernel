# SPDX-License-Identifier: GPL-2.0
obj-m += fx3_oplus_gauge.o
fx3_oplus_gauge-y := fx3_gauge_api.o oplus_gauge.o gauge_ic/oplus_bq27541.o \
	gauge_ic/oplus_sh366002.o fx3_gauge_registry.o

ccflags-y += -I$(src) -I$(src)/include

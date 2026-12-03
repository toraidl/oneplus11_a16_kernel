# E5D9 v5 GLINK/PDR pair. build.sh selects the hold, delay and bypass arms.
obj-m += qcom_glink.o pdr_interface.o
qcom_glink-y := qcom_glink_native.o qcom_glink_ssr.o qcom_glink_memshare.o
ccflags-y += -I$(srctree)/drivers/remoteproc -I$(srctree)/drivers/rpmsg -I$(srctree)/drivers/soc/qcom
FX3_E5D9_HOLD_BYPASS ?= 0
FX3_E5D9_UP_DELAY_MS ?= 0
FX3_E5D9_TIMEOUT_MS ?= 30000
ccflags-y += -DFX3_E5D9_HOLD_BYPASS=$(FX3_E5D9_HOLD_BYPASS) -DFX3_E5D9_UP_DELAY_MS=$(FX3_E5D9_UP_DELAY_MS) -DFX3_E5D9_TIMEOUT_MS=$(FX3_E5D9_TIMEOUT_MS)

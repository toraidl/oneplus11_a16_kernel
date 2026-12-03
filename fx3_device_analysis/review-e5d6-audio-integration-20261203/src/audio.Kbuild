# E5D6 v2: build exactly the diagnostic-hold pair.
obj-m += qcom_glink.o pdr_interface.o
qcom_glink-y := qcom_glink_native.o qcom_glink_ssr.o qcom_glink_memshare.o
pdr_interface-y := pdr_interface.o
ccflags-y += -I$(srctree)/drivers/remoteproc -I$(srctree)/drivers/rpmsg -I$(srctree)/drivers/soc/qcom

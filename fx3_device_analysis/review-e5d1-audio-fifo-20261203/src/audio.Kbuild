obj-m += qcom_glink.o pdr_interface.o frpc-adsprpc.o
qcom_glink-y := qcom_glink_native.o qcom_glink_ssr.o qcom_glink_memshare.o
frpc-adsprpc-y := adsprpc.o adsprpc_rpmsg.o
frpc-adsprpc-$(CONFIG_COMPAT) += adsprpc_compat.o
ccflags-y += -I$(srctree)/drivers/remoteproc -I$(srctree)/drivers/char
ccflags-y += -I$(srctree)/drivers/rpmsg -I$(srctree)/drivers/soc/qcom

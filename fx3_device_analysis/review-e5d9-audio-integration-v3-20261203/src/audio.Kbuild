# E5D9 v3: build exactly the diagnostic-hold pair.
# NOTE (FAIL 6 fix): pdr_interface is listed directly in obj-m.
# The v2 file additionally carried `pdr_interface-y := pdr_interface.o`
# (a composite-object self-dependency: pdr_interface.o built from
# itself), which kbuild resolves only by accident of ordering.  v3
# drops the self-dependency line.
obj-m += qcom_glink.o pdr_interface.o
qcom_glink-y := qcom_glink_native.o qcom_glink_ssr.o qcom_glink_memshare.o
ccflags-y += -I$(srctree)/drivers/remoteproc -I$(srctree)/drivers/rpmsg -I$(srctree)/drivers/soc/qcom

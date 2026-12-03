# E5D9 v4: build exactly the diagnostic-hold pair (qcom_glink + pdr_interface).
#
# FAIL 4 fix (Sol re-audit of v3): the donor qcom_glink.ko imports NO
# param_ops_*/msleep/jiffies/timer symbols (verified via donor nm -u), and
# the full-build ELF audit forbids new imports.  v3's five module_param
# knobs (param_ops_bool/param_ops_uint imports) and msleep are therefore
# REMOVED.  Arm selection and timing are compile-time constants selected
# by the make variables below (defaults = hold arm, zero delay):
#
#   FX3_E5D9_HOLD_BYPASS=0/1  hold vs falsification open-control arm
#   FX3_E5D9_UP_DELAY_MS=0/N   validated-UP delay window in ms (delay arm)
#   FX3_E5D9_TIMEOUT_MS=30000  gate deadline in ms (0 disables the opener)
#
# build.sh --full builds the three pinned variants (hold / delay / bypass)
# from this single source; the baked arm string is asserted in each ELF.
obj-m += qcom_glink.o pdr_interface.o
qcom_glink-y := qcom_glink_native.o qcom_glink_ssr.o qcom_glink_memshare.o
ccflags-y += -I$(srctree)/drivers/remoteproc -I$(srctree)/drivers/rpmsg -I$(srctree)/drivers/soc/qcom
FX3_E5D9_HOLD_BYPASS ?= 0
FX3_E5D9_UP_DELAY_MS ?= 0
FX3_E5D9_TIMEOUT_MS ?= 30000
ccflags-y += -DFX3_E5D9_HOLD_BYPASS=$(FX3_E5D9_HOLD_BYPASS) -DFX3_E5D9_UP_DELAY_MS=$(FX3_E5D9_UP_DELAY_MS) -DFX3_E5D9_TIMEOUT_MS=$(FX3_E5D9_TIMEOUT_MS)

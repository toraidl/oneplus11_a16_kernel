# External 5.15 build for the stock OnePlus AW8697 haptic driver set.
# CONFIG_OPLUS_HAPTIC_OOS matches the stock OnePlus OOS Makefile path.
ccflags-y += -I$(src)/include
ccflags-y += -DCONFIG_OPLUS_HAPTIC_OOS
ccflags-y += -DOPLUS_FEATURE_CHG_BASIC
ccflags-y += -DCONFIG_HAPTIC_FEEDBACK_MODULE

obj-m += aw8697.o
obj-m += haptic.o
haptic-objs := aw8692x.o haptic_hv.o
obj-m += haptic_feedback.o

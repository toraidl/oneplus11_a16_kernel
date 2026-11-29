# IIO discovery false-negative review

The valid5.15 provider-only capture f89a52d21bb31106c5f9b4420affd06f6d7738d73505e7e1504d89801ba600c0 reports all three ADC platform drivers bound with DRIVER=qcom-spmi-adc5. It has no invalid-channel/probe-failure log, but the old discovery helper returns0. No SMB5 consumer boot occurred.

The helper incorrectly assumes a class-style `device` parent symlink under `/sys/bus/iio/devices/iio:deviceN`. In exact common source, drivers/iio/industrialio-core.c:1683-1686 sets the ADC platform parent and IIO bus, with no class; :1933-1934 copies the parent's of_node onto the IIO device. drivers/base/core.c:3131-3142 creates the own of_node link but returns before creating the class-only `device` link at3150-3152. Thus metadata is read at the IIO device's own /of_node, and the bound platform driver's /driver and /uevent are reached through /../.

The exact packaged ADC5 probe ends with devm_iio_device_register, so an ADC platform driver bound after probe is compatible with successful IIO registration. It is not evidence that the old helper path exists. Required IIO attributes were not captured previously and remain a runtime acceptance condition.

The new init only changes IIO-specific path suffixes: /device/of_node -> /of_node, /device/driver -> /../driver, /device/uevent -> /../uevent. RTC class paths keep their proper /device links. SID2, reg0x3100, fullOFpath, driverlink/uevent and genericPMIC matching remain unchanged. No ADC/module/kernel/TLMM modification or sample reading is included.

A native-host regression compiles the actual old and new adc5_find C functions with only syscall adapters. Seven filesystem cases pass: old rejects correct bus topology; new selects only SID2 among three bound ADCs; wrongSID, missingdriver, wrongfullpath and wrongreg all reject; restoredtarget passes. This models the kernel source topology but is not a5.15 hardware test. See iio-discovery-regression.json and the generated before.c/after.c fixtures.

Subsequent tests remain gated provider-only first; only valid5.15 capture of specificIIO binding+requiredchannelattributes and safe stock restore can permit SMB5. Keep173realGPIOread/mask/basechain/RTC gates. Existing USB-temperature and curve risks remain outside currentfiveSMB5inputs and unresolved. No device command was executed in this offline repair.


## Concrete package and bounded execution scope

Fresh builders passed actualCPIO28module/1261import audit (zeroCRC mismatch/untracked), bootv2 readback and pairedCPIOonlyinit difference. A second comparison against each previous reviewedimage also finds onlyinit changed; module payloads, kernel, standardmaskDTB, cmdline and reader are unchanged. GeneratedC source differs only by the three reviewedIIO path-suffix substitutions.

Provider-onlyimage: e446366daa4ab49ed1bcf6bd3a42340a7dc9264b0f68e55fedf5d3d99a4300dc
SMB5image: 5276a71649942c6aac78fc2ee65b82d76554b74d9ff3b9217d49fe215e5dd625

Mainthread authorizes at mostone temporaryprovider boot, then at mostoneconsumer boot only ifall prior gatespass: freshspecificUSBidentity/stockbootcomplete/battery/STOP preflight; valid5.15capture;173actualdirectionset withzerooverride; correctlivereservedmask; PDC/SPMI/corePMICGPIO/TLMM/Kona andRTC/alarmtimer; specificPM8150BIIO path andrequired1e/07/99/83/09attributes; noADCprobeerrors; safestockrestoreandabsentSTOP. Failureblockssecondboot; preserveSTOP. NoextraGPIOscan, driverchange, ADCsampling, UFS/writer/USBdescendants. ExactcommandsinDEVICE_COMMANDS.txt. Noexecutionhasoccurredatthisentry.

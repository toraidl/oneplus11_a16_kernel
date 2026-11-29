# Main review: staged runtime validation

Main thread independently verified the delivered hash manifest, reparsed actual boot-image CPIOs and confirmed pair-only-init difference. Actual ADC5 payload matches reviewed v3 SHA40b2ca9b51dd13c1783bef32e772292061af4965979bab2bf1d3cbf74c6d8710; SMB5 matches82113123b0b606f98ad512602ddc11322c2175262a89ac4a06b707e0fc8c081f. The inherited Image, standard-mask DTB, PDC, pinctrl modules and reader are the successful173-real-read baseline. Init parameters disable all skip/force-input; live mask logging reads sysfs. The target ADC predicate uses the generic PMIC parent with SID2,reg0x3100, full OF path, driver link and uevent. ADC attribute listing is bounded to24 entries and does not sample values.

The two historical a822.../50c6... image provenance labels in the delivery review referred to v1, not v3; labels corrected. Current packages contain the exact verified v3 module. Old review and manifest copies are retained. No binary changed during review.

Read-only preflight observed sole USB7f95dee9 PEDM00/OP4E5D/kona, incrementalC.3601857-f47121-f4775e, stock4.19.325-perf+, boot_completed1, battery100, rootSTOP absent. Sole device owner must repeat this immediately before each boot.

Authorized staged scope: at most one provider-only temporary boot (image957109797d47287f0cb692e11c9e14310ca8618b28540fe2404d2649d67b5817), then at most one SMB5consumer boot (imagef264b05edaba63914b4d486db8956fb977bbd8c100f9c9d37ef745dbefd86204) only after every provider acceptance condition is satisfied. Exact commands and unique tags remain NOT_EXECUTED_DEVICE_COMMAND.txt. No command has executed as of this review. No more GPIO scans, UFS/writer or USB descendants.

Provider gate: valid5.15 one-shot capture;173 actual callbacks with preciseexpectedset,0skipped/force-input; live maskhex0000001c000000040000002800000004; PDC/SPMI/corePMICgpio/TLMM/Kona binding/probe evidence; RTC driver plus selectedalarmtimer; specificallyPM8150B@2 ADC5 IIO binding and required channel attributes; no invalid-channel error on any of three expectedADCnodes; safe stock identity/bootcomplete restoration and absentSTOP. Module rc0 or runner base-chain success alone does not pass.

If all pass, inspect the consumer arm independently for SMB5 match/driver binding, firstactualprobeoutcome, errors and deferred suppliers; never equate SMB5 success toPDPHY/UDC. Any no-capture, missingprovider/attribute, incorrectdirectionset, unresolveddriver state, STOP or newanomaly blocks secondboot; preserve STOP untouched and report. Keep host-only reserve5/proc pre/post/identity snapshots perarm.

Separate functional risks remain0x50/0x55 oldOplusvoltage-vs-temperature contract and0x0e curveconfig. Those consumers are not included here and those muxes are not the currentfiveSMB5inputs. Do not claim ADC sampling, fullGPIO, secureownership or USBUDC acceptance.

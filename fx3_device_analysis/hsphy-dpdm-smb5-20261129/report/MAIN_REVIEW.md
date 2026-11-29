# Main review and bounded HS-PHY runtime authorization

Delivery manifest113entries checked, actualCPIO independently parsed:29modules, the onlyPHY module isphy-msm-snps-hs.ko SHA401aed3c370f99ec8d59a1ae5a02b2cbf11a21ba4e09a77fdd5cbca3fe7c1031. Pairpayload difference isinit only. Existing strictactualpackageaudit1314imports andbootv2componentreadbackPASS. Prior28modulepayloads/Image/maskDTB/cmdline/reader remainfixed.

Root inspected HS/DPDM init diagnostics and regulator core class-device/parent/of_node semantics. GenericIIO paths remainfixed and noADCsample read added. HSmoduledepends onlyqcom-scm, alreadyloaded. Clock/reset/threeLDO runtimeavailability remainsunproven; provider test mustcapture binding/deferred reasons. HSdriver's ordinaryprobe may retainLDO power ifEUD bootloaderstatus isalreadyon; noEUDmodule/enablewrites are included. Same module can match second enabledHSnode88e4000; originalreport's claim that it cannot load was corrected. Targetgate is88e3000 plusassociatedDPDM, never secondHS substitute.

Mainthread authorizes at mostoneprovider-only temporaryboot (image3e276e0a6e5c0619fa727b6e225b702b6295265f157e1da89d32199252e60be1), andonlyafter allfunctional/provider/stockrestore gatespass permits at mostoneHS+SMB5boot (imagecbc34c9402d48676eeaf933ce65290caf3d6c9599c533b8b605d1a60c3042451). No extra module/DT/driver changes, no retries or thirdboots. AnySTOP/newanomaly blocks continuation;preserveSTOP.

## Mandatory execution entry

Use builder/reviewed_run.py for botharms; it collects/verifies freshpre reserve5/proc/liveidentity, parsesgeometry/sidecar andchecks sameboot beforecalling the unchangedstrict runner. It rejectsexistingexecutionevidence and records execution-started. Afterrunner returns it verifiesstock andcollects/parsespost automatically. Missingpre/changedboot/hash/identity/STOP aborts beforeboot. Without--boot it only preparesread-onlypre. Originalrunner stays unchanged.

```sh
python3 /home/bruce/kernel_build/fx3_device_analysis/hsphy-dpdm-smb5-20261129/builder/reviewed_run.py provider --boot
# Only after actualprovider evidence andsafe stock restorationpass:
python3 /home/bruce/kernel_build/fx3_device_analysis/hsphy-dpdm-smb5-20261129/builder/reviewed_run.py smb5 --boot
```

Eachfirstarmgate: valid5.15one-shot4MiBcapture;exact173realGPIOset,zerooverrides andlivemask;PDC/SPMI/coreGPIO/TLMM/Kona/RTC/alarmtimer/specificADC5IIOrequiredattributes;exactHSnode driverbind plusDPDM regulator classobjectwithcorrectofnode/parentlinks. Distinguishhelperfailure frommissingprovider, inspectread-error markers. NoADCvalue orregulatorstate read. HSbind/DPDMpresence is notusb_phy_init/UDC.

Secondarm separatelyrequiresactualSMB5devicebind/probe outcome, firsterrors/deferredsupplier andbaselineproviders retained. MissingPDPHY/UDC stilloutsidecandidate scope. Freshpre/post perarmis mandatoryand nowautomatic; oldproviderpresnapshotgap remainsrecorded andmustnotbefilledretroactively.

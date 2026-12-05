# WiFi-2 Route B runtime, 2026-12-05 16:18-16:24 (PEDM00, 5.15.197)

Image f4b2f185; 9 new coherent modules in /data/fx3mods; live capture.sh 7416594e.

## Result: providers load, CNSS stack blocked at ENODEV

- 00-cfg80211.ko rc=0; 10-qrtr-mhi.ko rc=0; mhi/qrtr/qrtr-smd/qmi_helpers/
  qrtr_mhi/cfg80211 all in lsmod.
- 20-cnss_prealloc rc=1 (No such device), 30-cnss_utils rc=1 ENODEV,
  40-cnss_plat_ipc_qmi_svc rc=1 ENODEV, 45-wlan_firmware_service rc=1
  ENODEV, 50-cnss_nl rc=1 ENODEV.
- 60-cnss2 rc=1 ENOENT (cascading missing cnss_utils/wlfw/dms symbols),
  90-qca_cld3_wlan rc=1 ENOENT.
- No wlan0; cmd wifi reports 'Can't find service: wifi'; wificond and
  android.hardware.wifi@1.0-service are running.

## Root cause: missing exact DT property "qcom,wlan"

The 5.15 WLAN helper module_init functions all require a DT node with the
exact property "qcom,wlan" and status available:
- cnss_prealloc/cnss_prealloc.c:380  for_each_node_with_property(dn, "qcom,wlan")
- cnss_utils/cnss_utils.c:488
- cnss_utils/wlan_firmware_service_v01.c:6701
- cnss_genl/cnss_nl.c:227

The live DT node /soc/qcom,cnss-qca6390@b0000000 (raw 3157c2de and the
stock-effective merge) has compatible "qcom,cnss-qca6390", wlan-en-gpio,
qcom,bt-en-gpio, qcom,wlan-rc-num, qcom,wlan-ramdump-dynamic, the MHI
properties, but NOT the boolean "qcom,wlan" property. Hence every helper
returns -ENODEV at module_init, the cnss2 module cannot resolve their exports,
and qca_cld3_wlan never loads.

## Fix direction

Add "qcom,wlan;" to the qcom,cnss-qca6390@b0000000 node through a narrow DT
overlay on the raw DTB (camera Stage-1 vehicle), verify the stock DTBO merge
keeps it, repack the wifi candidate, and boot. Alternative: patch the four
helper checks to accept the node by compatible (needs rebuilding the five
helper modules). The DT property is the smaller change.

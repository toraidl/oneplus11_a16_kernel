# E4f-r37：撤掉 DWC3 gate 仍稳定 120 s；ADB 卡在 DWC3 IOMMU domain（2026-12-01）

镜像：`review-vendor-stage-neon-20261201/candidate/Image-r36` + r36 CPIO，
cmdline 去掉 `fx3.dwc3_no_autoresume=1`；boot image `b1a21bd3...`。

## 结果

- 心跳持续到 **120.87 s**（marker `FX3SEL hb done c=1 n=235`），
  `ph=c:exit`、T1 在 ppoll、nD=0 —— **DWC3 gate 已可撤**。
- strict_abi 干净拒载 vendor audio DLKM（`q6_pdr_dlkm`/`snd_event_dlkm`/
  `pinctrl_wcd_dlkm`，`this_module_size=896` vs 内核 960），
  第二个 hang 不再出现。
- Android userspace：servicemanager/APEX/VINTF 运行；
  `/odm/etc/vintf/manifest/manifest_telephony_nfc.xml` 缺失，
  keystore2 lazy service 未起。
- **ADB 没起来**：initramfs dwc3-msm probe 成功
  （`DWC3-PROBE-BREADCRUMB step=probe_success ret=0`），
  `dr_mode forced to gadget`，随后：

```
msm-dwc3 a600000.ssusb: dwc3 msm iommu domain not available
```

  即 `iommu_get_domain_for_dev(&mdwc->dwc3->dev)` 返回 NULL；
  `usb_config: config=mtp,adb` 已设置，`init.usb.configfs.rc` 已解析，
  但没有 UDC/adbd 枚举。

## 结论

- DWC3 runtime PM gate 不是长期必需；
- 当前 ADB 的唯一直接 blocker 是 **DWC3 IOMMU domain 未 attach**
  （或 fault-handler-only 检查失败），需要 r38 处理；
- `/odm` VINTF 缺失是并行的 userspace 问题，需判断是否影响 adbd。

## 下一步

Antigravity Neon Medium（DWC3 IOMMU/UDC）与 Codex Sol 6.2 Medium
（交叉验证 + /odm/userspace）并行分析，产出 r38。

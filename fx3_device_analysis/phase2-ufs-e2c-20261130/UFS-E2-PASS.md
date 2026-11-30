# UFS E2/E3 分区头探测：7/7 PASS（2026-11-30）

镜像：`candidate/phase2-ufs-e2c.img`
SHA256：`48ea0ccb5564e572c5438b8dbcd11c3ef3d248a416c5e0a3c2e5f3c1d5be156f`
设备日志：`../exp-boot1/device-logs/usbfix-msm-dwc3-ufs-e2c-20261130/`

## 1. 为什么是 E2c

E2 的 10 秒窗口在 UFS probe 前结束；E2b 改成 20 秒仍失败，因为
E2 探测点在 qnoc-kona 之前，而 UFS host/SCSI 实际在 qnoc 之后才
probe。E2c 只把探测调用移到 qnoc-kona 之后、phy-generic/DWC3 之前；
等待保持 20 秒。UFS 在 18.92s bind，E2 在 19.105s 开始，sda10 已
OBSERVED。

## 2. 结果

```
FX3UFS-E2: sda10_wait result=OBSERVED wait_limit_s=20 elapsed_max_s=0
FX3UFS-E2: name=sda7 role=metadata ... ext4_magic@1080=OK expect_hex=53ef actual_hex=53ef result=PASS
FX3UFS-E2: name=sda10 role=super ... lp_geometry_magic@4096=OK expect_hex=67444c61 actual_hex=67444c61 result=PASS
FX3UFS-E2: name=sde11 role=boot ... android_boot_magic@0=OK expect_hex=414e44524f494421 actual_hex=414e44524f494421 result=PASS
FX3UFS-E2: name=sde16 role=vbmeta_system ... avb_magic@0=OK expect_hex=41564230 actual_hex=41564230 result=PASS
FX3UFS-E2: name=sde17 role=vbmeta_vendor ... avb_magic@0=OK expect_hex=41564230 actual_hex=41564230 result=PASS
FX3UFS-E2: name=sde18 role=vbmeta ... avb_magic@0=OK expect_hex=41564230 actual_hex=41564230 result=PASS
FX3UFS-E2: name=sde19 role=dtbo ... dtbo_table_magic@0=OK expect_hex=d7b7ab1e actual_hex=d7b7ab1e result=PASS
```

- 7/7 目标 PASS；分区名与内容 self-consistent；
- ADB `echo hello` 正常，runner `capture_ok=1`、回 stock；
- 只读边界：mknod 临时节点 + O_RDONLY 8 KiB，无 mount/write；
- 无 SMMU fault/oops。

## 3. 结论

- **CONFIRMED**：E1 的 `sda7=metadata`、`sda10=super`、`sde11=boot`、
  `sde16/17/18=vbmeta_*`、`sde19=dtbo` 映射与内容 magic 一致。
- **CONFIRMED**：metadata ext4、super LP geometry、boot、dtbo 头部有效。
- **REMAINING**：AVB0 只证明 vbmeta 头标记，不证明签名/descriptor/
  rollback；E3 仍需完整 AVB header/descriptor/key chain 只读解析。
- **E4 仍受 capture/metadata 写风险约束**：metadata fstab 有
  `check,formattable`，stock init 的 e2fsck 可能写 metadata；E4 前
  必须完成 metadata 只读备份和 capture/rollback 方案。

## 4. 下一步

1. 从 stock 4.19 root ADB 只读备份 metadata/vbmeta/boot/dtbo（不写分区）。
2. E3：完整 vbmeta AVB header/descriptors/chain/rollback 只读解析。
3. E4 capture 方案（Luna 报告）确认后，再构建 stock ramdisk + 50 modules。

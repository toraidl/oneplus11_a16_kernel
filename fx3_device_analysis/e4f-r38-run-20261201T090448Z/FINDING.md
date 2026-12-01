# E4f-r38：第一个 ODM VINTF symlink 生效；第二个 telephony_manifest 缺失（2026-12-01）

镜像：Sol r38 `review-dwc3-iommu-sol-20261201/r38-build/r38.img`
SHA256 `63b7635e...`；kernel `bfd807c5...`（r35+r36+proc symlink）。

## 结果

- 内核日志确认 `FX3VINTF: DSDS proc symlink created`（0.0058 s）。
- 原 `/odm/etc/vintf/manifest/manifest_telephony_nfc.xml` ENOENT **消失**。
- servicemanager 现在报第二个缺失路径：

```
VINTF parse error: Cannot read /odm/etc/vintf/manifest/telephony_manifest.xml:
No such file or directory
```

- 系统未死：心跳到 37.6 s（n=74），T1 在 ppoll，nD=0；用户因无 ADB 重启。
- keystore2 仍未被 vold 等到；USB 配置/adbd 仍未执行。

## 结论

- r38 的 `/proc/oplusVersion/manifest -> /odm/etc/vintf/manifest_dsds.xml`
  正确且生效；
- 同一 provider 还会创建第二个入口
  `/proc/oplusVersion/telephony_manifest ->
  /odm/etc/vintf/telephony_manifest_dsds.xml`；
- r39 只需补这个 symlink，预期 `telephony_manifest.xml` ENOENT 消失，
  servicemanager 继续到 device manifest，keystore2/vold 或许继续。

## 回退

设备已回 stock；STOP 恢复；无 flash/erase/EDL。

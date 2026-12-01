# E4f-r39：两个 ODM VINTF symlink 都生效；卡点转到 keystore2/vold（2026-12-01）

镜像：`review-dwc3-iommu-sol-20261201/r38-build/r39.img` SHA256 `5c8d3095...`；
kernel `983e52d0...`（r38 + telephony_manifest symlink）。

## 结果

- `FX3VINTF: DSDS manifest symlinks created`；`manifest_telephony_nfc.xml`
  与 `telephony_manifest.xml` 的 ENOENT 都消失。
- 系统稳定存活 101.6 s（marker `hb n=198 dt=101146`），T1 在 ppoll，nD=0。
- keystore2 服务已启动（`init: starting service 'keystore2' ... pid 423`，
  10.62 s），但 servicemanager 找不到
  `android.system.keystore2.IKeystoreService/default`；lazy start 失败，
  init 控制消息队列被打满（`Too many pending control messages`）。
- vold（pid 394）在 `late-fs` 等 keystore2；框架还去拉
  `keymaster@4.0`，vendor 只有 `keymaster@4.1-service-qti`（pid 389）。
- 因此 `on boot` 的 vendor USB 配置（g1/ffs.adb/adbd/UDC）从未执行；
  `usb_config` 虽早设 `mtp,adb`，但没有 configfs gadget/adbd。

## 结论

- VINTF 修复链已走完；当前是 **Android userspace HAL/服务图**问题
  （Android 16 keystore2 需要 AIDL KeyMint，vendor 提供 HIDL 4.1），
  不是内核。
- ADB 的最快路径：**early ADB-only FunctionFS**，绕过 vold/keystore2，
  直接建 g1/ffs.adb、启动 adbd、写 UDC。

## 下一步

Sol 6.2 Medium 设计 r40：early ADB-only 的 helper/rc/脚本，
基于 port 树的 `init.usb.configfs.rc`/`init.qcom.usb.rc` 与项目已有 FFS 代码。

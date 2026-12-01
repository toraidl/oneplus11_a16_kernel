# E5a：null-display 让 composer 存活；TEE 无回归（2026-12-02）

镜像：`review-r47m-qseecomd-20261202/r47m-sg.img` `39f2523e…`
（r47m 内核 `#8` + `qcom-scm.ko`/`qseecom.ko`/`sg.ko` + 原始 DTB）。

## 结果

- 运行时 `setprop vendor.display.enable_null_display 1` 在 5.15 ADB
  起来时（约 14 s）执行成功；composer 第一次启动在 ~10.25 s 已经崩溃，
  但 init 重启后的 composer 读到属性并走 null-display 分支，**保持
  running**（pid 829）。
- `lshal`：`IComposer@2.1/2.2/2.3/2.4` 与
  `IQtiComposer@3.0/default` 全部注册；SurfaceFlinger/zygote running。
- **TEE gate 通过**：`vendor.qseecomd`、`qseecom-service`、
  `vendor.keymaster-4-1`、`keystore2`、`vold` 全部 running；
  `android.system.keystore2.IKeystoreService/default: found`；
  `/dev/qseecom`、`/dev/sg0`、`/dev/ion` 仍在。
- 下一个 blocker 确认：
  - `/dev/dri` 不存在（5.15 没有 DRM/display 驱动）
  - `/dev/kgsl-3d0` 不存在（SurfaceFlinger RenderEngine/EGL 需要）
  - `/dev/ion` 只有 qseecom shim 的 19/26/27；`cdsprpcd` 日志需要
    `system (0x2000000)` = heap 25
  - `sys.boot_completed` 为空，bootanim stopped
- SDM 日志只有 `UEvent dropped. No uevent listener.`（null-display 正常）。

## 结论

- null-display 方案有效：composer 可以跳过 display core 存活，且不碰 TEE。
- 下一步是 **E5b**：把 null-display 属性放进 initramfs（而不是晚到的
  ADB setprop）+ 补 ION heap 25 + 5.15 kgsl，目标 headless
  `boot_completed`；然后再做 **E5c** 的 display-drivers/SDE（真正的画面）。
- runner 的 fastboot 序列号 tab 解析 bug 与“把 8T 自己当 Find X3”的
  fallback 已修；8T 的 SELinux 已恢复 Enforcing。

## 证据

- `console.log`、`8t/`（pre `3904de79…`、run.log）
- `live/e5a-tee-state.txt`、`live/live-logcat.txt`、`live/live-dmesg.txt`
- 5.15 tail 待 stock 重启后补抓

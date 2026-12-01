# E4f-r36：strict ABI 清掉 vendor 模块 hang，5.15 进入 Android userspace 并存活 60 s（2026-12-01）

镜像：`review-vendor-stage-neon-20261201/candidate/phase2-ufs-e4f-r36.img`
SHA256 `6e091d91...`；kernel `306d0bab...`；wrapper `532e2f3a...`。

## 组合

r35 基线 + `fx3.mod_strict_abi=1`（拒绝 this_module 大小/vermagic
不匹配的模块），wrapper 过滤 apexd loop spam、flush 阈值调整。

## 结果

- 心跳连续到 **60.17 s**（n=117，dt=60169 ms），`ph=c:exit`、`sb=erofs`，
  T1 在 `ppoll`，nD=0 —— **系统没有死**。
- 已进入 Android userspace：
  - `servicemanager: Loaded APEX Infos from /apex/apex-info-list.xml`
  - `libbinder: Waited one second for android.system.keystore2.IKeystoreService/default`
  - `servicemanager: VINTF parse error: Cannot read
    /odm/etc/vintf/manifest/manifest_telephony_nfc.xml`
- 没有 ADB：`fx3.dwc3_no_autoresume=1` 同时禁掉了 USB 控制器的
  runtime resume，gadget 无法枚举；不是系统挂死。
- 用户因无 ADB 重启回 stock；reserve5 保留 60 s 心跳和 userspace 日志。

## 结论

- strict_abi 成功阻止了不兼容 vendor 模块的 init/hang；
- 5.15 首次稳定进入 Android userspace 并存活 >60 s；
- 当前唯一挡住 ADB 的是 DWC3 runtime PM 门控。

## 下一步 r37

只撤 `fx3.dwc3_no_autoresume=1`，保留 strict_abi / UFS no-PM /
permissive / lazy / hb，验证 USB/ADB 是否回来；若 DWC3 死亡复现，
说明该门控仍是必要 workaround。

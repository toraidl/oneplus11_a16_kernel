# E4f-r47m-sg：TEE/QSEE/keystore2/vold//data 成功；display composer SIGSEGV（2026-12-02）

镜像：`review-r47m-qseecomd-20261202/r47m-sg.img` `39f2523e…`；
内核 `#8`（`e1b813fd…`，r38 基线、无内置 QCOM_SCM）；
`qcom-scm.ko` `55a3cfd9…`（`fx3_shmbridge_nodt=1`）；
`qseecom.ko` `d8f9b6ee…`；`sg.ko` `e507b5fc…`；initramfs `dd761e97…`；
原始 DTB `f7686af1…`。

## 结果

- 5.15 ADB 正常（uid 2000）。
- **sg.ko 修复了 qseecomd 的 RPMB 初始化**：`/dev/sg0`/`/dev/sg1` 出现；
  `vendor.qseecomd`（pid 413）保持 **running**，不再 restart。
- QSEECOMAPI：`QSEECom_get_handle` → `App is not loaded in QSEE` →
  `Loaded image: APP id = 20` → shutdown；TA 真正加载成功。
- **`android.system.keystore2.IKeystoreService/default: found`**。
- **`/data` 已挂载**（f2fs `/dev/block/dm-13`，`/data/user/0`、`/data_mirror`）。
- `vold`、`keystore2`、`zygote`、`surfaceflinger`、`system_server` 都启动过；
  collector 13 s 时 qseecomd/keystore2/vold 均为 running。
- **`vendor.qti.hardware.display.composer`（SDM/HWC）在 ~12.1 s 收到
  SIGSEGV**（`sdm::HWCSession::Init()+1864`，空指针），init SIGKILL
  zygote（pid 720）与 zygote_secondary；framework 重启循环。
- `sys.boot_completed` 始终为空；**用户随后强制重启回 stock**。
- 之后的 `boot_completed=1`/composer running/`uname 4.19` 是 **stock 4.19
  #155**，不是 5.15；之前把它当成 5.15 成功是误判，已更正。
- 5.15 的 tail `valid=true`、9494 条；`collector_done=0`（25 s 前被强制重启）。

## 结论

- **TEE/QSEE/keystore2/vold//data 这一层已经打通**，是 r47m-sg 的真实里程碑。
- 下一个 blocker 是 **vendor SDM/HWC 与 5.15 display/DRM 内核 ABI**：
  composer 在 `HWCSession::Init` 空指针崩溃，导致 SurfaceFlinger/zygote
  重启，5.15 无法到达 boot_completed。
- 需要分析 5.15 的 DRM/msm 与 vendor 4.19 SDM 期望的接口；并行交给
  Opus 5.5（SDM/HWC 根因与修复设计）和 Sol 6.2（5.15 display/DRM 内核
  侧审计与补丁方案）。

## 证据

- `post/tail-post.bin`（`672b24ad…`，2 MB；9494 条，`valid=true`）
- `post/reserve5-log.txt`、`post/reserve5-parse-report.json`
- `post/fx3-events.txt`（243 条）
- `live/live-dmesg.txt`、`live/live-identity.txt`、`live/live-logcat.txt`
- `live/display-composer-crash.txt`（SDM 空指针 backtrace）
- `post/post.sha256`

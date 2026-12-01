# E4f-r47m：/dev/qseecom 成功出现；vendor.qseecomd exit 255（2026-12-02）

镜像：`review-r47-qseecom-module-20261201/r47m.img` `a6b6fca8…`；
内核 `#8`（`e1b813fd…`，r38 基线、无内置 QCOM_SCM）；
`qcom-scm.ko` `55a3cfd9…`（`fx3_shmbridge_nodt=1`）；
`qseecom.ko` `d8f9b6ee…`；initramfs `9a072389…`；原始 DTB `f7686af1…`。

## 结果

- 5.15 ADB 正常（uid 2000，boot_id `7563fa92…`）。
- **`/dev/qseecom` 成功出现**：mode 020660、rdev 506:0，在 6/13/25 s
  collector 采样中均为 success；`/dev/ion` 也在（10:124）。
- `qcom-scm.ko` 0.948 s 加载：`convention: smc arm 64`；
  `fx3_shmbridge_nodt=1` → `qtee shmbridge registered default bridge
  with size 4194304 bytes`；`shmbridge is enabled`；
  `FX3 shmbridge nodt: enabled=1 pool=1`。
- `secure_buffer` / `arm_smmu` / `crypto-qti-tz` / `ufs_qcom` 全部加载，
  UFS/`sdf17` 正常（tail `valid=true`，4959 条）。
- `qseecom.ko` 1.784 s 加载：`using vendor SCM module, shmbridge enabled=1`；
  `QSEECOM: qseecom_init_control: QSEE version=0x1402000 whitelist=1
  reentrancy=2`。
- `vendor.qseecomd` 4.684 s 启动（pid 413），**4.888 s 以 status 255
  退出**（约 204 ms），init 随即重启它；`qseecomd` 不在 ps 中。
- `qseecom-service`、`vendor.keymaster-4-1`、`vold`、`keystore2` 都在跑；
  `sys.boot_completed` 为空。
- qseecomd 的 stderr 没有进 kmsg；live logcat 被 `sscrpcd` 的 ADSP RPC
  报错刷屏，qseecomd 的用户态错误未捕获。

## 结论

- QSEECOM 模块、vendor SCM、QTEE bridge、ION、原始 DTB 这一层已经通了：
  `/dev/qseecom` 节点存在，模块 probe/版本查询成功。
- 下一个 blocker 是 **`vendor.qseecomd` 的第一次 ioctl/TA/监听器操作**
  （204 ms 内 exit 255）。需要把 qseecomd 二进制/libQSEEComAPI 的首个
  调用与模块对表；tail 只能给出 exit status，用户态错误需要另一次
  logcat/trace 或二进制分析。

## 脚本更新

r46/r47/r47m 的 runner 已从 150 s 单次等待改为 **20 s 首次 + 20 s 重试**，
失败立即退出，不再长时间卡在 bootloader。

## 证据

- `post/tail-post.bin`（2 MB，`5894ae2d…`）
- `post/reserve5-log.txt`（4959 条，`valid=true`）
- `post/fx3-events.txt`（265 条 FX3ADB/FX3COL）
- `live/live-dmesg.txt`、`live/live-identity.txt`、`live/live-logcat.txt`
- `post/post.sha256`、`post/identity-post.txt`

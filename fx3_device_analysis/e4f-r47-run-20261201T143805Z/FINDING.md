# E4f-r47：SCM 隔离实验 —— 重编译 DTB 不可用；mainline qcom_scm probe 复位（2026-12-01）

镜像候选：`review-r47-qseecom-impl-20261201/r47.img`（Image `87eb3703…`，
r47 内核 + r46 collector initramfs + 新 DTB）`ca90f224…`。

## 实验矩阵

| 镜像 | 内核 | DTB | 结果 |
|---|---|---|---|
| r46.img | r39/r46 5.15 | 原始 `dtb-v3e-qos` | **正常起 5.15 ADB**（控制组） |
| test-r46k-r47dtb | r46 | 重编译 r47 noscm DTB | **卡死**（无 ADB、无 fastboot；8T OTG 掉） |
| r47-noscm | r47 | 重编译 DTB，SCM disabled | 快速回 stock |
| r47-origdtb | r47 | 原始 DTB（`qcom,scm` 匹配） | **<2 s 复位回 stock**；tail 0 条 FX3 |
| r47-scmnomatch | r47 | 原始 DTB，二进制 `qcom,scm`→`qcom,scx` | **完整起 5.15**（5102 条、collector_done=1） |

## 结论

- **重编译的 DTB 不可用**：连已知可用的 r46 内核都会卡死；原始
  `dtb-v3e-qos.dtb` 必须保留，只允许同长度二进制字符串补丁。
- r47 内核 + 原始 DTB（SCM 匹配）在 **mainline `qcom_scm` probe** 阶段复位，
  发生在 helper/logger 之前（tail 全零）。
- 同一 r47 内核把 `qcom,scm` 改成 `qcom,scx`（驱动不匹配）后能完整启动到
  Android 17 userspace：`/dev/qseecom` 不存在（qseecom defer）、
  qseecomd restarting、keystore2/Keymint AIDL 缺失、collector 采样 1/2/3
  和 `collector_done` 全部写入，tail `valid=true`、510 页。
- 64.6 s 的 `sys.powerctl=reboot,bootloader`（来自 `/system/bin/reboot`）是
  userspace boot-failure 策略，不是内核崩溃。
- 因此 r47 内核的 QSEECOM/ION 代码本身能启动；**卡点是 SCM probe 与
  vendor `qcom,scm` 节点的兼容性**（或补丁 0001 对核心 SCM 的改动）。

## 证据

- `post2/tail-post.bin`（2 MB，SCM-nomatch 启动；`f1a44330…`）
- `post2/reserve5-log.txt`（parser 输出，5102 条）
- `post2/fx3-events.txt`（266 条 FX3ADB/FX3COL）
- `post2/post.sha256`、`post2/identity-post.txt`
- `post/`（r47-origdtb 那一发：tail 全零，0 条 FX3 事件）
- `console.log`、`post-console-2.log`

## 下一步

Sol 6.2 已接手 SCM 后端修复（vendor 4.19 SCM / 解耦 mainline probe）；
Opus 5.5 high 并行做只读根因分析。修复后用**原始 DTB**（必要时一字节
`qcom,scm`→`qcom,scx`）重打镜像，再跑一次。

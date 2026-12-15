# PEDM00 通话上行回归修复候选（2026-12-15）

**REGRESSION**　实机为 PEDM00 / SM8250，系统 PEDM00_17.0.2.301(CN01)，5.15.197-o-g5f6c469e916c-dirty。20:47:19 的 Telecom 记录为 MT 来电，20:47:22.762 IMS ACTIVE、mute:N，20:47:37.251 结束。用户报告对端听不到。挂断后 DAPM 的 TX DMIC1 输入为 MIC BIAS1，Digital Mic1 没有到 TX DMIC1 的输出。运行时 machine 模块 Build ID 为 b5756aa70d0b96c4c4b36504c496b9fa56245e8b，与 boot52 相同。未采到通话中的电源状态，不能仅凭挂断后的 Off 判断上行。

**VERIFIED**　源基线 368973870。实机 boot 前 50,999,296 字节匹配 84408c6f。12 月 10 日 mhi-ch100-alwaysdb 打包器第 14 行以 boot52 为底，12 月 11 日指纹 r5、12 月 13 日 s2idle 和统一 boot 输入 372b40d7 的 machine 均为 f1892ae4。统一包 strip 后为 76646e00。历史修复 21a61099e 的 [boot53 报告](../../fx3_device_analysis/bringup-20261207/voice-audio-20261208/boot53-machine/REPORT.md) 记录了真实双向验收。

## 生成与适用范围

在仓库根目录执行以下命令，输出目录须未包含同名文件。必须保留本地 boot53、对应基线、Stage 1–6 vendor、工具链和符号表。

```sh
python3 -B sm8250_boot_unified/pack_fx3_dmic.py --base active --out-dir out/fx3-dmic-rebuild
python3 -B sm8250_boot_unified/pack_fx3_dmic.py --base diagnostic --out-dir out/fx3-dmic-rebuild
```

- **active** 为唯一建议的首测包，直接基于实机 boot。回退使用原始 84408c6f，保持 a557580a vendor。
- **diagnostic** 只供离线对照。输入 564492b5 另含 cluster-e3-off DTB 和三个音频清理模块，不能与 active 混测。
- 这是统一打包后的 FX3 专用步骤。共享打包器本身仍产出旧模块。未更改 8T，未降低共享 G8 门槛。修复后 FX3 与旧 8T 的 machine 存在已知差异，不能宣称 137/137 双机一致。

## 离线检查

**VERIFIED**　两份输出分别用统一打包器及 boot53 的解析器复核。各自 159 个 CPIO 成员中仅 lib/modules/5.15/machine_dlkm.ko 内容变化，kernel、DTB、cmdline、604 B BOOTCONFIG、modules.load/dep 不变。新模块 Build ID 为 ce55238e7f1fbe02ec03105abddb23b72c5545a4，包含 reverse_supply_rewire。102 个导入 CRC、vermagic 和 depends 相同。旧镜像、篡改 kernel 和篡改 cmdline 的负例均被拒绝。

**VERIFIED**　检查 137 个 boot 与 47 个 vendor 模块，未发现缺失符号。按统一打包器的符号表算法，active 原有 6 项 CRC 差异，diagnostic 原有 2 项，逐项前后一致，详见同目录 JSON。实机 47 个 vendor 模块与 a557580a 镜像逐个匹配。qca_cld3_wlan/WCNSS_qcom_cfg.ini 实机和镜像 SHA256 均为 e0226e5e61d04845cd1e6249eb85a7ef398ccb8635ca686e2f65be27a818538a，gInterfaceChangeWait=0。

**HYPOTHESIS**　恢复 boot53 的供电链可解决本次上行静音。未刷机、未重启、未进行通话验收。经协调者独立审核后仅测试 active 一次。核对启动、Enforcing、音频服务和模块 Build ID，确认静态 MIC BIAS1 → Digital Mic1 → TX DMIC1，接通后检查 Digital Mic1/TX DMIC1 On、LPI 6–13 及对端听感。挂断后确认路由释放、媒体播放、显示和休眠恢复。异常保留首轮现场并停止，不在线卸载模块。

## 实机刷入结果（2026-12-15 21:32 CST）

**VERIFIED**　协调者按用户批准用 `dd` 刷入 active 镜像至 Find X3 `boot`：`12451` 块写入 `dd_rc=0`，回读 SHA-256 `ae7e05e4...` 与镜像一致；刷前 boot 首 `50,999,296 B` = `84408c6f...`，完整分区备份 `boot-fx3-pre-dmic-partition-backup.img`（`0d3b6f8a...`）。强制重启后 `machine_dlkm` Build ID = `ce55238e...`，音频 HAL/audioserver running，DAPM 静态路由已恢复 `MIC BIAS1 -> Digital Mic1 -> TX DMIC1`（DMIC2 同理），基带 `radio_ready`/`Q_V1_P14`/`NR_SA`/`lock=0` 正常。**P0 暖重启卡死仍复现**：`adb reboot` 的 shutdown gate `exec 869` 成功退出后，日志在 SIGTERM 中途（`9803.748s`）停止，无 umount/reboot，需强制重启；动态通话验收仍待完成。完整记录见 [docs/sm8250-5.15-optimization/evidence/boot-fx3-dmic-20261215/REPORT.md](/home/bruce/kernel_build/docs/sm8250-5.15-optimization/evidence/boot-fx3-dmic-20261215/REPORT.md)。

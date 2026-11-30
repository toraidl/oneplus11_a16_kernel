# Phase2 UFS first-stage 测试镜像离线构建报告

日期：2026-11-30  
任务目录：`/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-firststage-20261130/`  
性质：**纯离线集成、构建和静态审计**。未执行 adb/fastboot/su/刷写/启动，未操作设备，未做 git 提交；所有写入均限制在上述任务目录。

## 0. 结论

以已审计的 R3 镜像 `phase2-icc-r3.img`（SHA256 `2c75576bd04ee6a01111e95005c320bb05aae6dc3a827b608ba2fc0c0a58967e`）为基座，已成功生成：

| 项 | 结果 |
|---|---|
| 测试镜像 | `candidate/phase2-ufs-firststage.img` |
| SHA256 | `b05aa1fd15c1e8040c946533dae900a10b178aecfde8ee346ac644d54ab89859` |
| 大小 | 79,384,576 B |
| 静态审计 | **57/57 通过，failed=[]** |
| boot header | v2，page 4096，三段回读哈希一致 |
| kernel/DTB/cmdline | 与 R3 字节完全一致 |
| 原 41 个模块 | 集合与逐字节内容均不变 |
| 新增 UFS 模块 | 9 个，`boot_mode.ko` 未加入 |
| 模块总数 | 50 |
| ABI | 2559 个非-layout imports：0 mismatch / 0 untracked |
| module_layout | 50/50 为 `0x0222dd63`（审计 JSON 中记录为 `0x222dd63`） |
| 新增 9 模块 vermagic | `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64` |
| 确定性 | audit 内二次完整 rebuild，image/cpio/gz/init/source/provenance 哈希完全一致 |

关键产物哈希：

```text
b05aa1fd15c1e8040c946533dae900a10b178aecfde8ee346ac644d54ab89859  candidate/phase2-ufs-firststage.img
5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4  candidate/kernel.Image
49a1b51a2cb2b21579fb9fc1d310aef8ec51d82a7b36d77c04d8e60344dc2fef  candidate/dtb-v3e.dtb
91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27  candidate/cmdline.txt
a284878885f08ebb25ec2997c021adfa84f0011c5a7fb17baff526eb60f8a7b7  candidate/initramfs-kcap.cpio
267b59ed66cf1520b45329e9c6b4e0e611b62dae3f1194ef173080cbf677d136  candidate/initramfs-kcap.cpio.gz
c1670702f7e1310bfbb48a0a16fec818cd29fb4e61611de7e4f653cb43e9f992  candidate/init_kexecfull
e0665c5607a7617e3df50ecc77adc4c7dbc29a1b583437ef6ac2ddc161ff07f6  candidate/init_kexecfull.c
```

## 1. init 变更和插入点

init diff 固定在 `candidate/init-diff-vs-r3.patch`：**2 个插入 hunk、新增 98 行、0 行删除**。这表示 R3 既有代码没有被删除或改写；USB/ADB/ACM、SMMU、ICC、qnoc、DWC3、pullup、60 秒窗口、phase2-exit/kexec 逻辑都按原顺序保留。

### 1.1 helper hunk

在 `_start` 前新增只读 helper：

- 扫描 `/sys/class/block` 中 `sd*` 条目；
- 观察以下路径：
  - `/sys/bus/platform/drivers/ufs_qcom/1d84000.ufshc`（按任务指定保留的兼容观测）；
  - `/sys/bus/platform/drivers/ufshcd-qcom/1d84000.ufshc`（源码中真实 platform driver 名）；
  - `/sys/bus/platform/devices/1d84000.ufshc/driver`；
- `phase2_ufs_probe_wait()` 最多等待 3 秒，只打印 `FX3UFS:` 结果，不返回错误、不跳转、不阻塞后续 USB/ADB。

注意：`ufs-qcom.c` 中 `.name = "ufshcd-qcom"`，因此上机判读时 `ufshcd_qcom_link=1` 是主 positive bind 证据；`ufs_qcom_link=0` 不能单独解释为失败。静态事实已固定在 `candidate/evidence/dtb-ufs-static-facts.json`。

### 1.2 加载序列 hunk

插入点在 `stagea_iommu_load_sequence();` 后、`loadrep("/modules/socinfo.ko")` 前。选择理由：

1. `qcom_ipc_logging/smem/clk-qcom/qcom-scm/secure_buffer` 已在更早位置加载；
2. `arm_smmu` 与 `gcc-sm8250` 也已在原顺序中加载；
3. qcom-scm runtime gate、PDC、stagea IOMMU 代码不需要重排；
4. 插入点仍在 `socinfo/icc-rpmh/qnoc-qos/qnoc-kona/DWC3/ADB/ACM` 之前；
5. 全部变更保持为一个连续、可审计的单变量插入块，没有重排任何既有语句。

加载顺序与依赖闭包一致：

1. `device_info.ko`
2. `minidump.ko`
3. `crypto-qti-tz.ko`
4. `crypto-qti-common.ko`
5. `ufshcd-crypto-qti.ko`
6. `phy-qcom-ufs.ko`
7. `phy-qcom-ufs-qmp-v4.ko`
8. `phy-qcom-ufs-qmp-v4-kona.ko`
9. `ufs_qcom.ko`

每个模块前都有 `FX3UFS: load N/9 path=/modules/<name>`；随后原有 `loadrep()` 仍打印 `FX3DIAG: load ... rc=<errno>`。`boot_mode.ko` 既未打包也未加载。

## 2. initramfs 与 modules.dep 审计

`candidate/evidence/cpio-diff-vs-r3.json` 证实：

- R3 原始 cpio 条目相对顺序完全保留；
- 新增条目正好是上述 9 个 `modules/*.ko`，并按同一依赖顺序排在 trailer 前；
- 只有 3 个原条目 payload 改变：
  - `init`；
  - `modules/modules.dep`；
  - `modules.dep`；
- 其他原条目 payload 和 metadata 完全不变；
- 改变条目的 metadata 除 file size 外不变；
- 新增模块 entry 使用 deterministic inode/mode/uid/gid/mtime；
- `boot_mode.ko` 和 `dwc3-no-pullup.ko` 均不存在；
- `arm_smmu.ko`、两个 qnoc 模块仍保持 R3 pin 哈希。

两份 dep 文件均采用 append-only 方式加入 9 行 UFS 依赖，不包含 `boot_mode`；`candidate/modules.dep` 对应 cpio 内 `modules/modules.dep`，`candidate/modules.dep.root` 对应顶层 `modules.dep`。

## 3. 新增模块哈希、vermagic 与 ABI

| 模块 | SHA256 | imports |
|---|---|---:|
| device_info.ko | `332a8d24da12970f80d2941b6be9adac2c02e5c9cb04bb9ef15414407980475d` | 48 |
| minidump.ko | `858ce5212e07b601ebc16916dd77f042b4acaf7516cee934bf355deacabf98b2` | 115 |
| crypto-qti-tz.ko | `73ca922d9a3399a430ffcca4448d862cf05a2774fe44f042ca18a903c15d3be5` | 17 |
| crypto-qti-common.ko | `893ceb62a14a3cc49324979f9c679cce467d5da5d8be084b8953f8787233f030` | 14 |
| ufshcd-crypto-qti.ko | `7433f932c2912b3c008fb827fc9a358b5228041ca843741fcdc3503cefda1c81` | 13 |
| phy-qcom-ufs.ko | `c7f2701adaa12f8f7f26dd19cafd06f9e22f5bcfb8e76b3566d7c9dc3ebdae14` | 46 |
| phy-qcom-ufs-qmp-v4.ko | `f25f614d48a29cc566c81a12051af2cdfe9d265f9b2996044a7c0c4c0455804b` | 24 |
| phy-qcom-ufs-qmp-v4-kona.ko | `af146de86174bfd6b0aa2cf0df3304e325d68c20658fdf35f7a0d2f8da2e1d9d` | 24 |
| ufs_qcom.ko | `1d431be3cbcc8a4ad684fda20de1c6609a74253fc8d38662578bee1f9dfb875c` | 228 |

9 个新增模块全部满足：

- vermagic：`5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`；
- `module_layout=0x0222dd63`；
- SHA256 与 `ufs-firststage-20261130/out/modules/` 输入完全一致。

ABI 审计使用 pinned controlled kernel `Module.symvers`、peer `Module.symvers` 和 UFS stage2 extra symvers；controlled kernel 优先。peer 文件中有 11 个与 controlled kernel 重名但 CRC 不同的符号，已按既有 R3 审计规则以 controlled kernel 为准并记录在 `module-abi-audit.json`；最终全 50 模块结果为：

- 非-layout checked imports：2559；
- 总 modversion entries（含 module_layout）：2609；
- mismatch：0；
- untracked：0；
- `module_layout_counts`: `0x222dd63: 50`。

## 4. USB/ADB/ACM/SMMU 保持性

除插入式 UFS 块外没有删除任何 R3 行。audit 明确检查并通过：

- early `arm_smmu` 仍在 `gcc-sm8250` 前；
- `FX3S1/FX3S2` 观测仍在；
- qnoc 顺序仍为 `icc-rpmh < qnoc-qos < qnoc-kona < dwc3-msm`；
- `ffs.adb`、`fallback=configfs-acm`、`configure_acm_gadget()`、`gadget_pullup=real` 均在；
- `ADB_WINDOW_SECONDS 60` 不变；
- 无 `apps_smmu_not_bound` / `DWC3-CHAIN skipped`；
- `dwc3-no-pullup.ko` 未加入；
- kernel、DTB、cmdline 完全没有改动。

## 5. 上机预期（本任务未执行）

成功且无回归时，应按时间顺序看到：

1. R3 既有早期日志和模块加载日志不变；
2. 在 `stagea_iommu` 后、`socinfo/icc/qnoc` 前出现：
   - `FX3UFS: begin chain=core9 boot_mode=excluded order=dependency`；
   - `FX3UFS: load 1/9` 至 `FX3UFS: load 9/9`；
   - 对应 `FX3DIAG: load /modules/<name> rc=0`；
3. `ufs_qcom` 后最多 3 秒出现一次：
   - `FX3UFS: wait result=OBSERVED ... scan_rc=0 wait_limit_s=3 nonfatal=1`；
   - 若 bind 成功，主证据应为 `driver_registered=1`、`ufshcd_qcom_link=1`、`device_driver_link=1`；`ufs_qcom_link` 只是兼容观测；
   - 若 SCSI disk 已枚举，`block_count>0` 且 `blocks=sda...`；
4. `/sys/class/block/sd*` 是可靠 block-device 信号；
5. `/dev/block/platform/soc/1d84000.ufshc/...` 在本 first-stage 中**不应作为硬预期**：受控配置 `# CONFIG_DEVTMPFS is not set`，当前 init 也未创建 devtmpfs/by-name 节点；
6. 后续 qnoc provider、PDPHY/SSPHY、DWC3 probe、`write_UDC`、gadget `BOUND`、ADB `CNXN`、ACM fallback、60 秒 window 与 R3 相同；ADB 应仍可用。

### 静态 DTB 风险解释

boot image 内基座 DTB 的 `/soc/ufshc@1d84000` 与 `/soc/ufsphy_mem@1d87000` 均为 `status="disabled"`；但 Android 设备通常还可能由 bootloader/dtbo overlay 在运行时启用节点。因此：

- 若 runtime overlay 启用 UFS，期望看到上述 `OBSERVED`；
- 若 runtime 仍为 disabled，platform device 不会创建，结果可能是 `FX3UFS: wait result=TIMEOUT driver_registered=1 ... block_count=0`，这首先说明 DT/platform device 未启用，**不能单独解释为 9 个模块 ABI 或打包错误**；
- 只有模块 `rc<0`、kernel oops/reset、DWC3/ADB/ACM 回归才构成本镜像集成失败。

## 6. 失败处理和回退

上机实验若出现任何 reset、oops/panic、DWC3 不绑定、主机不枚举、ADB 不可用、ACM fallback 异常或 SMMU 行为异常，应立即停止，不自动重试，不回写分区。首选回退 R3：

```text
phase2-icc-r3.img
SHA256 2c75576bd04ee6a01111e95005c320bb05aae6dc3a827b608ba2fc0c0a58967e
```

后续回退阶梯仍按 R3 报告：已实机通过 R2、S2/M4、ADB baseline、M5c ACM baseline，最后 stock。任何后续镜像若要打开 UFS 节点或创建 `/dev/block` 节点，都应作为新的单变量实验，不得混入本镜像结论。

## 7. 复现和证据

复现命令：

```bash
cd /home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-firststage-20261130
TMPDIR=$PWD/tmp python3 tools/build.py
TMPDIR=$PWD/tmp python3 tools/audit.py
sha256sum -c SHA256SUMS
```

主要证据：

- `evidence.json`：全量汇总；
- `SHA256SUMS`：交付文件哈希清单；
- `candidate/evidence/static-checks.json`：57/57 机器审计结果；
- `candidate/evidence/cpio-diff-vs-r3.json`：cpio 结构对照；
- `candidate/evidence/module-abi-audit.json`：50 模块 ABI/CRC/vermagic；
- `candidate/evidence/module-hashes.json`：50 模块 SHA256；
- `candidate/evidence/ufs9-module-details.json`：新增 9 模块摘要；
- `candidate/evidence/dtb-ufs-static-facts.json`：UFS DTB/driver/devtmpfs 静态事实；
- `candidate/init-diff-vs-r3.patch`：init 完整插入式 diff；
- `candidate/logs/build.log`、`candidate/logs/audit.log`、`candidate/logs/audit-rebuild.log`。

## 8. 约 200 字中文总结

已离线生成 `phase2-ufs-firststage.img`：R3 kernel/DTB/cmdline 与 41 个原模块字节不变，仅 init 和两份 modules.dep 受控变化，新增 9 个 UFS 模块并排除 `boot_mode.ko`。审计 57/57 通过：模块 50 个，ABI 0 mismatch/0 untracked，layout 全为 `0x0222dd63`，重建哈希一致。UFS 链位于基础 SoC 依赖后、qnoc/DWC3/ADB 前，3 秒观测不阻塞。未触碰设备/git；若 reset、oops 或 ADB 失效，立即回退 R3。

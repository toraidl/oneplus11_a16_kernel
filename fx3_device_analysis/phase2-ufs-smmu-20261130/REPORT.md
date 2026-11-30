# Phase2 UFS clockfix + SMMU handoff 组合镜像离线集成报告

日期：2026-11-30  
任务目录：`/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-smmu-20261130/`  
性质：**纯离线解包、单变量替换、重打包和静态审计**。未执行 adb、fastboot、su、刷写、启动或任何设备分区/寄存器操作；未执行 git commit/push；所有写入均限制在上述任务目录。

> 注：任务中给出的基线相对路径在当前工作区实际位于 `fx3_device_analysis/` 下；本报告使用完整路径固定证据。

## 0. 结论总表

| 结论 | 状态 | 证据 |
|---|---|---|
| UFS clockfix 基线镜像哈希正确，确为任务指定 `c501ac04...` | **CONFIRMED** | `/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-clockfix-20261130/candidate/phase2-ufs-clockfix.img`；`tools/build.py:30-40` pin，`tools/audit.py:256` |
| handoff `arm_smmu.ko` 哈希正确，确为任务指定 `6d00a28b...` | **CONFIRMED** | `/home/bruce/kernel_build/fx3_device_analysis/smmu-handoff-20261130/module/arm_smmu.ko`；alias 同哈希；`tools/audit.py:257-258` |
| 已生成组合镜像 `phase2-ufs-smmu.img` | **CONFIRMED** | SHA256 `01641c21688d96f88e5890637bdd009b666d9624d6221501f387c721617fdf12`，79,388,672 B |
| kernel、DTB、cmdline、init 与 UFS clockfix 基线逐字节一致 | **CONFIRMED** | kernel `5e97d120...`，clockfix DTB `76686b73...`，cmdline `91fce6a3...`，init `c1670702...`；`tools/audit.py:270-277,340-342`；`candidate/evidence/boot-segment-hashes.json` |
| initramfs 是严格单变量替换：只有 `modules/arm_smmu.ko` payload 改变 | **CONFIRMED** | `candidate/evidence/cpio-diff-vs-clockfix.json`：`changed_payload_entries=["modules/arm_smmu.ko"]`；`tools/audit.py:319-335` |
| 模块集合为 41 个原模块 + 9 个 UFS 模块 = 50；除 `arm_smmu.ko` 外 49 个模块字节不变 | **CONFIRMED** | `candidate/evidence/module-diff-vs-clockfix.json`；`tools/audit.py:354-367` |
| 全部 50 个模块 ABI：0 mismatch、0 untracked、`module_layout=0x0222dd63` | **CONFIRMED** | `candidate/evidence/module-abi-audit.json`；checked=2559，总 modversion entries=2609；`tools/audit.py:507-516` |
| handoff 模块与目标 kernel vermagic/release 精确匹配，imports 与 clockfix 内 S2 模块同集同 CRC | **CONFIRMED** | vermagic `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`；147 kernel + 15 peer imports；added/removed/crc_changed 均为空；`candidate/evidence/arm-smmu-compat-audit.json` |
| boot image 为 Android boot header v2、page 4096；header 与基线除 `ramdisk_size` 外逐字节一致 | **CONFIRMED** | `candidate/evidence/boot-segment-hashes.json`；`tools/audit.py:259-279` |
| 构建可确定性复现 | **CONFIRMED** | audit 内二次运行 `tools/build.py`，image/cpio/gz/kernel/DTB/cmdline/init/modules.dep/provenance 哈希全部不变；`candidate/evidence/deterministic-rebuild.json`；`tools/audit.py:630-665` |
| 上机后 UFS 枚举和 ADB 共存应保持 | **HYPOTHESIS** | clockfix 基线已在实机证明 UFS/ADB 共存且无 SMMU fault（`phase2-ufs-clockfix-20261130/UFS-ENUM-PASS.md:47-63`）；本组合镜像的这些字节与 init 不变，但本任务未重新上机 |
| handoff-scan 预期 `valid=5/cb_handoff=5/bad_trans_cb=0` | **HYPOTHESIS** | readonly live snapshot 显示 idx0/1/2/3/6 五条 valid TRANS SMR：`exp-boot1/device-logs/usbfix-msm-dwc3-smmu-readonly-20261130/fx3smr.txt:1-8`；patch scan 行号见下文 |
| DWC3 SID0 预期分配 idx4/CB4 | **HYPOTHESIS** | idx0/1/2/3/6 被导入后 idx4 是首个空闲 SMR；CB0/1/2/3/5 被 pin 后 CB4 是首个空闲 CB。对照 readonly baseline 原分配 idx0/CB0：`fx3sme.txt:1-4` |
| 本 handoff 模块不能直接读取/打印 post-test SMR 或 DWC3 allocation | **CONFIRMED** | `candidate/evidence/arm-smmu-string-audit.json`：`FX3SMR/FX3SMRTEST/FX3SME` hooks 均不存在，`direct_post_test_readout_possible_from_this_module=false` |
| 实际上机结果、fault 计数、ADB/ACM bulk、UFS 与本组合镜像共存 | **UNKNOWN** | 本任务明确未运行设备；必须由后续授权设备实验证伪 |

## 1. 交付产物与哈希

| 项 | 路径 | SHA256 / 大小 |
|---|---|---|
| 组合 boot image | `candidate/phase2-ufs-smmu.img` | `01641c21688d96f88e5890637bdd009b666d9624d6221501f387c721617fdf12`，79,388,672 B |
| kernel | `candidate/kernel.Image` | `5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4`，41,875,968 B |
| clockfix DTB | `candidate/dtb-v3e-clockfix.dtb` | `76686b73d53d0820764db9fabea657c5cf82be22fa9be2ab33d65176d200a07b`，573,583 B |
| cmdline | `candidate/cmdline.txt` | `91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27`，344 B |
| initramfs cpio | `candidate/initramfs-kcap.cpio` | `00a458ab50c2e24bbfb0bbec410177e327174bc284e2a074878c44b2fdf05087`，107,821,196 B |
| initramfs cpio.gz | `candidate/initramfs-kcap.cpio.gz` | `ab8cc6941117cb0cd10abd17015a14ba23bc32f2dfc4ff72c4411f81f72793d1`，36,926,642 B |
| init payload | `candidate/init` | `c1670702f7e1310bfbb48a0a16fec818cd29fb4e61611de7e4f653cb43e9f992`，175,856 B |
| handoff arm_smmu.ko | 输入 `/home/bruce/kernel_build/fx3_device_analysis/smmu-handoff-20261130/module/arm_smmu.ko` | `6d00a28bbb9b45f3c130c4b9c4180adaa286af4b8344e8a47d8a3e7d0ecab423`，2,230,992 B |
| 被替换的 clockfix/S2 arm_smmu.ko | cpio 内原 payload | `926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86`，2,223,232 B；外部 S2 参照文件未覆盖 |

尺寸变化完全来自模块 payload：uncompressed cpio 增加 7,760 B（2,230,992 - 2,223,232）；gzip ramdisk 从 36,923,901 B 变为 36,926,642 B；boot image 因 4096 B page 对齐从 79,384,576 B 变为 79,388,672 B。

## 2. 构建方法与单变量边界

构建脚本：`tools/build.py`。

关键行号证据：

1. `tools/build.py:30-40` 固定基线 image、kernel、ramdisk、cpio、clockfix DTB、cmdline、init、原/新 `arm_smmu.ko` 哈希；
2. `tools/build.py:150-159` 在写任何输出前强制校验输入 pin 和 handoff alias；
3. `tools/build.py:161-177` 解析 Android boot image v2，验证 kernel/ramdisk/DTB/cmdline/cpio 哈希，并确认 newc cpio 可无损 parse/re-serialize；
4. `tools/build.py:179-183` 定位唯一 `modules/arm_smmu.ko`，确认原 payload 是 S2 pin `92618390...` 后仅替换 data bytes；
5. `tools/build.py:185-192` 强制模块数为 50、不含 `dwc3-no-pullup.ko`，并确认 init 哈希；
6. `tools/build.py:194-204` 重序列化 newc，用 gzip level 9、`mtime=0` 生成确定性 ramdisk，并写出独立组件；
7. `tools/build.py:206-219` 以基线 boot header 为字节模板，仅更新 `ramdisk_size` 字段，按 page 对齐重排 kernel/ramdisk/DTB。

审计脚本：`tools/audit.py`。

- boot/header/component：`tools/audit.py:255-304`；
- cpio 结构、payload、metadata：`tools/audit.py:306-345`；
- 模块集合与哈希：`tools/audit.py:347-385`；
- 全模块 ABI：`tools/audit.py:452-517`；
- handoff 兼容性和 strings：`tools/audit.py:531-628`；
- 确定性重建：`tools/audit.py:630-665`。

审计结果为 **71/71 通过，`failed=[]`**，机器证据在 `candidate/evidence/static-checks.json`。

## 3. 字节一致性审计细节

### 3.1 boot image

- magic：`ANDROID!`；
- header version：2；
- page size：4096；
- header size：1660；
- kernel segment offset 4096、size 41,875,968、SHA256 `5e97d120...`，与基线 segment 和独立文件完全一致；
- DTB size 573,583、SHA256 `76686b73...`，与 clockfix DTB 文件及基线 segment 完全一致；
- cmdline SHA256 `91fce6a3...`，344 B，与基线 boot header 提取值完全一致；
- 新 boot header 与基线除 bytes 16:20 的 `ramdisk_size` 外逐字节一致；这是必要的合法变化。

### 3.2 initramfs/cpio

- 基线 gzip SHA256 `267b59ed...`、uncompressed cpio SHA256 `a2848788...` 均被确认；
- candidate gzip header `mtime=0`；
- candidate cpio parse/re-serialize lossless；
- cpio 条目数 63，名称和顺序与基线完全一致；
- payload 变化列表严格为 `['modules/arm_smmu.ko']`；
- 除 `arm_smmu.ko` file size 合法更新外，metadata/mode/uid/gid/mtime/nlink 均不变；
- `init`、`rkernel`、`rinitrd`、`modules/modules.dep`、顶层 `modules.dep` payload 全部逐字节不变。

### 3.3 模块集合

- 总数 50；
- 非 UFS 原模块数 41，UFS 新增链 9，合计 50；
- 模块集合和顺序与 clockfix 基线一致；
- 变化模块严格为 `modules/arm_smmu.ko`；其余 49 个模块逐字节相同；
- 9 个 UFS 模块仍位于 cpio 尾部且顺序为：`device_info`、`minidump`、`crypto-qti-tz`、`crypto-qti-common`、`ufshcd-crypto-qti`、`phy-qcom-ufs`、`phy-qcom-ufs-qmp-v4`、`phy-qcom-ufs-qmp-v4-kona`、`ufs_qcom`；
- 9 个 UFS 模块哈希均与 firststage pin 完全一致；
- 不含 `boot_mode.ko`、不含 `dwc3-no-pullup.ko`；两个 qnoc 模块哈希仍为先前 pin。

## 4. ABI / vermagic 审计

使用三个 pinned symvers 输入：

- controlled kernel `Module.symvers`：`b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f`；
- peer modules `Module.symvers`：`925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae`；
- UFS stage2 extra symvers：`1bb3dd85c4fc472f04081657afc2dfe236e572abfc5ceab0957ef79e649155ed`。

结果（`candidate/evidence/module-abi-audit.json`）：

| 指标 | 值 |
|---|---:|
| 模块数 | 50 |
| checked imports（不含 module_layout） | 2,559 |
| total modversion entries（含 module_layout） | 2,609 |
| mismatch | 0 |
| untracked | 0 |
| `module_layout=0x0222dd63` | 50/50 |

handoff `arm_smmu.ko` 专项结果：

- vermagic：`5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`；
- depends：`qcom-scm,qcom_iommu_util,iommu-logger`；
- imports：162 行 = 147 kernel + 15 peer + 0 UFS-extra；
- focused mismatch=0、untracked=0；
- 与 clockfix 内原 S2 模块相比，versioned import added=[]、removed=[]、crc_changed=[]；
- kernel.Image 内嵌 banner包含 `Linux version 5.15.197-o-g5f6c469e916c-dirty`，release 出现 5 次。

## 5. handoff patch 证据链

输入 patch：`/home/bruce/kernel_build/fx3_device_analysis/smmu-handoff-20261130/patch/arm-smmu-handoff-scan.patch`  
SHA256：`631e01ca35973d566a592df51d4d795e4c3decb08f837f7178afb49637a81808`

关键行号（由 `candidate/evidence/arm-smmu-compat-audit.json` 固定）：

- pinned entry 不重写：line 17；
- `arm_smmu_scan_handoff_hw` 函数入口：line 37；
- 只读 SMR/S2CR：lines 50-51；
- EXIDS/non-EXIDS valid decode：lines 54、58；
- TRANS+CB 边界检查：line 74；
- `context_map` pin：line 79；
- per-entry `handoff-scan idx=%u` 日志：line 92；
- summary 日志：line 98；
- `qcom,skip-init` gate 与调用：lines 117-118。

组合镜像内模块确实包含 `handoff-scan idx=%u` 和 `handoff-scan summary valid=%u` 格式串，也保留 `SMMU-PROBE-BREADCRUMB`。同时确认不包含 readonly 诊断 hooks：`FX3SMR`、`FX3SMRTEST`、`FX3SME` 均为 absent。

## 6. 上机预期（未执行设备）

### 6.1 UFS 枚举 + ADB 共存

**HYPOTHESIS**：应保持 UFS 枚举并与 ADB 共存。理由：

- clockfix 基线已经实机证明 `ufshcd-qcom`/SCSI disk/LUN 枚举，且 ADB `echo hello` 同时正常、无 SMMU fault/oops：`phase2-ufs-clockfix-20261130/UFS-ENUM-PASS.md:47-63`；
- 本组合镜像中 kernel、clockfix DTB、cmdline、init、UFS 9 模块、qnoc/DWC3/ADB 相关其余模块全部字节不变；
- 唯一变化是 `arm_smmu.ko`，其 ABI/vermagic 与目标 kernel 精确兼容。

**UNKNOWN**：组合镜像本身未上机，因此不能把“组合后仍枚举”标成 CONFIRMED。

### 6.2 handoff-scan

**HYPOTHESIS**：若 bootloader 状态仍与 readonly run 相同，应看到：

```text
handoff-scan idx=0 ... id=0x4a0 mask=0x0 type=0 cb=0 pinned=1
handoff-scan idx=1 ... id=0xc0 ... cb=1 pinned=1
handoff-scan idx=2 ... id=0x4e0 ... cb=2 pinned=1
handoff-scan idx=3 ... id=0xe0 ... cb=3 pinned=1
handoff-scan idx=6 ... id=0x820 mask=0x402 ... cb=5 pinned=1
handoff-scan summary valid=5 cb_handoff=5 unpinned=0 bad_trans_cb=0
```

依据：`fx3smr.txt:1-8` 中 idx0/1/2/3/6 是仅有的 5 条 valid TRANS SMR，且 CBNDX 分别为 0/1/2/3/5，均小于 74 个 context banks。

### 6.3 DWC3 idx4/CB4

**HYPOTHESIS**：DWC3 `a600000.ssusb` SID0 不再复用 idx0/CB0；若上述 5 条 handoff entry 被 pin，预期首个空闲分配为 **idx4/CB4**。

证据链：

- readonly baseline 的 mask test 曾选中 idx0 并写入测试值，破坏原 `SMR=0x800004a0`：`fx3smrtest.txt:1-5`；
- readonly baseline 的 DWC3 SID0 allocation 使用 idx0/CB0：`fx3sme.txt:1-4`；
- handoff scan 导入 idx0/1/2/3/6 后，idx4 成为首个 software-invalid/free SMR；CB0/1/2/3/5 被 pin 后 CB4 成为首个 free CB。

**CONFIRMED 限制**：本 handoff 模块不包含 `FX3SME` allocation hook，也不包含 post-test `FX3SMR/FX3SMRTEST` readout hook，所以无法直接从该模块日志读出 DWC3 idx/cbndx 或 post-test SMR 内容；只能依靠 `handoff-scan`、fault/功能结果，或另做诊断 variant 间接/补充验证。

### 6.4 ADB/ACM 与 fault

- **HYPOTHESIS**：ADB 应继续可用；ACM/bulk 不应因本单变量退化，因为 init 和 DWC3/ADB 链字节不变，且 handoff 模块 imports 与原 S2 完全同集同 CRC。
- **UNKNOWN**：主机 `1d6b:0104` 枚举、ADB 返回、ttyACM bulk echo、apps-SMMU context fault、DWC3 endpoint timeout 都必须由后续实机日志判定。

## 7. 停止与回退条件

任一条件成立即停止，不自动重试：

1. 无 `handoff-scan summary`，或 summary 不是预期 `valid=5/cb_handoff=5/bad_trans_cb=0`；
2. 缺少 `idx=0/id=0x4a0/type=0/cb=0/pinned=1`；
3. `bad_trans_cb>0`、probe 报错、PS_HOLD/reset/oops/panic；
4. UFS host/SCSI 枚举消失，或相对 clockfix 基线出现新的 UFS probe 错误；
5. DWC3/UDC 不绑定、ADB 不返回、主机不见 `1d6b:0104`、ACM echo 失败；
6. 出现 apps-SMMU context/global fault、FSR/FAR/FSYNR 或 DWC3 endpoint timeout。

回退顺序：

1. **UFS clockfix 基线**：`/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-clockfix-20261130/candidate/phase2-ufs-clockfix.img`，SHA256 `c501ac046fc191f35dcc15865d1530641ce478cf20bbbf62e3c14e34a9c9cd25`；
2. **R3**：`/home/bruce/kernel_build/fx3_device_analysis/phase2-icc-r3-20261130/candidate/phase2-icc-r3.img`，SHA256 `2c75576bd04ee6a01111e95005c320bb05aae6dc3a827b608ba2fc0c0a58967e`；
3. S2/M4 或 stock；原 S2 `arm_smmu.ko` hash pin 为 `926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86`，本任务未覆盖该外部文件。

## 8. 复现命令

```bash
cd /home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-smmu-20261130
TMPDIR=$PWD/tmp python3 tools/build.py
TMPDIR=$PWD/tmp python3 tools/audit.py
sha256sum -c SHA256SUMS
```

## 9. 主要证据文件

- `candidate/evidence/static-checks.json`：71/71 布尔检查，failed=[]；
- `candidate/evidence/boot-segment-hashes.json`：boot 三段 offset/size/hash/clockfix 对照；
- `candidate/evidence/cpio-diff-vs-clockfix.json`：cpio 条目、payload、metadata 对照；
- `candidate/evidence/module-diff-vs-clockfix.json` 与顶层副本：50 模块逐项 hash/size/mode/changed；
- `candidate/evidence/module-abi-audit.json`：50 模块 ABI/CRC/vermagic 细节；
- `candidate/evidence/module-hashes.json`：50 模块 SHA256；
- `candidate/evidence/ufs9-module-details.json`：UFS 9 模块摘要；
- `candidate/evidence/arm-smmu-compat-audit.json`：handoff 模块目标兼容性、imports diff、patch 行号；
- `candidate/evidence/arm-smmu-import-audit.tsv`：handoff 模块逐符号 CRC audit；
- `candidate/evidence/arm-smmu-string-audit.json`：handoff/readonly hook strings；
- `candidate/evidence/deterministic-rebuild.json`：重建前后哈希；
- `candidate/build-provenance.json`：输入 pin、替换源、输出 hash；
- `candidate/logs/build.log`、`candidate/logs/audit.log`、`candidate/logs/audit-rebuild.log`。

## 10. 200 字中文总结

已离线生成 UFS clockfix + SMMU handoff 组合镜像 `phase2-ufs-smmu.img`：以 `c501ac04...` 为基线，仅将 initramfs 内 `arm_smmu.ko` 从 S2 `92618390...` 替换为 handoff `6d00a28b...`。kernel、clockfix DTB、cmdline、init、rkernel/rinitrd、modules.dep 及其余 49 个模块字节不变；模块总数 41+9=50。审计 71/71 通过：boot header v2、ABI 0 mismatch/0 untracked、50/50 `module_layout=0x0222dd63`、确定性重建一致。未触碰设备/git；实际上机共存仍需验证，异常先回退 UFS clockfix/R3。

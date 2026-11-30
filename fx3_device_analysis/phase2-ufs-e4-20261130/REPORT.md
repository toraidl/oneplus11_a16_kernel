# E4 stock first-stage 镜像离线构建与静态审计报告

日期：2026-11-30  
任务目录：`/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4-20261130/`  
性质：**纯离线构建与静态审计**。未运行 adb/fastboot/su，未启动、刷写、挂载、格式化或写任何设备分区，未执行 git add/commit/push。本文不声称任何运行时证明。

## 0. 结果摘要

| 项 | 结果 |
|---|---|
| 镜像 | `candidate/phase2-ufs-e4.img` |
| 镜像 SHA256 | `92b7126d507fcca16eda5a138f0165c729526a410f0fb16afcb1a2665a11237b` |
| 镜像大小 | **53,620,736 B** |
| boot header | v2，page 4096，header_size 1660 |
| kernel SHA256 | `5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4` |
| DTB SHA256 | `76686b73d53d0820764db9fabea657c5cf82be22fa9be2ab33d65176d200a07b` |
| cmdline 长度 | **824 B**（上限 1535 B） |
| cmdline SHA256 | `638796b8b985e0ca3b4104c1fbf7384ce730899159dfa42f90f2019ad6cfc4a5` |
| ramdisk cpio SHA256 | `2a2ab2bb15ae92bef0bd705d25a4c13ec7b83de281adac7e822f73414d4170ff` |
| ramdisk gzip SHA256 | `06f4c7de5a9fd1f06876308cd390b8aefac5c5eda283d523f6165f6ca376de2e` |
| 模块数 | **50 个非 fx3kmsg 模块**；见 §7 的输入口径冲突 |
| modules.load 数 | 50 行，首行 `qcom-scm.ko` |
| 静态审计 | **46/46 通过，failed=[]** |
| `sha256sum -c` | 全部 OK |
| 确定性 | audit 内完整二次 build，所有 artifact 哈希一致 |

## 1. 重要口径偏差：委托要求 49，但 pinned 源实际为 50

委托文本称 firststage cpio 内有“50 modules; exclude fx3kmsg.ko”，因此目标应为 49。离线清点 pinned 输入：

- `phase2-ufs-firststage-20261130/candidate/initramfs-kcap.cpio`
- SHA256 `a284878885f08ebb25ec2997c021adfa84f0011c5a7fb17baff526eb60f8a7b7`

结果为：**该 cpio 本来就没有 `fx3kmsg.ko`，且已经有 50 个非 fx3kmsg `.ko`**。因此“排除 fx3kmsg 后剩 49”在输入事实层面不成立。为不随意删除一个真实平台/外设驱动，本构建采用 pinned cpio 中全部 50 个非 fx3kmsg 模块。审计显式记录该偏差，没有把任意模块伪装成 fx3kmsg 删除。

若协调方强制要求 49，必须先指定要排除的额外模块及其理由；当前没有证据支持唯一选择。

## 2. stock first-stage ramdisk 保持性

源：`boot-unpack/ramdisk`  
SHA256 `9a1c9875e9d90678be053c5638713fbbd702324dec002694a87fc74de345631a`，gzip/newc。

审计确认：

- stock cpio 的 12 个非 trailer 条目作为前缀逐条保留，顺序不变；
- 所有 stock entry 的 newc metadata 完全一致；
- 所有 stock payload 完全一致；
- `/init` 为 stock 二进制，不是自定义 init，SHA256 `8773fd85c7cabc2172622a4afb8b4a7bc99da604c7338abf75bd33ce54b51285`；
- `/fstab.qcom` SHA256 `00fd600f86112220346fbb3b68002143aba752e24f60c2abf0e987337fb395d6`；
- `/oplus.fstab` SHA256 `e971c3c2ca930d39398b3caf3748720451e81af8666458360878a0964d3c9c57`；
- `/avb/q-gsi.avbpubkey` / `r-gsi` / `s-gsi` 哈希分别保持 `07b37325…`、`4706b8d2…`、`ec60e13d…`；
- 未添加/替换任何 init、fstab 或 AVB key。

追加条目仅为：

```text
lib/
lib/modules/
lib/modules/5.15/
lib/modules/5.15/*.ko
lib/modules/5.15/modules.load
lib/modules/5.15/modules.dep
lib/modules/5.15/modules.alias
lib/modules/5.15/modules.softdep
```

追加项全部 root:root、mtime 0；目录 0755、文件 0644；gzip 使用 level 9 且 gzip header mtime=0；cpio trailer 后补齐到 512 字节边界。

## 3. 模块装载顺序与依赖

`candidate/modules.load` 共 50 行，使用 stock Android 常见的 `.ko` 拼写。首行必须是：

```text
qcom-scm.ko
```

理由：Android `libmodprobe` 会把 `qcom-scm` canonicalize 为 `qcom_scm`，并从内核 cmdline 收集 `qcom-scm.*` 模块参数；把 qcom-scm 放第一行可确保它不会先作为其他模块的依赖被隐式加载。

顺序主体沿用自定义 init 已实机证明的平台/依赖顺序；为满足任务约束，四个 UFS host/PHY 尾项被放在最后：

```text
phy-qcom-ufs.ko
phy-qcom-ufs-qmp-v4.ko
phy-qcom-ufs-qmp-v4-kona.ko
ufs_qcom.ko
```

`device_info/minidump/crypto-qti-*/ufshcd-crypto-qti` 作为 UFS 支持依赖排在这四项之前。完整顺序见 `candidate/modules.load`。

`modules.dep` 由 host `depmod -b tmp/depmod-root 5.15` 生成。审计逐项确认：

- 50 个 `modules.load` 条目全部有 `modules.dep` 行；
- `modules.dep` 正好 50 个模块条目；
- 每行目标 canonical name 与模块名一致；
- 所有依赖文件都存在于 `/lib/modules/5.15/`；
- 递归闭包无缺失、无循环；
- depmod 依赖覆盖 `modinfo -F depends` 的直接依赖；
- `modules.alias` 332 行、`modules.softdep` 5 行，注释与语法符合 Android `ParseCfg` 预期；
- `fx3kmsg.ko` 在源 cpio 和输出 ramdisk 中均不存在；
- 50 个 `.ko` payload 与 pinned firststage cpio 逐字节一致。

注意：depmod 对缺失的 `modules.order/modules.builtin` 打出预期 warning；这只是 host staging root 不含完整 kernel build tree，不影响模块间依赖文本生成，warning 固定在 `candidate/logs/depmod.log`。

## 4. cmdline 构成和 token 解释

最终 cmdline（824 B）：

```text
console=ttyMSM0,115200n8 earlycon=msm_geni_serial,0xa90000 androidboot.hardware=qcom androidboot.console=ttyMSM0 androidboot.memcg=1 lpm_levels.sleep_disabled=1 service_locator.enable=1 androidboot.usbcontroller=a600000.dwc3 swiotlb=2048 loop.max_part=7 cgroup.memory=nokmem,nosocket reboot=panic_warm kpti=off buildvariant=user ignore_loglevel androidboot.vbmeta.device_state=unlocked androidboot.verifiedbootstate=orange androidboot.boot_devices=soc/1d84000.ufshc androidboot.bootdevice=1d84000.ufshc androidboot.fstab_suffix=default androidboot.mode=normal androidboot.enable_dm_verity=1 androidboot.secboot=enabled androidboot.rpmb_enable=true androidboot.serialno=7f95dee9 androidboot.dtbo_idx=0 androidboot.dtb_idx=0 qcom-scm.download_mode=0 qcom-scm.diag_skip_dload_query=1 qcom-scm.diag_skip_kexec_poweroff_actions=1
```

基础 cmdline 已含 `androidboot.hardware=qcom`、`androidboot.console=ttyMSM0`、`ignore_loglevel`，未重复添加。实际追加 15 个 token：

| token | 解释 |
|---|---|
| `androidboot.vbmeta.device_state=unlocked` | 向 Android fs_mgr/libavb 传递同机当前解锁状态，避免误按 locked 处理。 |
| `androidboot.verifiedbootstate=orange` | 与 unlocked 一致的 verified-boot 状态；5.15 实机 cmdline 已观察到 orange。 |
| `androidboot.boot_devices=soc/1d84000.ufshc` | first-stage DeviceHandler 据此为 UFS 平台设备建立 `/dev/block/by-name/*`。 |
| `androidboot.bootdevice=1d84000.ufshc` | bootloader 兼容字段，标识根存储控制器。 |
| `androidboot.fstab_suffix=default` | 复现 stock 查找路径：先试 `/fstab.default`，不存在后按 hardware 回落 `/fstab.qcom`。 |
| `androidboot.mode=normal` | 声明正常 Android 启动而非 recovery/charger。 |
| `androidboot.enable_dm_verity=1` | 保留 stock dm-verity 语义；不关闭验证、不改 vbmeta。 |
| `androidboot.secboot=enabled` | 传递 Qualcomm secure-boot 状态。 |
| `androidboot.rpmb_enable=true` | 声明 RPMB 可用，匹配 stock bootloader/Android 输入。 |
| `androidboot.serialno=7f95dee9` | 目标设备序列号。 |
| `androidboot.dtbo_idx=0` | stock dtbo 只有索引 0 overlay。 |
| `androidboot.dtb_idx=0` | 声明所选 DTB 索引；本镜像使用 clockfix DTB。 |
| `qcom-scm.download_mode=0` | qcom-scm 模块参数：禁止下载模式，复现已验证自定义 init 参数。 |
| `qcom-scm.diag_skip_dload_query=1` | qcom-scm 模块参数：跳过 dload 查询。 |
| `qcom-scm.diag_skip_kexec_poweroff_actions=1` | qcom-scm 模块参数：跳过 kexec/poweroff 动作。 |

未加入 stock vendor display 参数：没有 `video=`、`msm_rtb.*` 或 display token。三个已存在 token 的含义：`androidboot.hardware=qcom` 用于 fstab 选择；`androidboot.console=ttyMSM0` 对应控制台；`ignore_loglevel` 保留完整日志。

## 5. boot image 审计

`tools/pack_boot.py` 是从 `phase2-ufs-e2c-20261130/tools/pack_boot.py` 逐字节复制的版本。审计确认：

- magic `ANDROID!`；
- header_version=2，page=4096，header_size=1660；
- kernel/load address、ramdisk/load address、dtb address 与 packer 固定 stock PEDM00 布局一致；
- boot image 内 kernel/ramdisk/DTB 三段回读哈希分别等于 pinned 输入/生成物；
- header 中 logical cmdline 回读与 `candidate/cmdline.txt` 完全一致；
- 镜像末尾无多余字节，长度等于 dtb 段对齐结束偏移；
- 输入 kernel 与 DTB 哈希精确匹配任务指定值。

## 6. 确定性与 checksum

`tools/audit.py` 在审计中再次完整执行 `tools/build.py`；以下产物哈希前后完全一致：

- boot image；
- uncompressed cpio；
- gzip cpio；
- kernel/DTB/cmdline；
- `modules.load/modules.dep/modules.alias/modules.softdep`；
- `build-provenance.json`。

`sha256sum -c SHA256SUMS` 最终结果全部 OK。机读结果：

- `candidate/evidence/static-checks.json`：46/46，`failed=[]`；
- `candidate/evidence/dependency-audit.json`；
- `candidate/evidence/module-hashes.json`；
- `candidate/evidence/module-vermagic.json`；
- `candidate/evidence/cpio-inventory.json`；
- `candidate/evidence/boot-image-extract.json`；
- `evidence.json`；
- `candidate/logs/sha256sum-check.log`。

## 7. 残余风险与开放问题

1. **模块计数冲突（最重要）**：委托要求 49，但 pinned firststage cpio 实际已有 50 个非 fx3kmsg 模块。当前输出是 50。若必须 49，需要协调方明确额外排除哪个模块以及依据。
2. **vermagic 混合**：37 个模块 vermagic 为 `5.15.197-g8b939bbf6d30-dirty ...`，13 个为 `5.15.197-o-g5f6c469e916c-dirty ...`；kernel banner 是 `-o` 版本。既有 clockfix 实机自定义 init 链已接受同一批字节，但 stock init 的 strict `LoadListedModules` 路径尚未实测，不得把离线构建当作运行时证明。
3. **strict 模式的爆炸半径**：本次按任务把 USB/充电/调试相关模块也列入 `modules.load`；strict first-stage 中任何一个非存储模块失败都可能致命。这是任务要求与最小化 first-stage 风险之间的权衡，后续可考虑只保留平台/UFS 闭包的单独变量。
4. **softdep 空依赖**：`modules.softdep` 含 `arm_smmu pre: virt-arm-smmu-v3`，该模块不存在；Android softdep 加载是非 strict 的“尝试”，预期不致命，但需实机日志确认。
5. **cmdline 与 bootloader 参数可能重复**：内核配置此前审计为 `CONFIG_CMDLINE_EXTEND=y`，真实 bootloader 也会注入 androidboot token；本构建按任务显式补齐同值 token。重复项通常以 Android 属性解析结果为准，但必须同一次启动读取 `/proc/cmdline` 复核。
6. **runtime 风险不在本报告闭环内**：metadata `check,formattable` 的写风险、AVB flags=3 基线、DT fstab runtime status、UFS scan 10 秒窗口、DEVPATH 是否匹配，都必须由授权后的 E4 实机运行验证。
7. **无运行时声明**：本报告只证明离线字节、结构、依赖文本和确定性构建；不证明模块在 stock init 下加载成功，不证明 mount/AVB/switch_root 成功。

## 8. 结论

在“采用 pinned firststage cpio 中全部非 fx3kmsg 模块”的事实口径下，E4 stock-first-stage 离线镜像已构建完成，stock init/fstab/oplus.fstab/AVB key 全部字节不变，49/50 计数偏差已显式记录，静态审计 46/46 通过且 rebuild 确定。镜像可交给后续**单独授权**的 E4 capture/runbook 流程；本任务未也不应启动或刷写它。

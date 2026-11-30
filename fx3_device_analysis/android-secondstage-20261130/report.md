# Android 5.15 userspace second-stage 修复计划

日期：2026-11-30  
目标：Find X3 / PEDM00（OP4E5D），Android 17 stock userspace，目标内核 5.15.197 kona  
范围：基于冻结输入的离线方案；本次未操作设备、未构建、未刷写。

## 判定摘要

- **CONFIRMED**：冻结输入身份为 PEDM00/OP4E5D、Android 17，stock kernel 4.19.325；冻结目录 98 个文件按 `input-sha256.txt` 逐项复核，98/98 匹配。
- **CONFIRMED**：当前 5.15 合并配置缺少 ION、ZRAM、ZSMALLOC；QCOM dma-buf heaps 是模块配置。stock codec2 属性 `debug.c2.use_dmabufheaps=0` 是 ION 路径证据，但不证明 gralloc 或全部媒体客户端都依赖 ION。
- **CONFIRMED**：`/data` fstab 要求 `checkpoint=fs,fscompress,reservedsize=128M`，审计所见 5.15 f2fs 源码不识别这些令牌。**UNKNOWN**：目标 fs_mgr 是否预先过滤/转换它们，及每个选项是否为数据分区功能所必需。
- **CONFIRMED**：冻结的 41 个 vendor `.ko` 均来自 4.19.157，module_layout 导入 CRC 为 `0xd17e7f2f`，当前 5.15 目标为 `0x0222dd63`；全体 matrix 行都标示 layout 不匹配，且无一项是 first-stage 必需。完整 stock vendor 功能若保留，不能直接装载这些原始模块。
- **CONFIRMED（冻结文件）/HYPOTHESIS（运行后果）**：fstab 要求 spunvm 的 `spunvm_file` context，而冻结 vendor 标签和策略使用 `vendor_spunvm_file`；rc 请求的 `vendor-qti-testscripts` 域在冻结策略里缺失。最终 system_ext/product 合并策略、实际脚本是否存在、运行时 AVC 都未知。
- **CONFIRMED**：binder IPC 与 binderfs 配置在 stock 和 5.15 配置中均开启；节点权限、实际挂载及服务可用性仍须启动后验收。

## 证据基线与完整性

一阶段总审计是静态差距清单，不是可启动镜像或第二阶段验收（`SUMMARY.md:1-5,123-127`）。冻结说明记录输入树、设备构建、排除项（`INPUT-FREEZE.md:1-7,19-35`）。下列路径均相对 `fx3_device_analysis/`：

| 证据 | 路径/行 | SHA-256 |
|---|---|---|
| 一阶段总审计 | `android-firststage-audit-20261130/SUMMARY.md:70-90` | `8718416928c3824e31ac13fd4b33a15fc856033c83e00c0563d93608e8dfd29d` |
| stock config | `android-firststage-inputs-20261130/configs/stock-config.gz`；冻结清单 `android-firststage-audit-20261130/input-sha256.txt:2` | `92d89eb2496b4259fa21f79b7eb3b62195f4ae1937ebf92e6036412868dd89f9` |
| `/data` fstab | `android-firststage-inputs-20261130/meta/fstab.qcom:87`；清单 `input-sha256.txt:4` | `d25799c10c15d46388c5e5b8c5589465616cc833862b7121977d4162d4461aef` |
| vendor policy | `android-firststage-inputs-20261130/vendor/etc/selinux/vendor_sepolicy.cil`；清单 `input-sha256.txt:50` | `2b865de17a3706d0e63cd84f329ae1b5ac7e54a1f68ca48cfa74d431e81ded44` |
| vendor file contexts | `android-firststage-inputs-20261130/vendor/etc/selinux/vendor_file_contexts`；清单 `input-sha256.txt:45` | `4e46d51b14ab3bb62d48253fd7ee82c60dfb45724c89d2c599aa5adc0a61b397` |
| ABI 矩阵当前文件 | `android-firststage-audit-20261130/vendor-abi/module-matrix.tsv:1-42` | `8fe8e3cdedd29f59337ad1c0df5f47acd63bba799c15555e9d64d24658c61b07` |
| ABI 提取摘要 | `android-firststage-audit-20261130/vendor-abi/extraction-summary.json:18-20` | 声明的 matrix SHA-256 为 `0cfcb6c347f809c258cf7c983adf06668a309ce6b2174aaf07e7170c708493f8` |

**证据限制：** 输入树校验通过，但当前 ABI 矩阵文件哈希与其提取摘要中的声明值不同。当前矩阵仍有 41 条模块记录，报告按可见行给出分组结论；在将其用于构建清单前，先让 ABI owner 重新生成/校验摘要和矩阵配对。此不一致不代表 98 个冻结输入不匹配。

## 执行边界与依赖顺序

### 必须先过 UFS / first-stage gate

这些是二阶段验证的前置条件，不能由下面的 userspace 修复替代：

1. UFS PHY/host/crypto 模块及依赖进入目标 first-stage ramdisk，按依赖顺序加载。当前合并 config 中相关项为模块，但现有 41 模块集合不含 UFS 链（`SUMMARY.md:46-68`；`kernel-config/config-gap.tsv:2-3,18`）。
2. 固定目标 vendor_boot/ramdisk、ueventd、有效 first-stage fstab、AVB/vbmeta 与密钥；当前冻结输入不含 ramdisk、ueventd 规则和完整 vbmeta 描述符（`INPUT-FREEZE.md:24-30`）。
3. 同设备首启确证 UFS block device、metadata/super 与逻辑分区可用，init 成功 switch_root 并进入策略加载后的 second-stage。first-stage 未通过前，不要以 `/data`、vendor modules 或 framework 节点缺失判断本计划失败。

### 可并行离线准备

在不启动、不写分区的阶段，可以并行做：检查精确 vendor 镜像中的 ION/dma-heap 客户端；核对 fs_mgr 与目标 f2fs 源码的 option 解析；按 5.15.197 源码与符号表准备模块移植清单；补全 SELinux 合并输入并做策略编译检查；核对 init/ueventd 中 binder、dma_heap 与 zram 的节点/服务规则。只有完成上述准备并通过 UFS/first-stage gate 后，才执行设备侧逐项验收。不要把离线静态判断标成运行通过。

## P1/P2 最小修复矩阵

完整项目矩阵见同目录 `matrix.tsv`。原则是按用户可见功能和依赖闭包逐项处理：先确认实际消费者，再作单项改动；不整体打开配置，也不绕过 vermagic、module_layout 或 SELinux。

### ION 与 dma-buf heaps

优先离线检查实际随 ROM 出货的 gralloc、codec2、camera 与媒体 HAL 对 `/dev/ion`、ION ioctl、heap ID/name 以及 `/dev/dma_heap/*` 的引用。已知 `debug.c2.use_dmabufheaps=0` 支持“至少 codec2 仍走 ION”的推断，不能据此直接切换整机路径（`SUMMARY.md:78-81`；`init-fstab/report.md:126-138`）。

若所有关键客户端都能使用 heaps，最小变更是启用现有 `CONFIG_QCOM_DMABUF_HEAPS=m` 模块、依赖及目标设备所需 heap，确保 second-stage 加载、ueventd 节点权限和 SELinux 标签一致，并只修改已确认需要的 userspace 开关。若必须保留 ION ABI，则仅为已确认的 ioctl/heap 集合准备兼容实现或替换受影响的客户端；不要假定一个 `CONFIG_ION` 开关就能恢复 4.19 厂商 ION 行为。两条路径都要以实际分配/导入和媒体流程验证后才可接受。

### zram / zsmalloc

离线比对 stock Oplus zram 配置脚本及 `persist.sys.oplus.nandswap`、`swapsize` 的读取路径；这些脚本没有包含在冻结输入中。对 5.15 仅补齐 ZRAM 所依赖的 ZSMALLOC/ZRAM 配置和明确被脚本调用的算法/参数，再决定 Oplus 优化是否需要移植；不得把整份 stock config 合并进 5.15。运行时逐项检查 zram 设备创建、大小/算法、`/data/vendor/swap` 路径和 `/proc/swaps`。8G 等配置值不能直接照抄，需按目标内存与脚本真实语义校核（`init-fstab/report.md:140-150`；`config-gap.tsv:6-7`）。

### f2fs Oplus 参数

`/data` 是 `latemount`，fstab 同时传入三项审计所见 5.15 f2fs 未支持的选项（冻结 `meta/fstab.qcom:87`；`init-fstab/report.md:157-168`）。先离线确认 Android 17 fs_mgr 对每项的行为，再检查实际 5.15 f2fs option parser 与 stock 私有实现语义。选择最窄方案：移植确有数据兼容/容量需要的具体选项，或仅在证明不影响现有 userdata 格式和功能后删去不需要项。首启验收前不得格式化、重建或清除 `/data`；失败时保留 mount/fs_mgr/f2fs 日志，逐项定位，不用“去掉全部 mount 参数”规避。

### 41 个 4.19 vendor modules

按当前矩阵，41 个模块分为 P2 连接性 4 个（`qca_cld3_qca6390.ko`、`qca_cld3_qca6490.ko`、`rmnet_perf.ko`、`rmnet_shs.ko`）、P3 音频 31 个、P4 可选 6 个。矩阵显示 0 个要求 first-stage；所有 41 个 vermagic 尾部文本相同，但 module_layout 均不匹配；提取汇总统计有 649 个目标/候选符号均不存在、89 个在目标 kernel 缺失而 vendor 对应符号有记录（`module-matrix.tsv:2-42`；`extraction-summary.json:3-16`）。这说明只绕开版本检查不构成兼容修复。

如保留完整 stock vendor 功能，离线建立 41 项的源码移植/重建清单，目标必须是精确 5.15.197 构建目录、配置、头文件、`Module.symvers` 与相同签名策略；先收敛依赖，再为 P2 Wi-Fi/蜂窝模块、P3 音频模块、P4 可选模块分别重建。缺失平台子系统/接口要移植其必要的实现或放弃该可选功能，不能伪造 CRC 或只改 vermagic。P2 功能模块在 first-stage 后、vendor 分区可访问且设备/固件就绪时验收；音频模块按功能闭包加载。最终任何要求保留却未重建的 stock 模块都应列为明确功能缺口。

### SELinux：spunvm 与 vendor-qti-testscripts

先取得真实目标 system/system_ext/product/vendor 策略与 rc/脚本构建物，离线合并编译。针对 spunvm，若最终策略没有 `spunvm_file`，优先将 fstab context 与现有 `vendor_spunvm_file` label/type/allow 对齐；只有存在明确策略需求时才新增专用类型和窄权限。针对 `vendor-qti-testscripts`，先确认脚本存在且是否为产品必需：可选调试脚本应通过产品调试条件成组启停；必需脚本再定义专用 domain、exec label 和最小访问规则，并保证 release/debug policy 一致。启动后查看实际 AVC/source-target/class/permission，只做单条必要授权；始终保持 SELinux enforcing（`selinux/gap-matrix.md:10-15,19-21`）。

## Second-stage 验收清单

以下命令是后续获准设备验证的观察方法，本次没有执行。每项记录同一 boot ID、构建 fingerprint、配置/模块哈希、原始 logcat 与 dmesg，结果按 CONFIRMED/HYPOTHESIS/UNKNOWN 记录。

1. **DMA heaps / ION**：检查 `ls -lZ /dev/dma_heap /dev/ion`、`/sys/kernel/dmabuf/buffers` 可用性及 `dmesg` 中 heap/ION 初始化信息；按离线消费者清单分别验证 heap 分配、import/export 和 codec2/gralloc 工作流。预期 heaps 节点与权限正确；若消费者要求 ION，则 `/dev/ion` ABI 必须实测可用。目录存在不等于实际 DMA 分配成功。
2. **zram swap**：检查 `/sys/block/zram*`、`/sys/block/zram0/{disksize,comp_algorithm,mm_stat}`、`/proc/swaps`、`free` 与 Oplus zram 服务日志；确认设备大小/算法和活动 swap 符合最终配置，无脚本失败。只读采集，不在验收中手工清空 swap。
3. **`/data` f2fs**：检查 `findmnt -no SOURCE,FSTYPE,OPTIONS /data` 或 `/proc/mounts`、init/fs_mgr logcat 与内核 f2fs 日志；确认 `f2fs` 已挂载且关键选项被接受/按设计处理，FBE、metadata encryption、quota 等挂载条件无退化。不要对已挂载数据分区运行修复性 fsck。
4. **vendor module load**：每个目标模块记录 `modinfo` 对应构建、`/proc/modules`、`dmesg` 的 load/CRC/undefined symbol/签名结果；先覆盖 4 个 P2 模块和依赖，再按需求覆盖音频/可选集合。判定需模块成功初始化，不能只以 `insmod` 返回 0 为准；Wi-Fi/蜂窝再核对固件、接口注册与基本连接能力。
5. **SELinux / AVC**：`getenforce` 必须为 `Enforcing`；采集 `dmesg` 与 `logcat -b all` 中 AVC/策略加载记录，核对 spunvm 挂载 context、脚本 exec domain 和相关服务标签。对缺少完整策略/脚本的项目继续标 UNKNOWN；禁止用 permissive/关闭 SELinux 作为通过条件。
6. **binder / binderfs**：确认 `/dev/binder`、`/dev/hwbinder`、`/dev/vndbinder` 或目标 init 配置要求的 binderfs 节点具有正确 owner/mode/SELinux label；若 init 使用 binderfs，检查其挂载及节点创建。再核对 servicemanager/hwservicemanager 启动与 binder transaction 日志。配置项为 y 只证明驱动编入配置，不证明节点或服务可用。

## 200字总结

冻结输入98项哈希通过。静态审计确认5.15缺ION、zram/zsmalloc，/data参数不匹配，41个vendor模块ABI不兼容，并有spunvm和调试域策略缺口。先过UFS、ramdisk、AVB及逻辑分区门槛。消费者、fs_mgr、模块和策略可离线并行准备；之后验收dma_heap/ION、swap、f2fs、模块加载、Enforcing/AVC与binder。不要全开配置或绕过ABI；未验证项保持UNKNOWN。

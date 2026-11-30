# AVB 状态冲突与 descriptor 只读取证计划

日期：2026-11-30  
范围：只读静态分析与下一步验证计划；未操作设备、未构建、未修改设备分区。  
证据级别：**CONFIRMED** = 本地材料直接证明；**HYPOTHESIS** = 与实现/顺序相符但目标运行时未验证；**UNKNOWN** = 输入材料不足。

## 结论

1. **CONFIRMED**：本次 `ufs-clockfix` 捕获中的 bootloader 记录 `lock_state:0`，随后同一份原始启动日志的内核命令行显式带有 `androidboot.vbmeta.device_state=unlocked` 与 `androidboot.verifiedbootstate=orange`。这是这份启动记录交给内核/first-stage 的状态输入。`stock-getprop.txt` 的 `locked/green/enforcing` 来自另一份冻结的 14:38 stock 快照，不能覆盖本次启动的 cmdline，也不能与本次启动混作同一次 first-stage 证据。路径和行号见 §1。
2. **CONFIRMED**：该 clockfix 候选启动只证明 UFS/SCSI/GPT 枚举；候选 cpio 使用自制 `init`，没有 stock Android init、fstab、AVB key 或 fs_mgr。因而本次虽能判定传给候选内核的 boot state 是 unlocked/orange，却**没有证据表明 Android fs_mgr/libavb 在该候选启动中实际验证或挂载了 AVB 分区**。
3. **CONFIRMED**：bootloader 记录 `vbmeta: HASH_MISMATCH`，但日志没有把失败归属到 sde16、sde17 或 sde18，也没有给出其 AVB header、descriptor、签名 key、child-key 链或 rollback index。E1 只证实名称映射。内容验证仍全部 UNKNOWN。
4. 对 `/vendor/etc/oplus_avb.pubkey`：该文件不在初始 ramdisk（归档清单只列出 `/avb/q-gsi...` 三把 key）。若 first-stage 先挂载并验证 `/vendor`，之后才验证 oplus.fstab 的 `/odm`、`my_*` 项，fs_mgr 在验证时可重新读取该路径；但若这些条目早于 vendor 处理，key 不可读会令 standalone AVB 验证失败。**建议顺序：先以 `vbmeta_vendor` 成功挂载只读 `/vendor`，再读取并核对 `oplus_avb.pubkey`，最后验证使用该 key 的 odm/my_*；若必须在 vendor 前完成验证，应把同一、经独立核验的公钥放入 ramdisk 可读路径并保持 fstab 一致。**不要以三把 GSI key 替代 Oplus key。
5. 继续条件：先以同一次启动原始记录确认锁定状态与传入属性；再只读采集 sde16/17/18 的实际大小和完整 vbmeta 数据，验证 AVB0、结构、descriptor 链和 key。若头无效、所需分区/descriptor/key 缺失，或关键 rollback index 无法核对，则停止 AVB 接受结论；不建议关闭 verity 或 SELinux。

## 1. 冲突裁决与同一次启动证据

| 证据 | 本地证据 | 结论 |
|---|---|---|
| 冻结 getprop | `android-firststage-inputs-20261130/meta/stock-getprop.txt:1038,1065-1071`；`ro.boot.flash.locked=1`、`vbmeta.device_state=locked`、`verifiedbootstate=green`、`veritymode=enforcing`。SHA-256 `cdb47baed98af4edbfddc44c89acb80fd17b06ea626a434cb1a56de3c9df9c40`。旧审计记为 14:38，见 `review-ufs-avb-20261130/report.md:103-110`。 | **CONFIRMED（旧快照）**；不能判定 16:19 clockfix 启动的 state。属性是 init 从 bootconfig/cmdline 导入的状态副本；必须连同 boot identity 看。 |
| bootloader AVB/RPMB | `exp-boot1/device-logs/usbfix-msm-dwc3-ufs-clockfix-20261130/proc-boot_dmesg-post.raw:492-506`：vbmeta hash 多次不匹配，`:499` 明确 `vbmeta: ... HASH_MISMATCH`，`:506` 打印 `secureboot_state:1 lock_state:0`。文件 SHA-256 `86c8171b14797292428306fa8001373fbc18f8860b1c496d0ce5738e42627740`。 | **CONFIRMED**：这份启动记录有 bootloader 校验失败与 RPMB lock 字段。`secureboot_state:1` 不等价于 Android device locked/green；`lock_state:0` 与后续 cmdline 一致。 |
| bootloader → kernel 的真实状态输入 | 同一 `proc-boot_dmesg-post.raw:924` 明确包含 `androidboot.vbmeta.device_state=unlocked`、`androidboot.verifiedbootstate=orange`。 | **CONFIRMED**：相对于这份启动记录，unlocked/orange 才是内核/first-stage 收到的状态。命令行证据优先于另一启动快照中的 `getprop`。 |
| Android first-stage AVB 是否执行 | `E1-PARTNAME-RESULT.md:76-80` 说明候选 cpio 只有 175 KB 自制 init，没有 stock init/fstab/AVB keys；`UFS-ENUM-PASS.md:47-63,78-84` 只证实块设备枚举，明确 metadata/super/AVB mount 未验证。 | **CONFIRMED**：本轮不是 Android fs_mgr first-stage AVB 接受测试。不能据 bootloader 解锁后继续启动推导 fs_mgr 已验证 descriptor，也不能把失败归因到任何单个 sde vbmeta。 |

**裁决边界：**本次“真实输入”是 bootloader 同一记录中传给内核的 unlocked/orange；本次 Android fs_mgr 对 vbmeta 的真实决定仍 UNKNOWN，因为目标候选没有运行它。对原生 Android first-stage 的行为判断须在下一次完整 stock-init/first-stage 测试中取证，不能拿后续 stock boot 的 `getprop` 回填。

**同一次 boot 的建议取证包（只读）：**

1. 同一 run 目录先生成唯一 run id，记录设备 serial、型号、slot/slot suffix、镜像哈希、墙钟与单调时钟；保留 bootloader UART/boot log 的原始字节，不拼接不同启动。
2. 在 first-stage 最早可用点、Android init 尚未启动普通服务前，同一采集记录 `/proc/cmdline`、`/proc/bootconfig`（若存在）、`/proc/sys/kernel/random/boot_id`、`getprop ro.boot.*` 中的 `vbmeta.device_state`/`flash.locked`/`verifiedbootstate`/`veritymode`/`vbmeta.digest`/`vbmeta.public_key_digest`。记录采集时刻及 boot_id；原样保存 init/fs_mgr/libavb 日志。
3. 将 bootloader 侧 `lock_state`、AVB 校验结果及 rollback-index 读数放进该 run 的同一封存包；用 boot id/run id、serial 与单调时钟关联。若 bootloader/OS 日志缺少共同 boot token，则标为“高度相关但未证明同一 boot”，不可跨 boot 对比。
4. first-stage 同时只读采集 `/sys/class/block/*/uevent`、`/dev/block/by-name` 链接、三个 vbmeta 分区完整只读副本/哈希，以及对应 fs_mgr mount/AVB 日志。`post-identity.json` 记录的是采集后的 stock 状态（`boot_id=e8940c26-09cf-4b07-a1c2-2cc3a9100eb2`，时间 16:19:39）；除非原始启动记录明确包含同一 boot_id，否则它不能单独证明 `proc-boot_dmesg-post.raw` 所记录启动的身份。

## 2. sde16/17/18 只读 descriptor 验证计划

### 2.1 输入和边界

- **CONFIRMED 名称映射**：E1 报告 `review-ufs-avb-20261130/E1-PARTNAME-RESULT.md:40-53,68-75` 证实 `sde16=vbmeta_system`、`sde17=vbmeta_vendor`、`sde18=vbmeta`；该结果由 `sysfs uevent PARTNAME` 得出。E1 SHA-256 `bd74acb0852c74031e6b7c844e21b84b5c548ecbfe93f1035ab7db1ad3428f11`。
- **UNKNOWN 内容**：E1 `:74-75` 明确这些分区的 AVB0 内容尚未采样；分区大小、完整 image bytes、设备实际 AVB 公钥、child vbmeta index、RPMB rollback values 均未提供。
- 本计划只读分区逻辑偏移，不写 GPT、RPMB 或任何分区；需记录映射节点与读数的 SHA-256。优先通过只读 `pread`/只读块副本取样，不按 sde 整盘猜字节偏移。先查各分区实际 byte size，限制读量于分区边界。

### 2.2 AVB0 和头部读取偏移

vbmeta image 起始逻辑偏移 `0` 应为 ASCII `AVB0`（hex `41 56 42 30`）；头长固定 256 bytes，字段为网络字节序。根据 AOSP `avb_vbmeta_image.h`：[`AVB magic、头大小及分块格式`](https://android.googlesource.com/platform/external/avb/+/refs/heads/main/libavb/avb_vbmeta_image.h#45)，[头字段偏移定义](https://android.googlesource.com/platform/external/avb/+/refs/heads/main/libavb/avb_vbmeta_image.h#129)。读 `offset 0..255`，解析至少：

| 字节偏移 | 字段 | 检查用途 |
|---:|---|---|
| 0–3 | magic `AVB0` | 非此 magic：不能作为裸 vbmeta 解析，先停止并确认分区/偏移，不扫描任意位置冒认。 |
| 4、8 | required libavb major/minor（各 4 B） | 确认消费者支持；不支持则停。 |
| 12–19 | authentication data block size（u64） | 边界检查；auth block 从 offset 256 开始。 |
| 20–27 | auxiliary data block size（u64） | 边界检查；aux 起点 `256 + auth_size`。 |
| 28–31 | algorithm type（u32） | 确认 hash/signature 算法及是否为 NONE。 |
| 32–39、40–47、48–55、56–63 | hash offset、hash size、signature offset、signature size（各 u64） | 均相对 auth block；越界或算法/长度不一致即停。 |
| 64–71、72–79、80–87、88–95 | public-key offset、public-key size、metadata offset、metadata size（各 u64） | 均相对 aux block；提取公钥并与预期 trust anchor/父链 key 比对。 |
| 96–111 | descriptors offset/size | 均相对 aux block；descriptor 字节范围 = `256 + auth_size + descriptors_offset` 起、`descriptors_size` 长。逐项遍历，校验长度/边界/8-byte alignment。 |
| 112–119 | vbmeta rollback_index（u64） | 记录值；只有与该 vbmeta 所属 rollback location 的可信 RPMB/secure storage 当前值比较后才可判定可接受。 |
| 120–123 | flags（u32） | 记录 hashtree-disabled/verification-disabled 位；出现任一位时按禁用状态处理，停止“完整 AVB 保护已证实”结论，不建议通过设置位绕过。 |
| 124–127 | rollback_index_location（u32） | 记录 top-level 所用位置；chain child 应由父 chain descriptor 指定位置。 |

分块位置以 AOSP header 定义为准：auth block 含 hash/signature，aux block 含 public key 和 descriptor 区；descriptor 起点不是固定绝对偏移，应按上述 header fields 计算。只读计划：先读头 256 B；校验尺寸未越界后再读 auth 与 aux（或对分区做完整只读副本），保存副本 hash；用 `avbtool info_image`/等价解析器列出结构，并用可信公钥验证签名。`AVB0` 本身只证明格式标记，不证明签名正确。

### 2.3 每个分区需要的检查

| 分区 | 必须检查的 descriptor/公钥 | rollback 检查 | 和 first-stage fstab 的对应 |
|---|---|---|---|
| **sde16 `vbmeta_system`** | 先从 sde18 的 chain descriptor 确认该 child 名称、公钥字节和 chain rollback location；再验证其 AVB header/signature。枚举所有 descriptor tag：应找出实际存在的 `HASH(2)`/`HASHTREE(1)` 及分区名。按 ramdisk fstab 预期核对 `system`、`system_ext`、`product`；其他 system 类分区只按实际 descriptor 记录，不预设一定存在。 | 记录 header rollback_index 与父 descriptor location；要读同位置 secure/RPMB 已存值后才能判定 `stored <= image`。 | ramdisk `fstab.qcom:38-43` 对 system/system_ext/product 标 `logical,first_stage_mount`，**没有 `avb=` 或 `avb_keys`**。因此这是应核对的 AVB 内容，但当前 first-stage fstab 不表明它会以 `vbmeta_system` 启动 dm-verity。第二阶段 vendor fstab 另有 `avb=vbmeta_system`（旧审计 `report.md:81-86`），不能代替 ramdisk 配置。 |
| **sde17 `vbmeta_vendor`** | 从 sde18 chain descriptor 核对 child key/名称；解析其 descriptor 清单。至少检查 vendor 的 hash/hashtree descriptor 名称、root digest/tree/FEC 范围，并与实际 vendor 分区内容对应；保留其他 descriptor 原样列出。 | header rollback_index 对照父 chain descriptor 的 rollback_index_location 和 secure storage。 | ramdisk `fstab.qcom:44-45` 对 `/vendor` 指定 `avb=vbmeta_vendor`；vendor 是本轮 first-stage 明确的 AVB 挂载门。`oplus.fstab` 不替代此条目。 |
| **sde18 `vbmeta`** | 作为顶层 image 检查 root-of-trust 公钥是否由 bootloader 已知信任根接受；同次启动 `vbmeta.public_key_digest` 应与该公钥摘要匹配。列出 `CHAIN_PARTITION(4)` descriptor，核对 `vbmeta_system`、`vbmeta_vendor` child 名称、公钥与 rollback locations；再递归核验 child。若无 chain descriptor，应按实际布局停下查证，不因名字推定链关系。 | 核对 header rollback_index/location 与 bootloader/RPMB 的同次启动值；父链 rollback location 对应各 child。现有 `lock_state:0` 不含 rollback 数值。 | ramdisk `/vendor` entry 明确以 `vbmeta_vendor` 命名；该分区的父链和签名 key 需要由顶层/实际设备 root-of-trust 证实。system 项当前无 first-stage AVB fstab flag。 |

descriptor tag 依据 AOSP `avb_descriptor.h` 的枚举：`PROPERTY=0, HASHTREE=1, HASH=2, KERNEL_CMDLINE=3, CHAIN_PARTITION=4`（[`AOSP descriptor tags`](https://android.googlesource.com/platform/external/avb/+/master/libavb/avb_descriptor.h)）。Chain descriptor 存 child partition name、公钥及 rollback index location（[`AOSP chain partition descriptor`](https://android.googlesource.com/platform/external/avb/+/refs/heads/main/libavb/avb_chain_partition_descriptor.h)）。不从经验填入 key 哈希、rollback 数字或 descriptor 数量；这些全部待实际 sde image 与同次 boot secure-storage 读数。

### 2.4 只读执行序列与停止条件

1. 锁定 serial、boot_id、run id、设备节点映射；确认 `sde16/17/18` 分区大小及 `PARTNAME`。**若名称/映射与 E1 不符、设备切换或 boot identity 不一致：停止并重新建立基线。**
2. 按分区偏移 0 读取 256-byte header 和 AVB0 magic；校验所有加法、分区边界、认证块与 aux 块长度。**magic 不符、字段越界/溢出、算法未知或版本不支持：停止，不执行 AVB 接受判定。**
3. 只读导出完整 vbmeta image 或头声明的整个结构，记录 SHA-256；解析 descriptors。验证 top-level trust anchor → chain descriptor key → child key 的逐级匹配。**签名校验失败、key 不可取得/不匹配、预期分区名不在 descriptor 中：停止。**
4. 把每个 header rollback_index 映射到准确 rollback_index_location，再与同次启动 bootloader/安全存储当前值比对。**若读数缺失或来源不是同一次 boot，rollback 结论保持 UNKNOWN；不可仅凭 image index 声称安全/可启动。**
5. 只在 header、签名链、descriptor、内容 digest/hashtree 结构及 rollback 前置均通过后，进入 fstab 首阶段顺序验证。出现 `HASH_MISMATCH`、`AVB0`/descriptor 结构无效或 key path 不可读时保留原始证据并停止；不得修改 verity/SELinux 设定来越过失败。

## 3. `/vendor/etc/oplus_avb.pubkey` 的 first-stage 时序风险

### 已证实的配置关系

- ramdisk 归档 SHA-256：`boot-unpack/ramdisk` = `9a1c9875e9d90678be053c5638713fbbd702324dec002694a87fc74de345631a`。`gzip -dc | cpio -it` 列出 `fstab.qcom`、`oplus.fstab`、`avb/q-gsi.avbpubkey`、`avb/r-gsi.avbpubkey`、`avb/s-gsi.avbpubkey`；没有 `vendor/etc/oplus_avb.pubkey`。q-gsi key SHA-256 `07b37325316fd483765d474aafcaca908b4de4773e16ed87aed415c15f71fb98`（旧审计 `report.md:40-48`）。
- `fstab.qcom:44-45`：vendor `logical,first_stage_mount,avb=vbmeta_vendor`；`:46-47` odm 是 logical first-stage mount、无 avb flag。
- `oplus.fstab:4-5,8-27`：odm 与多个 my_* 条目含 `avb_keys=/vendor/etc/oplus_avb.pubkey`。该 key 文件本身不在现有 ramdisk 证据中，**是否存在、内容/格式、是否匹配 sde 分区 signer 均 UNKNOWN**。

### 顺序评估

- **CONFIRMED（AOSP 当前实现）**：first-stage `PreloadAvbKeys()` 在 `TrySwitchSystemAsRoot()` 阶段先尝试读取 key 并缓存；该读取若路径不可读会被跳过。稍后对 entry 做 `SetUpDmVerity()` 时，`avb_keys` 的 fstab path 仍会参加 public-key 匹配，因此 key 可以是在 chroot/挂载之后才可用。参见 [first_stage_mount.cpp:489-529,536-553,609-640](https://android.googlesource.com/platform/system/core/+/refs/heads/main/init/first_stage_mount.cpp) 与 [fs_avb.cpp:296-333,370-429](https://android.googlesource.com/platform/system/core/+/main/fs_mgr/libfs_avb/fs_avb.cpp)。这说明“预读发生在 vendor 前”本身不必然失败。
- **HYPOTHESIS（依目标 init 与 fstab 合并/排序实现）**：若 `/vendor` 确实先以 `vbmeta_vendor` 成功挂载，然后 fs_mgr 才处理带上述 `avb_keys` 的 odm/my_* entry，运行时 key path 可读并用于验证；若目标合并后的 fstab 让这些 entry 早于 `/vendor`，读取 key 会失败，且 first-stage mount 有可能中断。AOSP `MountPartitions()` 对必需 mount 失败返回 false（`:609-640`）；但项目使用的 OPPO Android 17 init/fs_mgr 是否与上游同序尚未证明。
- **建议顺序**：首先建立 block/by-name 与 super logical mappings；挂 `/vendor` 时按 `vbmeta_vendor` 做 AVB；确认 vendor mount 成功后读 `/vendor/etc/oplus_avb.pubkey`、保存内容哈希/公钥表示及日志；再处理 odm/my_*。优先从实际已合并 fstab 和 init/fs_mgr 日志证明条目顺序。若架构要求在 `/vendor` 前验证这些分区，把该公钥随 ramdisk 提供在早期可读路径、将 `avb_keys` 指向该路径，并确认它与 vendor 文件逐字节等价且为授权 signer。
- ramdisk 中三把 `/avb/*-gsi.avbpubkey` 的用途只由文件名/旧审计标为 GSI key；**不等价于** `oplus_avb.pubkey`，不得自动替代。缺 Oplus key、路径不可读或签名 key mismatch 时，保留失败现场并停止接受验证，不绕过 AVB。

## 4. locked/green 与 unlocked/orange 的行为边界

| 状态 | AVB 错误处理原则 | first-stage 后续仍需满足 | 停止条件 |
|---|---|---|---|
| locked + green（且可信根正常） | bootloader 应先验证签名/链与 rollback；验证失败不能以“允许未验证启动”解释。AOSP libavb 在 locked 状态不传 `ALLOW_VERIFICATION_ERROR`，verification/public-key/rollback error 非致命许可不存在。此组合表示完整链验证通过；单独 getprop 旧快照不能证明本次就是此状态。 | fs_mgr 仍须解析真实 fstab、可读 vbmeta、匹配 descriptor、创建 logical/verity dm 设备、按 first-stage 顺序挂载必需分区。 | 同次 boot 出现 bootloader vbmeta mismatch、root/child key 不匹配、rollback 低于 secure value、必需 descriptor/device 不存在或 AVB setup/mount 失败：停止该配置的启动/接受结论，转入受支持的恢复路径；不以改属性覆盖。 |
| unlocked + orange（本次 clockfix 日志） | AOSP libavb 可按 unlocked 传 `ALLOW_VERIFICATION_ERROR`，signature/public-key/rollback 错误可能以 verification-error 状态继续；这不是签名通过，也不表示目录结构、descriptor、I/O、key 文件、logical mapping 或 mount 错误可忽略。libfs_avb 仍解析 vbmeta 并核对启动摘要；结构无效/数据不可读仍可失败。 | 仍需分别证明 fs_mgr 已运行、AVB descriptors 对应 fstab mount、dm-verity/table setup 及只读 mount 成功。Orange 不意味着 `veritymode` 必然 disabled；`veritymode=enforcing` 来自其他 boot 快照。 | AVB header/descriptor malformed、缺少目标 vbmeta / logical partition / key path、dm setup 或必需 mount 失败、同次启动证据混杂：停止 AVB 结论。若只是允许签名错误继续，也必须明确标记“unverified/verification-error”，不能标为 CONFIRMED verified。 |

AOSP AVB 对 locked/unlocked 的规定：locked 只把 `AVB_SLOT_VERIFY_RESULT_OK` 当作非致命结果；unlocked 可设置 `AVB_SLOT_VERIFY_FLAGS_ALLOW_VERIFICATION_ERROR` 继续验证并返回错误状态（[`libavb AVB README`](https://android.googlesource.com/platform/external/avb/+/android11-release/README.md)、[`avb_slot_verify.h`](https://android.googlesource.com/platform/external/avb/+/master/libavb/avb_slot_verify.h)）。AOSP 文档规定 bootloader 通过 cmdline 或 bootconfig 把 `verifiedbootstate` 传给 Android，unlocked 对应 orange；veritymode 是独立的 dm-verity 错误处置参数（[Android boot flow](https://source.android.com/docs/security/features/verifiedboot/boot-flow)）。目标 OPPO 分支是否完全使用上游逻辑仍需运行时确认。

## 5. 证据索引与限制

| 输入 | SHA-256 | 行/范围与用途 |
|---|---|---|
| `review-ufs-avb-20261130/report.md` | `c2488597d879cae688c8d0d159ef4bec1ac54529019815db7328ca98e2552e73` | `:103-115` 冲突摘要；`:81-101` ramdisk fstab 与 oplus key 风险；`:20-48` 归档与文件哈希。 |
| `review-ufs-avb-20261130/E1-PARTNAME-RESULT.md` | `bd74acb0852c74031e6b7c844e21b84b5c548ecbfe93f1035ab7db1ad3428f11` | `:40-53` sde16/17/18 名称；`:68-80` 映射已确认、内容仍未知、候选 init 缺 fs_mgr。 |
| `boot-unpack/ramdisk` | `9a1c9875e9d90678be053c5638713fbbd702324dec002694a87fc74de345631a` | gzip cpio 归档；归档目录含 fstab、oplus.fstab 与三把 GSI key，不含 vendor Oplus key。 |
| `track-a-firststage-20261130/evidence/fstab.qcom` | `00fd600f86112220346fbb3b68002143aba752e24f60c2abf0e987337fb395d6` | `:38-47` system/vendor/odm AVB flags；`:82` metadata first_stage_mount。字节哈希与 ramdisk 提取的 fstab 一致。 |
| `track-a-firststage-20261130/evidence/oplus.fstab` | `e971c3c2ca930d39398b3caf3748720451e81af8666458360878a0964d3c9c57` | `:4-5,8-27` odm/my_* 的 `avb_keys=/vendor/etc/oplus_avb.pubkey`。 |
| `android-firststage-inputs-20261130/meta/stock-getprop.txt` | `cdb47baed98af4edbfddc44c89acb80fd17b06ea626a434cb1a56de3c9df9c40` | `:1038,1065-1071` locked/green/enforcing 快照。 |
| `exp-boot1/device-logs/usbfix-msm-dwc3-ufs-clockfix-20261130/proc-boot_dmesg-post.raw` | `86c8171b14797292428306fa8001373fbc18f8860b1c496d0ce5738e42627740` | `:492-506` LK vbmeta mismatch / RPMB fields；`:924` kernel cmdline unlocked/orange。 |
| `phase2-ufs-clockfix-20261130/UFS-ENUM-PASS.md` | `1fa88b4442b162b9e324dcb336d9d37a3e5dffdc3e3c687db39fb86ec78fe5e5` | `:47-63,78-84` 只证实 UFS 枚举，AVB mount/switch_root 未验证。 |

**最后 200 字中文总结：**本次 clockfix 启动的 bootloader/RPMB 与传给内核的 cmdline 指向 unlocked/orange；14:38 getprop 是另一启动快照。候选自制 init 未运行 Android fs_mgr，因此本次没有 first-stage AVB 验证结论。E1 仅确认 sde16/17/18 分区名；须只读检查 AVB0、签名链、descriptor、key 与同次启动 rollback 值。先验证并挂载 vendor，再读取 Oplus key 验证 odm/my_*；顺序未证实或 key 不可读即停止，不关闭 verity/SELinux。

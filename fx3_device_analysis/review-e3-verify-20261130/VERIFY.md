# E3 AVB/LP 结论独立复核报告（review-e3-verify-20261130）

日期：2026-11-30
复核对象：`phase2-ufs-e4-backup-20261130/E3-AVB-BACKUP.md`（含 REBUILD.md 注记）
输入（只读）：`phase2-ufs-e4-backup-20261130/` 下 metadata.img、super-lp-first8MiB.img、
vbmeta.img、vbmeta_system.img、vbmeta_vendor.img、boot.img、dtbo.img
工具：自研 `verify.py`（纯 Python stdlib，从原始字节独立重算全部结构）；
交叉对照 `avbtool 1.2.0`（prebuilts/kernel-build-tools/linux-x86/bin/avbtool）、
`dumpe2fs 1.47.2`、`sha256sum`。
约束遵守：无设备、无构建、无 git；未修改备份目录任何字节；全部输出写于本目录。

## 0. 总评

- 备份完整性：`sha256sum -c SHA256SUMS` 7/7 OK（[sha256sum-check.txt](sha256sum-check.txt)）。
- **E3 报告绝大多数数值判定 PASS**：三个 vbmeta 的 flags/算法/rollback、存/算哈希前缀、
  chain descriptor 全部字段、公钥 SHA1、链身份；boot footer 与内嵌 vbmeta 有效性、
  hash descriptor 与实际数据不匹配；dtbo 无 AVB 且表头/entry 数值；metadata ext4 全部字段；
  super LP 的 magic/版本/表大小/13 个分区字节表（逐字节全对）/块设备容量。
- **2 处 FAIL（不可复现的"checksum OK"声明）**：
  geometry 与 LP metadata 的 checksum 在任何可构造的 CRC32/CRC32C 约定下都不成立
  （geometry checksum 字段为全零；metadata 两个候选字段与所有计算值不符）。
  结构本身自洽有效，但报告不应以 "checksum OK" 作为依据。
- **1 处核心 CORRECTION（签名判定）**：报告写 "签名/哈希失效"。重算证明
  **存储签名并未失效**——它是对 *改动前（flags=0）内容* 的有效 OEM 签名；
  三个 vbmeta 的唯一改动是 header 内 flags 字段 0→3 的就地篡改（未重签）。
  该发现把结论从 "签名坏了" 修正为 "内容被就地改、签名仍是原始的"，
  且能反证 stock 出厂时 verification/hashtree 是开启的（flags=0）。
- 其余 CORRECTION：LP 实际有 **2 个 group**（default + qti_dynamic_partitions），不是 1 个；
  顶层 vbmeta 的 security_patch property descriptor 出现 **两次**；
  "LP 容量 > hashtree image_size" 仅对 system/product 成立，system_ext/vendor 相反。
- 未发现针对 fs_mgr 行为的无证据断言：报告相关表述均已用 "可能/仍需实机确认" 限定。

## 1. 逐项判定表

判定符号：PASS=独立重算一致；FAIL=重算不成立；CORRECTION=结论方向对但需修正表述/补充；
INF=推断类（按其措辞限定评估）；N/A=非镜像可验证项（已核对旁证）。

### 1.1 §1 备份清单

| 报告内容 | 重算结果 | 判定 |
|---|---|---|
| 7 个镜像 + SHA256SUMS 全 OK | `sha256sum -c` 7/7 OK | PASS |
| boot 96 MiB / dtbo 24 MiB / metadata 16 MiB / super 前 8 MiB / vbmeta×3 64 KiB | 文件长度 100663296 / 25165824 / 16777216 / 8388608 / 65536×3 全部吻合 | PASS |
| 分区设备节点 sda7/sda10/sde16-19 | 与 manifest.tsv 一致；镜像本身无法反推节点名 | N/A |
| stock ramdisk 哈希 `9a1c9875…345631a`（boot-unpack/ramdisk，gzip/newc，解压后 2,285,568 B） | `sha256sum boot-unpack/ramdisk` = `9a1c9875e9d90678be053c5638713fbbd702324dec002694a87fc74de345631a`；`gzip -dc` 后恰为 2,285,568 B（哈希指压缩文件本身） | PASS |

### 1.2 §2.1 三个 vbmeta 的 AVB 状态

重算的完整 header 字段（大端，256 B header，偏移按规范）：

| 字段 | vbmeta | vbmeta_system | vbmeta_vendor |
|---|---|---|---|
| magic | `AVB0` ✓ | `AVB0` ✓ | `AVB0` ✓ |
| required_libavb (maj.min) | 1.0 | 1.0 | 1.0 |
| auth_block / aux_block | 576 / 4800 | 320 / 2880 | 320 / 1344 |
| algorithm | 2 = SHA256_RSA4096 | 1 = SHA256_RSA2048 | 1 = SHA256_RSA2048 |
| hash off/size | 0 / 32 | 0 / 32 | 0 / 32 |
| signature off/size | 32 / 512 | 32 / 256 | 32 / 256 |
| public_key off/size | 3768 / 1032 | 2352 / 520 | 808 / 520 |
| descriptors off/size | 0 / 3768 | 0 / 2352 | 0 / 808 |
| rollback_index | 0 | 1782864000 | 1782864000 |
| **flags**（offset 120） | **3** | **3** | **3** |
| rollback_index_location | 0 | 0 | 0 |
| release | avbtool 1.1.0 | avbtool 1.1.0 | avbtool 1.1.0 |

哈希与签名重算（完整值；报告只给了前缀，逐字符一致）：

| 项 | vbmeta | vbmeta_system | vbmeta_vendor |
|---|---|---|---|
| 存储 hash | `7e0832e30959679b5b6552d1ebf1eb7676b7fc4d9670d7626c2742f6a09c0922` | `3e2f76aa9784627402135dfc1cbb7b1482f73181385097f1849256bfa93e6a91` | `e73ca6db017b50644adf177b3ca521e502d2d92a6fee48d047b3f0697c75755e` |
| SHA256(当前 header‖aux) | `4444b342a741b85becd68fbd73bd4f77b6dc82faa55e43e6aae1270158eccf3e` | `e7135688d18182a362592686aac2fe39efb5ac8f2090440d7e209fb2ffd63cc4` | `2525f4d2b69b9a5535c890469c0c0271322d3a80ef6209ca5ef3860776304034` |
| 与存储一致？ | 否 | 否 | 否 |
| RSA 签名 over 存储 hash（用内嵌公钥） | **有效** | **有效** | **有效** |
| SHA256(header flags=0 ‖ aux) == 存储 hash？ | **是** | **是** | **是** |
| RSA 签名 over flags=0 内容？ | **有效** | **有效** | **有效** |

| 报告内容 | 重算结果 | 判定 |
|---|---|---|
| "avbtool info_image 均报告 Flags: 3" | header 偏移 120 独立读出 flags=3 ×3 | PASS |
| §2.1 表：算法/rollback/存储与重算哈希前缀 | 6 个前缀逐一吻合（`7e0832e3…/4444b342…`、`3e2f76aa…/e7135688…`、`e73ca6db…/2525f4d2…`） | PASS |
| 表头标注"前 8 字节" | 所列为 8 个 hex 字符 = 4 字节 | 措辞 CORRECTION（不影响数值） |
| **"签名/哈希失效"** | 存储签名对存储 hash **RSA 验证通过**；且把 header flags 改回 0 后 SHA256(header‖aux) **等于存储 hash**，签名对该内容同样**通过**。即：签名未失效，唯一改动是 flags 0→3 的就地篡改，auth 块是 OEM 原始签名 | **CORRECTION（核心）** |
| "三个 vbmeta 分区已被改过（典型目的是关 verification/hashtree），且没有重新签名" | 改动定位到 header 偏移 120 的 u32（0→3）；未重签（存储签名仍验证原内容） | PASS |
| "对已解锁刷过第三方内核/ROM 的设备是预期基线，不是新故障；不修改 vbmeta" | 与重算状态自洽；flags=0 可复现证明 stock 出厂时 verification/hashtree 是开启的 | PASS |
| chain `boot` loc 4 key `1a386384…`；`dtbo` loc 3 key `1a386384…`；`vbmeta_system` loc 2 key `1a130f9a…`；`vbmeta_vendor` loc 5 key `1a130f9a…` | 4 个 chain descriptor（tag 4）逐字段吻合：`1a38638478d682b11e32cdb80c6a78b6eacbce91`（1032 B blob）×2、`1a130f9ac8720d5c66e8b62c92505173633166f6`（520 B blob）×2 | PASS |
| `com.android.build.boot.os_version=12`、`security_patch=2026-07-01` | 两值吻合；但 security_patch descriptor 在顶层 vbmeta 出现 **2 次**（vbmeta_system/vendor 内亦有同型重复），报告只列 1 次 | PASS + 补充 CORRECTION |
| 顶层公钥 SHA1 `1a386384…`；system/vendor 公钥 SHA1 `1a130f9a…` | 独立对 1032/520 B blob 计算 SHA1，逐字节吻合。blob 格式 `num_bits|n0inv|n|rr`（无独立 e 字段，e=65537；n0inv 与 R²mod n 自检均通过） | PASS |
| "chain key 哈希与子 vbmeta 内嵌公钥一致，链的身份关系自洽，但子 vbmeta 自身签名已失效" | 链身份 PASS（boot/dtbo 的 chain key = 顶层公钥 = boot 内嵌 vbmeta 公钥，均为 `1a386384…`；system/vendor 的 chain key = 各自内嵌公钥 `1a130f9a…`）；"子签名已失效"须按上表 CORRECTION 修正表述 | PASS + CORRECTION |

### 1.3 §2.2 boot

| 报告内容 | 重算结果 | 判定 |
|---|---|---|
| boot.img 末尾有效 AVB footer | footer @100,663,232（=96 MiB−64）：magic `AVBf`，版本 1.0 | PASS |
| `original_image_size=73,822,208`；`vbmeta_offset=73,822,208`，`vbmeta_size=2,432` | u64（footer 偏移 12/20/28）逐一吻合 | PASS |
| 内嵌 vbmeta：SHA256_RSA4096，flags=0，rollback=0，key `1a386384…` | 全部吻合（内嵌公钥 SHA1 = `1a386384…`，与顶层/chain 同 key） | PASS |
| "存储 hash 与重算 hash 一致，签名验证通过" | 存=算=`79036dfdf2af5a5120b9b15997f639d99fa38b10c73a250971485344f1c73d0b`；RSA over 存储 hash 与 over 重算 hash 均**通过**（auth 块是未经改动的 OEM 原始签名） | PASS |
| Hash descriptor `Image Size: 80,928,768`，`Digest: 621ad39a…` | 吻合（完整 digest `621ad39a14795a36f054f18ea985e1f8f2ac4d92fdb64a3807fbb0881b756b3d`，salt `200532c543530e893aa7dda69a78df1a`，分区名 boot） | PASS |
| "avbtool verify_image 明确报告 `sha256 digest of boot.img does not match digest in descriptor`" | 复现：该行 + "vbmeta: Successfully verified footer and SHA256_RSA4096 vbmeta struct in boot.img"，exit 1（[avbtool-verify.txt](avbtool-verify.txt)） | PASS |
| "当前 boot 分区内容不是该 descriptor 签名时的那份 boot 数据" | 实测 `SHA256(boot[0:80,928,768])`=`4501fafc2e74f5a22792b032205bec4deca0b87704b06635149a2647fea81635`、加盐 `SHA256(salt‖…)`=`ddb188a59837a705b98a216c2f11ea87f50a9f86abb5f419928cf32fe82f0946`，均 ≠ digest；当前数据区 `SHA256(boot[0:73,822,208])`=`264924d9…bb666` 亦不匹配。补充：descriptor image_size(80,928,768) > footer original_image_size(73,822,208)，两者内部不自洽——footer 是按当前(较小)镜像重写的，而 vbmeta blob 是 stock 原件；全 96 MiB 扫描仅 1 处 `AVB0`（@73,822,208）与 1 处 `AVBf`（@100,663,232），无陈旧副本 | PASS |
| "bootloader 记录的 `vbmeta: HASH_MISMATCH` 与此一致" | 该行存在于此前阶段证据 `exp-boot1/device-logs/boot_dmesg-current.txt:500`（`avb_slot_verify.c:612`），与离线重算方向一致；本行属设备日志，非镜像可复算 | N/A（旁证一致） |

### 1.4 §2.3 dtbo

| 报告内容 | 重算结果 | 判定 |
|---|---|---|
| "24 MiB 内搜索不到任何 `AVBf`" | 全文件扫描：`AVBf` 0 处、`AVB0` 0 处；表后 24,507,938 字节**全零**（含尾部 64 B） | PASS |
| `magic=0xd7b7ab1e total=657886 header=32 entry=32 count=1` | 大端逐字段吻合（含 `entries_off=32, page=4096, version=0`） | PASS |
| `entry: dt_size=657822 dt_offset=64 id=0 rev=0` | 吻合；32+32+657,822=657,886 恰为 total；@64 处有合法 dtb magic `0xd00dfeed` | PASS |
| "顶层 vbmeta 有 dtbo chain；verification 开启则该项失败；当前 flags=3 不会被强制" | chain dtbo 存在（loc 3）已证；后半句为按 AVB 语义的推断，措辞无过度声明 | INF（一致） |

### 1.5 §2.4 对 E4 的含义

| 报告内容 | 评估 | 判定 |
|---|---|---|
| "当前设备是 unlocked + verification/hashtree disabled 的既有基线；本次只读" | flags=3 与就地篡改已证；"unlocked" 依赖此前的设备日志（lock_state:0），镜像本身只能证 verification-disabled | PASS（含旁证） |
| "不能把 E4 的'能挂载'写成'AVB 验证通过'" | 与重算一致（boot 数据 ≠ 签名 digest），该自我限定正确且必要 | PASS |
| "stock Android 能在同一组 vbmeta 上启动 → stock init/fs_mgr 有容忍路径；仍需实机确认" | 属推断；已用"可能/预期/仍需实机确认"限定；此前 stock 日志（HASH_MISMATCH 后仍全部挂载）在 track-a-firststage-20261130 留有证据 | INF（措辞合格） |
| "不写 vbmeta、不改 verity、不关 SELinux；E4 只换 ramdisk 内容" | 与本次复核的"签名仍为 OEM 原件、不应回写"结论一致 | PASS |

### 1.6 §3 metadata

| 报告内容 | 重算结果 | 判定 |
|---|---|---|
| dumpe2fs 引用块（volume `<none>`、Last mounted on `/metadata`、UUID `b42ea716-f1ce-42f8-80fd-5aa0f78567a8`、magic 0xEF53、state clean、Block count 4096、Block size 4096、Mount count 797） | 用 dumpe2fs 1.47.2 复现逐字一致（[dumpe2fs-metadata.txt](dumpe2fs-metadata.txt)）；并从原始超块独立重算：`53ef` @绝对 1080、s_state=1、s_mnt_count=797、s_log_block_size=2→4096、s_blocks_count=4096、UUID 字节吻合、卷名为空 | PASS |
| "ext4 magic 53ef at 绝对 offset 1080" | 原始字节 `53 ef` @1080 ✓（"Last mounted on"来自超块偏移 136 的 `s_last_mounted`，原始串 `/metadata` @1160） | PASS |
| "fstab.qcom 的 /metadata 带 check,formattable,first_stage_mount" | `android-firststage-inputs-20261130/meta/fstab.qcom:82`：`wait,check,formattable,first_stage_mount` | PASS |
| "stock init 可能运行 e2fsck 并写 metadata" | 已用"可能"限定；fstab 标志位使其成立性充分，无行为断言越界 | INF（措辞合格） |

### 1.7 §4 super LP

geometry（主 @4096 与备份 @8192 同值）：

| 字段 | 重算值 |
|---|---|
| magic（LE） | `0x616c4467` ✓ |
| struct_size | 52 ✓ |
| 偏移 8..40 | 32 字节随机区（SHA256 `fc2f3c202b500ea23c4d7be262a6ea1c6a0eaca16405541c65ba49e1c211a998`，OPPO 变体特征） |
| metadata_max_size / slot_count / logical_block_size | 65536 / 2 / 4096 ✓✓✓ |

metadata slot0 @12288：magic `0x414c5030` ✓、version 10.0 ✓、header_size 128 ✓、
tables_size 1196（@0x2C）✓；4 组表描述符位于 header 偏移 0x50：partitions(0,13,52)、
extents(676,15,24)、groups(1036,2,48)、block_devices(1132,1,64)，严格连续且 1132+64=1196。
分区表 13 项、extent 15 项、extent 无重叠、最大 extent 结束字节 10,667,675,648 ≤ 块设备 11,190,403,072。
header 偏移 0x10..0x2B 与 0x30..0x4F 为不透明字节（用 geometry 随机区做 32 种旋转 XOR 亦解不出标准 AOSP 字段）。

| 报告内容 | 重算结果 | 判定 |
|---|---|---|
| geometry magic/struct 52/max/slots/lbs | 全部吻合 | PASS |
| **"geometry checksum OK"** | checksum 字段（偏移 508）为**全零**；CRC32[0:508]=`807647dc`；crc32/crc32c × 多种子区间 × 512 B 内全部 4 字节窗口搜索均无匹配 | **FAIL** |
| primary metadata magic/version/header 128/tables 1196 | 吻合 | PASS |
| **"header/table checksum 均 OK"** | 候选字段 @0x0C=`63236395`、@0x28=`7675923c` 与 CRC32(tables)=`ac29d4aa`、CRC32C=`58aa7bdf`、CRC32(header[0:0x2C])=`6203a5ad` 等全部不符；全 slot 65536 B 窗口搜索亦无任何匹配 | **FAIL** |
| （补救性说明） | metadata **内容**自洽有效：4 组 {offset,count,size} 描述符严格求和等于 tables_size、名称 ASCII、extent 无重叠且在设备范围内、slot1 亦然——结构可用，但 "checksum OK" 不可作为依据 | CORRECTION |
| "13 个 logical partition" 及 13 行字节表 | 13 个分区自 extent 求和的字节数与报告 13 行**逐字节全对**（system 1,106,223,104 … odm 1,261,981,696） | PASS |
| "1 个 group `qti_dynamic_partitions`（max 11,190,403,072 B）" | 实际 **2 个 group**：`default`（max 0）+ `qti_dynamic_partitions`（max 11,190,403,072 ✓，13 个分区全在其中）；max 值本身正确 | CORRECTION |
| "1 个 block device `super`（size 11,190,403,072 B）" | count=1，slot 名 `super`，size u64=11,190,403,072（另 first_sector=2048、alignment=524,288、alignment_offset=491,520） | PASS |
| "与 fstab.qcom / oplus.fstab 的 logical 名称一致" | fstab.qcom：13 个 LP 名称全部以 logical 出现 ✓；另注：fstab 还有 my_company/my_preload 两个 logical 名在本 LP 表中**无**分区；oplus.fstab 本地证据目录未见，该半句不可本地验证 | PASS（oplus.fstab 部分 N/A） |
| "`system` 的 LP 容量大于 vbmeta_system hashtree 的 image_size（扩容/重用；flags=3 下不构成 first-stage 阻塞）" | 对 system 成立：LP 1,106,223,104 > descriptor 821,641,216 ✓；但关系不均匀：product 194,502,656 ≫ 4,997,120（大）；**system_ext 1,038,856,192 < 1,140,670,464；vendor 374,333,440 < 403,673,088（LP 反而小于 descriptor）**。"扩容/重用"不能推广到全部分区 | PASS（单点）+ CORRECTION（推广） |
| （报告未提）slot1 @77824 | 同样有效的另一套布局：13 分区/13 extents、尺寸不同（如 system 1,019,695,104、my_stock 4,374,589,440），同 2 groups、同块设备——属两 slot 正常差异，建议补充记录 | 补充 |

vbmeta_system / vbmeta_vendor hashtree descriptor 重算值（供上表比对）：
product 4,997,120（tree 45,056）、system 821,641,216（tree 6,479,872）、
system_ext 1,140,670,464（tree 8,986,624）；vendor 403,673,088（tree 3,186,688）。

### 1.8 §5 结论 与 REBUILD.md

| 报告内容 | 评估 | 判定 |
|---|---|---|
| "E2/E3 magic 探测闭环；E3 有完整 header/descriptor/key 链/rollback" | 本次独立解析全部结构成功，佐证"完整" | PASS |
| "AVB 链的密码学校验在当前设备上本来就不成立（既有解锁基线）" | 效果层面成立（当前字节验不过）；成因层面须按 CORRECTION 精确化：签名是 OEM 原件、仅 flags 被就地改 | CORRECTION（表述） |
| "metadata 与 super LP 结构有效" | metadata 有效 ✓；LP 结构自洽 ✓，但不应引用 checksum（见 FAIL 两项） | PASS + CORRECTION（依据） |
| E4 三条操作约束 | 与复核结论一致，无异议 | PASS |
| REBUILD.md："avbtool verify_image 对三个 vbmeta 会报签名失败" | 复现：`Signature check failed for SHA256_RSA4096 vbmeta struct vbmeta.img`（system/vendor 同型，RSA2048）；注：avbtool 是对**当前**字节重算所以报失败，与本复核的"签名对原始内容有效"不矛盾 | PASS |
| REBUILD.md："不要通过改写 vbmeta 去修复" | 与发现一致：auth 块是 OEM 原件，改写只会破坏证据 | PASS |

## 2. 专项：过度声明检查（按任务要求）

1. **"signature invalid" 类表述**：报告 §2.1/§5 的 "签名/哈希失效""子 vbmeta 自身签名已失效"
   属于任务点名要查的过度声明。重算结果：存储 hash 与存储签名**都没有失效**——
   `RSA_verify(存储签名, 存储 hash, 内嵌公钥)` 三例全部通过；且唯一需要解释的
   差异是 header flags 字段 0→3。判定为 CORRECTION 而非 PASS。
   修正表述（建议 E3 采用）：
   > "三个 vbmeta 的 header 均被就地篡改：仅 flags 字段 0→3（偏移 120），auth 块
   > 仍为 OEM 原始签名（对 flags=0 内容 SHA256/RSA 全部验证通过）。因此 stock 出厂
   > 状态 verification/hashtree 是开启的；flags=3 为事后编辑。当前字节无法通过
   > avbtool/libavb 校验，效果等同于 verification/hashtree 被关闭。不改写 vbmeta。"
2. **hash mismatch vs RSA 验证的区分**：已分开报告三行：`SHA256(当前)≠存储`、
   `RSA(存储签名,存储hash)=有效`、`RSA(存储签名,flags=0 重构内容)=有效`。
3. **fs_mgr 行为**：E3 报告未做无来源的 fs_mgr 断言；"stock init 可能运行 e2fsck 并写
   metadata" 有 "可能" 限定，且 fstab.qcom 的 `check,formattable,first_stage_mount`
   已逐字核实；§2.4 的 stock 容忍路径标注 "仍需实机确认"。判定：无越界。
4. **"checksum OK"**：两处不可复现（FAIL）。建议 E3 改为：
   > "geometry/metadata 的 checksum 字段为 OPPO 变体格式（含 32 字节随机区/不透明区），
   > 无法用标准 CRC32 约定复现，不以 checksum 作为有效性依据；有效性以结构自洽
   > （描述符求和、名称、extent 无重叠、分区表与 fstab 一致）论证。"
5. 其余措辞（"典型目的就是关闭 verification/hashtree"）由 flags=0→3 的证据升级为
   **可证事实**，不再是推测。

## 3. 附加发现（报告未含，供 E3/E4 参考）

- 公钥 blob 为 `num_bits(4)|n0inv(4)|n|rr` 共 1032 B（RSA4096）/520 B（RSA2048），
  不含独立 exponent 字段；e=65537（由 RSA 验证成功反证），n0inv 与 rr=R²mod n 自检通过。
- 顶层及各子 vbmeta 的 property descriptor 中 security_patch 均重复出现两次
  （构建工具重复写入，无实质影响）；另存在
  `com.android.build.boot.fingerprint=qti/kona/kona:12/UKQ1.230924.001/1783665270043:user/release-keys`。
- vbmeta_system 内还有 `oplus_custom_images` 属性组：os_version=11、security_patch=2020-10-05
  （旧 OPPO 基镜像遗留，仅记录）。
- boot.img 首部 `ANDROID!` magic 正常；96 MiB 内仅一处 AVB0/一处 AVBf，无残留旧 stock vbmeta。
- 三个 vbmeta 的 rollback 1782864000 = 2026-07-01 UTC epoch，与 security_patch 日期一致。
- `*.img.struct` 三个文件分别是各 vbmeta.img 的 header+auth+aux 前缀原样拷贝
  （5632/3456/1920 字节，`==` 前缀比对通过），非独立结构。

## 4. 方法与复现

- 独立解析器：[verify.py](verify.py)（本次实际执行的版本；结构布局全部按字节实测并用
  avbtool 输出逐字段交叉验证；descriptor 走查与 desc_size 严格闭合计数）。
  输出：[verify-output.json](verify-output.json)（全部重算字段与布尔判定）。
- avbtool 交叉：[avbtool-info.txt](avbtool-info.txt)、[avbtool-verify.txt](avbtool-verify.txt)。
- dumpe2fs：[dumpe2fs-metadata.txt](dumpe2fs-metadata.txt)。
- 哈希校验：[sha256sum-check.txt](sha256sum-check.txt)。
- LP checksum 尽调：crc32/crc32c × {geometry[0:508]、[0:52]、header[0:0x2C]、
  header[0:0x0C]、header 各子区间、tables[0:1196]、header+tables 全区间} ×
  两字节序 × 全窗口搜索；geometry 随机区 32 种旋转 XOR 解密尝试——均无匹配。
- 只读声明：备份目录 7 个镜像 SHA256 复验后与采集时一致，本复核未产生任何写入。

## 5. 结论

E3 报告的事实性数值几乎全部可独立复算（含 13 个 LP 分区字节表逐字节一致、
boot/dtbo/metadata 全部结构字段、AVB header/descriptor/key 链全字段），
方向性结论（既有解锁基线、不动 vbmeta、E4 不得声称密码学验证通过）成立。
需要修正的是三点表述/依据：①"签名失效"应改为"flags 0→3 就地篡改、OEM 签名对原始
内容仍有效"（并可据此确认 stock 出厂 verification/hashtree 为开启状态）；
②LP "1 个 group" 应为 "2 个 group（default + qti_dynamic_partitions）"；
③"checksum 均 OK" 两处删除或改为"以结构自洽论证有效性"（checksum 字段不可复现）。
"system LP 容量 > hashtree image_size" 成立但不可推广到 system_ext/vendor（两者相反）。

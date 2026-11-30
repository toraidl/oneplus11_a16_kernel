# E4 前只读备份与 E3 AVB/LP 解析（2026-11-30）

目录：`/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4-backup-20261130/`

性质：从 stock 4.19 root ADB 只读采集；未挂载、未格式化、未写任何设备分区。
镜像文件因体积被 `.gitignore` 排除，哈希固定在 `SHA256SUMS`，文本证据入库。

> **独立复核修正（2026-11-30）**：`review-e3-verify-20261130/VERIFY.md`
> 重算确认三个 vbmeta 的 **auth 签名是 OEM 原件**，唯一改动是 flags
> 0→3；此前“签名失效”的表述已在本文件修正。另：LP geometry/metadata
> 的 checksum 字段不可用标准 CRC32 复现，有效性改以结构自洽为准；
> LP 实际有 2 个 group，不是 1 个。

## 1. 备份清单

| 分区 | 设备节点 | 采集长度 | 说明 |
|---|---|---:|---|
| metadata | `/dev/block/sda7` | 16 MiB | 完整 |
| super LP 区 | `/dev/block/sda10` | 前 8 MiB | geometry + 两个 metadata slot 的前部 |
| vbmeta | `/dev/block/sde18` | 64 KiB | 完整分区 |
| vbmeta_system | `/dev/block/sde16` | 64 KiB | 完整分区 |
| vbmeta_vendor | `/dev/block/sde17` | 64 KiB | 完整分区 |
| boot | `/dev/block/sde11` | 96 MiB | 完整分区 |
| dtbo | `/dev/block/sde19` | 24 MiB | 完整分区 |

`sha256sum -c SHA256SUMS` 全部 OK。stock ramdisk 哈希：
`9a1c9875e9d90678be053c5638713fbbd702324dec002694a87fc74de345631a`
（`boot-unpack/ramdisk`，gzip/newc，解压后 2,285,568 B）。

## 2. AVB 结论（CONFIRMED）

### 2.1 三个 vbmeta 都是 flags=3：当前 hash 不匹配，auth 签名是 OEM 原件

`avbtool info_image` 均报告 `Flags: 3`（HASHTREE_DISABLED |
VERIFICATION_DISABLED）。但按 AVB 头重算
`SHA256(header || auxiliary)` 后，与 authentication block 中存储的 hash
全部不一致：

| 分区 | 算法 | rollback | 存储 hash（前 8 字节） | 重算 hash（前 8 字节） | 结论 |
|---|---|---:|---|---|---|
| vbmeta | SHA256_RSA4096 | 0 | `7e0832e3…` | `4444b342…` | flags 0→3 就地篡改；当前 hash 不匹配；auth 签名对 flags=0 内容有效 |
| vbmeta_system | SHA256_RSA2048 | 1782864000 | `3e2f76aa…` | `e7135688…` | 同上 |
| vbmeta_vendor | SHA256_RSA2048 | 1782864000 | `e73ca6db…` | `2525f4d2…` | 同上 |

独立复核（`review-e3-verify-20261130/VERIFY.md`）进一步定位到：三个
vbmeta 的唯一改动是 header 偏移 120 的 flags 字段 0→3；auth block 仍是
OEM 原始签名，对 flags=0 的 header‖aux 做 SHA256/RSA 验证均通过，且
`SHA256(header flags=0‖aux)` 正好等于存储 hash。因此准确表述是：
**flags 被就地改成 3、未重签；当前字节无法通过 avbtool/libavb 的 hash
校验，但签名块本身不是伪造的**。这也反证 stock 出厂时
verification/hashtree 是开启的。对一台已经解锁并刷过第三方内核/ROM
的设备而言，这是既有基线，不是新故障。**我们不修改 vbmeta。**

顶层 vbmeta 的 descriptor：

- chain `boot`，rollback index location 4，key SHA1 `1a386384…`
- chain `dtbo`，rollback index location 3，key SHA1 `1a386384…`
- chain `vbmeta_system`，location 2，key SHA1 `1a130f9a…`
- chain `vbmeta_vendor`，location 5，key SHA1 `1a130f9a…`
- `com.android.build.boot.os_version=12`
- `com.android.build.boot.security_patch=2026-07-01`

顶层公钥 SHA1 `1a38638478d682b11e32cdb80c6a78b6eacbce91`；
system/vendor 公钥 SHA1 `1a130f9ac8720d5c66e8b62c92505173633166f6`。
chain descriptor 中的 key 哈希与子 vbmeta 内嵌公钥一致，链的“身份”
关系自洽；子 vbmeta 的当前 header 因 flags 就地修改而无法通过自身 hash
校验，但 auth 签名块仍是 OEM 原件（对 flags=0 内容有效）。

### 2.2 boot 内嵌 vbmeta 有效，但 boot 数据与 hash descriptor 不符

`boot.img` 末尾有有效 AVB footer：

- `original_image_size=73,822,208`
- `vbmeta_offset=73,822,208`，`vbmeta_size=2,432`
- 内嵌 vbmeta：SHA256_RSA4096，flags=0，rollback=0，key `1a386384…`
- 内嵌 vbmeta 的存储 hash 与重算 hash 一致，签名验证通过
- Hash descriptor：`Image Size: 80,928,768`，
  `Digest: 621ad39a…`
- `avbtool verify_image --image boot.img` 明确报告
  `sha256 digest of boot.img does not match digest in descriptor`

即：boot 内嵌的 vbmeta 本身是有效签名的，但当前 boot 分区内容不是
该 descriptor 签名时的那份 boot 数据（与 Magisk/第三方 boot 修改一致）。
bootloader 记录的 `vbmeta: HASH_MISMATCH` 与此一致。

### 2.3 dtbo 没有 AVB footer

在 24 MiB `dtbo.img` 中搜索不到任何 `AVBf` footer。dtbo 表头有效：

```
magic=0xd7b7ab1e total=657886 header=32 entry=32 count=1
entry: dt_size=657822 dt_offset=64 id=0 rev=0
```

顶层 vbmeta 有 `dtbo` chain descriptor，但 dtbo 分区没有 AVB 元数据；
若 verification 开启，该项会失败。当前 flags=3，所以不会被强制。

### 2.4 对 E4 的含义

- 当前设备是 **unlocked + verification/hashtree disabled** 的既有基线；
  本次备份只是读取，没有进一步关闭任何校验。
- 不能把 E4 的“能挂载”写成“AVB 验证通过”。准确表述是：
  “在该设备既有的 flags=3/已解锁基线下，stock first-stage 的 AVB 路径
  被跳过或容忍；我们观察的是 mount/switch_root，而不是密码学验证。”
- stock Android 本身能在同一组 vbmeta 上启动，说明 stock init/fs_mgr
  对当前状态有容忍路径；E4 沿用同一 ramdisk/init，预期行为一致，但仍需
  实机确认。
- 不写 vbmeta、不改 verity、不关 SELinux；E4 只换 ramdisk 内容。

## 3. metadata（CONFIRMED）

`dumpe2fs -h metadata.img`：

```
Filesystem volume name:   <none>
Last mounted on:          /metadata
Filesystem UUID:          b42ea716-f1ce-42f8-80fd-5aa0f78567a8
Filesystem magic number:  0xEF53
Filesystem state:         clean
Block count:              4096
Block size:               4096
Mount count:              797
```

- ext4 magic `53ef` at absolute offset 1080，与 E2 探测一致。
- `fstab.qcom` 的 `/metadata` 带 `check,formattable,first_stage_mount`；
  stock init 可能运行 e2fsck 并写 metadata。该备份用于失败后取证，
  **不用于回写**（遵守“不写 metadata”的约束）。
- 若 E4 需要绝对只读的 metadata，必须另做单变量 fstab/包装器实验，
  不能声称是 stock fstab。

## 4. super LP metadata（CONFIRMED）

`super` 前 8 MiB：

- geometry @4096：magic `0x616c4467`，struct 52，
  `metadata_max_size=65536`，`metadata_slot_count=2`，
  `logical_block_size=4096`。geometry 的 checksum 字段为全零/OPPO
  变体格式，无法用标准 CRC32 复现；有效性以结构字段和后续 metadata
  表自洽为准，不再声称 “checksum OK”。
- primary metadata @12288：magic `0x414c5030`，version 10.0，
  header_size 128，tables_size 1196。header/table 的 checksum 字段是
  OPPO 变体/不可复现，不能作为有效性依据；4 组表描述符
  partitions(0,13,52)、extents(676,15,24)、groups(1036,2,48)、
  block_devices(1132,1,64) 严格连续且求和等于 tables_size。
- 13 个 logical partition，2 个 group：`default`（max 0）+
  `qti_dynamic_partitions`（max 11,190,403,072 B）
  （max 11,190,403,072 B），1 个 block device `super`
  （size 11,190,403,072 B）。

| partition | bytes |
|---|---:|
| system | 1,106,223,104 |
| vendor | 374,333,440 |
| product | 194,502,656 |
| system_ext | 1,038,856,192 |
| my_product | 705,605,632 |
| my_bigball | 16,384 |
| my_carrier | 8,192 |
| my_heytap | 4,096 |
| my_manifest | 585,728 |
| my_region | 7,909,376 |
| my_stock | 5,011,189,760 |
| my_engineering | 12,288 |
| odm | 1,261,981,696 |

这与 `fstab.qcom` 的 logical 名称一致（`oplus.fstab` 本地证据目录未
单独保留，该半句不作本地断言）。`system`（1,106,223,104）和
`product`（194,502,656）的 LP 容量大于对应 hashtree descriptor 的
image_size；但 `system_ext`（1,038,856,192 < 1,140,670,464）和
`vendor`（374,333,440 < 403,673,088）相反，不能把“扩容/重用”推广到
全部分区。在 flags=3 下均不构成 first-stage 阻塞。

## 5. 结论

- E2/E3 的只读 magic 探测已闭环；E3 现在有完整的 vbmeta header /
  descriptor / key 链 / rollback 值。
- 当前 vbmeta 字节因 flags 0→3 无法通过 hash 校验；但 auth 签名块
  仍是 OEM 原件，对 flags=0 内容有效。准确说法是“当前字节验不过”，
  不是“签名被伪造”。这不是 E4 引入的，也不应通过修改 vbmeta 去
  “修复”。
- metadata 与 super LP 结构有效；E4 可以做 stock ramdisk + 49 模块
  （排除自制 `fx3kmsg.ko`）的 first-stage 实验，但必须：
  1. 不写 vbmeta/super/metadata；
  2. 观察 stock init 的 module load、metadata mount、logical partition
     creation、AVB 跳过路径和 switch_root；
  3. 失败时用 pstore/panic 证据或 stock 恢复，不靠回写 metadata。

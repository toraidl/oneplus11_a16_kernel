# oplusreserve5 所有权与几何审查报告（E4f `[62,64) MiB`）

日期：2026-11-30  
审查类型：**只读离线审查**。本报告编写过程中没有运行 adb/fastboot，没有启动、刷写或挂载设备分区，没有构建，也没有执行 Git 写操作。

## 0. 最终结论

| 审查项 | 判定 | 结论 |
|---|---|---|
| 已知 OPLUS/UEFI/kernel_log 几何 | **PASS** | donor 5.15 与 stock 4.19 writer 的常量、槽公式和 2 MiB 上限一致；已知 kernel_log 写区结束于 `0x1401000`（20 MiB + 4 KiB），不接触 `[62,64) MiB`。 |
| E4f 实验区对齐与尺寸 | **PASS** | `0x03e00000`（62 MiB）按 4 KiB 对齐，长度 `0x00200000`（2 MiB），结束正好为分区末尾 `0x04000000`（64 MiB）。E4f 当前格式为 1 个头块 + 511 个数据块，总计 512×4096 = 2 MiB。 |
| preimage 几何/旧尾区归因 | **PASS** | preimage 大小和 SHA256 匹配；八个槽均验证为 stock 4.19 记录。62 MiB 头块全零；63 MiB 的 394 个非零字节是既往 `init_resv.c` 实验遗留文本，不是 OPLUS writer 数据。 |
| “尾区由所有 OPLUS/userspace/UEFI 组件正式保留” | **FAIL / 未证实** | 本地源码只证明了两个 kernel writer 的写入边界；没有完整专有 XBL/UEFI/Android userspace 源码可枚举所有潜在写者。强负证据是：在当前 bootcount 1643–1650 的样本中，`0x1401000–0x3dfffff` 全零，尾区唯一非零内容是已知旧实验。 |
| strict“只有 `[62,64) MiB` 可变”验收若经由 stock Android/recovery 后取 postimage | **FAIL / 不可满足** | stock 系统每次正常启动都会由 OPLUS kernel_log writer 更新 `0x400000` header 和一个 2 MiB slot；这些变化在尾区之外。若实验后必须 boot stock/recovery 才能读盘，严格 byte-diff 必然失败，不能把这种 postimage 当作验收通过或失败原因不明的证据。 |
| 是否允许使用 `[62,64) MiB` | **有条件 GO** | 可以使用且建议保持 `[0x03e00000,0x04000000)` / 2 MiB，不改到 63 MiB、不扩大。前提是 postimage 必须由“不含 OPLUS reserve5 writer 的只读 harvest 环境”或仍在 E4f 环境内的 shell 取得，并用本报告的 hash/diff/parser 证据验收。若目前只有 stock Android/recovery 取盘路径，则本次实验按该严格验收标准为 **NO-GO**。 |

简言之：**几何和现有证据支持 `[62,64) MiB`；独占所有权不能被完全证明；真正的阻断点是 postimage 获取路径不能引入 stock writer 的区外写入。**

---

## 1. 输入与证据边界

### 1.1 冻结 preimage

- 文件：`/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130/preimage/oplusreserve5-pre.img`
- 大小：`67,108,864` bytes = 64 MiB = `0x04000000`
- SHA256：`2f07fb4ead8ca0cddac32462885844c3a4815465c9ae1cdc8003502a6f5a4449`
- 本次复核 size/hash 与任务给定值一致；文件只读解析，未修改。

### 1.2 已读输入

- `reserve5-writer-offline/report.md`
- `reserve5-writer-offline/source/oplus_kmsg_wb.c`（donor 5.15）
- `reserve5-writer-offline/source/stock4.19-oplus_kmsg_wb.c`（stock 4.19）
- `exp-boot1/init_resv.c`
- `review-e4f-reserve5-20261130/DESIGN-REVIEW.md`
- `PROGRESS.md` 中 reserve5/stockresv1/modinit4/modinit5/E4f 历史
- 当前 E4f 源 `phase2-ufs-e4f-reserve5-20261130/source/init_e4f.c` 与 host 工具，仅用于核对实验格式/边界；本报告不审查其完整 PID1/exec/logger 设计。

辅助输出已保存在本审查目录：

- `preimage-analysis/report.md`：既有 reserve5 analyzer 对冻结 preimage 的只读解析结果；
- `preimage-e4f-parse/stdout.txt`：E4f tail parser 对 preimage 的负向解析结果（无 `FX3E4LG1` header）。

---

## 2. 已知 OPLUS / UEFI / kernel_log 精确布局

以下布局来自 donor 5.15 `oplus_kmsg_wb.c` 与 stock 4.19 `stock4.19-oplus_kmsg_wb.c` 的相同常量，并被 64 MiB preimage 直接验证。

### 2.1 分区级布局

所有 offset 均为分区相对字节 offset，区间为左闭右开：

| 区域 | hex range | 十进制/MiB range | 用途/证据 |
|---|---|---|---|
| UEFI 保留区 | `[0x00000000,0x00400000)` | `[0,4 MiB)` | 源码注释 “reserve 0~4Mb for uefi log thread use”；kernel writer 只从 offset 0 读取 UEFI header。preimage 中这 4 MiB 全零。 |
| kernel_log header block | `[0x00400000,0x00401000)` | `[4 MiB,4 MiB+4 KiB)` | `KERNEL_HEAD_OFFSET=4 MiB`，`HEADER_BLOCK=1`，reserved 4 KiB；实际 C header 写 40 bytes。 |
| slot 0 | `[0x00401000,0x00601000)` | 4 MiB+4 KiB 起 2 MiB | bootcount `% 8 == 0` |
| slot 1 | `[0x00601000,0x00801000)` | 2 MiB | bootcount `% 8 == 1` |
| slot 2 | `[0x00801000,0x00a01000)` | 2 MiB | bootcount `% 8 == 2` |
| slot 3 | `[0x00a01000,0x00c01000)` | 2 MiB | bootcount `% 8 == 3` |
| slot 4 | `[0x00c01000,0x00e01000)` | 2 MiB | bootcount `% 8 == 4` |
| slot 5 | `[0x00e01000,0x01001000)` | 2 MiB | bootcount `% 8 == 5` |
| slot 6 | `[0x01001000,0x01201000)` | 2 MiB | bootcount `% 8 == 6` |
| slot 7 | `[0x01201000,0x01401000)` | 2 MiB | bootcount `% 8 == 7` |
| 未证明归属的中空区 | `[0x01401000,0x03e00000)` | 20 MiB+4 KiB 到 62 MiB | preimage 全零；已知 kernel writer 不使用。 |
| E4f 实验尾区 | `[0x03e00000,0x04000000)` | `[62 MiB,64 MiB)` | 本次审查对象；preimage 中只有 63 MiB 旧实验块非零。 |

### 2.2 header 与 slot 公式

源码常量：

```text
WB_BLOCK_SIZE      = 4096
UEFI_HEAD_OFFSET   = 0
HEADER_BLOCK       = 1
KERNEL_HEAD_OFFSET = 4 MiB
PER_LOG_BLOCKS     = 512        # 512 * 4096 = 2 MiB
MAX_LOG_NUM        = 8
```

writer 在 `init_header()` 后使用：

```text
slot = bootcount % 8
slot_start(slot)
  = 4 MiB + (1 + slot * 512) * 4096
  = 0x00401000 + slot * 0x00200000
```

slot 最大写范围为：

```text
[slot_start, slot_start + 0x00200000)
```

因此 8 个 slot 的总范围为：

```text
[0x00401000, 0x01401000)
```

kernel header 本身只在 `0x400000` 写 `sizeof(struct kernel_log_thread_header)`；两版源码的该结构自然对齐大小均为 40 bytes。`write_block_cnt >= 512` 即退出，所以 kernel log writer 不会从 slot 7 溢出到 `0x1401000` 之后；即使 bootcount 无限增加，也只通过 `% 8` 回绕到既有 8 个 slot。

### 2.3 UEFI header

两版 kernel writer 都只调用 `read_header(..., UEFI_HEAD_OFFSET=0)` 读取 UEFI header；它们不写 UEFI header。stock 4.19 结构没有 `retry_bootcount`，自然对齐大小 32 bytes；donor 5.15 增加 `retry_bootcount` 后为 40 bytes。donor 源只打印 `uefi_head.bootcount`，没有用 `retry_bootcount` 选择写 offset。preimage 的整个 `[0,4 MiB)` 均为零，所以当前没有可见 UEFI 内容。

### 2.4 preimage 中的 kernel header

`0x400000` 的 40-byte header 解析为：

```text
bootcount       = 1650 (0x672)
magic           = "PHOENIX2.0"
is_monitoring   = 0x00
is_needfeedback = 0x78 ('x')
last_bootcount  = 0
nobootcount     = 1649 (0x671)
```

header block 的非零字节只在前 40 bytes 内；4 KiB block 其余部分为零。`1650 % 8 = 2`，与 slot 2 为最新记录一致。

---

## 3. preimage 逐区实测结果

### 3.1 区域 hash 与非零统计

| 区域 | SHA256 / 实测 |
|---|---|
| 全 64 MiB | `2f07fb4ead8ca0cddac32462885844c3a4815465c9ae1cdc8003502a6f5a4449` |
| `[0,4 MiB)` UEFI | SHA256 `bb9f8df61474d25e71fa00722318cd387396ca1736605e1248821cc0de3d3af8`；**0 个非零字节** |
| `[4 MiB,4 MiB+4 KiB)` kernel header block | SHA256 `8bfc2c488ba05a96e4eb6a87a26f5d5a1348bfd475c8ddf555c0d2a060d5bfe8`；15 个非零字节，全部位于 40-byte header 内 |
| `[4 MiB+4 KiB,20 MiB+4 KiB)` 8 slots | SHA256 `fbf565df4ababcaa867547850ff52b4499e899807d72986a447d3f18694d38cf`；存在 stock 4.19 日志 |
| `[20 MiB+4 KiB,62 MiB)` | SHA256 `b0d4057b998e14073981b4e75548596c2cb74ec93c2d676822457b11b964c50d`；**0 个非零字节** |
| `[62 MiB,64 MiB)` E4f tail | SHA256 `fcc5aad4b059c54f7b5cbd9dbe182526b2a4febd2b6bcfc015b027a4a79c3628`；唯一非零 4 KiB block 在 63 MiB |
| `[62 MiB,62 MiB+4 KiB)` E4f header block | SHA256 `ad7facb2586fc6e966c004d7d1d16b024f5805ff7cb47c7a85dabd8b48892ca7`，与 4096 字节全零相同 |
| `[63 MiB,63 MiB+4 KiB)` old probe block | SHA256 `d3d9fb3915e5f1e4b335a68f8613eed98dc1743b6eb5cc5620e365fdc4b15797`；394 个非零字节，最后一个非零 byte 在绝对 offset `0x03f00189` |

`0x1401000` 之后整个分区中唯一的非零 4 KiB block 是 `0x03f00000`（63 MiB）。没有找到第二个 `PHOENIX2.0`，没有找到 `FX3E4LG1` 或 `FX3BLK01`。

### 3.2 八个 slot 的 chronology

reserve5 analyzer 验证该 preimage 的 geometry 为 `validated_from_size_and_all_slot_headers`。chronology 为：

| 物理 slot | bootcount | kernel release | 结论 |
|---:|---:|---|---|
| 3 | 1643 | `4.19.325-perf+` | stock |
| 4 | 1644 | `4.19.325-perf+` | stock |
| 5 | 1645 | `4.19.325-perf+` | stock |
| 6 | 1646 | `4.19.325-perf+` | stock |
| 7 | 1647 | `4.19.325-perf+` | stock |
| 0 | 1648 | `4.19.325-perf+` | stock |
| 1 | 1649 | `4.19.325-perf+` | stock |
| 2 | 1650 | `4.19.325-perf+` | stock / 最新 |

所有 slot 内 `Linux version` 均为 stock `4.19.325-perf+`；没有 5.15 记录。slot 内 late timeout/call trace 是否是 active/stale 需要 same-boot writer bound；本所有权审查不依赖这些字符串归因。

### 3.3 63 MiB 旧实验文本的确切归因

`0x03f00000` 起始内容是无 `_M5` 后缀的纯文本：

```text
FX3_515_RESERVE5_PROBE
MODPASS 0
 progress 0
 left 69
...
MODFINAL_UNLOADED
MODFAIL fx3_memmarker.ko -126
SDF17_MAJ 259
SDF17_MIN 1
MKNOD_RET 0
OPEN_SDF17 0
REPORT_LEN 363
PWRITE_RET 4096
```

`exp-boot1/init_resv.c` 明确用 `pwrite64(..., 4096, 63*1024*1024)` 写 4 KiB 报告；`PROGRESS.md` 的 stockresv1/modinit4/modinit5 历史进一步说明：

1. stock 4.19 控制实验曾在 63 MiB 写入该报告，证明 direct-write 路径当时可用；
2. modinit4 中相同文本是 pre 已存在的 stale stockresv1 数据；
3. modinit5 也没有写入 `_M5`，因此当前无 `_M5` 文本仍是 stockresv1 残留。

所以该文本**不是 OPLUS/UEFI/userspace 正常数据**，而是本项目旧实验遗留。它只能证明“63 MiB 曾被实验写穿并可读回”，不能证明尾区正式归属实验，也不能作为新一轮 E4f 成功证据。

---

## 4. 谁能写 reserve5，谁不能到达 62–64 MiB

### 4.1 源码已证实的 writer 边界

1. **stock 4.19 `oplus_kmsg_wb`**：查找 `PARTLABEL=oplusreserve5`，找不到时回退 `opporeserve5`；打开 flags 是 `FMODE_READ|FMODE_WRITE`，无 `FMODE_EXCL`。写 header 和 `%8` slot，边界同第 2 节。
2. **donor 5.15 `oplus_kmsg_wb`**：只查找 `PARTLABEL=oplusreserve5`，要求 `FMODE_READ|FMODE_WRITE|FMODE_EXCL`。写 header 和 `%8` slot，边界同第 2 节。离线报告还说明该 donor module 尚未完成可加载 `.ko` 闭包，不能假定它会进入 E4f。
3. **stock `oplus_kernel_log_v2`**：不是 reserve5 writer；其目标为 `PARTLABEL=kernel_log`。
4. **shutdown_detect**：项目审计证据指向 `oplusreserve3`，不是 reserve5。

因此，两个已审 OPLUS kernel writer 的最大写入边界是 `0x1401000`，无法到达 `[62,64) MiB`。

### 4.2 不能完全排除的写者

- 没有完整专有 XBL/UEFI 源码。虽然 kernel 源注释把 `[0,4 MiB)` 保留给 UEFI log，但不能用该注释证明 UEFI 永远不会写 62–64 MiB。
- 没有完整 OPLUS Android userspace / log upload / crash upload 源码。不能证明没有任何 userspace 服务会把 reserve5 tail 当作私有扩展区。
- 本地树中除 `oplus_kmsg_wb` 外没有发现另一个以 `oplusreserve5/opporeserve5` 为目标的内核写路径；这并不等于专有闭源组件不存在。

### 4.3 当前 target-specific 负证据强度

preimage 已覆盖 bootcount 1643–1650 的 8 个 stock 记录，说明该分区经历过多轮 ring 复写。此时：

- `[0x1401000,0x3e00000)` 完全为零；
- `[62 MiB,63 MiB)` 完全为零；
- `[63 MiB+4 KiB,64 MiB)` 完全为零；
- 尾区唯一非零 block 是已归因的旧实验文本。

这是很强的实证负证据：**至少在这些 stock boot 周期内，没有观察到 OPLUS/UEFI/userspace 使用尾区。** 但它不是形式化所有权证明。因此所有权项不能给 PASS，只能给“FAIL/未证实”；风险评估则可以把它作为有条件 GO 的依据之一。

---

## 5. E4f `[62,64) MiB` 格式与旧数据共存分析

当前 `init_e4f.c` 的常量：

```text
DISK_BASE_OFF    = 62 * 1024 * 1024 = 0x03e00000
DISK_AREA_LEN    = 2  * 1024 * 1024 = 0x00200000
DISK_BLOCK_SIZE  = 4096             = 0x1000
DISK_BLOCK_COUNT = 511
```

磁盘格式布局：

| 内容 | 公式/位置 | range |
|---|---|---|
| E4f header block | `DISK_BASE_OFF` | `[0x03e00000,0x03e01000)` |
| payload block 0 | `DISK_BASE_OFF + 4096 + 0*4096` | `[0x03e01000,0x03e02000)` |
| payload block 255 | `DISK_BASE_OFF + 4096 + 255*4096` | `[0x03f00000,0x03f01000)` |
| payload block 510（最后一块） | `DISK_BASE_OFF + 4096 + 510*4096` | `[0x03fff000,0x04000000)` |

合计：`1 + 511 = 512` 个 4 KiB block，正好 2 MiB。最大写 end exclusive 是 `0x04000000`，不会越过分区末尾。旧 probe block 正好是未来 E4f payload block index 255。

候选 initramfs 的 50 个模块中没有 `phoenix`、`oplus_kmsg_wb`、`kernel_log`、`kmsg_wb` 类模块；这支持“实验内核自身不包含 OPLUS reserve5 writer”。但这不覆盖后续 stock boot，也不替代 harvest 环境审查。

---

## 6. pre/post 验收协议（严格限区版）

下面的设备读取命令只读取 block device，不写设备、不在设备上创建临时文件。它们是**未来获得单独设备授权后的执行模板**，本审查没有执行它们。

### 6.1 postimage 捕获环境的硬约束

严格验收只允许以下两类 postimage 捕获环境之一：

1. **仍在 E4f 实验系统内、尚未 reboot 到 stock/recovery 时**，通过该环境已有的 adb/FFS shell 直接读取；必须保存该 E4f image hash/config/module census，证明没有 OPLUS reserve5 writer；或
2. **单独审查过的 read-only harvest 环境**：该 harvest kernel/initramfs 不包含 `oplus_kmsg_wb`/Phoenix reserve5 writer、不加载它、不主动写 reserve5，只通过 adb/FFS 把 `sdf17` 字节流给 host。

**禁止**把“实验后自动回 stock Android/recovery 再 cat”作为严格验收 postimage。原因是 stock boot 会更新 `0x400000` header 和下一 bootcount slot；这些区外变化会使“只有 `[62,64) MiB` 改变”的条件必然失败。项目历史已多次观察到 stock run 后 slots 改变，例如 bootcount 连续递增且 active slot 切换。

若没有上述 no-writer harvest 通道，则严格验收无法执行，本次 E4f 设备实验应判定 **NO-GO**，而不是放松 diff 规则。

### 6.2 只读取盘命令模板

先确认分区身份（read-only）：

```sh
adb -s 7f95dee9 exec-out ls -l /dev/block/by-name/oplusreserve5 /dev/block/sdf17
```

stock/root 或 no-writer harvest 环境中，直接 stream 到 host：

```sh
adb -s 7f95dee9 exec-out su -c 'cat /dev/block/sdf17' \
  > /path/to/run/oplusreserve5-post.img
```

若 harvest/recovery 环境没有 `su` 但当前用户可直接读 block node：

```sh
adb -s 7f95dee9 exec-out cat /dev/block/sdf17 \
  > /path/to/run/oplusreserve5-post.img
```

要求：

- host 端立即记录命令、stderr、退出码、UTC/CST 时间、设备 serial/model/build/boot_id（若环境可得）；
- postimage 必须是完整 `67,108,864` bytes；
- 不在设备上落临时文件，不用 `dd` 写设备，不 mount，不修改分区。

### 6.3 host 端 hash 与严格 diff 命令

设：

```sh
PRE=/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130/preimage/oplusreserve5-pre.img
POST=/path/to/run/oplusreserve5-post.img
RUN=/path/to/run
TOOLS=/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130/tools
```

冻结 preimage 必须先复核：

```sh
test "$(stat -c %s "$PRE")" = 67108864
test "$(sha256sum "$PRE" | awk '{print $1}')" = \
  2f07fb4ead8ca0cddac32462885844c3a4815465c9ae1cdc8003502a6f5a4449
```

postimage 尺寸和全镜像 hash：

```sh
test "$(stat -c %s "$POST")" = 67108864
sha256sum "$PRE" "$POST" | tee "$RUN/reserve5-sha256sums.txt"
```

严格限区 diff（canonical 工具）：

```sh
python3 "$TOOLS/check_reserve5_diff.py" "$PRE" "$POST" \
  -o "$RUN/reserve5-diff.json" | tee "$RUN/reserve5-diff.stdout.json"
```

验收解读：

- 进程退出码必须为 0；
- JSON 中 `"valid": true`；
- `"outside_tail_identical": true`；
- `"before_tail_sha256_pre" == "before_tail_sha256_post"`；
- `"after_tail_sha256_pre" == "after_tail_sha256_post"`（因 tail 到文件末尾，该段长度为 0，但字段仍应一致）；
- `"tail_change_ranges"` 是 tail 内精确 byte ranges；工具只扫描 tail 内差异，区外由前后两段 SHA256 全等约束。

如需一个不依赖项目工具的独立逐字节 diff，可运行：

```sh
python3 - "$PRE" "$POST" <<'PY'
import json, sys
TAIL_OFF = 62 * 1024 * 1024
TAIL_END = 64 * 1024 * 1024
a = open(sys.argv[1], 'rb').read()
b = open(sys.argv[2], 'rb').read()
ranges = []
if len(a) == len(b):
    start = None
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y and start is None:
            start = i
        elif x == y and start is not None:
            ranges.append([start, i])
            start = None
    if start is not None:
        ranges.append([start, len(a)])
outside = [r for r in ranges if r[0] < TAIL_OFF or r[1] > TAIL_END]
print(json.dumps({
    'sizes': [len(a), len(b)],
    'range_count': len(ranges),
    'first_ranges_hex': [[hex(x), hex(y)] for x, y in ranges[:64]],
    'outside_tail_ranges_hex': [[hex(x), hex(y)] for x, y in outside[:64]],
    'all_changes_confined_to_62_64_MiB': len(a) == len(b) == TAIL_END and not outside,
}, indent=2, sort_keys=True))
raise SystemExit(0 if len(a) == len(b) == TAIL_END and not outside else 1)
PY
```

该脚本输出所有起始/结束 byte ranges 的十进制并以前 64 项 hex 摘要显示；若任何 range 与 `[0x03e00000,0x04000000)` 之外相交，退出码为 1。

### 6.4 E4f tail 提取与 parser 命令

提取 2 MiB tail（host-only，输入不改）：

```sh
dd if="$POST" of="$RUN/oplusreserve5-tail-62_64.bin" \
  bs=4096 skip=15872 count=512 status=none
test "$(stat -c %s "$RUN/oplusreserve5-tail-62_64.bin")" = 2097152
sha256sum "$RUN/oplusreserve5-tail-62_64.bin" | tee -a "$RUN/reserve5-sha256sums.txt"
```

解析：

```sh
python3 "$TOOLS/parse_reserve5_log.py" "$RUN/oplusreserve5-tail-62_64.bin" \
  -o "$RUN/e4f-tail-parse" | tee "$RUN/e4f-tail-parse.stdout.json"
```

快速 magic 检查（不是替代 parser）：

```sh
# 62 MiB header block 前 16 bytes；新格式应为 ASCII FX3E4LG1 + version bytes
dd if="$POST" bs=4096 skip=15872 count=1 status=none | xxd -l 16

# 63 MiB block 前文本；若仍看到 FX3_515_RESERVE5_PROBE，它可能只是 preimage 旧残留
dd if="$POST" bs=4096 skip=16128 count=1 status=none | xxd -l 96
```

### 6.5 如何区分新 `FX3E4LG1` 与旧 `FX3_515_RESERVE5_PROBE`

| 证据 | 新 E4f 记录 | 旧 stockresv1 文本 |
|---|---|---|
| 位置 | header magic 必须在 `0x03e00000`；block magic 在 `0x03e01000 + index*0x1000` | 纯文本从 `0x03f00000` 开始 |
| magic | `FX3E4LG1` / `FX3BLK01` | `FX3_515_RESERVE5_PROBE`，无二进制 header |
| 结构 | version=1、block_size=4096、block_count=511、header CRC、block commit `0xc0ffee01`、payload CRC、boot_magic 匹配 | 无 CRC/commit/boot_magic |
| preimage 状态 | `0x03e00000` 全零，不存在 | 已存在于 preimage |
| 归因方式 | 必须是 pre/post byte diff 新增/变化，并通过 parser | 即使 post 中仍存在，只要与 pre 相同，就不是本 run 证据 |

`parse_reserve5_log.py` 对冻结 preimage 已给出负向基准：header magic/version/block size/CRC 全部无效，records=0。这是预期结果，证明 pre 中没有当前 E4f 格式。

---

## 7. 验收判定矩阵

| postimage 结果 | 判定 | 解释 |
|---|---|---|
| size 不是 64 MiB、hash/命令/时间戳缺失 | **FAIL / 证据无效** | 不能进入后续判断。 |
| `check_reserve5_diff.py` exit != 0 或 `valid=false` | **FAIL / 安全验收失败** | 有区外变化。若 post 来自 stock/recovery，这多半是预期 stock writer，但仍不满足本实验严格验收。 |
| 区外完全一致，tail 也完全未变 | **安全 PASS / 诊断 INCONCLUSIVE** | 没有持久证据；不能推断 stock init 无错误，也不能推断 logger 未运行。可能 UFS/sdf17 未出现、logger 早失败或设备在写盘前复位。 |
| 区外完全一致，tail 改变但无 valid `FX3E4LG1` | **安全 PASS / 诊断 FAIL 或污染** | 可能写了一半、被其他写者覆盖、格式 bug、旧文本误判。必须保存 parser errors 和 exact diff ranges。 |
| 区外完全一致，`FX3E4LG1` header/blocks CRC 全部 valid，boot_magic 一致，records 含 `LOGGER_READY`/`RESV5_OPEN_OK` 等 | **安全 PASS / 持久通道 PASS** | 才能作为 E4f logger 成功写入的正证据。 |
| 只在 63 MiB 看到 `FX3_515_RESERVE5_PROBE`，但 pre 中已有且 byte-identical | **不是本 run 证据** | 旧 stockresv1 残留。 |

必须保留的 postimage evidence：

1. 原始 64 MiB postimage、size、SHA256；
2. 精确 capture 命令、环境、serial/model/build/boot_id/时间和退出状态；
3. harvest 环境 provenance：image/CPIO/hash/module census，证明没有 reserve5 writer；或 E4f 内捕获的等价证据；
4. `reserve5-sha256sums.txt`；
5. `reserve5-diff.json` 与 stdout；
6. 2 MiB tail 文件及 SHA256；
7. `reserve5-parse-report.json`、`reserve5-records.jsonl`、`reserve5-log.txt` 与 parser stdout；
8. 若 strict diff 失败，应另存 reserve5 slot analyzer 报告用于归因 stock header/slot 变化，但该报告不能替代 strict PASS。

---

## 8. 失败风险评估

| 风险 | 影响 | 评估/缓解 |
|---|---|---|
| stock/recovery boot 的 OPLUS kernel writer | 写 `0x400000` 和一个 slot，造成区外 diff | **高且确定会发生**。必须用 no-writer harvest 或 E4f 内捕获；否则 strict 验收不可行。 |
| slot wrap / bootcount modulo | 每 8 次 boot 覆写旧 slot，不会写尾区 | 不会跨出 `0x1401000`；但 bootcount 递增导致区外变化。不得把 slot 内容误归因到 E4f。 |
| UEFI 潜在写入 | 理论上可清/写分区任意处；当前无证据 | `[0,4 MiB)` 在 preimage 全零且 tail 无 UEFI 数据。strict diff 可捕捉区外写入；若 UEFI 写 tail，parser/boot_magic/CRC 与 pre/post diff 可发现污染。不能形式化排除。 |
| OPLUS userspace 潜在写入 | 可能覆盖/污染实验 tail 或造成区外变化 | 未发现本地源码证据；preimage 强负证据。仍属未证实所有权，要求严格 postimage 验证。 |
| E4f ring wrap | 写满 511 payload blocks 后覆盖旧 E4f blocks | 覆盖严格限制在 tail 内；代码记录 `DISK_RING_WRAP` 和 lost count。不会越过 64 MiB。 |
| 旧 63 MiB probe 残留 | 可能被 naive `strings` 误认为新证据 | 必须按 pre/post diff + `FX3E4LG1`/CRC/boot_magic 判定；旧文本可留在 payload block 255，直到 ring 写到该块。 |
| userspace logger 非 panic-safe | CPU/调度/UFS hang 时最后日志丢失 | 该方案不是 panic writer。无 tail 变化只能判“无持久通道”，不能判无故障。 |
| 并发/独占 | stock writer 用 exclusive open；E4f userspace `O_RDWR` 无 exclusive | E4f 候选 5.15 模块集没有 Phoenix writer，实验内核内冲突风险低；若未来把 donor writer 加回同一 boot，则必须重新审查并发所有权。 |
| UFS 不可用或 sdf17 超时 | 无法写 tail | 这是实验预期风险；结果必须标为无持久证据，不得放宽 diff 或伪称 PASS。 |
| 写错设备节点/分区编号变化 | 可能写错块设备，风险严重 | 取盘和写盘前都必须核对 `oplusreserve5 -> sdf17`、major/minor、容量 64 MiB；E4f 代码已有 `BLKGETSIZE64 >= 64 MiB` 检查，但仍需外部 identity 证据。 |

---

## 9. 推荐 offset/size 与最终 GO/NO-GO

### 推荐保持的实验区

```text
start  = 0x03e00000  # 62 MiB, 4096-byte aligned
length = 0x00200000  # 2 MiB, 4096-byte aligned
end    = 0x04000000  # exclusive, exactly end of 64 MiB partition
```

理由：

1. 与已知 OPLUS UEFI/kernel header/slots 完全不重叠，间隔约 42 MiB；
2. 末尾对齐使任何 4 KiB block 写入都不会越出分区；
3. 63 MiB 旧写入证明该尾区至少曾经可被 direct block write/read 使用；
4. 62 MiB header block 在 preimage 全零，给 `FX3E4LG1` 提供了干净的新 magic 判定面；
5. 旧 63 MiB 文本虽在 ring 内，但已归因且可用 parser/pre-post diff 区分，不构成搬移实验区的充分理由。

不建议改到 `[60,62) MiB`：它同样没有所有权证明，只是避免了已知 stale 文本；却失去 end-of-partition 边界和 63 MiB 历史可写证据。除非未来发现尾区确实被其他组件使用，否则没有理由迁移。

### 最终裁决

**有条件 GO：可以使用 `[62,64) MiB` 作为 E4f 实验区。**

GO 条件缺一不可：

1. 写入范围固定为 `[0x03e00000,0x04000000)`，所有写 offset/length 4096 对齐，禁止清写或修改 62 MiB 之前的数据；
2. 不通过写 OPLUS header/slot 来标记失败；
3. postimage 只能由 E4f 内捕获或经审查的 no-OPLUS-writer read-only harvest 环境取得；
4. pre/post 必须满足 `check_reserve5_diff.py` exit 0、`outside_tail_identical=true`；
5. 正证据必须由 `FX3E4LG1`/CRC/commit/boot_magic/parser records 证明；裸 `strings` 或旧 `FX3_515_RESERVE5_PROBE` 不算；
6. 严格承认所有权限制：没有完整专有 UEFI/userspace 枚举，因此这是一项带风险控制的实验使用许可，不是对尾区正式所有权的证明。

**NO-GO 条件：**如果执行方只能先回 stock Android/recovery 再取 postimage，或无法提供 no-writer harvest provenance，则严格“只有 `[62,64) MiB` 改变”的验收必然被 stock writer 破坏；在这种执行路径下不得启动 E4f 设备实验。

---

## 10. 引用

- donor 5.15 writer：`/home/bruce/kernel_build/fx3_device_analysis/reserve5-writer-offline/source/oplus_kmsg_wb.c`
- stock 4.19 writer：`/home/bruce/kernel_build/fx3_device_analysis/reserve5-writer-offline/source/stock4.19-oplus_kmsg_wb.c`
- 离线 writer 审查：`/home/bruce/kernel_build/fx3_device_analysis/reserve5-writer-offline/report.md`
- 旧 63 MiB 实验：`/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/init_resv.c`
- E4f logger：`/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130/source/init_e4f.c`
- diff 工具：`/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130/tools/check_reserve5_diff.py`
- tail parser：`/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130/tools/parse_reserve5_log.py`
- preimage analyzer 输出：`/home/bruce/kernel_build/fx3_device_analysis/review-reserve5-ownership-20261130/preimage-analysis/report.md`
- E4f 设计审查：`/home/bruce/kernel_build/fx3_device_analysis/review-e4f-reserve5-20261130/DESIGN-REVIEW.md`
- reserve5 综合审计：`/home/bruce/kernel_build/fx3_device_analysis/parallel-audit-oplusreserve-515-20261128.md`

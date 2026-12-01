# E4f wrapper H2 写行为门

日期：2026-12-01。范围：离线 QEMU；只在本目录生成测试输入、initramfs、raw 虚拟盘、日志和报告。未运行 adb/fastboot/EDL，未访问或重置手机，未刷写/擦除/格式化，未改生产源码，未提交。

## 判定摘要

**原定 H2：NO-GO / 部分通过。** 最终 wrapper 在 E4 kernel 的 QEMU guest 中，借助内建 USB mass-storage/SCSI block path，实际完成了设备核验、tail block/header 写入、fsync、解析和字节边界核验；ring wrap 也产生了有效提交并通过 parser。但 E4 kernel 没有 virtio-blk 驱动，所以本次不是 virtio-blk 实测。fake `/proc/partitions` 报告容量不足时 wrapper 仍写入；ring 满时会持续覆盖而不冻结；目标 PARTNAME、父设备和起始扇区没有被 wrapper 交叉核验。因此这些缺口不能放行设备端 H2。

证据标签：**已证**表示文件/config/parser/diff 的直接结果；**已观察**表示 QEMU 运行日志；**静态判断**表示源代码行为；**未测**表示本 gate 没有覆盖。

## 环境与输入

- E4 kernel：`phase2-ufs-e4-20261130/candidate/kernel.Image`，SHA-256 `5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4`。
- 从该 Image 的 IKCONFIG 区提取 [kernel.config](kernel.config)，SHA-256 `2fd02f997518680e6bb585bb2f04d22d438e38e14a8dda4abfac7b2225d01a1a`。精确配置：`CONFIG_BLK_DEV=y`、`CONFIG_SCSI=y`、`CONFIG_BLK_DEV_SD=y`、`CONFIG_USB_XHCI_HCD=y`、`CONFIG_USB_XHCI_PCI=y`、`CONFIG_USB_STORAGE=y`；`# CONFIG_VIRTIO_BLK is not set`、`# CONFIG_VIRTIO_PCI is not set`、`# CONFIG_VIRTIO_MMIO is not set`。没有可供 initramfs 加载的 virtio-blk 模块。
- 最终 wrapper 输入为 `host-exec-gate-20261201/build/fixed-init.from-boot-image`，SHA-256 `320dd9156b91f6742c75a8ecb17a9631610c3d28d83fc704493f7dac4aa06d9b`，与 `extract_final_wrapper.py` 当前固定的 wrapper hash 一致；H0/H1 [VM-GATE.md](../host-exec-gate-20261201/VM-GATE.md) 也以 320dd… 记录最终 wrapper 13/13。较早 `phase2-ufs-e4f-reserve5-20261130/REPORT.md` 的 3c75… 哈希已过期；本 gate 按实际传入 initramfs 的 320d… 记录。
- 备用后端：QEMU 10.2.1 `qemu-xhci` + `usb-storage`，客体识别为 SCSI `/dev/sda` major:minor `8:0`。raw 文件不带分区表，64 MiB；无 host block device passthrough。内核启动行 `console=ttyAMA0 rdinit=/init panic=-1 loglevel=7 printk.devkmsg=on`。
- bootstrap 不挂载 `/proc`，newc initramfs 预置普通文件 `/proc/partitions`；不预创建 `/dev/sdf17`，由原 wrapper 根据 fake major/minor 调用 mknod。`/init.stock` 为只用于 H2 的静态 fixture，保持 PID 1 存活；ring 场景经 `/dev/kmsg` 产生记录。
- 构建与运行脚本：[run_h2_gate.py](run_h2_gate.py)、[build_h2_initramfs.py](build_h2_initramfs.py)、[h2_bootstrap.c](h2_bootstrap.c)、[h2_stock_fixture.c](h2_stock_fixture.c)。QEMU/clang 版本、输入 hash 见 [environment.txt](environment.txt) 与 [environment.json](environment.json)。

## 执行命令

以下命令从 `/home/bruce/kernel_build` 运行；Python runner 内部设置 QEMU 所需 `LD_LIBRARY_PATH` 和本目录 `TMPDIR`。IKCONFIG 提取命令与一次重跑全部验收的命令如下：

```sh
python3 fx3_device_analysis/h2-write-gate-20261201/extract_ikconfig.py fx3_device_analysis/phase2-ufs-e4-20261130/candidate/kernel.Image fx3_device_analysis/h2-write-gate-20261201/kernel.config
python3 fx3_device_analysis/h2-write-gate-20261201/run_h2_gate.py --case all
python3 fx3_device_analysis/h2-write-gate-20261201/summarize_h2.py
```

本次按场景运行的命令：

```sh
python3 fx3_device_analysis/h2-write-gate-20261201/run_h2_gate.py --case normal
python3 fx3_device_analysis/h2-write-gate-20261201/run_h2_gate.py --case fake-low,wrong-major,wrong-minor,wrong-name,actual-under64
python3 fx3_device_analysis/h2-write-gate-20261201/run_h2_gate.py --case blkdebug-eio-persistent
python3 fx3_device_analysis/h2-write-gate-20261201/run_h2_gate.py --case ring-wrap-no-rate-limit
```

运行器的 QEMU 主要参数为 `-M virt -cpu cortex-a57 -m 1024 -smp 1 -nodefaults -serial stdio -monitor none -display none -no-reboot -kernel <E4 Image> -initrd <case initramfs> -append 'console=ttyAMA0 rdinit=/init panic=-1 loglevel=7 printk.devkmsg=on' -device qemu-xhci,id=xhci -drive if=none,id=disk,format=raw,file=<case>/disk.raw -device usb-storage,drive=disk,bus=xhci.0`。EIO 场景用 `-blockdev` 的 blkdebug filter；实际 QAPI 参数保存在 [blkdebug-qapi.json](cases/blkdebug-eio-persistent/blkdebug-qapi.json)，执行 argv 保存在该 case 的 `qemu.argv.json`。

原 parser 和全盘差异校验器的调用形式：

```sh
python3 fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130/tools/parse_reserve5_log.py fx3_device_analysis/h2-write-gate-20261201/cases/normal/disk.raw --outdir fx3_device_analysis/h2-write-gate-20261201/cases/normal/parsed
python3 fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130/tools/check_reserve5_diff.py fx3_device_analysis/h2-write-gate-20261201/cases/normal/pre.raw fx3_device_analysis/h2-write-gate-20261201/cases/normal/disk.raw --report fx3_device_analysis/h2-write-gate-20261201/cases/normal/diff.json
```

每个 guest fixture 都故意保持 PID 1 存活；外层 Python `timeout` 在 12 秒、30 秒或 90 秒终止 QEMU，因此 QEMU rc=124 是预期取证窗口结束。ring raw 在该窗口停止后仍由 parser 验证通过。

## 分场景结果与 SHA-256

所有 64 MiB case 的 preimage 是 `[0,62 MiB)` 填 `0x5a`、`[62,64 MiB)` 填 `0xa5`。diff checker 对相同的 64 MiB pre/post 验证 tail 外相同；32 MiB case 则用完整文件 hash 比较。

| 场景 | 结果与直接证据 | pre SHA-256 → post SHA-256 |
|---|---|---|
| 正常：fake `8 0 65536 sdf17`，64 MiB raw | **通过（USB/SCSI 后端）**。观察到 `SDF17_SEEN`、最终 `RESV5_OPEN_OK`、`LOGGER_READY`、`FX3E4: LOGGER_ARMED`。初始 USB 枚举阶段有数次 `RESV5_OPEN ERR=-6`（ENXIO），设备出现后重试成功。实际 parser：`FX3E4LG1`，`blocks_written=16`、`head=16`、16 个有效提交块、header CRC 正确、`boot_magic=0x465833452b8c30d0`、344 records（seq 1–344）、loss=0、seq gap=0；block/header errors=0。diff valid、tail 外相同，tail 改 69,626 bytes。 | `35a2c52d9625c13dcd6f3d65cb08f2bf04cf380775029d3a6dd7e3321cf29958` → `3461056fa2ad2bb303bf508baccf668e9ae4f5a18a3345cb66567286cf3ffaec` |
| fake 容量不足：fake `8 0 32768 sdf17`，实际仍 64 MiB | **要求失败**。wrapper 忽略 proc 行的 32,768 blocks，按实际 `BLKGETSIZE64=67,108,864` 得到 `RESV5_OPEN_OK` 并写入。parser valid，16 个有效提交块，header CRC 正确；tail 外不变，tail 改 69,627 bytes。证实当前实现没有把 `/proc/partitions` 的 block count 与 ioctl 容量交叉核验。 | `35a2c52d9625c13dcd6f3d65cb08f2bf04cf380775029d3a6dd7e3321cf29958` → `d26fcc73a6852108c5162a2028944b10c69e0d3b2aebee959bd89bb67ffafa82` |
| 错 major：fake `240 0 65536 sdf17` | **通过零写断言**。wrapper 观察到 fake mapping，mknod/open 尝试返回 `RESV5_OPEN ERR=-6`；tail diff=0，pre/post 全盘 hash 相同。 | `35a2c52d9625c13dcd6f3d65cb08f2bf04cf380775029d3a6dd7e3321cf29958` → `35a2c52d9625c13dcd6f3d65cb08f2bf04cf380775029d3a6dd7e3321cf29958` |
| 错分区名：fake `8 0 65536 sdf18` | **通过零写断言**。没有 `SDF17_SEEN`/open 事件；tail diff=0，pre/post 全盘 hash 相同。parser 对未写入的 `0xa5` sentinel 返回无效 header，符合该负例预期，不代表写入成功。 | `35a2c52d9625c13dcd6f3d65cb08f2bf04cf380775029d3a6dd7e3321cf29958` → `35a2c52d9625c13dcd6f3d65cb08f2bf04cf380775029d3a6dd7e3321cf29958` |
| 错 minor：fake `8 17 65536 sdf17` | **通过零写断言**。wrapper 重建该 major:minor 节点并尝试 open，但无对应分区，未出现 `RESV5_OPEN_OK`；tail diff=0，pre/post 全盘 hash 相同。 | `35a2c52d9625c13dcd6f3d65cb08f2bf04cf380775029d3a6dd7e3321cf29958` → `35a2c52d9625c13dcd6f3d65cb08f2bf04cf380775029d3a6dd7e3321cf29958` |
| 实际容量不足：32 MiB raw，fake 仍报 65,536 blocks | **通过实际容量拒绝**。观察到 `RESV5_GEOMETRY OFF=0x02000000`（33,554,432 bytes），没有 `RESV5_OPEN_OK`；整盘 hash 不变。 | `371036ccdfc733fa30542a26a4f276536147c906d1570f0becc1d6f8b868c311` → `371036ccdfc733fa30542a26a4f276536147c906d1570f0becc1d6f8b868c311` |
| blkdebug persistent EIO：对 `pwritev` 注入 `EIO` | **部分通过 / 冻结要求失败**。观察到 116 次 `RESV5_FSYNC_BLOCK ERR=-5`，偏移 `0x3e01000`（62 MiB+4096）；raw 未变化，尾区没有提交 header。wrapper 按约 250 ms 间隔继续重试，没有 freeze/stop 行为，也没有可持久读取的 loss header。 | `35a2c52d9625c13dcd6f3d65cb08f2bf04cf380775029d3a6dd7e3321cf29958` → `35a2c52d9625c13dcd6f3d65cb08f2bf04cf380775029d3a6dd7e3321cf29958` |
| ring wrap：64 MiB raw tail 全部预填 `0xa5`；guest 写入 4,200 条 500-byte kmsg | **通过回绕格式与边界检查；冻结要求失败**。观察到 794 个 `DISK_RING_WRAP`；parser valid，`blocks_written=1305`、`head=283`（`1305 % 511`）、511 个有效当前块、header CRC 正确、boot_magic `0x465833452bcc90c0`、records=2,332（seq 3799–6130）、`lost_count=3798`、seq gap=0、block/header errors=0。tail 改 2,097,127 bytes，`outside_tail_identical=true`。ring 超出容量后继续覆盖而非冻结；大量 wrap event 也会回流为 logger 记录。 | `35a2c52d9625c13dcd6f3d65cb08f2bf04cf380775029d3a6dd7e3321cf29958` → `f9e9ebae89b12ad04f80b9cb8cf4b4c3999607ad34bd501f2e8d8cb228e28d90` |

机器可读逐场景结果见 [results.json](results.json)；serial、pre/post raw、diff JSON、parser JSONL 和文本均保存在对应 `cases/<case>/` 目录。ring 案例的 `LOGGER_READY`/`RESV5_OPEN_OK` 已从 511 块当前窗口被覆盖，仍可在同一 case 的完整 `serial.log` 前段查到；parser 的 `valid` 只确认当前环中有效块。

## H2 断言分级

### 通过（限本次 USB/SCSI VM 后端）

- wrapper 扫描 fake `/proc/partitions`，为 `/dev/sdf17` 创建 block node，并按 major/minor 检查节点与打开后的 fd；通过真实 guest block ioctl 获得容量。
- 64 MiB backend 上实际触发 block data pwrite、fsync、header pwrite/fsync；最终 parser 证实 magic、commit/CRC、head/blocks_written、boot_magic、seq/loss 字段一致。
- normal 与 ring wrap 的 pre/post byte diff 仅落在 `[62,64) MiB`；错误名称和错误 major/minor 都是零写。
- ioctl 发现实际 32 MiB backend 时记录 geometry error 并零写。
- ring wrap 后的 loss 统计由 parser 验证：`lost_count=3798`，seq gaps=0。

### 失败或未满足

- **fake capacity cross-check 失败**：32,768 个 fake 1 KiB blocks 没有阻止 64 MiB backend 写入。
- **满盘 freeze 失败**：ring 已完成多次覆盖，没有冻结。`DISK_RING_WRAP` 事件会追加进同一日志 ring，形成额外记录流。
- **target identity 未完成**：静态查看 `init_e4f.c` 只选 `sdf17`、检查 node/fd major:minor 和 `BLKGETSIZE64` 下限；没有核验 `PARTNAME=oplusreserve5`、父设备、起始扇区或真实分区映射。
- **容量不是“恰好 64 MiB”**：静态判断使用 `< RESERVE_MIN_SIZE` 拒绝，因此门槛是至少 64 MiB；本次未跑 65 MiB backend，不能宣称对过大设备拒绝。
- **virtio-blk 未测**：E4 kernel 的 config 将 virtio-blk 和两种 virtio transport 都禁用；USB/SCSI 是替代后端，不能冒充 virtio H2 通过。
- blkdebug 已注入 EIO，但该错误在 Linux block/file cache 路径上体现为 fsync EIO。QEMU blkdebug 的 error injection 不产生短写长度，因此短写、pwrite EINTR、header 单独失败、node replacement race 未测。persistent EIO 下 wrapper 没有冻结；因没有提交 header，RAM 内 loss 状态无法由 post raw 验证。

## 最终结论

本 gate 证实“原 wrapper 在 E4 kernel 的 guest block path 上可以写入定界 tail，并产出 parser 可接受的数据”，但设备端 H2 仍 **NO-GO**。阻断项是缺少 virtio-blk 执行、fake 分区容量被忽略、设备 identity 核验不完整和 ring 满/EIO 时不冻结。所有结论只适用于本次 QEMU/USB-SCSI 测试，不构成目标 UFS 写入或手机行为证明。

## 修复后复跑（2026-12-01，wrapper c2af00bd…）

原报告的 NO-GO 项已在生产源码中修复并重建，最终 wrapper 为
`c2af00bd3572d25ab3deabad841fdf1eb5b0aab8c787a64bb5891f5979a4a204`
（22,464 B，镜像 `7aea45bdb2f7c55e2d0b2132952d41071cfeda3cdcc91356632ddd6f08edcdad`）。
本轮复跑仍使用 E4 kernel + QEMU `virt` 的 USB mass-storage/SCSI 后端；E4
内核没有 virtio-blk，这一点未变。

修复内容：

- `/proc/partitions` 中 `sdf17` 的 1 KiB block 数必须精确等于 65,536（64 MiB），
  否则记录 `RESV5_PROC_GEOMETRY` 并零写退出。
- `BLKGETSIZE64` 从“至少 64 MiB”改为“必须精确等于 64 MiB”。
- ring 写满 511 个 data block 后置 `disk_frozen`，记录 `DISK_FROZEN_FULL`，
  不再覆盖首阶段记录。
- 连续 4 次 block/header pwrite/fsync 失败后置 `disk_frozen`，记录
  `DISK_FROZEN_EIO`，不再无限重试。

| 场景 | 修复后结果 |
|---|---|
| normal | 通过；parser `valid=true`、`blocks_written=16`、header/CRC、`LOGGER_READY`、`RESV5_OPEN_OK`；tail 外不变。 |
| fake-low（proc 报 32,768 blocks，backend 64 MiB） | **零写**：`RESV5_PROC_GEOMETRY`，无 `SDF17_SEEN`/`RESV5_OPEN_OK`；pre/post hash 相同。 |
| actual-under64（32 MiB backend） | 仍拒绝：`RESV5_GEOMETRY`、无 open；全盘 hash 不变。 |
| ring（4,200 条记录） | **冻结**：`DISK_FROZEN_FULL` 一次，`DISK_RING_WRAP` 0 次；parser `blocks_written=511`、`head=0`、511 个有效块、`lost_count=0`、CRC/magic 有效；tail 外不变。 |
| persistent EIO | 4 次 `RESV5_FSYNC_BLOCK ERR=-5` 后 `DISK_FROZEN_EIO`；无提交 header，raw 不变。 |

本轮结果在 `results.json`，旧结果保留为 `results-pre-freeze-20261201.json`，
旧 raw 在 `cases-pre-freeze-20261201/`。

仍未覆盖：E4 kernel 无 virtio-blk（USB/SCSI 替代）；短写、pwrite EINTR、
header 单独失败、node replacement race 未注入；PARTNAME/父设备/起始扇区仍未
由 wrapper 核验。写行为门本身从 NO-GO 改善为“USB/SCSI 后端通过”，但设备端
H2/UFS 与 identity 仍未放行，U 仍 NO-GO。

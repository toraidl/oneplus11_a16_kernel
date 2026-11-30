# FOLLOWUP：auto-reset 后的放宽 pre/post 验收

日期：2026-11-30  
范围：只读离线分析；未运行 adb/fastboot、未启动/刷写/挂载设备、未构建、未执行 Git 写操作。

## 结论

### 1. 按问题字面给出的“宽泛掩码”是 NO-GO

不能接受“尾区之外允许整个 `[0,0x1401000)` 任意变化”的验收。原因：

- `[0,4 MiB)` UEFI 区在 preimage 全零，当前没有证据表明每次启动合法写入它；允许它变化会掩盖误写。
- kernel header 实际只应写 `0x400000` 起 40 bytes，不是整个 4 KiB header block。
- 8 个 slot 中只有本次 stock boot 对应的新 slot 应变；其余 7 个 slot 必须 byte-identical。
- 即便在新 slot 内，stock writer 也有 same-boot `/proc/boot_dmesg` 可绑定的 writer extent；超过该 active upper bound 的变化可能是旧字节、误写或污染，不能无条件允许。

因此，**宽版 relaxed acceptance：NO-GO**。

### 2. 收窄为“可归因 OPLUS writer 变化”后有条件 GO

若 E4f 自动复位后只发生**一次** stock Android boot，则可以接受以下且仅以下变化：

1. `0x400000..0x400027` 的 40-byte `PHOENIX2.0` kernel header；
2. 新 bootcount 对应的一个 slot 内、且不超过 same-boot writer upper bound 的字节；
3. E4f 自有尾区 `[0x03e00000,0x04000000)`。

其他所有字节必须不变，包括：

- `[0,0x400000)` 整个 UEFI 区；
- `[0x400028,0x401000)` header padding；
- 其他 7 个 slot；
- 新 slot 的 active writer upper bound 之后到 slot 末尾；
- `[0x1401000,0x3e00000)` 中空区。

对当前冻结 preimage，具体数值为：

```text
pre bootcount  = 1650
post bootcount = 1651       # 必须正好增加 1
expected slot  = 1651 % 8 = 3
slot3 range    = [0x00a01000,0x00c01000)
tail           = [0x03e00000,0x04000000)
```

所以本轮实例的允许变化范围是：

```text
[0x00400000,0x00400028)  # 40-byte kernel header
[0x00a01000,W)           # slot3 内 same-boot writer upper bound W 之前；W 必须由 post /proc/boot_dmesg 绑定
[0x03e00000,0x04000000)  # E4f tail
```

若 post bootcount 不是 1651、slot 不是 3、没有唯一 same-boot writer extent、UEFI 区变化、其他 slot 变化、header padding 变化，或 tail 中 `FX3E4LG1` 格式不 valid，则该 relaxed run **不通过**。

这仍不是严格所有权证明；它只是“已知 stock writer 归因 + E4f tail 验证”的实验验收。若验收目标必须是数学意义上的“只有 tail 变化”，仍应使用文末 no-writer harvest 路径。

## 3. 只读 post 采集命令

以下为未来经授权后的命令模板；本审查未执行。它们只读取设备字节流，不写设备、不落设备临时文件。

```sh
RUN=/path/to/e4f-run
mkdir -p "$RUN"

adb -s 7f95dee9 exec-out su -c 'cat /dev/block/sdf17' \
  > "$RUN/oplusreserve5-post.img"

adb -s 7f95dee9 exec-out su -c 'cat /proc/boot_dmesg' \
  > "$RUN/proc-boot_dmesg-post.raw"
```

必须同时保存 capture 命令、退出码、时间、serial/model/build/boot_id。post reserve5 必须是 67,108,864 bytes。

## 4. Host 验收命令

设：

```sh
PRE=/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130/preimage/oplusreserve5-pre.img
POST="$RUN/oplusreserve5-post.img"
SIDE="$RUN/proc-boot_dmesg-post.raw"
ANALYSIS="$RUN/reserve5-analysis"
VALIDATOR=/home/bruce/kernel_build/fx3_device_analysis/review-reserve5-ownership-20261130/validate_relaxed_diff.py
TOOLS=/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130/tools
```

### 4.1 size/hash

```sh
test "$(stat -c %s "$PRE")" = 67108864
test "$(sha256sum "$PRE" | awk '{print $1}')" = \
  2f07fb4ead8ca0cddac32462885844c3a4815465c9ae1cdc8003502a6f5a4449
test "$(stat -c %s "$POST")" = 67108864
sha256sum "$PRE" "$POST" "$SIDE" | tee "$RUN/post-sha256sums.txt"
```

### 4.2 用既有 analyzer 验证 slot/header 和 same-boot writer extent

```sh
python3 /home/bruce/kernel_build/fx3_device_analysis/reserve5-tools/reserve5_analyze.py \
  --pre "$PRE" --post "$POST" \
  --post-sidecar "$SIDE" \
  --out "$ANALYSIS" | tee "$RUN/reserve5-analyzer.stdout.txt"
```

从 JSON 中取 post slot3 的 final writer upper bound：

```sh
SLOT_END=$(python3 - "$ANALYSIS/report.json" <<'PY'
import json, sys
r=json.load(open(sys.argv[1]))
slots=r['inputs']['post']['slots']
s=[x for x in slots if x['physical_slot']==3]
if len(s)!=1:
    raise SystemExit('slot3 not found')
s=s[0]
b=s['active_boundary']
if s['bootcount'] != 1651:
    raise SystemExit(f"post slot3 bootcount={s['bootcount']} expected 1651")
if not b.get('upper_bound_is_final_writer_bound'):
    raise SystemExit('slot3 lacks final same-boot writer upper bound')
print(b['end_exclusive_upper_bound'])
PY
)
echo "SLOT_END=$SLOT_END" | tee "$RUN/slot-end.txt"
```

注意：`1651` 是当前冻结 preimage 的期望值。若实验前重新抓了新的 preimage，必须按新 pre bootcount 重新计算；不得沿用 1651。

### 4.3 收窄 relaxed byte-diff

本审查新增了只读 host 校验器：

`/home/bruce/kernel_build/fx3_device_analysis/review-reserve5-ownership-20261130/validate_relaxed_diff.py`

它已用合成 pre/post 通过一次 smoke test。运行：

```sh
python3 "$VALIDATOR" "$PRE" "$POST" \
  --slot-end "$SLOT_END" \
  -o "$RUN/relaxed-diff.json" | tee "$RUN/relaxed-diff.stdout.json"
```

通过条件：退出码 0 且 JSON `"valid": true`。该校验器硬性要求：

- pre/post 都是 64 MiB；
- header magic 均为 `PHOENIX2.0`；
- bootcount 正好增加 1；
- post slot 内有目标 stock `4.19.325-perf+` 和对应 `log number` 证据；
- 所有非 tail、非 40-byte header、非 active slot bound 内变化的 byte 都为 0。

### 4.4 E4f tail 解析

```sh
dd if="$POST" of="$RUN/oplusreserve5-tail-62_64.bin" \
  bs=4096 skip=15872 count=512 status=none
test "$(stat -c %s "$RUN/oplusreserve5-tail-62_64.bin")" = 2097152

python3 "$TOOLS/parse_reserve5_log.py" "$RUN/oplusreserve5-tail-62_64.bin" \
  -o "$RUN/e4f-tail-parse" | tee "$RUN/e4f-tail-parse.stdout.json"
```

功能性正证据仍要求：header magic `FX3E4LG1`、version/block size/count 正确、header/payload CRC 正确、block commit 正确、boot_magic 一致、records 含 `LOGGER_READY` 和 `RESV5_OPEN_OK` 等。旧 `FX3_515_RESERVE5_PROBE` 仍不算证据。

## 5. 无按键 no-OPLUS-writer read-only harvest 路径

若主线程不接受上述收窄 relaxed 验收，唯一严格路径是使用不含 OPLUS reserve5 writer 的 harvest boot。它不需要用户按键：

1. 在 stock Android 已回 adb 后，由 host 经授权执行 `adb -s 7f95dee9 reboot bootloader`；若已在 fastboot 则跳过。
2. host 执行一次性 `fastboot boot <reserve5-readonly-harvest.img>`；不 flash、不按电源/音量键。
3. harvest 镜像必须满足：
   - 使用受控 5.15 kernel/DTB，`CONFIG_OPLUS_FEATURE_KMSG_WB` 未启用，Image/CPIO 中无 `oplus_kmsg_wb`、Phoenix writer、`PHOENIX2.0` writer 路径；
   - initramfs 只加载经审查的 UFS host/PHY/crypto 依赖闭包，使 `sdf17` 可枚举；不加载 stock Android userspace，不启动 OPLUS log writer；
   - 对 `/dev/sdf17` 只 open/read，不 open-for-write、不 `pwrite`、不格式化、不 mount；
   - 复用项目已验证的 USB FunctionFS/`pyusb_read.py` 链，或暴露 adb shell；host 直接 stream 64 MiB 到 `oplusreserve5-post.img`。
4. harvest 镜像 hash、kernel config、module census、init 源码和 host capture 命令必须随 postimage 一并保存。
5. 严苛验收仍执行原报告中的 `check_reserve5_diff.py`：只有 `[62,64) MiB` 可变。

注意：不能用 stock kernel 做该 harvester，因为 stock kernel 自带/会运行 OPLUS writer；也不能用 stock Android/recovery root shell。必须是受控无-writer kernel/initramfs。该 harvester 的构建和设备运行不在本审查范围内，需要单独授权与审查。

## 最终裁决

- **宽泛 `[0,0x1401000)` mask：NO-GO。**
- **收窄到 40-byte header + 一个 same-boot-bound slot + tail：有条件 GO**，前提是完全执行第 4 节并通过 E4f parser。
- **若要求严格 tail-only diff：只能走第 5 节 no-OPLUS-writer harvest 路径；否则 NO-GO。**

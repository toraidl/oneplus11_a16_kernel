# PLAN U：E2c 同启动单页 UFS 写探针运行手册

**本手册是未来一次性设备运行模板。当前工作仅离线设计；本轮没有执行设备命令、构建或修改 E2c 镜像。所有涉及设备的命令均需等待新的现场授权。**

## 当前状态与硬门

- **[已观察]** PLAN 当前决定是 STOP。若 `STOP_ALL_TESTS` 存在，拒绝运行；不得删除、覆盖或自动清除 STOP。
- **[已观察]** 现有 E2c 启动清单中的镜像 SHA-256 是 `48ea0ccb5564e572c5438b8dbcd11c3ef3d248a416c5e0a3c2e5f3c1d5be156f`，但它只有只读 UFS 头探测；它不是本探针的候选镜像，也不包含写入接口。
- **[已证明]** 当前 custom ADB 只有小型只读 shell，没有 `push`/`sync`，`cat` 输出上限 3,000 字节；无法用现有镜像传输一页或采集 64 MiB 全盘。因此下列 `fx3-probe` 命令是**待实现接口**，不能对当前 E2c 镜像执行。
- **[假设/待测]** 只有在最小的单变量候选实现、离线审计及新候选镜像哈希完成，现场人员在场，用户为该镜像哈希和恰好一次 4,096 字节写入作出单独授权后，才可考虑运行。

## 运行前准备（主机；当前不执行）

1. **[假设/待测]** 创建独立 RUN 目录；原始镜像、命令输出、日志、前后镜像及身份 sidecar 都只追加保存，不覆盖。
2. **[假设/待测]** 保存本次候选启动镜像 SHA-256、构建输入清单和一次性授权记录。授权记录至少包含：设备 serial、候选镜像 SHA-256、最大启动数 `1`、最大 block pwrite 调用数 `1`、pwrite 长度 `4096`、offset `0x03fff000`、授权时间/操作者、RUN 目录、紧急停止条件。任何哈希不符则 STOP。
3. **[假设/待测]** 检查 STOP：

   ```bash
   STOP=/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/STOP_ALL_TESTS
   if test -e "$STOP"; then echo "STOP active; abort without clearing"; exit 90; fi
   ```

4. **[假设/待测]** 现场核对设备贴纸/序列号、型号 PEDM00、SoC kona、供电、正常 stock 恢复路径、人员可操作性；历史 USB serial `FX3ADB0001` 只作模板，不能代替当次核验。
5. **[假设/待测]** `pre-registered-nonce.json` 必须在启动前复制到不可改写的 RUN 记录并记其 SHA-256；不得为同一次实验重新生成 nonce 或重用本 nonce 做第二次写。
6. **[假设/待测]** 在前述现场门全部通过且操作者开始唯一观察计时后，只允许一次临时 `fastboot boot`；不得 `flash`。候选路径和哈希必须填为已经离线审计的实际产物，不可使用当前 48ea…d5be156f 只读镜像：

   ```bash
   FB_SERIAL='<本次现场确认的 fastboot serial>'
   IMG=/path/to/audited/phase2-ufs-e2c-probe.img
   IMG_SHA256='<本次授权记录中的完整 64 位哈希>'
   test "$(sha256sum "$IMG" | awk '{print $1}')" = "$IMG_SHA256" || exit 94
   fastboot -s "$FB_SERIAL" boot "$IMG"
   ```

## 启动后身份与 preimage（未来候选接口）

以下命令约定新候选实现 `fx3-probe` 的 ADB built-in。当前镜像不认识它们。`fx3-probe export-pre` 必须通过 ADB packet streaming 将原始 64 MiB 读流逐字节送到主机，不得缓存或截断为现有 3,000 字节 shell buffer。

```bash
SER=FX3ADB0001
RUN=/path/to/authorized-run
adb devices -l | tee "$RUN/adb-devices.txt"
adb -s "$SER" get-state | tee "$RUN/adb-state.txt"
adb -s "$SER" exec-out fx3-probe identity --json > "$RUN/identity-before.json"
adb -s "$SER" exec-out fx3-probe export-pre > "$RUN/pre-64MiB.img"
sha256sum "$RUN/pre-64MiB.img" | tee "$RUN/pre.sha256"
test "$(stat -c %s "$RUN/pre-64MiB.img")" = 67108864 || exit 91
```

- **[假设/待测]** `identity-before.json` 必须含当前 boot ID、model/SoC/build、唯一 `PARTNAME=oplusreserve5` 设备、父 sysfs canonical path、父 major:minor/DISKSEQ、分区 major:minor、start、size、逻辑块大小和设备节点映射。
- **[假设/待测]** 主机只在候选项恰好一个、`size * 512 == 67108864`、partition 节点与 sysfs major:minor 一致、字段齐全且符合用户对当前设备授权的情况下继续。将身份元组与 pre SHA-256 写入授权 sidecar；不以 `sdf17` 名字或相似容量单独判定身份。
- **[假设/待测]** 生成页及差异描述符：

   ```bash
   python3 /home/bruce/kernel_build/fx3_device_analysis/e2c-probe-design-20261201/scripts/make_probe_page.py \
     --preimage "$RUN/pre-64MiB.img" \
     --nonce-file /home/bruce/kernel_build/fx3_device_analysis/e2c-probe-design-20261201/pre-registered-nonce.json \
     --page-out "$RUN/probe-page.bin" \
     --descriptor-out "$RUN/expected-diff.json"
   sha256sum "$RUN/probe-page.bin" "$RUN/expected-diff.json" | tee "$RUN/probe-artifacts.sha256"
   ```

## 分页暂存、唯一写入与同启动 postimage

**以下接口都需在新候选内实现并离线审计；当前 E2c 没有这些命令。** 新 built-in 必须只在 initramfs RAM 中暂存 page，并拒绝分区未唯一绑定、身份元组/boot ID 改变、全盘现值不再匹配 pre SHA、nonce/counter/page CRC/offset/长度错误或已写过的请求。

```bash
# 每个命令把 512 字节（1024 个 hex 字符）存入 RAM；共 8 块，偏移是 page 内偏移。
python3 - "$RUN/probe-page.bin" "$SER" <<'PY'
import pathlib, subprocess, sys
page = pathlib.Path(sys.argv[1]).read_bytes()
serial = sys.argv[2]
if len(page) != 4096:
    raise SystemExit("expected exactly 4096 bytes")
for offset in range(0, len(page), 512):
    cmd = "fx3-probe stage-chunk %d %s" % (offset, page[offset:offset+512].hex())
    subprocess.run(["adb", "-s", serial, "shell", cmd], check=True, timeout=10)
PY

# 确认目标身份仍与 pre sidecar 相同；新 built-in 校验完整 pre SHA 后仅发起一次 pwrite。
adb -s "$SER" exec-out fx3-probe identity --json > "$RUN/identity-immediate-before-write.json"
PRE_SHA=$(sha256sum "$RUN/pre-64MiB.img" | awk '{print $1}')
PAGE_SHA=$(sha256sum "$RUN/probe-page.bin" | awk '{print $1}')
IDENTITY_TUPLE_SHA='<fx3-probe identity --json 返回并写入 sidecar 的规范化 tuple_sha256>'
adb -s "$SER" shell "fx3-probe write-once --pre-sha256 $PRE_SHA --page-sha256 $PAGE_SHA --identity-sha256 $IDENTITY_TUPLE_SHA --offset 0x03fff000 --length 4096"
```

**[假设/待测]** 新 built-in 必须比较完整的 `--pre-sha256` 与当前全盘读哈希、比较 `--page-sha256` 与 RAM 暂存页、规范化并比较身份 tuple、重查 boot ID 和唯一 PARTNAME，并验证固定 offset/length。成功日志必须分别证明 `identity_gate=PASS`, `preimage_sha256=PASS`, `pwrite_calls=1`, `pwrite_ret=4096`, `fsync_ret=0`, `close_rc=0`, `reopen_rc=0`, `readback_len=4096`, `readback_matches=1`。只允许一个请求被接受；设备端持久化的一次性 guard 在本 boot 内不得重置。任何非零/缺失字段都 STOP，不重发。

```bash
# 在同一个 boot、同一身份 tuple 下读取完整 64 MiB postimage；保存前后 boot-id sidecar。
adb -s "$SER" exec-out fx3-probe identity --json > "$RUN/identity-post-before.json"
adb -s "$SER" exec-out fx3-probe export-post > "$RUN/post-64MiB.img"
adb -s "$SER" exec-out fx3-probe identity --json > "$RUN/identity-post-after.json"
sha256sum "$RUN/pre-64MiB.img" "$RUN/post-64MiB.img" \
  "$RUN/probe-page.bin" "$RUN/expected-diff.json" | tee "$RUN/same-boot-sha256sums.txt"
test "$(stat -c %s "$RUN/post-64MiB.img")" = 67108864 || exit 92
python3 /home/bruce/kernel_build/fx3_device_analysis/e2c-probe-design-20261201/scripts/validate_same_boot.py \
  "$RUN/pre-64MiB.img" "$RUN/post-64MiB.img" \
  "$RUN/probe-page.bin" "$RUN/expected-diff.json" \
  --report "$RUN/same-boot-validation.json"
```

**[假設/待測]** Host acceptance also requires the three same-boot identity files to contain identical boot ID and identity tuple, capture commands to return zero, and pre/post file sizes to be exactly 67,108,864 bytes. Validator rc must be 0 and `valid=true`. Preserve every raw file on failure.

## 480-second observation cap and aborts

- **[假設/待測]** Start one wall-clock timer at the end of successful candidate handoff; the entire observation window ends at 480 seconds. Do not extend it for a slow enumeration, rerun the image, or issue another write.
- **[假設/待測]** Abort and latch STOP on multiple/no reserve5 matches, tuple/boot-ID changes, preimage mismatch, malformed page, failed/short pwrite, fsync/readback error, USB/ADB disconnect before complete post capture, reset/oops/panic, unexpected EDL/recovery, host timeout, post length/hash/diff failure, or any evidence that another writer touched the range.
- **[假设/待测]** After a write or ambiguous loss of connection, never retry, restore the preimage, clear the page, mount the partition, run fsck, reboot manually, flash, erase, format, or use EDL as part of this rung. Preserve logs and stop for review.

## Return-to-stock acceptance

- **[假设/待测]** Capture the strict same-boot postimage before allowing the candidate's already-approved stock-return path to proceed. The observed E2c runner returned to stock during the historical UFS probe run, but the candidate does not yet implement this write flow.
- **[假设/待测]** After the one permitted return, require the expected device serial/model/SoC, stock kernel/build, `sys.boot_completed=1`, and a newly recorded boot ID. Re-enumerate by the same `PARTNAME` gate; do not assume the former `sdf17` name or major:minor persists across boot.
- **[假设/待测]** Read the probe page only after identity is re-established; require exact expected 4,096-byte content. This supports reboot persistence of that page across the observed return. It does not prove power-loss durability or general flash reliability.
- **[假设/待测]** Once a fresh stock ADB identity sidecar selects the current reserve5 node, a read-only page capture can use:

   ```bash
   STOCK_SERIAL='<本次确认的 stock ADB serial>'
   NODE='<node from this stock boot identity sidecar>'
   adb -s "$STOCK_SERIAL" exec-out su -c "dd if=/dev/block/$NODE bs=4096 skip=16383 count=1 2>/dev/null" \
     > "$RUN/page-after-stock-return.bin"
   test "$(stat -c %s "$RUN/page-after-stock-return.bin")" = 4096 || exit 93
   cmp "$RUN/probe-page.bin" "$RUN/page-after-stock-return.bin" || exit 93
   ```
- **[未知]** A full reserve5 image after stock has booted may include legitimate Phoenix/stock-writer changes. Therefore do not apply the one-page-only validator across the reboot unless a separately reviewed same-boot ownership protocol proves no other writer ran. Report post-return page survival separately from strict same-boot diff acceptance.
- **[假设/待测]** Normal stock return is a separate acceptance item: if stock identity/boot completion fails by 480 seconds, report return-path failure even if the same-boot write/readback previously passed; do not relaunch.

## 结果解释

| 结果 | 能证明 | 不能证明 / 动作 |
|---|---|---|
| 身份歧义或 pre 条件失败，设备端零次 pwrite | 本次门控拒绝写入 | 不证明 reserve5 不存在、不可写或 UFS 故障；保持 STOP。 |
| 同启动 validator PASS，且写日志全部符合 | 该次身份元组下恰好一页与预期相符，采集到的 64 MiB 中其他字节相同 | 不定位 UFS 根因，不证明其他启动/设备可靠性，也不证明 stock init 曾运行失败。 |
| `pwrite`/fsync/readback 错，或 validator FAIL | 本次探针验收失败；保存部分写入可能性 | 不要重试或回写；不能只凭错误分类为介质损坏。STOP 并检查原始证据。 |
| 写后断联、超时或 post 缺失 | 探针结果未知；写是否发生、影响范围是否仅一页均未证明 | 不重试；等待人工恢复并保留证据。 |
| Same-boot PASS，但 stock 未正常返回 | 写路径在已收集同 boot 字节上的验收通过 | stock 返回未通过；不将两个结论混为一谈，不补跑。 |
| Stock 正常返回且重启后页仍逐字节匹配 | 该页在本次返回路径后仍可读，支持跨该次重启保存 | 不证明掉电持久性；若 stock writer 同时改了其它区域，严格全盘 one-page 条件只适用于重启前的同启动 pre/post。 |

## 最小单变量代码增量（只作设计，不构建/启动）

- **[已证明]** 当前 E2c `phase2_ufs_e2_probe()` 只读 sysfs/dev header；ADB command dispatcher 仅有上述内建只读命令，没有块设备写调用、页上传或全盘流输出。
- **[假设/待测]** 新候选唯一增量应限定为一个 PLAN-U probe state machine，放在当前 E2c 只读枚举和正常既定返回路径之间：新增可回压的 ADB raw streaming 读出（严格 64 MiB pre/post）、RAM-only 分块暂存页、同启动完整身份/哈希门、一次 `pwrite` + `fsync` + close/reopen readback、明确审计日志。保持 kernel、DTB、模块及加载顺序、USB/ADB/FFS 枚举、其它诊断、返回窗口完全不变。
- **[假设/待测]** 仅增加常规 ADB `push` 或调用 shell `dd` 不符合要求：现有 endpoint 没有 sync 服务；通用 shell 写命令不能确保身份闸门、恰好一次 pwrite、fsync 语义和禁止重试。
- **[未知]** 新 streaming ADB 与 writer 增量会如何影响 USB 时序、返回路径和 480 秒窗口，必须先在 host fake-device/state-machine harness 审计；不得在本任务内 build 或 boot。

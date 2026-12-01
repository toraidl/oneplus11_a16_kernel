# E2c same-boot reserve5 single-page probe design

**Scope:** offline host tooling and a future-run design for PLAN rung U. No device access, boot, flash, build, or image modification was performed for this delivery.

## Evidence labels

- **[OBSERVED]** appears in a preserved capture or run record.
- **[PROVEN]** follows directly from inspected bytes, source, or deterministic host-tool logic.
- **[ASSUMED]** is a proposed future-run condition and must be checked on that boot.
- **[UNKNOWN]** is not answered by the inspected evidence.

## Resolve the `sdf` identity conflict

- **[OBSERVED] E1 summary:** `review-ufs-avb-20261130/E1-PARTNAME-RESULT.md` says its read-only `/sys/class/block/<dev>/uevent` collection saw `sdf` as an 8 MB disk with no partitions.
- **[OBSERVED] E2c raw FFS:** `exp-boot1/device-logs/usbfix-msm-dwc3-ufs-e2c-20261130/ffs-capture.bin`, split-lines 2039–2054, contains the exact lines below. The file SHA-256 is `640c9258ef8b9202704508476cc289bb9840aeca1c415b9dc0af78873cd9da3a`.

```text
[   18.973959][  T179] sd 0:0:0:5: [sdf] 107520 4096-byte logical blocks: (440 MB/420 MiB)
[   18.974027][  T179] sd 0:0:0:5: [sdf] Write Protect is off
[   18.974035][  T179] sd 0:0:0:5: [sdf] Mode Sense: 00 32 00 10
[   18.974125][  T179] sd 0:0:0:5: [sdf] Disabling FUA
[   18.974133][  T179] sd 0:0:0:5: [sdf] Write cache: enabled, read cache: enabled, doesn't support DPO or FUA
[   18.974179][  T179] sd 0:0:0:5: [sdf] Optimal transfer size 524288 bytes
[   18.977180][  T179]  sdf: sdf1 sdf2 sdf3 sdf4 sdf5 sdf6 sdf7 sdf8 sdf9 sdf10 sdf11 sdf12 sdf13 sdf14 sdf15 sdf16 sdf17 sdf18
[   18.978491][  T179] sd 0:0:0:5: [sdf] Attached SCSI disk
```

- **[PROVEN]** E2c's kernel log reports 107,520 logical blocks of 4,096 bytes: 440,401,920 bytes (420 MiB), and a partition scan with `sdf1` through `sdf18`. This is inconsistent with the E1 summary's 8 MB unpartitioned `sdf`.
- **[PROVEN]** These are observations from different runs / images. They do not establish a contradiction within one boot, and `sdf` is an enumeration name that must not be treated as a stable partition identity.
- **[UNKNOWN]** The E2c FFS excerpt does not include `PARTNAME`, child start sector, partition byte size, parent `DISKSEQ`, or a full parent sysfs path. It does not prove `sdf17` is `oplusreserve5` and does not prove that any matching node is safely writable.
- **[PROVEN]** `execution-started.json` binds the tested image hash to `48ea0ccb5564e572c5438b8dbcd11c3ef3d248a416c5e0a3c2e5f3c1d5be156f`; `host-adb.log` shows serial `FX3ADB0001` and `echo hello`. The echo proves command transport only.
- **[PROVEN]** E2c `init_kexecfull.c`'s UFS E2 helper opens probed block nodes `O_RDONLY`, reads at most 8,192 bytes, and reports partition-header results. It contains no reserve5 write-probe path. Its custom ADB supports a small built-in command set (`echo`, `uname`, `id`, `cat`, `dmesg`, `help`, `phase2-exit`); `cat` output is capped at 3,000 bytes, and the protocol rejects non-shell services. It does not provide `push`, `sync`, or a 64 MiB stream.
- **[PROVEN]** The E2c builder pins its firststage/clockfix inputs and documents its only functional delta as the read-only UFS header probe. Its preserved static audit says `63/63` checks passed, including `e2_added_lines_no_block_write_or_mount=true`; that is static/package evidence, not evidence of a write path or the future candidate.
- **[PROVEN]** The requested `summary.json` is absent from the E2c run directory. This design uses the raw FFS capture, `execution-started.json`, `host-adb.log`, `ffs-validation.json`, and runner records; it does not invent a summary artifact.

### Mandatory same-boot identity gate

> **2026-12-01 实测：** stock 4.19 暴露 `PARTNAME=oplusreserve5`，5.15
> custom kernel 暴露 `PARTNAME=opporeserve5`；GPT 原始名称是
> `opporeserve5`。gate 必须接受两种 PARTNAME 与 GPT 名称别名，但仍按
> PARTN、sysfs start/size、父子 dev_t、GPT GUID 和 boot_id 绑定。不要
> 只匹配 `oplusreserve5`，也不要只依赖 `sdf17` 字母。

- **[ASSUMED]** A future candidate must enumerate the live block tree and find exactly one child whose uevent has the exact line `PARTNAME=oplusreserve5`. Zero or multiple matches mean **zero writes**.
- **[ASSUMED]** Before reading the preimage and immediately before writing, bind and compare this tuple from the same boot: partition `PARTNAME`; parent canonical sysfs path; parent `MAJOR:MINOR` and `DISKSEQ` (when exported); parent device name; partition `MAJOR:MINOR`; `start` sector; `size` sector count; parent logical block size; and boot ID. Reject missing or changed fields.
- **[ASSUMED]** Linux sysfs partition `start` and `size` are in 512-byte sectors. Require `size * 512 == 67,108,864` bytes exactly and require the target path to resolve to the same block major:minor as the matched sysfs node. Do not assume `sdf17`; record it only if the current tuple resolves there.
- **[ASSUMED]** Save a pre-capture identity sidecar before page generation. The write helper must re-read the tuple and boot ID just before opening the target. Any mismatch, stale boot ID, or ambiguity is a zero-write abort. Capture pre and post in the same boot; the host validator itself cannot prove boot identity.
- **[ASSUMED]** The operator must approve one candidate image hash and exactly one 4,096-byte write in a signed/recorded one-shot authorization. This design delivery does not authorize a device run and does not clear STOP state.

## Probe page and write contract

**[ASSUMED / future-run gate]** The target partition must be proven to be exactly 64 MiB on the selected boot. The only target range is `[0x03fff000, 0x04000000)` relative to that partition: one 4,096-byte page at the end of the authorized `[0x03e00000,0x04000000)` tail.

**[PROVEN: host-tool format]** `make_probe_page.py` defines this page layout:

| Byte offsets in page | Encoding | Field |
|---:|---|---|
| `0x000–0x007` | 8 bytes | Magic `FX3UFSU1` |
| `0x008–0x00b` | little-endian u32 | Version `1` |
| `0x00c–0x00f` | little-endian u32 | Header length (`68`) |
| `0x010–0x01f` | 16 bytes | Pre-registered run nonce |
| `0x020–0x02f` | 16 bytes | First 16 bytes of the full preimage SHA-256 |
| `0x030–0x037` | little-endian u64 | Run-local monotonic ordinal (this registration uses `1`) |
| `0x038–0x03f` | little-endian u64 | Absolute partition-relative page offset (`0x03fff000`) |
| `0x040–0x043` | little-endian u32 | CRC32 of all 4,096 bytes with this field zeroed |
| `0x044–0xfff` | bytes | Must be all zero |

- **[PROVEN]** `make_probe_page.py` rejects a non-64-MiB preimage, requires a pre-registered 16-byte nonce and nonzero u64 counter, builds the exact format, and writes a descriptor binding the preimage hash, expected page hash, expected full postimage hash, target offset and exact one-write contract. Output files are created exclusively and are not overwritten.
- **[ASSUMED]** Device writer contract: compare current boot ID and identity tuple; verify the complete live 64 MiB read matches the frozen preimage SHA-256; stage and verify the exact expected page in RAM; open the matched block node once with write access; issue exactly one `pwrite(fd, page, 4096, 0x03fff000)` and require return `4096`; call `fsync(fd)` and require return `0`; close; reopen read-only; read exactly 4,096 bytes and compare byte-for-byte; close. No retry, second write, mount, format, unrelated file write, or fallback path.
- **[ASSUMED]** Any page-stage, identity, preimage, pwrite, fsync, close/reopen, readback, or timeout error aborts the run and latches STOP. A partial/failed write is not repaired in place. Preserve evidence and do not retry.

## E4f tail-format coexistence

- **[PROVEN]** E4f's 2 MiB tail starts at `0x03e00000`; its first page is the `FX3E4LG1` header. The current parser defines 511 data blocks after that header, with data-block index 510 at tail offset `0x1ff000`, exactly absolute reserve5 offset `0x03fff000`.
- **[PROVEN]** The probe page therefore occupies the final E4f ring block. Treating it as an ordinary E4f block is unsafe even if its magic usually differs: an arbitrary nonce/hash/counter/CRC payload must not be parsed as a log block.
- **[ASSUMED]** Coexistence rule: reserve physical data-block index 510 permanently for `FX3UFSU1`; before combining the probe with any E4f logger, change that logger to 510 data blocks (indices 0–509), change header `block_count` to 510, prevent all writes to index 510, and update its parser to recognize and validate the probe page at the fixed absolute offset as a separate record. Old 511-block E4f parsers are not compatible with this new shared-tail contract.
- **[UNKNOWN]** This delivery does not modify E4f's logger or parser, and no claim is made that an existing parser will safely handle a probe page.

## Host validation contract

```bash
python3 scripts/make_probe_page.py \
  --preimage /path/to/same-boot-pre-64MiB.img \
  --nonce-file pre-registered-nonce.json \
  --page-out /path/to/run/probe-page.bin \
  --descriptor-out /path/to/run/expected-diff.json

python3 scripts/validate_same_boot.py \
  /path/to/same-boot-pre-64MiB.img \
  /path/to/same-boot-post-64MiB.img \
  /path/to/run/probe-page.bin \
  /path/to/run/expected-diff.json \
  --report /path/to/run/validation.json
```

- **[PROVEN]** `validate_same_boot.py` exits zero only when both images are exactly 64 MiB; the descriptor binds the actual preimage; the expected page file is 4,096 bytes and matches its descriptor; the post page equals all expected bytes and differs from the pre page; no byte outside the page changed; and the postimage full hash equals the descriptor's predicted hash. Wrong offset, extra-region changes, truncation, torn/short page, no write, or wrong expected input fail.
- **[PROVEN: limit]** Image comparison cannot prove how many kernel write syscalls occurred. If an incomplete write leaves bytes that already equal the expected zero padding, its final image can be byte-identical to the intended page. Therefore the separate device receipt must establish `pwrite_ret=4096` from the single call; host image validation establishes byte outcome and strict diff only.
- **[PROVEN]** Byte comparison cannot establish that captures share a boot. Keep pre/post boot ID, device identity, capture start/end, exit codes, exact lengths, and hashes in the operator sidecar. Reject missing or different boot IDs before interpreting the validator result.
- **[PROVEN]** The fake-disk suite uses a sparse 64 MiB image with sentinels around the page and E4f header/tail, and covers correct write, wrong offset, wrong size, unrelated page, short write, injected EIO, torn page, no write, and image-size mismatch. It is authored but not run in this offline delivery.

## Provenance and hashes

See `manifest.json` for SHA-256 values of the inspected raw evidence and delivered source files. The preimage is a future-run input, so its hash and expected postimage hash are intentionally created in that run's descriptor rather than guessed here.

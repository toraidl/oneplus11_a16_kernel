# PEDM00 reserve snapshot and 5.15 logger status

## Capture

- Device: USB serial `7f95dee9`, PEDM00 / OP4E5D, incremental `C.3601857-f47121-f4775e`.
- Stock state: `normal`, `boot_completed=1`, `4.19.325-perf+ #155`, SELinux Enforcing.
- reserve5 snapshot time: device clock `Sat Nov 28 23:43:18 CST 2026`.
- Full raw partition: [`oplusreserve5.raw`](oplusreserve5.raw), 67,108,864 bytes (64 MiB), SHA256 `44276cf6e73399e70fd6a80745506d575b345ad1d3da3e6dda35fd9e8cde4f28`.
- Read command: `adb -s 7f95dee9 exec-out su -c 'cat /dev/block/sdf17' > oplusreserve5.raw`. Data streamed directly to the host; no device temporary file or partition write.
- Same-boot `/proc/boot_dmesg`: [`proc-boot_dmesg.raw`](proc-boot_dmesg.raw), 1,778,644 bytes, SHA256 `b9505b188520855affff95ebf9fcc880311ddd971c6675f06051368c2c0997b6`.
- `/proc/boot_dmesg` command: `adb -s 7f95dee9 exec-out su -c 'cat /proc/boot_dmesg' > proc-boot_dmesg.raw`.

## Partition identity, sizes, and known use

The live `/dev/block/by-name` links were read on this device. Sizes were measured by counting bytes streamed from each block node; reserve2–4 payloads were not saved or inspected.

| Label | Live target | Measured size | Use/source evidence |
|---|---|---:|---|
| `oplusreserve2` | `/dev/block/sdf14` | 134,217,728 B (128 MiB) | Live `/vendor/etc/fstab.qcom:118-119` declares ext4 mounts at `/mnt/vendor/oplusreserve` and `/mnt/oplus/op2`. The current mount view shows tmpfs overlays at `/mnt/oplus/op2` and minidump subdirectories; the producing component and payload remain unknown. |
| `oplusreserve3` | `/dev/block/sdf15` | 67,108,864 B (64 MiB) | The checked stock and donor `shutdown_detect` sources name this label for shutdown kmsg/status data. This is a shutdown-detect path, not evidence of a continuously active panic logger. |
| `oplusreserve4` | `/dev/block/sdf16` | 33,554,432 B (32 MiB) | No writer/payload was established in the checked source and captures. The label alias alone does not establish use. |
| `oplusreserve5` | `/dev/block/sdf17` | 67,108,864 B (64 MiB) | Stock 4.19 `oplus_kmsg_wb` runtime records and this raw snapshot confirm the Phoenix kernel log ring. This is the relevant partition for the current investigation. |

The full mount and device-link metadata is in [`device-metadata.txt`](device-metadata.txt); `/proc/boot_dmesg` preflight is in [`boot-dmesg-preflight.txt`](boot-dmesg-preflight.txt). The static source audit is [`parallel-audit-oplusreserve-515-20261128.md`](../../../parallel-audit-oplusreserve-515-20261128.md).

## Geometry and slot chronology

The fresh 64 MiB image confirms the target layout directly:

- The UEFI/header area is at the start; the stock Phoenix writer reports `KERNEL_HEAD_OFFSET=4 MiB` and `HEADER_BLOCK=1`.
- Kernel records begin at `0x401000` (4 MiB + 4096 bytes).
- Eight slots are each `512 * 4096 = 0x200000` bytes. Each raw slot contains one `Linux version`, one `Now kernel boot count N ... log number:[i / 8]`, and one `Write back start offset` equal to the slot base.
- All observed entries satisfy `N % 8 == i`; the physical slot and embedded slot number agree.

| Slot | Boot count | Kernel release | Write start | First normal stop marker (absolute offset) | Later stale timeout marker (absolute offset) |
|---:|---:|---|---:|---:|---:|
| 0 | 1472 | `4.19.325-perf+` | `0x401000` | `0x48b6fa` | `0x4b1c86` |
| 1 | 1473 | `4.19.325-perf+` | `0x601000` | `0x685b00` | `0x6b5c46` |
| 2 | 1474 | `4.19.325-perf+` | `0x801000` | `0x88a025` | `0x8b52dd` |
| 3 | 1475 | `4.19.325-perf+` | `0xa01000` | `0xa88252` | `0xab821e` |
| 4 | 1476 | `4.19.325-perf+` | `0xc01000` | `0xc898ec` | `0xcc808e` |
| 5 | 1477 | `4.19.325-perf+` | `0xe01000` | `0xe867be` | `0xf3b680` |
| 6 | 1478 | `4.19.325-perf+` | `0x1001000` | `0x1086157` | `0x10bdebe` |
| 7 | 1479 | `4.19.325-perf+` | `0x1201000` | `0x128633a` | `0x1293f86` |

The first normal-stop marker in every slot is `system_server init ready, stop record`; later `system_server init not ready before timeout` and additional `Stop record` lines occur after that marker and were not attributed to the same active boot. Nonzero tail length is not an active-record boundary: the raw file retains bytes from earlier slot occupants.

For the latest slot 7 / bootcount 1479, `/proc/boot_dmesg` independently records the current writer's start offset `18,878,464` (`0x1201000`), normal stop at 9.472636 s, and finish at 13.089404 s with `write_block_cnt=142`. At 4096 bytes per completed block, that bounds the written extent from `0x128f000` through less than `0x1290000` (the final partial length is not recorded). The later stale timeout line at `0x1293f86` is beyond this maximum. The current snapshot therefore has a validated active/stale separation without relying on whole-image string hits.

The newest eight saved records all identify stock `4.19.325-perf+ #155`; none contains a 5.15 kernel record. This says what was written to reserve5 on this stock snapshot. It does not supply a 5.15 TLMM failure trace.

## Logger enablement in the tested 5.15 image

- Stock runtime is directly confirmed in the same-boot `/proc/boot_dmesg`: `kernel_log_wb_int`, `Start reserve_log_main`, `success to get dev block`, bootcount 1479 / slot 7, `Write back start offset 18878464`, and `system_server init ready`.
- The same stock boot logs `oplus kernel_log: PARTLABEL=kernel_log not found`. That is the separate `kernel_log_v2` path and does not identify reserve5 as its target.
- The donor source `oplus_kmsg_wb.c` targets `PARTLABEL=oplusreserve5`, but source presence is not enablement. The exact frozen 5.15 image/config and module census were reviewed in [`parallel-audit-oplusreserve-515-20261128.md`](../../../parallel-audit-oplusreserve-515-20261128.md): KMSG_WB and KERNEL_LOG_V2 are not enabled, the initramfs has no Phoenix/kmsg writer module, and it has no UFS/block/PHY chain. The current candidate cannot be expected to persist its own 5.15 logs to reserve5.
- The checked writer retries reserve5 lookup for about five seconds and is a polling/synchronous-write thread, not a guaranteed panic-time recorder. Do not add it or the UFS stack to the current TLMM experiment; that would change its inputs.


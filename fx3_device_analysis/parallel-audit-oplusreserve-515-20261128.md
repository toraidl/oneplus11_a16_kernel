# PEDM00 / OP4E5D reserve partition and 5.15 writeback audit

**Scope:** Only the Find X3 artifacts in this checkout: PEDM00 / OP4E5D, serial `7f95dee9`, stock `4.19.325-perf+`, and the local 5.15.197 experiment. No device commands were run. No source, candidate, or prior report was changed. Conclusions below separate source facts, captured evidence, and unknowns.

## Findings at a glance

- **Confirmed:** Stock 4.19 wrote the `FINDX3_INITPANIC_START` marker into reserve5 slot 4, bootcount 1188. The active/stale boundary was byte-checked against the pre-image. Earlier reserve5 triage was real and did not rely on whole-image `strings` alone.
- **Confirmed:** A 5.15 vendor source implementation of `oplus_kmsg_wb` exists and targets `oplusreserve5`. That does **not** mean it entered the current experiment. The exact current `Image` has no enabled KMSG_WB/KERNEL_LOG_V2 config; its CPIO has no Phoenix/kmsg writer module and no UFS chain.
- **Confirmed:** The latest archived TLMM failure evidence is from Nov 28. The B1 recovery archive has bootloader log and an empty Recovery pstore directory; B2 returned to stock without a Recovery archive. Neither has a new reserve5 post-image. The latest saved reserve5 image is from Nov 27 17:38; its parsed slots 1193–1200 are all stock 4.19. The latest TLMM attempt's reserve5 state remains unknown until the device owner performs the already-planned read-only extraction.
- **Not equivalent:** Stock 4.19 builds both `oplus_kmsg_wb.o` and `oplus_kernel_log_v2.o`; the checked 5.15 Phoenix Makefile builds only `oplus_kmsg_wb.o`. `kernel_log_v2` targets `PARTLABEL=kernel_log`, while `oplus_kmsg_wb` targets reserve5.

## 1. What is known about reserve2–5

| Partition | Confirmed evidence for this target | Writer / payload status |
|---|---|---|
| `oplusreserve2` (`/dev/block/sdf14`) | Target map in `PROGRESS.md:272-280`; stock fstab mounts it at `/mnt/vendor/oplusreserve` and `/mnt/oplus/op2` (`vendor_meta/fstab.qcom:118-119`). | **Unknown.** The local kernel sources and captures reviewed here do not establish who writes its contents. The fstab proves a mount/use path, not the producing component or payload. |
| `oplusreserve3` (`/dev/block/sdf15`) | Both stock 4.19 and donor 5.15 `shutdown_detect.c` name `/dev/block/by-name/oplusreserve3`. They write shutdown kmsg at offset 61 MiB and shutdown status at offset 0 (`drivers/soc/oplus/system/shutdown_detect/shutdown_detect.c:71-94,392-409,411-445`; `oneplus11_a16/vendor/oplus/kernel/dfr/common/shutdown_detect/shutdown_detect.c:86-105,881-930`). | **Source-confirmed intended writer:** shutdown-detect path stores kernel log and shutdown timeout/status data. It is triggered by the shutdown-detect timeout flow (`oneplus11_a16/vendor/oplus/kernel/dfr/common/shutdown_detect/shutdown_detect.c:1035-1098`), so it is not evidence of a general panic logger. Whether that module was loaded on a particular 5.15 attempt is not established. |
| `oplusreserve4` (`/dev/block/sdf16`) | Target map in `PROGRESS.md:272-280`; Recovery/bootloader captures show partition-name aliasing `opporeserve4->oplusreserve4` (for example `device-logs/usbfix-tlmm-v30h-B1-read-23-34/rec-boot_dmesg.txt`). | **Unknown.** The alias proves the label normalization only. No writer or payload was established in the audited source/captures. |
| `oplusreserve5` (`/dev/block/sdf17`) | Target map in `PROGRESS.md:272-280`; 64 MiB pre/post images and slot analysis are present under `exp-boot1/device-logs/`. | Stock 4.19 `oplus_kmsg_wb` and the 5.15 donor source both target this label. Stock runtime writeback is directly proven by the bootcount-1188 marker. The current experimental 5.15 image does not include that writer. |

Scope limit: “unknown” means no writer was demonstrated in the checked PEDM00 sources or saved captures. Proprietary bootloader/firmware code was not exhaustively audited, so absence of an audited kernel writer is not proof that no other component writes the partition.

### reserve5 layout and past checks

The Find X3 dump evidence revalidates the sample geometry for these 64 MiB files: UEFI/header area occupies the start; kernel records start at 4 MiB + 4096 bytes; eight 2 MiB slots follow. Slot headers carry `boot count N` and `log number`, and the records are sorted by bootcount with `N % 8` checked against the slot. See `device-logs/reserve5-slot-analysis.txt`; it identifies the same 64 MiB pre/post snapshots and their active ends. This is target evidence, not an assumption imported from another device.

- The Nov 27 initial 64 MiB pre/post comparison changed slot 3 from bootcount 1186 to 1187; its in-record kernel release stayed `4.19.325-perf+`. `PROGRESS.md:895-918` explicitly rejected that as evidence of a 5.15 boot.
- The later stock panic control wrote `FINDX3_INITPANIC_START` into slot 4 / bootcount 1188. `device-logs/stockpanic1/stale-slot-validation.txt` verifies the marker at post offset `0x405d7` and that the same-slot pre/post stale tail begins at `0x40f51`; the marker is before that boundary. The valid active record includes `Run /init as init process` immediately before the marker. This establishes a successful stock 4.19 reserve5 write, not a 5.15 write (`PROGRESS.md:986-1010`).
- Later module-init tests again read reserve5 before/after. The retained evidence says the 5.15 probes produced no new marker; bootcounts in the snapshots were stock 4.19 records (for example `PROGRESS.md:1338-1358` and `1741-1748`). The old `stockresv1` tail marker is explicitly identified as stale stock-control output, not a 5.15 write.
- **Recent TLMM gap:** The Nov 28 v30h B1 Recovery archive has `rec-boot_dmesg.txt`, `rec-pstore-ls.txt` (empty directory), and `rec-resetlines.txt` (`PM: HARD RESET by PS_HOLD`), but no reserve5 image (`device-logs/usbfix-tlmm-v30h-B1-read-23-34/`). B2 has no FFS capture and returned to normal stock, with no Recovery dump or reserve5 image (`.../usbfix-tlmm-v30h-B2-read-35-45/`). The v30c lower and v30f B1 recovery archives have the same Recovery-only pattern. The newest reserve5 image on disk is `pstorepanic1-recovered/oplusreserve5.img` (Nov 27 17:38); its parsed header list is bootcount 1193–1200, all `4.19.325-perf+`, with no 5.15 marker (`pstorepanic1-recovered/analysis.txt`). It predates all Nov 28 TLMM tests. Therefore, **the latest TLMM reserve5 state was not read/archived in the files available to this audit**. The device owner’s proposed read-only pre/post pull is the correct minimum evidence to close that gap.

## 2. Current 5.15 experiment: exact artifact census

The frozen experiment `Image` used by v21 and the v30h arms has SHA-256:

`0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d`

It is the file `exp-boot1/candidates/usb-cascade-repair-20261128-v21-tlmm-only-helper/kernel.Image`; the v30h build record says the same Image is used in all arms. The current v30h B2 CPIO SHA-256 is `1a177a1dbfbae9805549335252e1297d3eedd8040c5b9bfc05f2cb5be7f40459`.

I extracted the embedded config from that exact Image with `common/scripts/extract-ikconfig` (not just the mutable `.config`). It reports:

- `CONFIG_IKCONFIG=y`
- `CONFIG_PSTORE=y`, `CONFIG_PSTORE_CONSOLE=y`, `CONFIG_PSTORE_PMSG=y`, `CONFIG_PSTORE_RAM=y`
- `# CONFIG_DEVMEM is not set`
- no `OPLUS_FEATURE_KMSG_WB` or `OPLUS_FEATURE_KERNEL_LOG_V2` entry in the embedded config.

The supporting build output `out/kona-thinlto/dist/.config` explicitly has `# CONFIG_OPLUS_FEATURE_KMSG_WB is not set` and `# CONFIG_WB_KERNEL_LOG is not set` at lines 6141–6143, while PSTORE options are enabled at lines 7028–7041. The exact-image `strings` scan did not find `op_kernel_log`, `Start write back log`, `PHOENIX2.0`, or either feature config string.

The effective DT record used for this experiment has a `ramoops` region at `0xb0000000`, size `0x400000` (4 MiB), with `record-size=0x40000`, `console-size=0x40000`, and `pmsg-size=0x200000`; the base DT dump is `boot-unpack/boot-dtb.dts:24212-24218`. The v21/v30h candidate DTB is hash-pinned as `7a91c9a188d7b48650a00ca44aa5a1b51b41ad0728053a9ccd57de15e391ed55` in the candidate `SHA256SUMS.txt`. This establishes configured address/size, not runtime registration or retention.

The current boot CPIO is an SVR4 cpio with 35 entries. It contains the custom `/init` and 24 SPMI/GPIO/clock/interconnect diagnostic modules; it does **not** contain `oplus_kmsg_wb.ko`, `oplus_kernel_log_v2.ko`, `shutdown_detect.ko`, a `modules.load`, or UFS modules. The init code loads the enumerated modules and jumps via kexec; it has no vendor log writer load step. The v30h arms vary the diagnostic init/driver instrumentation while retaining the frozen kernel image and shared modules.

Runtime evidence must remain a separate layer: successful diagnostic arms produced a 4 MiB raw `DBGC` FFS capture from the 5.15 kexec boot, proving a RAM handoff/read path for those successful arms. That is not reserve5 writeback. The failed B1 arm’s empty **Recovery** pstore listing does not mean PSTORE was disabled in the 5.15 Image. A separate stock 4.19 control successfully wrote a pmsg/ramoops marker in the test boot, then Recovery pstore was empty after `PM: HARD RESET by PS_HOLD`; project analysis concludes DDR contents did not survive that hard reset (`PROGRESS.md:3164-3168`). This explains why an empty post-reset pstore is not evidence that PSTORE was unconfigured. Whether ramoops registered in the particular failed 5.15 kernel remains unknown, as does the missing reserve5 post-image content.

## 3. Stock 4.19 versus 5.15 vendor implementation

### Build selection is different

- Stock 4.19 Phoenix Makefile: `obj-$(CONFIG_OPLUS_FEATURE_KMSG_WB) += oplus_kmsg_wb.o` **and** `obj-$(CONFIG_OPLUS_FEATURE_KERNEL_LOG_V2) += oplus_kernel_log_v2.o` (`/home/bruce/android_kernel_oneplus_sm8250/drivers/soc/oplus/system/oplus_phoenix/Makefile:3-8`). Historical target config recorded `CONFIG_OPLUS_FEATURE_KERNEL_LOG_V2=y` (`PROGRESS.md:282-290`). The stock log contains `kernel_log_wb_int`, successful reserve-device acquisition, bootcount 1188, and its persisted marker, directly demonstrating `oplus_kmsg_wb` ran in the stock control.
- Checked 5.15 vendor Phoenix Makefile has the `CONFIG_OPLUS_FEATURE_KMSG_WB` object selection only (`oneplus11_a16/vendor/oplus/kernel/boot/oplus_phoenix/Makefile:3-12`). Its Kconfig symbol is `OPLUS_FEATURE_KMSG_WB` (`oneplus11_a16/vendor/oplus/kernel/boot/oplus_phoenix/Kconfig:10-14`). A vendor Kalama fragment sets it to `m`, but that is not proof for this Kona build. In the actual Kona ThinLTO `dist/.config` it is unset, and the frozen Image/CPIO audit above confirms it is absent from the experiment. No `oplus_kmsg_wb.ko` artifact was found in the local build output. The old “5.15 not connected” note at `PROGRESS.md:992` describes that earlier experiment; the source has since been located, but the current exact artifact remains unintegrated.

### The code has similar layout, but is not identical

Both `oplus_kmsg_wb.c` versions target `PARTLABEL=oplusreserve5`, keep the first 4 MiB for UEFI data, then write the kernel record into the 2 MiB slot selected by `bootcount % 8`. Both start a kthread from `late_initcall`, poll the kernel log every 500 ms, and sync block writes while recording (`stock: .../oplus_kmsg_wb.c:47-53,120-190,451-545`; `5.15: .../oplus_kmsg_wb.c:41-56,488-558`).

Differences relevant to porting and interpretation:

- Stock falls back from `oplusreserve5` to `opporeserve5` and opens without exclusive mode; the 5.15 source only looks up `oplusreserve5` and requests `FMODE_EXCL` (`stock:350-373`; `5.15:390-410`).
- The header/monitor bookkeeping differs. Stock detects an unfinished monitored boot, saves its feedback count, and marks normal boots in `init_header` (`stock:394-427`), then clears monitoring after system-server-start success (`stock:491-514`). The checked 5.15 version changes the header fields/updates, sets monitoring after an abnormal timeout path, and can set a flag in its post-record wait (`5.15:431-486,530-545`). Thus same partition/slot geometry does not mean all bootcount and failure classifications are interchangeable.
- Stock `oplus_kernel_log_v2.c` is a separate implementation and selects `PARTLABEL=kernel_log` (`.../oplus_kernel_log_v2.c:90-100`); it is not the reserve5 Phoenix writer. No counterpart was selected by the checked 5.15 Phoenix Makefile.

## 4. Could the 5.15 writer be integrated, and what would it buy?

**Plausible, not yet demonstrated on this build/device.** The donor has a 5.15-aware implementation. The smallest integration path would be to enable/build `CONFIG_OPLUS_FEATURE_KMSG_WB=m` against the exact Kona 5.15 configuration, then include its `.ko` and load it from the initramfs **after** the UFS host/PHY/crypto stack has registered partitions and `oplusreserve5` resolves. The official Kona modules list has `ufs_qcom`, `phy-qcom-ufs`, UFS QMP PHYs and `ufshcd-crypto-qti` around entries 44–49 (`kernel_platform/msm-kernel/modules.list.msm.kona`; `out/kona-thinlto/dist/modules.load:44-49`). The current experiment CPIO contains none of that chain. It also has no Phoenix writer module. Direct block-device access avoids needing to mount a filesystem, but it still requires the UFS/block device and GPT label to exist.

The source’s kthread retries partition lookup only 50 times at 100 ms (about 5 seconds), then exits if the bdev is unavailable (`5.15 .../oplus_kmsg_wb.c:38-40,390-410,497-501`). Therefore load order matters: add the required UFS modules in their working dependency order, wait until the block partition is enumerated, then load the writer; or alter the implementation to defer/retry safely. A built-in late-initcall alone is risky if UFS is modular and not ready. A module port also needs validation against the actual 5.15 exported/KMI symbols and the target’s feature dependencies. Source presence and the `kalama_GKI.config` setting are not that validation.

The existing writer is a polling thread with synchronous block writes, not a panic-time guarantee. It can preserve periodic pre-fault context while the CPU, scheduler, UFS and storage stack remain alive. A synchronous panic, lockup in TLMM, frozen worker, unavailable UFS, or hard reset can still lose the final stack/last sub-500 ms. It could improve observation of a later failure, but it cannot be assumed to capture the exact TLMM fault. Ramoops/pstore remains a separate RAM crash path and is the better mechanism for a panic stack when registration and post-reset retention/readout work.

For the current TLMM 23–45 MMIO question, a native writer is an independent observability improvement, not a replacement for the read-path bisection. It has useful parallel value only after the device owner’s read-only reserve5 baseline confirms a clean pre-state and after the UFS/module/load chain is statically proven. Current FFS captures already give detailed 5.15 logs for successful arms; the high-value missing case is the failed arm, where no reader appeared and Recovery pstore was empty.

## 5. Minimum next verification

1. Use the device owner’s planned **read-only** `oplusreserve5` pre/post extraction on the next already-authorized stock boundary. Preserve both original 64 MiB files, hashes, device/build identity, timestamp, and the capture command. Do not write a marker or test offset.
2. Parse each image by the validated 4 MiB + 4096 / eight-slot / 2 MiB geometry. Check each in-record `boot count`, `log number`, `N % 8`, active record start/end, and same-slot pre/post byte deltas. Attribute only active bytes to that attempt. This will show whether the latest TLMM failure was in the latest reserve5, rather than relying on old images or a global string hit.
3. In the same read-only collection, keep `/proc/boot_dmesg`, Recovery pstore listing, and reset reason as separate channels. A present-but-empty pstore directory is not equivalent to an absent pstore device or a missing reserve5 write.
4. If a writer is later justified, first produce a static artifact/ABI/load-order manifest proving the exact 5.15 Image config, writer module hash, required UFS/PHY/crypto modules, and that reserve5 is visible before the writer’s 5-second lookup deadline. Then run only an authorized boot and use before/after readback. A no-write build-and-inspection step is enough to estimate integration feasibility; it is not necessary to alter the current TLMM diagnostic candidate now.

## Evidence boundary

**Proven:** target partition labels/map from the project record; stock 4.19 reserve5 writeback at bootcount 1188; current exact 5.15 Image feature/PSTORE config; current CPIO module census; a 5.15 donor Phoenix source implementation; empty Recovery pstore listing for the v30h B1 recovery and no current TLMM reserve5 post-image.

**Not proven:** who writes reserve2/reserve4; whether the current failure kernel registered ramoops or retained its buffer across reset; any 5.15 write into reserve5; whether the donor writer will compile/load on the Kona artifact without KMI/dependency changes; whether a writer thread will capture the final TLMM failure stack.

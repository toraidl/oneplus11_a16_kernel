# Independent reserve5 log analysis: E5n / E5o / E5m

Read-only analysis of the three supplied 64 MiB reserve5 captures, parsed JSONL, run logs, the E5o diagnostic module/source snapshot, E5m SDE source snapshot, the E5l finding, and the stated 4.19 X3 display source. No device interaction or build was performed.

## Findings at a glance

- **E5n/E5o:** The committed record stream ends during the KGSL QSMMUv500 TBU registration sequence at about 2.58–2.60 s. No display SMMU probe marker is present in the persisted record stream. E5o’s exact diagnostic strings are present in the diagnostic `msm_drm.ko` and `arm_smmu.ko`, but their absence from the raw capture is not proof they were never emitted: the reserve5 producer watermark is ahead of committed record sequence, and the tail may have remained only in RAM at watchdog reset.
- **Raw ring:** All committed block CRCs/header CRCs validate. The next physical block after each committed head is entirely zero; there is no partial on-disk payload/header to decode, no `E5N-` text anywhere in the 64 MiB image, no full-ring condition, and no committed I/O/freeze error marker. This is not evidence of a corrupted or capacity-exhausted ring. It is evidence that the committed stream stopped; the reason cannot be uniquely distinguished from a blocked/stalled logger or lost in-memory tail.
- **E5m:** It does not stop at `Failed to allocate reg dma`. It continues into DRM object setup, logs `sde_plane_init failed` / `modeset init failed: -22`, then Oopses during error cleanup in `deinit_v1`. This is a source-visible ERR_PTR cleanup defect, after a separate no-valid-formats failure.
- **Causality:** E5m is strong evidence that the no-patch-1 path passes the earlier ~2.6 s point and reaches MMIO/SDE initialization. It supports patch 1 as the leading cause of E5n/E5o’s earlier stall, but does not prove causality without an identical one-variable image/control and a persisted boundary marker.

## Capture timelines and parser metadata

All timestamps below are the captured kernel log’s monotonic microseconds from boot; divide by 1,000,000 for seconds. “Ring seq” is the reserve5 JSONL record sequence; “kmsg seq” is the sequence embedded in the printk text. The parser validates the 64 MiB image at offset 62 MiB (the 2 MiB capture tail).

| Run | Host/run timeline | Last committed kernel record | Parse and ring metadata |
|---|---|---|---|
| E5n | 01:37:42 fastboot boot completed; kernel starts ~01:37:46; stock #155/watchdog recovery by 01:38:15 (FINDING.md). | ring seq 1405, kmsg seq 1400, 2.580285s, caller T147 | valid=True; 1405 committed records (seq 1–1405); 56/56 current blocks valid, 0 invalid; lost=0, gaps=0 (0 missing), non-monotonic=0; header CRC=True; head=56, blocks_written=56, total_seq watermark=1461; producer watermark minus last committed seq=56 |
| E5o | 02:05:19 fastboot boot completed; stock returned by watchdog at 02:06:06. | ring seq 1405, kmsg seq 1400, 2.600401s, caller T101 | valid=True; 1405 committed records (seq 1–1405); 56/56 current blocks valid, 0 invalid; lost=0, gaps=0 (0 missing), non-monotonic=0; header CRC=True; head=56, blocks_written=56, total_seq watermark=1408; producer watermark minus last committed seq=3 |
| E5m | 02:08:21 fastboot boot completed; stock returned by watchdog at 02:10:10. | ring seq 1464, kmsg seq 1459, 2.782116s, caller T1 | valid=True; 1464 committed records (seq 1–1464); 58/58 current blocks valid, 0 invalid; lost=0, gaps=0 (0 missing), non-monotonic=0; header CRC=True; head=58, blocks_written=58, total_seq watermark=1485; producer watermark minus last committed seq=21 |

### E5n timeline

- Candidate: `E5n-mdp-aspace.img`, with MDP-only configuration plus patch 1 (create display SMMU child devices in the `qcom,sde-kms` parent probe). Image SHA-256 `413c88af…`; `msm_drm.ko` SHA-256 `d8e0a238…` per its `FINDING.md`.
- Last committed display-relevant records: KGSL SMMU probe breadcrumbs, failed `gfx_0_tbu` registration (`-22`), then `sde rsc init successfully done` / `sde rsc index:0 probed successfully`. The last persisted event is a subsequent KGSL `tbu_register_before` at 2.580285 s. No persisted `skip connector`, display SMMU client `probing device` / `Created domain`, mapped MDP MMIO or `E5N-*` marker.
- Host record says no Android/ADB gadget from 5.15; stock 4.19 #155 returned after watchdog. The parser and raw image are valid; absence of later persisted output is not a parsed sequence gap.

### E5o timeline

- Candidate: E5n’s MDP-only path with diagnostic-only `dev_info` additions on the SDE child creation/client-probe path and vendor arm-smmu client path. The diagnostic report says no return, lock, MMIO or control-flow change beyond brace scoping. Image SHA-256 `c31ad1ad…`; diagnostic `msm_drm.ko` SHA-256 `0e4c7c13…`; diagnostic `arm_smmu.ko` SHA-256 `bd0bcc50…`.
- Last committed display-relevant record is KGSL `tbu_register_before` at 2.600401 s, after the MNOC parse and SDE RSC init/probe-success logs. The committed stream contains no E5N marker and no display SMMU probe (`probing device qcom,smmu_sde_unsec_cb`, `Created domain`). The watchdog returned stock at 02:06:06.
- Source strings were verified in the exact diagnostic modules (`E5N-SDE ...` in `msm_drm.ko`, `E5N-SMMU ...` in `arm_smmu.ko`). Therefore marker compilation/module omission is not the explanation. Persisted absence still cannot tell “never reached” from “emitted in an uncommitted in-memory logger tail.”

### E5m control timeline

- Candidate: MDP-only without patch 1. Fastboot boot completed 02:08:21; the log reaches `skip connector`, maps MDP **MMIO**, prints SDE hardware revision `0x60000000`, and logs `alloc_reg_dma_buf_v1 ... failed to get aspace -22` / `Failed to allocate reg dma` at ~2.775–2.776 s.
- It continues: debug-range warning; `sde_plane_init` says “no valid formats for plane”; `_sde_kms_drm_obj_init` fails and `_sde_kms_hw_init_blocks` logs `modeset init failed: -22`. Then at 2.776828 s the kernel reports a data abort at address `ffffffffffffffea` (−22); PC `deinit_v1+0x24`, followed by `sde_reg_dma_deinit`, `_sde_kms_hw_destroy`, `sde_kms_hw_init`, component master and platform probe frames. The stock watchdog recovery is later, at 02:10:10.

## Last 20 committed records per run

Each row shows reserve5 `ring seq`, printk `kmsg seq`, timestamp in µs, `caller`, and the complete parsed record text (line breaks retained as `<br>`). These are the last **committed** records; they do not include any hypothetical producer records remaining in RAM.

### E5n

| Ring seq | Kmsg seq | Timestamp (µs) | Caller | Record text |
|---:|---:|---:|---|---|
| 1386 | 1381 | 2529134 | T147 | 6,1381,2529134,-,caller=T147;arm-smmu 3da0000.kgsl-smmu: SMMU-PROBE-BREADCRUMB step=probe_exit_impl_init ret=-517<br> SUBSYSTEM=platform<br> DEVICE=+platform:3da0000.kgsl-smmu<br> |
| 1387 | 1382 | 2530110 | T149 | 3,1382,2530110,-,caller=T149;msm-dwc3 a600000.ssusb: dwc3 msm iommu domain not available<br> SUBSYSTEM=platform<br> DEVICE=+platform:a600000.ssusb<br> |
| 1388 | 1383 | 2535077 | T149 | 3,1383,2535077,-,caller=T149;msm-usb-ssphy-qmp 88e8000.ssphy: USB DP QMP PHY: Update TYPEC CTRL(3)<br> SUBSYSTEM=platform<br> DEVICE=+platform:88e8000.ssphy<br> |
| 1389 | 1384 | 2538430 | T122 | 6,1384,2538430,-,caller=T122;FX3SEL hb n=5 c=1 dt=2044 ph=- sb=- it=0 pr=0 st=4 t1=R/4/1 sw=579 thr=191 irq=345i,77,256i,95i,100,159i,82i,467i D0=124:init:wait_on_page_writeback D1=149:kworker/u16:7:msleep nD=2 t1stk=running dstk=124:__switch_to<wait_on_page_writeback<__filemap_fdatawait_range.llvm.12009910198623119414<file_write_and_wait_range<blkdev_fsync<__arm64_sys_fsync<br> |
| 1390 | 1385 | 2579693 | T147 | 6,1385,2579693,-,caller=T147;arm-smmu 3da0000.kgsl-smmu: SMMU-PROBE-BREADCRUMB step=probe_entry ret=0<br> SUBSYSTEM=platform<br> DEVICE=+platform:3da0000.kgsl-smmu<br> |
| 1391 | 1386 | 2579735 | T1 | 6,1386,2579735,-,caller=T1;[drm:sde_power_mnoc_bus_parse:470]: mnoc interconnect path(s) not defined, rc: 0<br> |
| 1392 | 1387 | 2579750 | T147 | 6,1387,2579750,-,caller=T147;arm-smmu 3da0000.kgsl-smmu: SMMU-PROBE-BREADCRUMB step=tbu_create_entry ret=0<br> SUBSYSTEM=platform<br> DEVICE=+platform:3da0000.kgsl-smmu<br> |
| 1393 | 1388 | 2579765 | T147 | 6,1388,2579765,-,caller=T147;arm-smmu 3da0000.kgsl-smmu: SMMU-PROBE-BREADCRUMB step=tbu_populate_before ret=0<br> SUBSYSTEM=platform<br> DEVICE=+platform:3da0000.kgsl-smmu<br> |
| 1394 | 1389 | 2579779 | T147 | 6,1389,2579779,-,caller=T147;arm-smmu 3da0000.kgsl-smmu: SMMU-PROBE-BREADCRUMB step=tbu_populate_after ret=0<br> SUBSYSTEM=platform<br> DEVICE=+platform:3da0000.kgsl-smmu<br> |
| 1395 | 1390 | 2579787 | T147 | 6,1390,2579787,-,caller=T147;arm-smmu 3da0000.kgsl-smmu: SMMU-PROBE-BREADCRUMB step=tbu_register_before ret=0<br> SUBSYSTEM=platform<br> DEVICE=+platform:3da0000.kgsl-smmu<br> |
| 1396 | 1391 | 2579798 | T147 | 3,1391,2579798,-,caller=T147;platform 3dc5000.gfx_0_tbu: TBU failed probe, QSMMUV500 cannot continue!<br> SUBSYSTEM=platform<br> DEVICE=+platform:3dc5000.gfx_0_tbu<br> |
| 1397 | 1392 | 2579805 | T147 | 6,1392,2579805,-,caller=T147;arm-smmu 3da0000.kgsl-smmu: SMMU-PROBE-BREADCRUMB step=tbu_register_after ret=-22<br> SUBSYSTEM=platform<br> DEVICE=+platform:3da0000.kgsl-smmu<br> |
| 1398 | 1393 | 2579814 | T147 | 6,1393,2579814,-,caller=T147;arm-smmu 3da0000.kgsl-smmu: SMMU-PROBE-BREADCRUMB step=probe_exit_impl_init ret=-517<br> SUBSYSTEM=platform<br> DEVICE=+platform:3da0000.kgsl-smmu<br> |
| 1399 | 1394 | 2579924 | T1 | 6,1394,2579924,-,caller=T1;[sde_rsc_hw:rsc_hw_init_v3:545]: sde rsc init successfully done<br> |
| 1400 | 1395 | 2579950 | T1 | 6,1395,2579950,-,caller=T1;[sde_rsc:sde_rsc_probe:1831]: sde rsc index:0 probed successfully<br> |
| 1401 | 1396 | 2580216 | T147 | 6,1396,2580216,-,caller=T147;arm-smmu 3da0000.kgsl-smmu: SMMU-PROBE-BREADCRUMB step=probe_entry ret=0<br> SUBSYSTEM=platform<br> DEVICE=+platform:3da0000.kgsl-smmu<br> |
| 1402 | 1397 | 2580251 | T147 | 6,1397,2580251,-,caller=T147;arm-smmu 3da0000.kgsl-smmu: SMMU-PROBE-BREADCRUMB step=tbu_create_entry ret=0<br> SUBSYSTEM=platform<br> DEVICE=+platform:3da0000.kgsl-smmu<br> |
| 1403 | 1398 | 2580263 | T147 | 6,1398,2580263,-,caller=T147;arm-smmu 3da0000.kgsl-smmu: SMMU-PROBE-BREADCRUMB step=tbu_populate_before ret=0<br> SUBSYSTEM=platform<br> DEVICE=+platform:3da0000.kgsl-smmu<br> |
| 1404 | 1399 | 2580277 | T147 | 6,1399,2580277,-,caller=T147;arm-smmu 3da0000.kgsl-smmu: SMMU-PROBE-BREADCRUMB step=tbu_populate_after ret=0<br> SUBSYSTEM=platform<br> DEVICE=+platform:3da0000.kgsl-smmu<br> |
| 1405 | 1400 | 2580285 | T147 | 6,1400,2580285,-,caller=T147;arm-smmu 3da0000.kgsl-smmu: SMMU-PROBE-BREADCRUMB step=tbu_register_before ret=0<br> SUBSYSTEM=platform<br> DEVICE=+platform:3da0000.kgsl-smmu<br> |

### E5o

| Ring seq | Kmsg seq | Timestamp (µs) | Caller | Record text |
|---:|---:|---:|---|---|
| 1386 | 1381 | 2545927 | T101 | 6,1381,2545927,-,caller=T101;arm-smmu 3da0000.kgsl-smmu: SMMU-PROBE-BREADCRUMB step=tbu_register_after ret=-22<br> SUBSYSTEM=platform<br> DEVICE=+platform:3da0000.kgsl-smmu<br> |
| 1387 | 1382 | 2545932 | T101 | 6,1382,2545932,-,caller=T101;arm-smmu 3da0000.kgsl-smmu: SMMU-PROBE-BREADCRUMB step=probe_exit_impl_init ret=-517<br> SUBSYSTEM=platform<br> DEVICE=+platform:3da0000.kgsl-smmu<br> |
| 1388 | 1383 | 2547017 | T10 | 3,1383,2547017,-,caller=T10;msm-dwc3 a600000.ssusb: dwc3 msm iommu domain not available<br> SUBSYSTEM=platform<br> DEVICE=+platform:a600000.ssusb<br> |
| 1389 | 1384 | 2555420 | T10 | 3,1384,2555420,-,caller=T10;msm-usb-ssphy-qmp 88e8000.ssphy: USB DP QMP PHY: Update TYPEC CTRL(3)<br> SUBSYSTEM=platform<br> DEVICE=+platform:88e8000.ssphy<br> |
| 1390 | 1385 | 2599868 | T101 | 6,1385,2599868,-,caller=T101;arm-smmu 3da0000.kgsl-smmu: SMMU-PROBE-BREADCRUMB step=probe_entry ret=0<br> SUBSYSTEM=platform<br> DEVICE=+platform:3da0000.kgsl-smmu<br> |
| 1391 | 1386 | 2599905 | T101 | 6,1386,2599905,-,caller=T101;arm-smmu 3da0000.kgsl-smmu: SMMU-PROBE-BREADCRUMB step=tbu_create_entry ret=0<br> SUBSYSTEM=platform<br> DEVICE=+platform:3da0000.kgsl-smmu<br> |
| 1392 | 1387 | 2599913 | T101 | 6,1387,2599913,-,caller=T101;arm-smmu 3da0000.kgsl-smmu: SMMU-PROBE-BREADCRUMB step=tbu_populate_before ret=0<br> SUBSYSTEM=platform<br> DEVICE=+platform:3da0000.kgsl-smmu<br> |
| 1393 | 1388 | 2599923 | T101 | 6,1388,2599923,-,caller=T101;arm-smmu 3da0000.kgsl-smmu: SMMU-PROBE-BREADCRUMB step=tbu_populate_after ret=0<br> SUBSYSTEM=platform<br> DEVICE=+platform:3da0000.kgsl-smmu<br> |
| 1394 | 1389 | 2599928 | T101 | 6,1389,2599928,-,caller=T101;arm-smmu 3da0000.kgsl-smmu: SMMU-PROBE-BREADCRUMB step=tbu_register_before ret=0<br> SUBSYSTEM=platform<br> DEVICE=+platform:3da0000.kgsl-smmu<br> |
| 1395 | 1390 | 2599934 | T101 | 3,1390,2599934,-,caller=T101;platform 3dc5000.gfx_0_tbu: TBU failed probe, QSMMUV500 cannot continue!<br> SUBSYSTEM=platform<br> DEVICE=+platform:3dc5000.gfx_0_tbu<br> |
| 1396 | 1391 | 2599938 | T101 | 6,1391,2599938,-,caller=T101;arm-smmu 3da0000.kgsl-smmu: SMMU-PROBE-BREADCRUMB step=tbu_register_after ret=-22<br> SUBSYSTEM=platform<br> DEVICE=+platform:3da0000.kgsl-smmu<br> |
| 1397 | 1392 | 2599943 | T101 | 6,1392,2599943,-,caller=T101;arm-smmu 3da0000.kgsl-smmu: SMMU-PROBE-BREADCRUMB step=probe_exit_impl_init ret=-517<br> SUBSYSTEM=platform<br> DEVICE=+platform:3da0000.kgsl-smmu<br> |
| 1398 | 1393 | 2599979 | T1 | 6,1393,2599979,-,caller=T1;[drm:sde_power_mnoc_bus_parse:470]: mnoc interconnect path(s) not defined, rc: 0<br> |
| 1399 | 1394 | 2600153 | T1 | 6,1394,2600153,-,caller=T1;[sde_rsc_hw:rsc_hw_init_v3:545]: sde rsc init successfully done<br> |
| 1400 | 1395 | 2600181 | T1 | 6,1395,2600181,-,caller=T1;[sde_rsc:sde_rsc_probe:1831]: sde rsc index:0 probed successfully<br> |
| 1401 | 1396 | 2600355 | T101 | 6,1396,2600355,-,caller=T101;arm-smmu 3da0000.kgsl-smmu: SMMU-PROBE-BREADCRUMB step=probe_entry ret=0<br> SUBSYSTEM=platform<br> DEVICE=+platform:3da0000.kgsl-smmu<br> |
| 1402 | 1397 | 2600380 | T101 | 6,1397,2600380,-,caller=T101;arm-smmu 3da0000.kgsl-smmu: SMMU-PROBE-BREADCRUMB step=tbu_create_entry ret=0<br> SUBSYSTEM=platform<br> DEVICE=+platform:3da0000.kgsl-smmu<br> |
| 1403 | 1398 | 2600388 | T101 | 6,1398,2600388,-,caller=T101;arm-smmu 3da0000.kgsl-smmu: SMMU-PROBE-BREADCRUMB step=tbu_populate_before ret=0<br> SUBSYSTEM=platform<br> DEVICE=+platform:3da0000.kgsl-smmu<br> |
| 1404 | 1399 | 2600396 | T101 | 6,1399,2600396,-,caller=T101;arm-smmu 3da0000.kgsl-smmu: SMMU-PROBE-BREADCRUMB step=tbu_populate_after ret=0<br> SUBSYSTEM=platform<br> DEVICE=+platform:3da0000.kgsl-smmu<br> |
| 1405 | 1400 | 2600401 | T101 | 6,1400,2600401,-,caller=T101;arm-smmu 3da0000.kgsl-smmu: SMMU-PROBE-BREADCRUMB step=tbu_register_before ret=0<br> SUBSYSTEM=platform<br> DEVICE=+platform:3da0000.kgsl-smmu<br> |

### E5m

| Ring seq | Kmsg seq | Timestamp (µs) | Caller | Record text |
|---:|---:|---:|---|---|
| 1445 | 1440 | 2778202 | T1 | 4,1440,2778202,-,caller=T1;x23: ffffffe4b6ba7700 x22: 0000000000003910 x21: 0000000000000001<br> |
| 1446 | 1441 | 2778212 | T1 | 4,1441,2778212,-,caller=T1;x20: ffffffe4b6d13000 x19: ffffffffffffffea x18: ffffffc00805d0e8<br> |
| 1447 | 1442 | 2778222 | T1 | 4,1442,2778222,-,caller=T1;x17: ffffffffffffffff x16: 0000000000000000 x15: 0000000000000004<br> |
| 1448 | 1443 | 2778231 | T1 | 4,1443,2778231,-,caller=T1;x14: ffffff8080361200 x13: ffffff808ec3ea58 x12: 0000000080200000<br> |
| 1449 | 1444 | 2778240 | T1 | 4,1444,2778240,-,caller=T1;x11: 0000000000000001 x10: fffffffe0237c660 x9 : 0000000000000002<br> |
| 1450 | 1445 | 2778249 | T1 | 4,1445,2778249,-,caller=T1;x8 : 0000000000010002 x7 : 205b5d3137373637 x6 : 372e32202020205b<br> |
| 1451 | 1446 | 2778259 | T1 | 4,1446,2778259,-,caller=T1;x5 : 0000000080200011 x4 : fffffffe0237c660 x3 : 0000000080200011<br> |
| 1452 | 1447 | 2778269 | T1 | 4,1447,2778269,-,caller=T1;x2 : ffffff808df19780 x1 : 0000000000000000 x0 : 0000000000000001<br> |
| 1453 | 1448 | 2778278 | T1 | 4,1448,2778278,-,caller=T1;Call trace:<br> |
| 1454 | 1449 | 2778283 | T1 | 4,1449,2778283,-,caller=T1; deinit_v1+0x24/0x4b0 [msm_drm]<br> |
| 1455 | 1450 | 2778830 | T1 | 4,1450,2778830,-,caller=T1; sde_reg_dma_deinit+0x48/0xac [msm_drm]<br> |
| 1456 | 1451 | 2779374 | T1 | 4,1451,2779374,-,caller=T1; _sde_kms_hw_destroy+0x188/0x1e4 [msm_drm]<br> |
| 1457 | 1452 | 2779918 | T1 | 4,1452,2779918,-,caller=T1; sde_kms_hw_init+0x35c/0x20e8 [msm_drm]<br> |
| 1458 | 1453 | 2780459 | T1 | 4,1453,2780459,-,caller=T1; msm_drm_component_init+0x218/0xb34 [msm_drm]<br> |
| 1459 | 1454 | 2780999 | T1 | 4,1454,2780999,-,caller=T1; msm_drm_bind+0x14/0x24 [msm_drm]<br> |
| 1460 | 1455 | 2781540 | T1 | 4,1455,2781540,-,caller=T1; try_to_bring_up_master+0x1fc/0x26c<br> |
| 1461 | 1456 | 2781555 | T1 | 4,1456,2781555,-,caller=T1; component_master_add_with_match+0x128/0x174<br> |
| 1462 | 1457 | 2781567 | T1 | 4,1457,2781567,-,caller=T1; msm_pdev_probe+0x31c/0x404 [msm_drm]<br> |
| 1463 | 1458 | 2782106 | T1 | 4,1458,2782106,-,caller=T1; platform_probe+0xc8/0x114<br> |
| 1464 | 1459 | 2782116 | T1 | 4,1459,2782116,-,caller=T1; really_probe+0x14c/0x4cc<br> |

## Raw ring and missing E5o breadcrumbs

- The capture tail is 2,097,152 bytes at absolute offset `0x03e00000` (62 MiB); each raw image is 67,108,864 bytes. All parse error arrays are empty, `seq_gaps=[]`, `marker_page=true`, and `stale_or_foreign_blocks=[]`. The reserve5 header page reports format `FX3E4LG1`, version 1, 4096-byte blocks, 510 ring blocks (511 physical blocks including the header), current-boot head/block count 56 (E5n/E5o) or 58 (E5m), and valid header CRC. E5n/E5o have 56 committed blocks (indices 0–55); E5m has 58 (indices 0–57).
- Raw block 56 is all zero in E5n and E5o; raw block 58 is all zero in E5m. There is no next-block magic (`FX3BLK01`), payload length, partial commit header, or partial payload/CRC. The preceding committed blocks have valid commit markers, header CRCs and payload CRCs. No `E5N-` occurrence is present in the full raw 64 MiB image for E5o (nor in E5n/E5m). No uncommitted **disk** block exists to decode.
- Parser loss fields are zero, but `lost_count` counts reported ring loss/overwrite and `seq_gaps` apply to the committed stream. They do not certify that the in-memory producer tail was fsynced. The logger source defines header `total_seq` as `mem_next_seq - 1` when a block header is written; `process_disk()` separately advances `disk_next_seq` through records and commits blocks. Thus the disk header’s producer watermark is ahead of the last committed record sequence: E5n 1461 vs 1405 (56), E5o 1408 vs 1405 (3), E5m 1485 vs 1464 (21). Treat this as producer/committed lag evidence, not proof that exactly that many final events were lost at reset. It leaves E5o’s last few marker events unresolved.
- The committed stream has no `DISK_FROZEN_FULL`, `DISK_FROZEN_EIO`, `RESV5_PWRITE_SHORT`, or `RESV5_PWRITE_BLOCK`/header failure marker. The ring was far from full and its committed data validates. Thus the alternatives are: the instrumentation site was not reached, or its printk(s) were among the uncommitted producer backlog; “partial/corrupt on-disk block” and “full ring” are ruled out. A broader logger stall remains possible but is not evidenced as a capacity or CRC fault.

## Direct answers to the five questions

### 1. Last records, validity, and E5o marker absence

See the per-run last-20 tables and parser metadata above. E5n’s last persisted SDE message is RSC probe success at 2.579950 s, followed by KGSL SMMU output through 2.580285 s. E5o has the same ordering through 2.600401 s. Both have valid parse reports, 0 committed loss/gaps, 56 current blocks, and a zero next block. E5m has 58 current blocks, 0 loss/gaps, and ends in the captured Oops unwind. E5o’s exact diagnostic module hashes and embedded marker strings were confirmed. The missing markers are **not** explained by a partially committed raw block; because the producer watermark exceeds committed seq, absence from persisted bytes cannot prove non-execution.

### 2. Does E5m prove patch 1 caused the earlier stop?

No. It is a useful negative control: without patch 1, the boot gets through the ~2.6 s window and into connector skipping, MDP MMIO mapping, catalog revision, MMU lookup and DRM object setup. E5n/E5o with patch 1 stop persisting earlier, before the display SMMU client probe. The E5n build report says patch 1 is the only source-level functional delta from the MDP-only E5m path, making eager child creation the leading cause of the earlier divergence. It is still not conclusive: these are separate boots, E5n/E5o lack a committed child-create boundary marker, producer-tail persistence is incomplete, and E5m itself has a distinct later failure. The clean discriminator is an otherwise byte-identical image pair that changes only child-creation timing, with an acknowledged/committed marker immediately before and after `of_platform_device_create()`.
For the E5n/E5o earlier stall, the leading exact call is `of_platform_device_create(node, NULL, dev)` inside `msm_sde_add_smmu_children()` from `msm_pdev_probe()`; likely blocking subpaths include `device_add()` / `of_iommu_configure()` / `arm_smmu_probe_device()`. This remains a hypothesis because no durable `create_before`/`create_after` boundary is available. Alternatives include a timing-sensitive parent-probe/dependency race, the arm-smmu runtime-PM/SME path reached by child registration, or a transient scheduler/logger delay that hides the marker tail.

### 3. What follows the reg-DMA allocation error in E5m?

It is not a blocking reg-DMA call and it is not the next MDP-power/MMIO step. There is no separate `sde_hw_reg_dma_init()` call on this path: the source uses `sde_reg_dma_init()` → `init_v1()`. `sde_kms_hw_init_ioremap()` and the power helper have already succeeded before `_sde_kms_hw_init_blocks()` reaches reg-DMA setup. `alloc_reg_dma_buf_v1()` returns `ERR_PTR(-22)` when the unsecure GEM SMMU aspace lookup fails. `init_v1()` logs the failure and returns **0** (comment: fall back to AHB), so `sde_reg_dma_init()` and `_sde_kms_hw_init_blocks()` continue. E5m proves this: it reaches debug registration and plane setup, then fails because there are no valid formats for a plane.
The proximate terminal fault is error unwind: `init_v1()` leaves its static buffer slot holding `ERR_PTR(-22)`; `deinit_v1()` tests only non-NULL and passes it to `dealloc_reg_dma_v1()`, which dereferences `dma_buf->buf`. The captured PC is `deinit_v1+0x24`; address `-22` matches the error pointer. So the immediate cause of reset is an Oops in `_sde_kms_hw_destroy()` → `sde_reg_dma_deinit()` → `deinit_v1()`, after `modeset init failed: -22`, not an earlier watchdog stall.

### 4. Is the aspace error fatal to `_sde_kms_hw_init` in MDP-only mode?

Not immediately. `init_v1()` intentionally returns 0 for allocation failure and the KMS initializer proceeds; no DSI/WB encoder is needed to reach that code because reg-DMA setup is unconditional in `_sde_kms_hw_init_blocks()`. In the observed MDP-only image, init later fails at `_sde_kms_drm_obj_init()` because `sde_plane_init` reports no valid formats; then the unsafe `ERR_PTR` cleanup causes the data abort. Thus the aspace failure is tolerated at the reg-DMA return boundary but is not a safe or successful overall initialization.

Note: log text `[drm] mapped mdp address space` is easy to misread as a GEM/IOMMU aspace. In source it is emitted immediately after `msm_ioremap(..., "mdp_phys", ...)` and describes **MDP MMIO mapping**, not successful `msm_gem_smmu_address_space_get()` for the display client.

### 5. Next diagnostic/functional step, priority order

1. **Prepare one revised, reviewed image; do not repeat E5n/E5o unchanged.** Move display SMMU child creation to the 4.19-like `_sde_kms_mmu_init()` timing in the component-bind path. The 4.19 X3 implementation creates the child from `msm_smmu_new()` called by `_sde_kms_mmu_init()`; the E5o patch creates it earlier inside `msm_pdev_probe()` before `msm_drm_device_init()`. Preserve the MDP-only isolation and change no DSI/WB paths.
2. **Make the boundary evidence durable.** Keep per-stage breadcrumbs around child enumeration/creation and the arm-smmu client path, but force/acknowledge reserve5 commit before entering a potentially blocking call and after each completed stage (or otherwise expose the logger producer/committed watermark). A `dev_info()` in the same stalled kernel is not enough when the capture can leave a RAM-only tail. Resolve these markers in order: `E5N-SDE populate_enter`; `create_before`; `create_after`; `E5N-SDE client_probe_enter`; `E5N-SMMU probe_enter`; `rpm_get_before/after`; `smes_before/after` plus SME write before/after; `link_before/after`; `populate_exit`; then `skip connector`, `probing device ...`, `Created domain`, and `mapped mdp address space` (MMIO).
3. **Before calling it a functional MDP-only pass, fix the independent E5m blockers.** Handle `ERR_PTR` safely in the reg-DMA error/deinit path so the failed probe can unwind without Oops; then resolve why `_sde_kms_drm_obj_init()` has no valid plane formats. After the aspace change, the reg-DMA `failed to get aspace -22` / `Failed to allocate reg dma` records should disappear if the intended display aspace is truly registered. A clean return, usable kernel/ADB, DRM device with expected zero connectors, and no watchdog reset are distinct acceptance checks.
4. **Execution gate:** one reviewed boot for the revised image, with exact image and module hashes, the existing stock #155 recovery path, and first-run capture preserved. If it fails, preserve that capture and stop for review; do not retry the same image. This report performs no authorization or device operation.

## Source and evidence pointers

- E5n run finding: `fx3_device_analysis/e4f-e5n-run-20261202T013719Z/FINDING.md`.
- E5o diagnostic report and marker expectations: `fx3_device_analysis/review-e5o-diag-smmu-20261202/REPORT.md`; exact sources `src/display-drivers/msm/msm_drv.c`, `msm_smmu.c`, and vendor `patches/0003-diag-vendor-arm-smmu-client.patch`.
- Reserve5 producer/commit semantics: `fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130/source/init_e4f.c` (`make_header`, `flush_disk_block`, and `process_disk`).
- E5m code snapshot: `fx3_device_analysis/review-e5m-mdp-only-20261202/src/display-drivers/msm/sde/sde_kms.c` (`_sde_kms_hw_init_blocks`, `_sde_kms_hw_init_ioremap`, `sde_kms_hw_init`) and `.../sde_hw_reg_dma_v1.c` (`init_v1`, `alloc_reg_dma_buf_v1`, `dealloc_reg_dma_v1`, `deinit_v1`).
- 4.19 X3 comparison: `/home/bruce/oplus_kernel_sm8250/android_kernel_modules_and_devicetree_oppo_sm8250-oppo-sm8250_u_14.0.0_oppo_find_x3/kernel/msm-4.19/techpack/display/msm/msm_smmu.c` and `.../msm/sde/sde_kms.c`.
- E5l independent aspace/DSI-WB failure reference: `fx3_device_analysis/e5l-tail-capture-20261202T010807Z/FINDING.md`.

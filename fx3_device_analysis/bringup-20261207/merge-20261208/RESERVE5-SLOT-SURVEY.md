# opporeserve5 slot survey (pulled from TWRP, 2026-12-08 ~11:45)

header block 1024: bootcount = 2139 -> expected live slot 3

| slot | sha256[:16] | lines | first uptime | break uptime | 5.15.197 | last line |
|---|---|---|---|---|---|---|
| slot0.bin | f8fef09e9d5c8845 | 17797 | 0.000 | 788.265 | 3 | <6>[ 1332.993344][ T7687] arm-smmu 15000000.apps-smmu: SMMU-PROBE-BREA |
| slot1.bin | 9cb81097868b5793 | 17709 | 0.001 | 554.541 | 3 | <6>[  631.842672][  T205] [kworke][0x2d8f3e9bc][12:57:06.552056] qca_c |
| slot2.bin | 49cb761763a25c5c | 17309 | 0.000 | 2519.130 | 5 | <11>[  321.221242][    T1] init: Control message: Could not find 'andr |
| slot3.bin | c736150e164b20a7 | 19342 | 0.000 | 109.831 | 1 | <6>[  244.999145][ T5596] [ADFR][0][DEBUG][oplus_adfr_set_display_id:1 |
| slot4.bin | d0e136e322cb2b79 | 16892 | 0.000 | 684.412 | 5 | <3>[ 6355.044767][T13687] [TP]synaptics-s3908: syna_i2c_resume is call |
| slot5.bin | 96329f9ebbbeb58a | 18819 | 0.001 | 827.343 | 3 | <6>[ 3030.470385][T11425] arm-smmu 15000000.apps-smmu: SMMU-PROBE-BREA |
| slot6.bin | 14c75a429ac12a0d | 18364 | 0.000 | -1.000 | 3 | <6>[ 2955.776798][    C0] FX3E5C9 qrtr_data_ingress ver=1 type=1 src=9 |
| slot7.bin | 70010eaa47f456de | 17725 | 0.000 | 617.559 | 3 | <6>[ 1128.090145][    C0] FX3E5C9 qrtr_data_ingress ver=1 type=1 src=9 |

## 结论

8 个槽全部是旧的 4.19 / TWRP 残留，wall-clock 时间戳落在 12:xx-18:xx，最高 uptime 600-2500 s。
没有任何一次新的 5.15 启动（无低 uptime 的 5.15.197 段）。oplus_kmsg_wb 位于 boot ramdisk
(SM8250_UNIFIED_PORTING_ARCHITECTURE.md:122)，第一段 init 即加载，因此“无日志”等价于“内核未运行”。

## 同一时刻抓取的其他分区（均为空，无法提供证据）

- logfs  (sde37, 8 MiB)  前 4 MiB 全零
- logdump(sde38, 64 MiB) 前 4 MiB 全零
- oplusreserve1 (sdf13) / oplusreserve4 (sdf16) 无文本内容
- misc 头 160 B 全零；devinfo 全零

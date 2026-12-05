# GENI crash bisect A/B — offline delivery

Produced exactly the two requested input combinations without recompiling or changing kernel sources. No device access, boot, flashing, or git commit was performed.

The coordinator reports luna2 and luna3 both reset to stock with XBL minidumps about 48–49 seconds after boot; no console from those attempts has identified a fault location. These packages provide the requested split of the kernel delta and DTB delta. No result is inferred before the coordinator runs them.

## A — DTB-only

- Image: `/home/bruce/kernel_build/fx3_device_analysis/review-touch-geni-20261205/bisect/boot-bisect-A-dtb-only.img`
- Boot image SHA-256: `12115bed8caee33f5bf0b8a452465889b240ef977e4f430838c4c904426cd389`.
- Kernel extracted from pinned `boot-geni-clkoptional.img` (`3b5a51cf…`), SHA-256 `95c836053d1853f1cd31b60219a1a737332a74a2d69132929404aec17bca99bf`.
- Embedded config confirms `# CONFIG_I2C_QCOM_GENI is not set` and no custom clock provider. Saved as `config-A.txt`.
- Exact luna2 DTB SHA-256: `df2c98dcd87251cdfe5e31b6f8b60def98bda56d4402768199fe789b49424bd8`. All 20 GENI I²C nodes have no `dmas`/`dma-names`; no luna3 clock provider node.

```sh
fastboot boot /home/bruce/kernel_build/fx3_device_analysis/review-touch-geni-20261205/bisect/boot-bisect-A-dtb-only.img
```

## B — I²C/kernel-only

- Image: `/home/bruce/kernel_build/fx3_device_analysis/review-touch-geni-20261205/bisect/boot-bisect-B-i2c-only.img`
- Boot image SHA-256: `99640123417c56442db1627926ddb9c7fc0e78073bb04e99ee2b30859fd28c77`.
- Kernel extracted from the pinned luna3 boot image, SHA-256 `b670835f5ec1d46521b97f50510445182df42e72754f6fdf513dce59323cf834`.
- Embedded config confirms `CONFIG_I2C_QCOM_GENI=y`, `CONFIG_QCOM_FX3_GENI_SE5_CLK=y`, and `# CONFIG_COMMON_CLK_QCOM is not set`. Saved as `config-B.txt`.
- Exact stage13 original DTB SHA-256: `8f5378f8da963857d58a7c5ddf65acfb29fcc399015355915b617d354b45dfae`. All 20 GENI I²C nodes retain their DMA properties; no luna3 clock provider node. `a94000` clock tuples remain `<0x16 0x74 0x16 0x86 0x16 0x87>`.
- The custom clock driver registration code is built in, but there is no matching DT node to instantiate it. I²C may be held by the existing GPI supplier dependency; if its probe reaches clock lookup, the missing GCC provider should defer it. B isolates the entire luna3 kernel delta; it does not isolate individual kernel functions.

```sh
fastboot boot /home/bruce/kernel_build/fx3_device_analysis/review-touch-geni-20261205/bisect/boot-bisect-B-i2c-only.img
```

## Structure validation

Both images pass `pack-validate.py` and `sha256sum -c SHA256SUMS`. Full input pins and readback checks are in `structure-validation.json`; run output is in `pack-validate.log`.

- Android boot header v2, page size 4096, no second/recovery-DTBO payload; section padding is zero and final image length matches the section geometry.
- Header kernel size at offset 8: **41,875,968 bytes** for both, matching the exact extracted kernel bytes.
- Header ramdisk size at offset 16: **54,581,076 bytes** for both. Both ramdisks are byte-identical to stage13, SHA-256 `253af816c12c740e3a99e8f09a983895e2aa619f891855d09d914dc63624fea6`.
- Footer: **140 bytes**, byte-identical to stage13, SHA-256 `87929f6a915f38953e0bccf23099acbce703c95e6d8981e7c6d7d7d2fa02a22c`.
- Header DTB size at offset 1648: A **574,690 bytes**, B **576,290 bytes**. Both packed DTBs match the exact requested input bytes; FDT magic/totalsize and GENI node properties were parsed from readback.
- Both packed images: **97,042,432 bytes**. A changes only DTB-size bytes 1648/1649 of the stage13 header; B preserves the entire stage13 header.

Run A first and preserve its evidence before the coordinator decides to run B. Neither candidate has been boot-tested by this worker. The external `/data/local/tmp/fx3mods/00-i2c-qcom-geni.ko` is outside these unchanged ramdisks; its device-side loader state remains the coordinator's responsibility and should be recorded when interpreting A.

## Intended interpretation

- A boots, B crashes: investigate the kernel delta, including built-in I²C and clock-driver registration.
- A crashes, B boots: investigate the DTB delta and stock DTBO interaction.
- Both boot: investigate the interaction between the two deltas.
- Both crash: neither delta is exonerated; consider independent failures or a shared boot/package/environment issue before attributing one root cause.

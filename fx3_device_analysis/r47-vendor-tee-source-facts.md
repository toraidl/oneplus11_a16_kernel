# r47 输入：4.19 vendor TEE/qseecom 源码事实（2026-12-01）

源码树：`/home/bruce/android_kernel_oneplus_sm8250`
Linux 4.19.325（OPlus，8T/Find X3 同为 SM8250/kona）。

## qseecom 驱动

- `drivers/misc/qseecom.c`（约 9900 行，273 KB）
- `drivers/misc/qseecom_kernel.h`
- `drivers/misc/Kconfig:488` `config QSEECOM`（tristate，QTI Secure
  Execution Communicator，走 SCM 与 QSEE 通信）
- `drivers/misc/Makefile:56` `obj-$(CONFIG_QSEECOM) += qseecom.o`
- 打开它的 defconfig：
  - `arch/arm64/configs/vendor/kona_defconfig:327` `CONFIG_QSEECOM=y`
  - 同文件 `:326` `CONFIG_HDCP_QSEECOM=y`
  - `arch/arm64/configs/defconfig:660` `CONFIG_TEE=y`（通用 TEE 子系统）

## DT（kona，SM8250）

`arch/arm64/boot/dts/vendor/20828/kona.dtsi`：

- `:595` `qseecom_mem: qseecom_region`，`shared-dma-pool`，`reusable`，
  `alignment 0x400000`，`size 0x1c00000`（28 MB）
- `:603` `qseecom_ta_mem: qseecom_ta_region`，`size 0x1000000`（16 MB）
- `:2423` `qcom_seecom: qseecom@82400000`
  - `compatible = "qcom,qseecom"`
  - `reg = <0x82400000 0xb400000>`, `reg-names = "secapp-region"`
  - `memory-region = <&qseecom_mem>`
  - `qcom,hlos-num-ce-hw-instances = <1>`、`qcom,hlos-ce-hw-instance = <0>`
  - `qcom,qsee-ce-hw-instance = <0>`、`qcom,disk-encrypt-pipe-pair = <2>`
  - `qcom,support-fde`、`qcom,no-clock-support`、`qcom,fde-key-size`
  - `qcom,appsbl-qseecom-support`、`qcom,commonlib64-loaded-by-uefi`
  - `qcom,qsee-reentrancy-support = <2>`
- `:3375` `intsp: qcom,qsee_irq`，`compatible = "qcom,kona-qsee-irq"`

## 驱动依赖（4.19 vendor 私有设施）

`drivers/misc/qseecom.c` 直接包含/使用：

- `linux/msm_ion.h`、`linux/ion_kernel.h`（legacy ION，非 dma-buf heaps）
- `soc/qcom/scm.h` 的 `scm_call2()` / `scm_call2_noretry()` / `struct scm_desc`
- `soc/qcom/qtee_shmbridge.h`（`qtee_shmbridge_allocate_shm/free_shm`）
- `soc/qcom/subsystem_restart.h`、`soc/qcom/socinfo.h`
- `linux/msm-bus.h`、`linux/msm-bus-board.h`
- `linux/pfk.h`（Per-File Key）、`crypto/ice.h`（Inline Crypto Engine）
- `soc/qcom/qseecomi.h`（QSEE SCM 命令号/结构）
- `compat_qseecom.h`（32 位 compat ioctl）

## 5.15 树的缺口（r38-build/kernel，mainline 5.15.197）

- `find -iname '*qseecom*'`：无结果；`drivers/misc` 没有 qseecom。
- 没有 `drivers/staging/android/ion`；只有 `drivers/dma-buf/heaps`
  （没有 legacy ION API）。
- 没有 `qtee_shmbridge`、`pfk`、`msm_ion.h`、`ion_kernel.h`。
- `drivers/firmware/qcom_scm.c` 存在，但使用 mainline API，不含
  `scm_call2`/`scm_desc`；`.config` 没有 `CONFIG_QCOM_SCM`（隐藏 bool，
  没有任何驱动 select 它，所以未编译）。
- `.config`：`# CONFIG_TEE is not set`、`# CONFIG_ARM_SMMU is not set`、
  `# CONFIG_QCOM_IOMMU is not set`。
- `arch/arm64/boot/dts/qcom/sm8250.dtsi` 没有 qseecom 节点/保留内存。

## 但运行时 DTB 已经带 qseecom 节点

`r38-build/Image-r38` 内嵌 DTB（FDT magic @ `0x1623648`，totalsize
`0x10fccf`），strings 含：

```
/soc/qseecom@82400000
/reserved-memory/qseecom_region
/reserved-memory/qseecom_ta_region
qcom,qseecom
qcom,appsbl-qseecom-support
```

即 5.15 启动时拿到的 DT 已经有 qseecom 节点和两块 reserved-memory；
r47 只缺驱动侧，不需要先改 DTB（但需要在 Kconfig 里 select QCOM_SCM）。

## 对 r47 的直接含义

1. 最小可行路径是移植 4.19 的 `qseecom.c`，但它的依赖面很大：
   legacy ION、vendor SCM ABI、qtee_shmbridge、PFK/ICE、msm-bus、
   subsystem_restart/socinfo。逐项移植的工作量远大于单文件。
2. 更现实的分层方案：
   - 先移植/补齐 `scm_call2` 兼容层（基于 5.15 qcom_scm 的 SMC 调用）；
   - 用 dma-buf heaps 实现 qseecom 需要的 ION 子集（或加一个
     `msm_ion` 兼容 shim）；
   - qtee_shmbridge 作为独立小模块移植；
   - PFK/ICE/msm-bus 做可选 stub（qseecom probe 不强制依赖时）。
3. 需要确认 vendor `qseecomd` 的 ioctl ABI 版本与 4.19 驱动一致；
   Find X3 的 vendor 镜像里 qseecomd 是 32/64 位、用哪些 ioctl，
   决定 compat 与结构体布局。
4. 备选：如果 5.15 只作为 bring-up 实验，TEE 可以暂时不在 5.15 上做，
   继续用 stock 4.19 启动 Android 17；但这会放弃 5.15 的 boot_completed
   目标，需要用户明确取舍。

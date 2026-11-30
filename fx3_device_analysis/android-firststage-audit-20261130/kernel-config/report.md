# Android first-stage 内核配置 gap 矩阵（真实 kona 合并配置）

日期：2026-11-30  
5.15 基线：`oneplus11_a16/kernel_platform/out/kona-thinlto/msm-kernel/.config`，SHA256 `1be9c51b559fc69d0110954ddebfc6e0996b2ea74f973a3754538c4d16212ec1`。  
stock：`configs/stock-config.gz`（4.19.325，6775 行）。  
`configs/dist-kernel.config` 是 GKI-only，**不是**启动基线；它缺 UFS，不能用它判断 first-stage 可行性。

## 结论

- **UFS 配置本身正确**：merged 里 `CONFIG_SCSI_UFS_QCOM=m`、`CONFIG_PHY_QCOM_UFS=m`、`CONFIG_PHY_QCOM_UFS_V4=m`、`CONFIG_SCSI_UFS_CRYPTO_QTI=m`。真正的 P0 是 **这些模块没有进当前 first-stage ramdisk/41 模块镜像**（P0-packaging，见 init-fstab G3），不是 Kconfig 缺失。
- **P1**：`CONFIG_ION` 缺失、`ZSMALLOC/ZRAM` 未启用、vendor hooks/模块 ABI 交叉。Android 17 userspace/vendor 模块可能依赖 ION 或 zram；需与 vendor ABI/SELinux/init 线交叉。
- **P2**：schedtune、串口 console、vendor UFS feature/turbo-write 等非首阶段硬阻塞项。
- `CONFIG_QCOM_DMABUF_HEAPS=m` 且 `QCOM_DMABUF_HEAPS_SYSTEM=y`；需确保模块在 early userspace 可用。

## 关键差异

```
stock 4.19:
  CONFIG_SCSI_UFS_QCOM=y (1849)
  CONFIG_PHY_QCOM_UFS=y (5809)
  CONFIG_ION=y (4910)
  CONFIG_ZSMALLOC=y / CONFIG_ZRAM=y (885/1628)
  CONFIG_SCHED_TUNE=y (199)

merged 5.15:
  CONFIG_SCSI_UFS_QCOM=m (2171)
  CONFIG_PHY_QCOM_UFS=m (6769) / V4=m (6770)
  CONFIG_SCSI_UFS_CRYPTO_QTI=m (2175)
  CONFIG_ION absent
  # CONFIG_ZSMALLOC is not set (1009); CONFIG_ZRAM absent
  CONFIG_QCOM_DMABUF_HEAPS=m (5478) / SYSTEM=y (5479)
  CONFIG_SCHED_TUNE absent
```

## 状态边界

- 配置状态来自两份文件逐行解析；`config-gap.tsv` 的 evidence 带原始行号。
- 本矩阵不验证模块是否被打包、签名是否匹配、first-stage 是否实际加载；这些在 init-fstab G3/G10 与 vendor ABI 线。
- 原 GLM-5.3 两次尝试没有落盘；本矩阵由主线程确定性脚本生成，避免继续空转。

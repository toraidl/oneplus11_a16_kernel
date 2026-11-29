# DT 暴露面统计：加载 arm_smmu 前有多少未绑定 stream

对合并 DTB（`b03de387…`）反编译后统计：

| 项目 | 数量 |
|---|---:|
| 带 `iommus` 的节点 | 60 |
| 其中 `status` 缺失或 `okay` | **53** |
| `status=disabled` | 2 |

53 个 enabled 且带 `iommus` 的节点里，最小 5.15 init **没有加载任何对应驱动**，包括：

- `ssusb@a600000`（目标）
- `qcom,mdss_mdp@ae00000` 的 `smmu_sde_unsec_cb` / `smmu_sde_sec_cb`（display）
- `qcom,kgsl-iommu@3da0000`（GPU）
- `qcom,cam_smmu/*`（camera）
- `qcom,ipa@1e00000`（IPA）
- `qcom,qupv3_*_geni_se@*`（串口 DMA）
- `qcom,vidc@aa00000`、`qcom,cvp@ab00000`
- `qcom,qcedev`、`qcrypto`、`tmc@6048000`、`usb_audio_qmi_dev`

在 `disable_bypass=true`（重建模块的默认值）下，这些未匹配 stream 的 S2CR 类型是
`S2CR_TYPE_FAULT`；一旦其中任何一个仍在发起 DMA，就会进入
`Blocked unknown Stream ID` 全局 fault 路径。

display 是最高风险项：bootloader continuation 可能仍在扫描输出；UFS/串口也可能有残留活动。

## 结论

D1 **必须**以 `disable_bypass=0` 加载 `arm_smmu.ko`，让未匹配 stream 走 bypass。
这不是可选项，而是当前证据下唯一安全的默认。

是否需要进一步在 kexec 前恢复 bypass / 跳过 SMMU shutdown，需等独立审查结论。

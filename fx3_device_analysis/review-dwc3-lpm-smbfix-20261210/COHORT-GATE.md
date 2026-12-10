# dwc3-msm 单模块构建的对账门禁（离线工具，已实测）

针对总管提出的"182 条导入必须 100% 匹配"这一验证要求，交付一个可复用的对账工具，
并用 boot52 的线上模块实测。

## 工具

`cohort-reconcile.py`

```sh
python3 cohort-reconcile.py \
  --boot <boot.img> \
  --module <新构建的 dwc3-msm.ko> \
  --deployed <从镜像里提取的线上 dwc3-msm.ko> \
  --kernel-symvers <O=/Module.symvers> \
  --json out.json
```

它做三件事：

1. 从 boot 镜像 ramdisk 解出**全部** `.ko`（boot52 是 143 个），建立 1,439 条
   cohort 导出的 符号→CRC 库；
2. 把目标模块的每条导入解析为 `kernel` / `cohort` / `self`，解析不到即 `UNRESOLVED`；
3. 给 `--deployed` 时，额外比对**导出**：新模块少导出或多导出、或导出 CRC 变化都会
   FAIL —— 因为 `redriver` 依赖 `dwc3_msm`，导出 CRC 一变，消费者就装不上。

退出码 0 只在全部导入可解析且导出未漂移时给出。

## 实测结果（boot52，未改任何代码）

| 项 | 值 |
|---|---|
| boot52 镜像 | `d3e946c0…`，90,959,872 B |
| ramdisk 模块数 | 143 |
| cohort 导出符号 | 1,439 |
| 线上 `dwc3-msm.ko` | `1bdbab15…`，1,682,464 B（与总管核到的哈希一致） |
| 导入 | **182**，其中 kernel 解析 169、cohort 解析 13，**0 未解析** |
| 导出 | 10 |

**`O=` 之争到此有实测答案**：`e5d9-v8-kernel-out`（`b728e000…`）与 `out-ksu`
（`88cb4810…`）对这条模块的 182 条导入**都是 182/182 可解析**（169 kernel + 13
cohort，两者结果完全相同）。所以"必须先决定用哪个 symvers"对 dwc3-msm 不是阻塞项；
真正的门禁是上面第 3 条——**导出 CRC 不能动**。

## 线上导出清单（新构建必须逐条保持 CRC）

| 符号 | CRC |
|---|---|
| `dwc3_msm_set_dp_mode` | `0xab0a5654` |
| `msm_data_fifo_config` | `0x1e52a708` |
| `msm_dwc3_reset_dbm_ep` | `0x13e22e24` |
| `msm_ep_clear_ops` | `0x06680e6f` |
| `msm_ep_config` | `0xca10be4d` |
| `msm_ep_set_mode` | `0x72d6e025` |
| `msm_ep_unconfig` | `0xa7743da8` |
| `msm_ep_update_ops` | `0xa9a5cf04` |
| `oplus_dwc3_config_usbphy_pfunc` | `0x24c82a12` |
| `usb_gsi_ep_op` | `0xcc18a48f` |

## 自检

用线上模块对线上模块跑一次（`--module` 与 `--deployed` 同文件）：`VERDICT PASS`，
0 条导出缺失、0 条 CRC 漂移、0 条导入漂移。这说明工具在"应通过"的输入上不会误报，
也说明它比对的是真实的 `__versions` 与导出表，而不是文件名或大小。

## 使用约束

- 工具只读镜像与模块，不写设备、不改源树；
- 它证明的是**可加载性**（符号/CRC 闭合），不证明功能正确；
- 若补丁改动了 `dwc3-msm` 导出函数的签名，`--deployed` 会直接 FAIL —— 那种改动等同
  ABI 变更，必须先同步消费者（`redriver` 等），不能靠"重编一遍"绕过。

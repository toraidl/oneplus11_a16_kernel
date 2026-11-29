# root 复核：PS_HOLD 不能用来区分 D3 失败

Gemini 4 Neon 的一个关键论据是“D3-E/D3-MS 均在 t=53s 经 PS_HOLD 硬复位”。
我核对了 post boot_dmesg，发现：

| 运行 | 结果 | post dmesg 的 power-on reason |
|---|---|---|
| D1 | 失败 | `PM: HARD RESET by PS_HOLD` / `startupmode=hard_reset` |
| **D1-noarm** | **成功** | **同样 `PM: HARD RESET by PS_HOLD` / `hard_reset`** |
| D1-E0 | 失败 | 同样 |
| D3 | 失败 | 同样 |
| D3-MS | 失败 | 同样 |
| D3-P | 失败 | 同样 |

成功运行与失败运行的 post dmesg 都带同一个 PS_HOLD / hard_reset 记录。
因此这条记录是 **stock reader 启动时的 power-on reason（或 bootloader 的
遗留标记）**，不是 D3 失败瞬间的复位原因，不能用来证明“53 秒 PS_HOLD 复位”。

## 仍然成立的部分

- 失败运行没有 FFS reader，说明 5.15 没有走到 kexec；
- D3-lite（不写 UDC）能 kexec，D3（写 UDC）不能；
- skip_phy_runtime 无效（D3-P 实测），与“pm_runtime 不经过 resume”一致；
- “EP0 首次 DMA 撞上未接管的 apps-SMMU / 零投票 AggreNoC”仍是合理假设，
  但需要独立证据，PS_HOLD 时间线不足以支持。

## 结论

Gemini 的根因假设可以保留，但 PS_HOLD 论据撤回。要验证 DMA 假设，仍需
crashkernel / KEXEC_FILE_ON_CRASH 或其它能捕获 5.15 现场的机制。

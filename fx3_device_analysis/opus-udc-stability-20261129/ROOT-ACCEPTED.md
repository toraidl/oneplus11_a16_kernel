# root 复核：接受 Opus 5.5 的分析

## 1. 两个改变计划的结论

### 1.1 补 DT interconnects 无效

- `qnoc-kona.ko` 没有加载（init 只加载 `icc-debug`/`icc-bcm-voter`/`icc-rpmh`）。
- provider 不存在时 `of_icc_get()` 返回 `-EPROBE_DEFER`，dwc3-msm 把它置 NULL，
  结果仍是零投票。
- 单独加载 `qnoc-kona.ko` 可能把 SN7 等非常开投票主动提交为 0，清掉
  bootloader 留下的投票。
- 结论：provider 与 USB 投票必须一起上，单独改 DT 没有用。

### 1.2 无法区分 panic 与总线挂死

- `CONFIG_PANIC_ON_OOPS=y`、`CONFIG_PANIC_TIMEOUT=-1`、`reboot=panic_warm`。
- 任何 oops 都会立即热复位，看起来和总线挂死一样。

## 2. 最可能的机制（接受为工作假设）

- USB 的 DMA 通路在 5.15 下没有任何 Linux 侧管理和投票。
- 删除 `iommus` 只改了 Linux 的 DMA 方式；USB（SID 0x0）事务仍经过
  `anoc_1_tbu`，需要向 TCU 查询。
- 5.15 下 TCU 读 ID0 就挂（D1），说明 TCU 很可能不可用。
- DT 没有 `interconnects`，USB→DDR 的 SN7 和 TCU 的 SH2 都不是常开投票，
  只能靠 bootloader 残留；配置通路的 CN0 是常开的，所以 D2 的寄存器访问正常。
- 写 UDC 后控制器第一次从内存取 EP0 TRB（`gadget.c:2857`），总线卡死，
  整机复位，来不及留日志。

## 3. 唯一实验

写 UDC 前让 `dwc3_gadget_pullup` 直接返回（kprobe 跳过），使绑定完成但不上拉：

- 系统稳定到 kexec 并拿到完整日志 → 故障在 pullup 之后的 DMA 段；
- 仍然失效 → DMA 类假设整体降级，问题在 bind/start 本身。

已委派 Devin 构建 `dwc3-no-pullup` kprobe 模块。

## 4. 里程碑（采纳）

| 阶段 | 内容 | 状态 |
|---|---|---|
| M0 | 控制器就绪（probe + UDC 注册） | **已达成（D2）** |
| M1 | 绑定但不上拉，系统稳定 | 进行中（no-pullup 实验） |
| M2 | 建立不依赖 USB 的取证手段 | 未开始 |
| M3 | DMA 通路有明确投票、SMMU 状态可知 | 未开始 |
| M4 | 只用 HS 完成 EP0 枚举 | 未开始 |
| M5 | 单 function 收发数据 | 未开始 |
| M6 | 恢复 SMMU 接管、启用 SS | 未开始 |

## 5. 需要记录的边界

- 以上是工程假设，不是已证实结论。
- 在 M2 完成前，UDC bind 失败不应继续用“换一个 function/参数”的方式盲试。

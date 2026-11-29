# D3-NP：绑定但不上拉，系统稳定（M1 达成）（2026-11-30）

镜像 `bd81d603`。D3 的 configfs + ACM，加载 `dwc3-no-pullup.ko`
（kprobe `dwc3_gadget_pullup`，pre_handler 设 x0=0、pc=x30 直接返回），
其余不变。

runner rc=0，`capture_ok=1`，`diagnostic_chain_ok=1`，返回 stock #155。

## 结果

```
DWC3-NO-PULLUP registered
DWC3-NO-PULLUP hit=1
FX3DIAG: GADGET step=write_UDC rc=13
FX3DIAG: GADGET step=verify_UDC rc=0
FX3DIAG: DWC3-PROBE ... udc=PRESENT
FX3DIAG: GDSC-GATE result=FOUND state=enabled num_users=1 consumer_link=1
FX3DIAG: UDC-STATE a600000=PRESENT
```

无 oops/BUG/SError。

## 结论

1. **configfs + composite bind + UDC start 本身是稳定的**：
   写 UDC 返回 13（写入字节数），UDC 读回成功。
2. **触发点在 pullup**：kprobe 命中并跳过 pullup 后，系统完整走到 kexec。
3. 因此 D3 的复位发生在 **pullup 之后的 DMA 段**，
   与 Opus 的假设一致：第一次从内存取 EP0 TRB 时总线卡死。
4. M1 里程碑达成。

## 仍未解决

- pullup 后的 EP0 DMA 为什么失败：TCU/SMMU 不可用、SN7 无投票、
  或两者共同作用。
- 需要 M2（不依赖 USB 的取证）才能看到 pullup 期间的调用栈。

## 下一步

- M2：建立 crashkernel 或可持久化日志，抓 pullup 期间的现场；
- 或 M3：先确认 SMMU/TCU 的硬件状态，再决定是否需要 bypass 配置。

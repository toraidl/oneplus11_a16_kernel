# D2-A：apid31 quiesce 模块未绑定，验证未成立（2026-11-29）

镜像 `706bfcbd`。D2 的 38 模块，其中 `qpnp-smb5-main.ko` 替换为
apid31 quiesce 构建版（`2927cf68`，132 imports 全匹配）。

结果：runner rc=0，`capture_ok=1`，返回 stock #155。

## 关键观察

- 模块确实加载（`/modules/qpnp-smb5-main.ko` at 15.78 s）；
- `driver_registered=1`，但 `device_driver=unbound`；
- `SMB5-WAIT result=TIMEOUT wait_limit_s=12`；
- 没有 `SMB5-DCDC-KEXEC-QUIESCE` 日志（shutdown 只对绑定设备调用）；
- reader 侧仍有 `spurious spmi irq received for apid=31` 和
  `cleanup_irq apid=31 ... irq=4`。

## 结论

- quiesce 代码本身没有机会执行：**SMB5 设备没有绑定**。
- 重建模块虽然 import CRC 全匹配，但 probe 行为与 dist 模块不同，
  最可能是源码版本差异（重建使用了 msm-kernel 树，dist 模块来自
  vendor/dist 源码）。这不能算 apid31 修复失败，只能算**验证前置失败**。

## 下一步

1. 对比重建源码与 dist 模块的源码版本，确认 probe 差异；
2. 或在 dist 源码上只打 quiesce 补丁并重建；
3. 在 SMB5 能正常绑定的前提下，再验证 quiesce 与 reader 侧 WARN。

在此之前，不宣称 apid31 已修复。

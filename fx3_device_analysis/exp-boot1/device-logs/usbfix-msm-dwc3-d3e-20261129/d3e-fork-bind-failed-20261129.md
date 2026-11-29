# D3-E：fork 子进程绑定 UDC 仍然全局挂起（2026-11-29）

镜像 `7e358397`。做法：configfs 配置完成后，用 `clone(SIGCHLD)` 在子进程写
`UDC=a600000.dwc3`；父进程只等待 4 秒，然后继续到 kexec。

结果：`capture_ok=0`，64 秒回 stock。

## 结论

- 即使把 UDC 写入放到子进程、父进程只等 4 秒，仍然拿不到 capture。
- 这说明 UDC bind 的挂起不是“父子进程同步等待”造成的局部阻塞，
  而是会影响整机、连 kexec 都无法完成的全局挂起。
- fork + 超时方案不能用于定位这个 hang。

## 局限

- 没有 5.15 日志，无法确认子进程是否真正执行到 write，也无法知道父进程是否被
  同一个全局挂起拖住。
- 不排除 fork/clone 本身在该 init 环境下引入额外风险，但 D3（无 fork）表现相同。

## 下一步

1. 用一个**空 config**（不创建任何 function）直接写 UDC，区分
   “composite/UDC pullup 公共路径” 与 “ACM/gserial function”。
2. 若空 config 也挂，则问题在 UDC start/pullup/runtime PM；
   若空 config 不挂，再针对 ACM。

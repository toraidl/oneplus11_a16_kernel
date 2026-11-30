# Phase2 ICC/SS R4 离线复现说明

范围：仅主机侧离线构建/静态审计；不要执行 adb、fastboot、su、刷写或启动；不要做 git 提交。生成物均应位于 `fx3_device_analysis/phase2-icc-r4-20261130/`。

## 输入基座

- 已实机通过 R3 镜像：`phase2-icc-r3-20261130/candidate/phase2-icc-r3.img`  
  SHA256 `2c75576bd04ee6a01111e95005c320bb05aae6dc3a827b608ba2fc0c0a58967e`
- R3 initramfs：`phase2-icc-r3-20261130/candidate/initramfs-kcap.cpio`  
  SHA256 `b2c7b8b5fb1982cc4710f0e65b617b0a6a466a6de051440297f555d474ba916f`
- R3 init 源码：`phase2-icc-r3-20261130/candidate/init_kexecfull.c`  
  SHA256 `71fac46724d9e6e88a4794e12b86a51b1b9d4479ef1fcb9ec3b657c6eaad3101`
- kernel/DTB/cmdline 直接复用 R3 candidate 字节，不重新生成 DT，不重编 kernel，不重编模块。

`tools/build.py` 会先校验上述 pin，再从 R3 init 源码应用固定变换：加入 tracefs 初始化/启动/过滤 dump helper、把两个 CNXN+2s/exit 前调用点改为 ICC+TRACE 组合 dump、在 `adb_setup_gadget()` 写 UDC 前一行调用 `fx3_trace_start()`、把版本字符串改为 icc-r4。initramfs 以 R3 cpio 为基座，只替换 `/init` payload。

## 复现命令

```bash
cd /home/bruce/kernel_build/fx3_device_analysis/phase2-icc-r4-20261130
TMPDIR=$PWD/tmp python3 tools/build.py
TMPDIR=$PWD/tmp python3 tools/audit.py
sha256sum -c SHA256SUMS
```

说明：`tools/audit.py` 内部会做一次确定性 rebuild 并比较前后哈希，因此耗时比单独 build 长；成功时应输出 `failed: []`，共 95/95 项通过。

## 关键产物

| 产物 | SHA256 | 大小 |
|---|---|---:|
| `candidate/phase2-icc-r4.img` | `3f7e1d6f03b044953a1607793030dd6e1c20ddabaec586cdf38911841e879b76` | 77,660,160 |
| `candidate/kernel.Image` | `5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4` | 41,875,968 |
| `candidate/dtb-v3e.dtb` | `49a1b51a2cb2b21579fb9fc1d310aef8ec51d82a7b36d77c04d8e60344dc2fef` | 573,583 |
| `candidate/initramfs-kcap.cpio.gz` | `f7023232e1c953ecef75c98f0a2f1fafae44a1a77d760744fdadd668152544a1` | 35,198,130 |
| `candidate/initramfs-kcap.cpio` | `efb46dfe13f5b1824d5189bf5e4cdeee81f715c7a8655ec34504128db066f6ea` | 101,796,460 |
| `candidate/init_kexecfull` | `28317949fd5eca9e7fad7c23106cfc62e72424d11a238540015ef22d6914b942` | 181,048 |
| `candidate/init_kexecfull.c` | `562ac19f1b95f133c1eaacb6081f700e3c5c60790131820b822861085f3dcdfa` | 160,529 |
| `candidate/cmdline.txt` | `91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27` | 344 |

审计覆盖：boot header v2 三段哈希、kernel/DTB/cmdline 与 R3 字节相等、cpio 仅 `/init` payload 改变、41 模块集合和字节相同、ABI 2039 imports 0 mismatch/0 untracked、`module_layout 0x0222dd63` 41/41、trace 事件路径/调用点/过滤器/一次性 guard、ADB/ACM/SMMU/USB 顺序保持、确定性重建。

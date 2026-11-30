# Phase2 ICC/SS R4′（r4p）离线复现说明

范围：仅主机侧离线构建/静态审计；不要执行 adb、fastboot、su、刷写或启动；不要做 git 提交。生成物均应位于 `fx3_device_analysis/phase2-icc-r4p-20261130/`。

## 输入基座

- 已实机通过 ADB/ICC、但 trace 窗口错误的 R4 镜像：`phase2-icc-r4-20261130/candidate/phase2-icc-r4.img`  
  SHA256 `3f7e1d6f03b044953a1607793030dd6e1c20ddabaec586cdf38911841e879b76`
- R4 initramfs：`phase2-icc-r4-20261130/candidate/initramfs-kcap.cpio`  
  SHA256 `efb46dfe13f5b1824d5189bf5e4cdeee81f715c7a8655ec34504128db066f6ea`
- R4 init 源码：`phase2-icc-r4-20261130/candidate/init_kexecfull.c`  
  SHA256 `562ac19f1b95f133c1eaacb6081f700e3c5c60790131820b822861085f3dcdfa`
- kernel/DTB/cmdline 直接复用 R4 candidate 字节；它们同时与 R3 对应字节一致。不重新生成 DT，不重编 kernel，不重编模块。

`tools/build.py` 会先校验上述 pin，再从 R4 init 源码应用固定变换：

1. 删除 `adb_setup_gadget()` 内、`write_UDC` 前的 `fx3_trace_start();`；helper 本体保留；
2. 在 `loadrep("/modules/icc-rpmh.ko");` 之后、`loadrep("/modules/qnoc-qos.ko");` 之前插入唯一的 `fx3_trace_start();`；
3. 将 trace 启动顺序改为 `buffer_size_kb` → `tracing_on=0` → 清空 `trace` → 逐个启用五个 event → `tracing_on=1`，并在 rc 日志中增加 `off_rc`；
4. 增加一次性 `FX3CMDB` streaming dump，并把它挂在原 R4 组合 dump helper 内，因此触发时机仍是首个 ADB CNXN 后 2 秒或 `phase2-exit` 前补做；
5. 只把信息性 phase 字符串从 `icc-r4` 改为 `icc-r4p`。

initramfs 以 R4 cpio 为基座，只替换 `/init` payload。

## 复现命令

```bash
cd /home/bruce/kernel_build/fx3_device_analysis/phase2-icc-r4p-20261130
TMPDIR=$PWD/tmp python3 tools/build.py
TMPDIR=$PWD/tmp python3 tools/audit.py
sha256sum -c SHA256SUMS
```

说明：`tools/audit.py` 内部会做一次确定性 rebuild 并比较 image/cpio/gz/init/source/patch 哈希，因此耗时比单独 build 长；成功时应输出 `failed: []`。本次固定审计结果为 **129/129** 项通过。

## 关键产物

| 产物 | SHA256 | 大小 |
|---|---|---:|
| `candidate/phase2-icc-r4p.img` | `41b177932f1f82ed43eade604bb841d21cc0884c0a6dfc72a7fcc44c10b7ceea` | 77,660,160 |
| `candidate/kernel.Image` | `5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4` | 41,875,968 |
| `candidate/dtb-v3e.dtb` | `49a1b51a2cb2b21579fb9fc1d310aef8ec51d82a7b36d77c04d8e60344dc2fef` | 573,583 |
| `candidate/initramfs-kcap.cpio.gz` | `1ae64018f345cf080e0a4207ce1edd050faed33db1606b679c1134b14b3f1678` | 35,198,613 |
| `candidate/initramfs-kcap.cpio` | `f76de0a67620356c93518c5781cbf06dec0f9e1dc7f7a291323ddd2f8d29fa63` | 101,800,028 |
| `candidate/init_kexecfull` | `02de37ed32e9c2dbb5955ce424992cf80c50dfe5447de3e472c3ced6d4bbaa20` | 184,616 |
| `candidate/init_kexecfull.c` | `011920191da2fbb114ccdbad2aff0d6040a2cb5325fc14517a2c249ea4145b35` | 163,536 |
| `candidate/cmdline.txt` | `91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27` | 344 |
| `init-diff-vs-r4.patch` | `e530bc30b8feb3dae7556486c696d20f3eddef6ed4297977ccce8bd98ce66369` | 6,161 |

审计覆盖：boot header v2 三段哈希、kernel/DTB/cmdline 与 R4/R3 字节相等、cpio 仅 `/init` payload 相对 R4 改变、41 模块集合和字节与 R4/R3 相同、ABI 2039 imports 0 mismatch/0 untracked、`module_layout 0x0222dd63` 41/41、trace 事件路径/标准顺序/唯一调用点、FX3CMDB 2 KiB streaming/32 KiB cap/unavailable nonfatal/一次性 guard、ADB/ACM/SMMU/USB 顺序保持、确定性重建。

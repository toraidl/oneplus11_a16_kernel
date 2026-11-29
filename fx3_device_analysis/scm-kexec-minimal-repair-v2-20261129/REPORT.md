# SCM/kexec 最小诊断修复 v2 离线报告

日期：2026-11-29  
目录：`/home/bruce/kernel_build/fx3_device_analysis/scm-kexec-minimal-repair-v2-20261129/`  
范围：仅离线设计、补丁、私有复制源码、私有 Kbuild、静态 ELF/CRC 审计、host 侧源码顺序/抽象状态验证。未修改 v1、共享源码、DT/Kbuild/Image/PROGRESS 或其他候选；未操作设备/ADB/fastboot/ARTEMIS；未生成或运行 boot 镜像/wrapper；未授权设备启动。

## 结论

v2 给出一个**受限 generic 诊断路径的离线候选**：编译和严格链接/CRC 审计通过，probe 失败/normal remove 的 IRQ→work→WAITQ/IDR 生命周期顺序已按源码修复并有证据；但它仍不是生产修复，也不授权设备启动。

- 补丁：`patch/qcom-scm-kexec-diag-v2.patch`，SHA-256 `d8fdff19576680be936175505cb780556fd6600659559dcc2277dcf829399d85`。
- 私有模块：`build/qcom-scm-diag.ko`，SHA-256 `8eefb6e0332de34f04f2bd20c831e03646d9460e9e9bdec137a061675cbae445`。
- clean module rebuild 复现同一 SHA-256：`8eefb6e0332de34f04f2bd20c831e03646d9460e9e9bdec137a061675cbae445`。
- 96 个 modversion imports 全部 kernel-first 命中；0 peer-only、0 CRC mismatch、0 untracked、0 direct-vmlinux CRC mismatch、0 undefined-not-modversioned；`.BTF` 存在。`module_layout` 是唯一 modversioned-but-not-nm-undefined 常规特例。
- 与 stock 相比新增 imports 均为 lifecycle/诊断所需且 frozen vmlinux CRC 匹配：`__init_rwsem`、rwsem 操作、`cancel_work_sync`、`devm_free_irq`、`idr_get_next`、reset controller 显式注册/注销、reboot notifier、`strcmp`、`_dev_info`、`of_property_read_string_helper` 等；移除的是不再使用的 `devm_reset_controller_register`。
- 两个诊断参数仍默认 false；普通 reboot/halt/poweroff 不全局禁用 vendor shutdown 动作。

## 对四项审查意见的处置

### 1. IRQ/work/IDR 生命周期

已改源码，不只是报告宣称。核心证据在 `evidence/patched-lifecycle-lines.txt` 与 `evidence/kernel-api-lifecycle-lines.txt`：

- v1.1 IRQ 在第一次可能 WAITQ 的 normal availability 查询前请求。
- `devm_free_irq()` 显式销毁匹配 IRQ devres并调用 `free_irq()`；后者等待执行中的 interrupt handler 完成，后续 devm 不会双重释放。
- `devm_free_irq()` 后才 `cancel_work_sync()`，覆盖已排队/正在运行的 `scm_irq_work`。
- drvdata clear 与 `idr_destroy()` 只在 callback sources unregister/drain、WAITQ wake/reject、normal-SCM drain、IRQ stop、work cancel 之后执行。
- WAITQ teardown 持 `idr_lock` 只设置标志；释放 spinlock 后才 `complete_all()`。不持 spinlock 等待 normal SMC/work/rwsem。
- 错误路径矩阵：`evidence/error-path-stage-matrix.md`。host 静态+抽象状态验证：`audit/lifecycle-model.json`，5 个场景全部 pass；这不是设备/内核运行证明。

### 2. delayed `__scm` 与 reset/restart 依赖

- reset ops 继续从 `reset_controller_dev` 反查实例，不依赖提前发布的 `__scm`。
- reset controller 改为显式 `reset_controller_register/unregister`，不再依赖 devm 在 devres release 时才注销；reset callback 由实例 rwsem drain，`owner=THIS_MODULE`。
- reset publication 推迟到 restart/reboot notifier 注册之后；之后无额外可失败 probe 步骤，因此 probe 失败不会留下“reset 已公开但 cleanup 未覆盖”的阶段。
- normal SCM call/noretry 由 sleepable lifecycle gate drain。atomic 无法用 rwsem；close 后返回 `-ENODEV`，其主要 callback 来源依靠 reboot blocking notifier write-side unregister 与 restart atomic notifier `synchronize_rcu()` 停止。
- 诊断参数只接受 exact generic `qcom,scm` 单 compatible 节点；v1.1/平台兼容/带 fallback 节点的诊断模式被拒绝。因此 v2 不宣称所有 v1.1 或全平台默认生命周期均已修复。

### 3. SMC dload availability 文档勘误

已按指定事实重写 `evidence/smc-encoding.txt`，并区分：

- atomic convention query：ARM64 `0xc2000601`、ARM32 `0x82000601`；
- normal INFO/IS_CALL_AVAIL availability query：ARM64 a0 `0x42000601`、ARM32 a0 `0x02000601`；
- BOOT/SET_DLOAD_MODE target owner+fnid `0x02000110` 是 `desc.args[0]`，进入寄存器 a2，不是 a0；
- direct SET_DLOAD_MODE 才有 ARM64 NORMAL `0x42000110` 或 atomic `0xc2000110`；
- 代码不硬编码这些值，本项仅是证据说明修订。

### 4. qtee 顺序与失败 cleanup

保留 qtee exit 先于 qcom_scm platform driver 撤销、QCPE/HAB 最后关闭的顺序。`qtee_shmbridge_driver_init()` 返回错误时，qcom driver unregister 走同一 normal remove。qtee 硬失败的既有内部 cleanup 证据在 `evidence/qtee-cleanup-lines.txt`；未扩大 qtee enable/disable、SMC retry、SysRq、watchdog 或恢复策略改造。

## 参数与行为对照

完整表：`evidence/behavior-normal-vs-kexec.md`；modinfo/source 默认证据：`evidence/parameter-defaults.txt`。

- 默认 false/false：dload query、shutdown SDI+SPMI halt 均保留 vendor 行为。
- `diag_skip_dload_query=1`：只跳过 pre-probe availability query；与 `download_mode=1` 冲突时 `-EINVAL`。
- `diag_skip_kexec_poweroff_actions=1`：只有 exact `"kexec reboot"` 的 `SYS_RESTART` arm 一次性跳过；普通 restart/halt/poweroff 清除状态。字符串识别只称诊断。
- 任一诊断参数用于非 exact generic 节点：probe `-EINVAL`。

## 编译与审计

冻结输入、private Kbuild 配置哈希、BuildID：`evidence/input-output-hashes.txt`、`evidence/config-evidence.txt`。symvers policy 仍是 kernel-first，peer 仅补 frozen vmlinux 没有的 module provider；不合并 peer vmlinux 行、不改写 CRC。冲突清单在 `build/symvers-source-manifest.json`。

精确复现命令：

```sh
bash /home/bruce/kernel_build/fx3_device_analysis/scm-kexec-minimal-repair-v2-20261129/build/rebuild.sh
```

脚本验证 frozen hashes，复制私有 vendor Kbuild 输出，准备 kernel-first/peer-only symvers，执行 module clean rebuild，并刷新 ABI/raw/lifecycle 审计。关键 make 命令：

```sh
make -C /home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel \
  O=/home/bruce/kernel_build/fx3_device_analysis/scm-kexec-minimal-repair-v2-20261129/build/kbuild-out \
  M=/home/bruce/kernel_build/fx3_device_analysis/scm-kexec-minimal-repair-v2-20261129/source/qcom-scm \
  ARCH=arm64 LLVM=1 LLVM_IAS=1 \
  KBUILD_EXTRA_SYMBOLS=/home/bruce/kernel_build/fx3_device_analysis/scm-kexec-minimal-repair-v2-20261129/build/peer-only.Module.symvers \
  modules
```

审计摘要（完整 JSON：`audit/qcom-scm-abi-audit.json`）：

| 项 | 结果 |
|---|---:|
| modversion imports | 96 |
| kernel-first imports | 96 |
| peer-only imports | 0 |
| CRC mismatches | 0 |
| untracked imports | 0 |
| direct vmlinux CRC mismatches | 0 |
| undefined-not-modversioned | 0 |
| modversioned-not-undefined | 仅 `module_layout` |
| `.BTF` | present |
| clean rebuild hash reproduction | pass |

## 保留限制

- generic `qcom,scm` 无 v1.1 IRQ；本补丁不声明所有 WAITQ 固件交互都会完成。诊断跳过的是已知 pre-probe dload availability query。
- lifecycle drain 之前的 WAITQ teardown 会唤醒 sleeper 并使其返回 `-ENODEV`，避免 remove 新锁死；但固件若在 SMC 内部永不返回，仍是既有固件 hang，不声称修复。
- `.shutdown` 的 SDI/SPMI policy 除受控一次性 kexec 诊断跳过外未改；本报告不做 4.19 reader 兼容性设备侧结论。特别是 v1.1 `.shutdown` 的 IRQ/work 全生命周期不在本候选认证范围内；受控 exact generic 诊断节点无 v1.1 IRQ 可调度该 work，且 v1.1 诊断模式会被拒绝。
- host 抽象模型只验证源码顺序和代表性交错，不是设备运行证据。

## 交付物

- `REPORT.md`、`design/DESIGN.md`
- `patch/qcom-scm-kexec-diag-v2.patch`
- `build/qcom-scm-diag.ko`、`build/rebuild.sh`、`build/build.log`、`build/rebuild-verify.log`、`build/symvers-source-manifest.json`
- `audit/qcom-scm-abi-audit.json`、`audit/audit-summary.txt`、`audit/modversions.raw.txt`、`audit/undefined.nm.txt`、`audit/lifecycle_model.py`、`audit/lifecycle-model.json`
- `evidence/`：输入/输出哈希、配置、参数默认、行为对照、SMC 编码勘误、错误路径矩阵、patched source/kernel API/qtee 行号证据
- `SHA256SUMS.txt`：交付物哈希清单

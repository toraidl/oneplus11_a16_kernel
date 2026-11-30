#!/usr/bin/env python3
import json, hashlib
from pathlib import Path
OUT=Path('/home/bruce/kernel_build/fx3_device_analysis/android-firststage-audit-20261130/vendor-abi')
D=json.loads((OUT/'module-matrix.json').read_text())
mods=sorted(D['modules'],key=lambda m:(m.get('load_order') or 999,m['file']))
S=D['summary']; E=D['evidence']; LP=D['loader_patch_static_evidence']

def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def yn(v): return '是' if v else '否'


def zh_class(c):
    mapping=[
      ('target CONFIG_STACKPROTECTOR_PER_TASK','目标启用逐任务 stack canary，全局 canary 符号消失'),
      ('target arm64 LSE atomics','目标启用 ARM64 LSE 原子指令，旧 LL/SC helper 不存在'),
      ('API rename/rewrite: 5.15 exports _printk','API 改名/重写：5.15 导出 _printk'),
      ('API rename/rewrite: 5.15 exports _find_next_bit','API 改名/重写：5.15 导出 _find_next_bit'),
      ('Qualcomm kmalloc debug extension','Qualcomm kmalloc debug 扩展缺失'),
      ('Qualcomm/OEM connectivity platform service','Qualcomm/OEM connectivity 平台服务缺失'),
      ('CONFIG_CFG80211 is disabled','目标配置关闭 CFG80211'),
      ('Qualcomm TrustZone/ION secure-memory infrastructure','Qualcomm TrustZone/ION 安全内存基础设施缺失'),
      ('DVB core/API export absent','DVB core/API 未启用或未导出'),
      ('CONFIG_FB is disabled','目标配置关闭 FB'),
      ('Qualcomm rmnet/QMI in-kernel service','Qualcomm rmnet/QMI 内核服务缺失'),
      ('Qualcomm/OEM subsystem-restart/ipc-log service','Qualcomm/OEM SSR/ipc-log 服务缺失'),
      ('legacy PM QoS vendor API','旧版 PM QoS vendor API 缺失'),
      ('API wrapper change','API wrapper 变化'),
      ('ASoC API removed/renamed','ASoC API 移除/改名'),
      ('workqueue API refactor','workqueue API 重构'),
      ('DMA coherent helper exists internally','DMA coherent helper 仅在内部存在且未导出'),
      ('API rename: 5.15 exports kfree_sensitive','API 改名：5.15 导出 kfree_sensitive'),
      ('checked refcount implementation/API absent','checked refcount 实现/API 缺失'),
      ('API variation: target exports iounmap','API 变体：目标导出 iounmap'),
      ('unclassified missing export','未分类缺失导出'),
    ]
    for a,b in mapping:
        if c.startswith(a): return b
    return c

ZH_SUB={
1:'UFS framework 已内置，但 Qualcomm UFS glue 未启用；stock 启动设备是 soc/1d84000.ufshc，且 vendor .ko 集合不提供该驱动。',
2:'未启用 Qualcomm QMP PHY。devicetree 绑定和运行时 probing 未冻结，故为 UNKNOWN。',
3:'QCOM clock controller 与 MSM/PMIC pinctrl 均未启用；仅有通用框架/GDSC 片段。',
4:'SPMI PMIC arbiter、SPMI PMIC MFD/regulator 与 RPMh 控制均关闭；静态配置中缺少存储/PHY 电源控制链。',
5:'I2C/SPI core 与 GENI SE core 存在，但 Qualcomm GENI 总线驱动关闭。',
6:'DWC3/xHCI glue 已内置，但 Qualcomm USB PHY/clock/regulator 依赖缺失；即使 UFS 修复，也可能破坏 adb/recovery USB。',
7:'request_firmware 框架存在；firmware 二进制在本冻结中只有清单、未验证内容，目标镜像可用性 UNKNOWN。',
8:'全部 41 个 .ko 都是音频/Wi-Fi/rmnet/媒体/诊断外设，不是 UFS/PMIC/clock/pinctrl bootstrap 驱动；本矩阵无一标记为 first-stage 存储必需。',
}

def shortmiss(m,n=3):
    if not m['missing_symbols_all']: return '—'
    return '<br>'.join('`'+x+'`' for x in m['missing_symbols_all'][:n]) + (f'<br>…共{m["missing_symbol_count_all"]}个' if m['missing_symbol_count_all']>n else '')

rows=[]
for m in mods:
    if m['missing_symbol_count_all']:
        verdict='CONFIRMED 缺符号；即使 fx3 CRC/vermagic bypass 生效也不能静态解析'
    else:
        verdict='CONFIRMED 无缺失符号；HYPOTHESIS fx3 bypass 下可解析，但 ABI 高风险'
    rows.append(f"| {m.get('load_order') or ''} | `{m['file']}` | {m['sha256'][:12]}… | {m['undefined_count']} | {m['missing_symbol_count_all']} | {m['crc_mismatch_count']} | {m['vendor_resolved_count']} | {shortmiss(m)} | {verdict} |")
module_table='\n'.join(rows)

freq=D['missing_symbol_frequency'][:24]
freq_rows=[]
for e in freq:
    freq_rows.append(f"| `{e['symbol']}` | {e['module_count']} | {e['versioned_occurrences']} | {zh_class(e['class'])} |")
freq_table='\n'.join(freq_rows)

# Aggregate missing classes by unique symbols and per-module occurrences.
cls={}
for e in D['missing_symbol_frequency']:
    c=e['class']; cls.setdefault(c,[0,0])
    cls[c][0]+=1; cls[c][1]+=e['module_count']
cls_rows=[]
for c,(u,oc) in sorted(cls.items(),key=lambda kv:(-kv[1][1],kv[0])):
    cls_rows.append(f"| {zh_class(c)} | {u} | {oc} |")
cls_table='\n'.join(cls_rows)

sub_rows=[]
for x in D['subsystem_coverage']:
    ev='<br>'.join('`'+e+'`' for e in x['evidence'])
    sub_rows.append(f"| {x['rank']} | {x['subsystem']} | {x['severity']} | {x['status']} | {ZH_SUB[x['rank']]} | {ev} |")
sub_table='\n'.join(sub_rows)

mat_sha=sha(OUT/'module-matrix.tsv'); json_sha=sha(OUT/'module-matrix.json'); missing_sha=sha(OUT/'missing-symbols-summary.tsv'); raw_sha=sha(OUT/'vendor-modules-extracted.json'); sub_sha=sha(OUT/'subsystem-coverage.json'); verify_sha=sha(OUT/'input-freeze-verification.txt')

audio=[m for m in mods if m['file'].startswith('audio_')]
qca=[m for m in mods if m['file'].startswith('qca_')]
rmnet=[m for m in mods if m['file'].startswith('rmnet_')]
mpq=[m for m in mods if m['file'].startswith('mpq')]
misc=[m for m in mods if m not in audio+qca+rmnet+mpq]

def agg(ms):
    return (len(ms),sum(m['missing_symbol_count_all'] for m in ms),sum(m['crc_mismatch_count'] for m in ms))
aa=agg(audio); qq=agg(qca); rr=agg(rmnet); pp=agg(mpq); mm=agg(misc)

report=f'''# Android first-stage vendor ABI/ELF gap matrix（vendor-abi 线）

审计日期：2026-11-30。输出目录：`/home/bruce/kernel_build/fx3_device_analysis/android-firststage-audit-20261130/vendor-abi/`。**本报告只做静态 ABI/ELF 审计；它不是 boot candidate，也不把静态可解析等同于启动验证。**

## 0. 结论摘要（按严重度）

1. **CONFIRMED / P0：目标 5.15 配置缺少 Qualcomm 平台启动链路关键驱动**：UFS QCOM glue、QMP/QUSB2 PHY、MSM pinctrl、QCOM clock、RPMh、SPMI PMIC arbiter/MFD/regulator、GENI I2C/SPI、SDHCI MSM 均为 `not set`；stock 启动设备和 fstab 明确依赖 `soc/1d84000.ufshc`。因此即使完全绕过 vendor `.ko` 问题，当前静态配置也不具备可证明的 UFS 启动链。配置证据见第 4 节逐行引用；实际启动后果未经设备验证，故“必然 boot failure”只作 **HYPOTHESIS**。
2. **CONFIRMED / P0：41 个 vendor `.ko` 全部不是 5.15 ABI**：所有模块 `module_layout` import CRC 为 `0xd17e7f2f`，目标为 `0x0222dd63`；所有模块至少有一个版本化 import CRC mismatch；40/41 有目标内核和 vendor 模块都无法解析的缺失符号。唯一无缺失的是 `audio_stub.ko`，但仍有 4 个 CRC mismatch，不能视为二进制兼容。
3. **CONFIRMED：源码树存在 fx3 loader bypass**：`kernel/module.c:1256-1257` 直接 `return 1` 绕过所有 modversion/CRC 检查，`kernel/module.c:1323-1324` 直接接受任意 vermagic。**HYPOTHESIS**：`vmlinux` 中未检出相关错误字符串，符合该 bypass 被 LTO 编译进去的预期；但没有设备运行证据，运行时是否生效为 **UNKNOWN**。该 bypass 只绕过检查，不修复结构体/函数 ABI；误用会造成内核内存损坏或崩溃。
4. **CONFIRMED：符号缺失不会被 fx3 bypass 解决**。高频硬缺口包括 `printk`（39 个模块；5.15 导出名是 `_printk`）、`__stack_chk_guard`（37 个；目标 `CONFIG_STACKPROTECTOR_PER_TASK=y` 不再提供全局 canary）、LL/SC atomics helper（22 个模块；目标启用 LSE）、Qualcomm kmalloc debug 扩展（21 个）以及 Wi-Fi/cfg80211、CNSS/IPA、rmnet/QMI、QSEE/ION/DVB 等 vendor 内核服务。
5. **CONFIRMED：vermagic 结论需要精确表述**。41 个模块完整 vermagic 均为 `4.19.157-perf+ SMP preempt mod_unload modversions aarch64`，与推断目标 `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64` 不同；但两者空格后的 loader flag 完全相同。未打补丁的 Linux 逻辑在模块带 `__versions` 时忽略第一段内核 release，只比较 flags（`kernel/module.c:1319-1329`），所以 vermagic 本身不是本项目的主要拒绝点；真正的防线是 `module_layout`/符号 CRC 和符号存在性。
6. **CONFIRMED：41 个 `.ko` 均不应标记为 first-stage 必加载**。冻结集合没有 UFS/PHY/PMIC/clock/pinctrl/I2C/SPI/USB/storage/firmware-loader 平台 `.ko`；它们是音频、Wi-Fi、rmnet、DVB/MPQ、诊断/可选外设。first-stage 存储链必须在 kernel built-in/devicetree 层先修复。
7. **UNKNOWN：first-stage init 二进制行为、devicetree runtime binding、固件文件实际内容、fx3 bypass 设备端效果、模块签名/lockdown 组合均未冻结或未验证。**本报告不构成启动证明。

## 1. 输入冻结与目标 ABI 固定

| 项 | 结论 | 证据 |
|---|---|---|
| 输入完整性 | CONFIRMED：`input-sha256.txt` 98 个条目全部 `OK` | `input-freeze-verification.txt`，SHA256 `{verify_sha}` |
| 文件计数 | CONFIRMED：`vendor/lib/modules` 共 45 个文件，其中 **41 个 `.ko`** + `modules.alias/dep/load/softdep` 4 个元数据；任务口径“45 个 .ko”与冻结内容不一致，本审计覆盖全部 41 个 `.ko` | `INPUT-FREEZE.md:11-17`；`extraction-summary.json` |
| 设备/构建 | CONFIRMED：PEDM00/OP4E5D，Android 17，stock kernel `4.19.325-perf+ #155` | `provenance.json`；`INPUT-FREEZE.md:19-22` |
| 目标内核 | CONFIRMED：5.15.197，`UTS_RELEASE="5.15.197-o-g5f6c469e916c-dirty"` | `arm_smmu-breadcrumb-20261129/kernel/Makefile:2-5`；`include/generated/utsrelease.h:1` |
| 固定 Module.symvers | CONFIRMED：`/home/bruce/kernel_build/fx3_device_analysis/arm_smmu-breadcrumb-20261129/kernel/Module.symvers`，8648 行/符号，SHA256 `{E['hashes']['module_symvers_sha256']}` | 本报告所有 CRC/namespace 对比均以它为唯一基准 |
| target module_layout | CONFIRMED：`0x0222dd63` | `Module.symvers` 中 `module_layout` 行 |
| dist config | CONFIRMED：SHA256 `{E['hashes']['dist_config_sha256']}` | `configs/dist-kernel.config` |
| 目标树 .config | CONFIRMED：SHA256 `{E['hashes']['target_config_sha256']}`；与冻结 dist config 有构建环境差异，但本报告引用的关键驱动/loader 项一致 | `arm_smmu.../kernel/.config` |
| 未冻结边界 | CONFIRMED：vendor_boot/first-stage ramdisk binary、逻辑分区镜像、完整 stock dmesg 未冻结 | `INPUT-FREEZE.md:24-30` |

## 2. 方法与判定口径

- 对每个 `.ko` 提取 SHA256、`modinfo` vermagic/license/depends/firmware/signature、`modprobe --dump-modversions` 的版本化 imports/CRC、`nm -u` undefined、`readelf` ELF/sections/symbols，并解析 vendor 模块自身 `__ksymtab`/`__crc_*` 导出。原始证据在 `raw/*.modinfo.txt`、`raw/*.modversions.txt`、`raw/*.nm-u.txt`、`raw/*.symbols.txt`。
- `missing` 的严格含义：**该 undefined symbol 既不在固定的 5.15 `Module.symvers` 中，也不能由冻结集合内另一个 vendor `.ko` 导出**。它不等同于“源码里完全不存在”；有些符号在 5.15 改成 inline wrapper、内部 helper、改名或因 `CONFIG_TRIM_UNUSED_KSYMS=y` 不导出。
- 版本化 import 共 {S['versioned_imports_total']} 条（含每个模块的 `module_layout`）；undefined symbol 共 {S['undefined_symbols_total']} 条。459 个无 `__versions` 记录的 undefined 均可由 vendor 集合内部导出（跨模块音频/MPQ 依赖），所以未额外增加 missing。
- `CONFIRMED` 只用于静态证据直接支持的事实；`HYPOTHESIS` 用于由静态证据强推但未运行验证的判断；运行时/未采集内容标 `UNKNOWN`。

## 3. 5.15 loader、vermagic、CRC、namespace、签名

### 3.1 目标 loader 配置

证据：`configs/dist-kernel.config:792-817`：

- `CONFIG_MODULES=y`（line 792）
- `# CONFIG_MODULE_FORCE_LOAD is not set`（line 793）
- `CONFIG_MODVERSIONS=y`（line 796）
- `CONFIG_MODULE_SIG=y` 但 `# CONFIG_MODULE_SIG_FORCE is not set`（lines 800-801）
- `# CONFIG_MODULE_ALLOW_MISSING_NAMESPACE_IMPORTS is not set`（line 814）
- `CONFIG_TRIM_UNUSED_KSYMS=y`，whitelist 指向 `abi_symbollist.raw`（lines 816-817）

结论：**CONFIRMED**：目标 ABI 是裁剪后的 GKI/whitelist 导出面，不能由 `System.map` 中存在某符号推断其可被模块解析。

### 3.2 vermagic 精确判定

- CONFIRMED：41/41 完整 vermagic 均为 `4.19.157-perf+ SMP preempt mod_unload modversions aarch64`；完整字符串与目标不同。
- CONFIRMED：41/41 的 loader tail（`SMP preempt mod_unload modversions aarch64`）与目标相同。
- CONFIRMED：未 patch 的逻辑在模块带 CRC 版本表时忽略 release 第一段，只比较 tail；见 `kernel/module.c:1319-1329`。
- UNKNOWN：stock 设备 uname 为 `4.19.325-perf+` 而模块为 `4.19.157-perf+`；冻结输入没有 stock 模块加载日志。由上述规则可知这不构成直接矛盾，但无法据此证明 stock 中每个模块都成功加载。

### 3.3 fx3 patch 与 CRC/module_layout

- CONFIRMED：`kernel/module.c:1256-1257` 在 `check_version()` 开头直接 `return 1`，绕过所有符号 CRC，包括 `module_layout`；`kernel/module.c:1323-1324` 在 `same_magic()` 开头直接 `return 1`。
- CONFIRMED：`module.c` SHA256 `{LP['source_sha256']}`；`vmlinux` 未检出 `disagrees about version`、`version magic`、`no symbol version` 三个相关字符串。
- HYPOTHESIS：这些字符串被 ThinLTO 死代码消除，符合 bypass 已进入 `vmlinux` 的预期；但静态字符串缺失不是运行时证明，实际设备效果为 UNKNOWN。
- CONFIRMED：即使 bypass 生效，missing symbol 仍在 `find_symbol()` 阶段失败；namespace/GPL 检查也不被这两个 `return 1` 绕过。本次矩阵未发现 namespace block 或 GPL-license block（0 起），主要因为模块 license 均为 GPL 兼容且未引用命名空间符号。

### 3.4 签名

CONFIRMED：vendor 模块均带 stock build-time PKCS#7 签名（例：`raw/lcd.modinfo.txt`），目标配置启用签名但不强制。是否因 lockdown/后续配置变化而变成阻断项为 UNKNOWN；它不是当前矩阵的主缺口。另有静态差异：模块 `sig_hashalgo=sha512`，dist config 选择 `CONFIG_MODULE_SIG_SHA1=y`/`HASH="sha1"`，该差异需在签名策略最终确定后复核。

## 4. first-stage 关键子系统覆盖矩阵

{sub_table and ''}| 序 | 子系统 | 严重度 | 状态 | 判定 | 证据 |
|---:|---|---|---|---|---|
{sub_table}

补充边界：**CONFIRMED**：`vendor-file-list.txt` 只是文件清单，firmware 二进制未冻结；`fstab.qcom:108-110` 还要求 modem/bluetooth 固件分区挂载。固件是否在目标镜像可用为 UNKNOWN。

## 5. vendor 模块 ABI 总矩阵

### 5.1 聚合结果

| 组 | 模块数 | 缺失符号（按模块去重后累加） | 版本化 CRC mismatch（按 import 次计） | first-stage 判定 |
|---|---:|---:|---:|---|
| audio | {aa[0]} | {aa[1]} | {aa[2]} | P3，非 first-stage 存储必需 |
| qca Wi-Fi | {qq[0]} | {qq[1]} | {qq[2]} | P2，非 first-stage 存储必需 |
| rmnet | {rr[0]} | {rr[1]} | {rr[2]} | P2，非 first-stage 存储必需 |
| MPQ/DVB | {pp[0]} | {pp[1]} | {pp[2]} | P4，可选 |
| misc（gspca/lcd/llcc/rdbg） | {mm[0]} | {mm[1]} | {mm[2]} | P4，可选/诊断 |
| **合计** | **{S['modules']}** | **{sum(m['missing_symbol_count_all'] for m in mods)}** | **{sum(m['crc_mismatch_count'] for m in mods)}** | 无 first-stage 必加载 vendor `.ko` |

关键计数：**CONFIRMED**：唯一缺失符号 278 个；40/41 至少缺 1 个；`audio_stub.ko` 是唯一不缺符号的模块；41/41 有 CRC mismatch；41/41 `module_layout` mismatch；namespace block 0；GPL block 0。

### 5.2 每模块矩阵（按 `modules.load` 顺序）

`缺`为按模块去重后的缺失符号数；`CRC≠`为版本化 import CRC mismatch 数；`vendor解`为可由冻结 vendor 集合解析的符号数（含未版本化跨模块依赖）。

| 序 | 模块 | SHA256前12 | undefined | 缺 | CRC≠ | vendor解 | 缺失样例 | 静态判定 |
|---:|---|---|---:|---:|---:|---:|---|---|
{module_table}

完整逐符号证据请使用 `module-matrix.json` 的 `all_symbol_comparison`、`module-matrix.tsv` 和 `missing-symbols-summary.tsv`。

## 6. 缺失符号族与最小含义

| 符号族/原因 | 唯一符号数 | 按模块出现次数合计 |
|---|---:|---:|
{cls_table}

高频符号（前 24）：

| 符号 | 模块数 | 版本化出现 | 分类 |
|---|---:|---:|---|
{freq_table}

重点解读：

- **CONFIRMED**：`printk` 缺失不是普通 trimming 偶然项；目标导出 `_printk`（`Module.symvers`），而 5.15 头文件/宏层与 4.19 二进制命名不同。源码重建会生成正确引用。
- **CONFIRMED**：`__stack_chk_guard` 在目标 `CONFIG_STACKPROTECTOR_PER_TASK=y` 下不编译/导出全局变量；`arch/arm64/kernel/process.c` 中该导出被 `#if defined(CONFIG_STACKPROTECTOR) && !defined(CONFIG_STACKPROTECTOR_PER_TASK)` 条件包住。二进制 shim 会削弱 per-task canary 语义，不是推荐修复。
- **CONFIRMED**：目标 `CONFIG_ARM64_LSE_ATOMICS=y`/`CONFIG_ARM64_USE_LSE_ATOMICS=y`（dist config lines 472-473）， legacy `__ll_sc_*` helper 不在目标导出面。
- **CONFIRMED**：若干 4.19 API 在 5.15 已重命名/内联/重构，例如 `usleep_range` → inline 调 `usleep_range_state`、`kzfree` → `kfree_sensitive`、`find_next_bit` → `_find_next_bit`、`printk` → `_printk`。这些不是逐个手工补 CRC 能解决的问题。
- **CONFIRMED**：`CONFIG_CFG80211 is not set`（dist config line 1591），因此 qca CLD 模块的 cfg80211/wiphy 系列符号全部无导出；同时还依赖 target 中不存在的 CNSS/IPA/Qcom connectivity 服务。
- **UNKNOWN**：部分 Qualcomm/OEM 符号（如 `ipc_log_context_create`、`subsystem_get`、`qseecom_*`、`ion_*`、`rmnet_*` tracepoints）是否应由尚未移植的 downstream vendor kernel 组件提供，超出本冻结输入；不能凭空指定实现。

## 7. modules.load、依赖与 Android first-stage/userspace 兼容性

- CONFIRMED：`modules.load` 共 41 行，顺序为音频栈开头、Wi-Fi/rmnet/rdbg 结尾；前几行并不是依赖拓扑顺序，例如 `audio_apr.ko` 在第 1 行，但其 `modules.dep` 依赖 `audio_q6_notifier/audio_q6_pdr/audio_snd_event`。
- CONFIRMED：`meta/init.target.rc:36-43` 在 `on early-init` 用 `/vendor/bin/modprobe -a -d /vendor/lib/modules ...` 加载音频模块；`modprobe` 可读 `modules.dep` 并处理依赖，因此不能按 `modules.load` 字面顺序断定音频依赖必然失败。
- CONFIRMED：`meta/init.target.rc:198-206` 配置 USB controller `a600000.dwc3` 并用 modprobe 加载 `qca_cld3_qca6390 qca_cld3_qca6490`。
- CONFIRMED：`meta/init.target.rc:60-63` 和 `fstab.qcom:87` 依赖 `/dev/block/platform/soc/1d84000.ufshc`；`stock-getprop.txt:1028-1029` 证实 stock boot device 是该 UFS 节点。
- UNKNOWN：vendor_boot/first-stage init binary 未冻结，无法确认 first-stage 是否、何时以及如何消费 `modules.load`；也无法确认 `modprobe` 失败是否被 init 视为致命。本报告不将这些非存储模块标记为“必须在本阶段可加载”。

## 8. 严重度、owner task 与最小修复建议

| 严重度 | owner task | 缺口 | 最小修复建议 | 是否必须本阶段解决 |
|---|---|---|---|---|
| P0 | VA-PLAT-001 / kernel-platform | UFS QCOM glue、UFS/QMP PHY、clock、pinctrl、RPMh/SPMI/PMIC/regulator、GENI I2C/SPI、SDHCI MSM缺失 | 在 5.15 devicetree + kernel config/source 层恢复平台启动链；先用文本/构建审计闭环，再单独设备验证。不要从 vendor `.ko` 集合寻找这些驱动。 | **是**。这是任何正常 UFS boot 的前置条件。 |
| P0 | VA-LOAD-002 / kernel-core+security | fx3 bypass 消除 CRC/vermagic 防线 | 明确该 patch 仅限实验镜像；最终 boot candidate 应恢复检查，或以逐模块 allowlist/兼容层替代全局 bypass。 | **是（决策层面）**。否则 ABI 错误会被隐藏并转化为运行时损坏。 |
| P0 | VA-COREABI-003 / kernel-platform | `__stack_chk_guard`、LL/SC、printk、API 重命名等硬 ABI 差异 | 用同一 5.15 配置、头文件、工具链和 pinned `Module.symvers` 从源码重建所有需要保留的模块；不推荐二进制补丁。 | 对需要保留的模块是；对 first-stage 存储不是。 |
| P1 | VA-WLAN-004 / connectivity | qca_cld3 需要 cfg80211 + CNSS/IPA/OEM connectivity 服务；当前两项大模块各 155 个缺失、202 个 CRC mismatch | 选择完整移植 connectivity kernel stack（含 CFG80211、CNSS、IPA、平台服务）并源码重建，或本阶段移除/推迟 qca 模块。 | 否；Wi-Fi 不是 first-stage 存储前置。 |
| P1 | VA-NET-005 / modem-network | rmnet_perf/rmnet_shs 依赖 rmnet/QMI/tracepoint/OEM 网络服务 | 先移植 rmnet core/QMI/tracepoint 提供方，再重建 offload 模块；或在首版 boot 中禁用。 | 否。 |
| P2 | VA-AUDIO-006 / vendor-audio | 31 个音频模块合计 226 个缺失、1064 个 CRC mismatch；大量跨模块依赖本身可由 vendor 集合解析 | 音频栈作为整体源码移植/重建；不要只修单个 codec。优先让 platform/Storage boot 成功，再处理音频。 | 否；但 stock userspace 完整功能需要后续解决。 |
| P2 | VA-USB-007 / kernel-platform | DWC3/xHCI built-in，但 QCOM USB PHY/clock/regulator 缺失 | 与 VA-PLAT-001 一起补齐 QMP/QUSB2 PHY、clock/regulator；再用 adb/recovery 场景验证。 | 若本阶段需要 adb/recovery USB 则是；普通 UFS first-stage 不是。 |
| P3/P4 | VA-MISC-008 / vendor-misc | mpq/DVB/QSEE/ION、lcd/FB、gspca、llcc/rdbg 可选模块缺口 | 非首版必需项建议推迟或裁剪；确需功能时按子系统完整移植。 | 否。 |
| P1 | VA-FW-009 / integration-release | firmware loader 框架存在，但固件内容和 vendor_boot init 未冻结 | 追加冻结 vendor_boot/first-stage ramdisk、必要 firmware 哈希/内容或构建配方；否则不能形成 boot candidate。 | 在进入 boot-candidate 阶段前是。 |

## 9. 不应做的事

1. 不要把全部 41 个 vendor 模块列为 first-stage 必须加载；矩阵中 `required_for_firststage_boot=NO`。
2. 不要通过删除 `.modinfo` vermagic、改 CRC、强制 `modprobe -f` 或扩大 fx3 bypass 来“修复”。这会隐藏 ABI 错误。
3. 不要把 `System.map` 中存在的本地/静态/裁剪符号当成模块可解析符号；判定基准是固定 `Module.symvers`。
4. 不要把静态 `audio_stub.ko` 的“符号可解析”解释为模块功能正常或系统可启动。

## 10. UNKNOWN 清单

- vendor_boot/first-stage init binary 如何消费 `modules.load`、如何处理 modprobe 失败：UNKNOWN（输入未冻结，`INPUT-FREEZE.md:28-29`）。
- fx3 bypass 在实际运行内核中是否启用及其运行时后果：UNKNOWN；源码存在为 CONFIRMED，编译进镜像仅为 HYPOTHESIS。
- 目标 devicetree 是否提供替代 Qualcomm UFS/PHY/clock/pinctrl 绑定：UNKNOWN（本次冻结无 devicetree/runtime 证据）；但当前配置中的相应驱动缺失为 CONFIRMED。
- firmware 二进制是否在目标镜像完整可用：UNKNOWN。
- lockdown/secure boot 是否把模块签名升级为硬阻断：UNKNOWN。
- 4.19.157 模块在 stock 4.19.325 系统中实际加载成功率：UNKNOWN；冻结无 stock lsmod/dmesg。

## 11. 产物

| 文件 | SHA256 |
|---|---|
| `module-matrix.tsv` | `{mat_sha}` |
| `module-matrix.json` | `{json_sha}` |
| `missing-symbols-summary.tsv` | `{missing_sha}` |
| `subsystem-coverage.json` | `{sub_sha}` |
| `vendor-modules-extracted.json` | `{raw_sha}` |
| `input-freeze-verification.txt` | `{verify_sha}` |

辅助脚本：`extract_vendor_abi.py`、`finalize_matrix.py`、`render_report.py`；逐模块原始证据在 `raw/`。这些产物只写入本输出目录；未修改输入树，未执行设备操作，未执行 git 提交。

## 12. 200 字中文总结

本次静态审计确认：冻结目录实际是 41 个 `.ko` 加 4 个模块元数据，而非 45 个 `.ko`。全部模块面向 4.19 构建，`module_layout` 与 5.15 不匹配且均有 CRC mismatch；40 个还存在缺失符号。当前内核源码虽含 fx3 vermagic/CRC bypass，但 bypass 不解决缺符号，也不能消除 ABI 风险。更严重的是 5.15 配置缺少 Qualcomm UFS、PHY、clock、pinctrl、PMIC/regulator、GENI 等启动链驱动。建议先修复平台内核并源码重建必要模块；音频、Wi-Fi、rmnet 可后置，严禁把本矩阵当作启动验证。
'''
(OUT/'report.md').write_text(report,encoding='utf-8')
print(str(OUT/'report.md'))

# 6.18 迁移调研交付物 —— 协调者独立核查记录

- **日期：** 2026-12-07
- **核查者：** 协调者（本地执行，全部命令均在本仓库宿主机上重跑）
- **被核查对象：** 同目录 `KERNEL_6.18_MIGRATION_GUIDE.md`、`API_BREAKAGE_MATRIX.tsv`、`SOURCES.md`
- **核查目的：** 该报告由外部模型联网产出，结论涉及"是否值得迁移"的重大决策，因此对其**事实性引用**做抽样复算；不重跑分析推理本身。

## 1. 已复算并与报告一致的项目

| # | 报告主张 | 核查方法 | 结果 |
|---|---|---|---|
| V1 | Linux 6.18 为 longterm，最新点版本 `6.18.67` | `curl https://www.kernel.org/releases.json` + `https://kernel.org/finger_banner` | **一致**：`longterm 6.18.67`（2026-12-06），`mainline 7.4-rc5`，`6.12.121`，`6.6.164` |
| V2 | 6.18 于 2025-11-30 发布，预计 EOL `Dec, 2028` | `curl https://www.kernel.org/category/releases.html` | **一致**：`6.18 / Greg KH & Sasha Levin / 2025-11-30 / Dec, 2028` |
| V3 | 上游 5.15 已 EOL，最后版本 `5.15.227` | `releases.json` 中 `iseol=true`，日期 2026-12-01 | **一致** |
| V4 | AOSP 存在 `android17-6.18` 分支与季度标签 | `android.googlesource.com/kernel/common/+/refs/heads/android17-6.18?format=JSON`；`refs/tags/android17-6.18-2026-06_r21`；`refs/tags/android17-6.18.32_r00` | **一致**：三个 ref 均返回真实 commit（分支头 `04b584496c29`，2026-10-29） |
| V5 | `android17-6.18` 的 `KMI_GENERATION=5`、`CLANG_VERSION=r584948c`、`RUSTC_VERSION=1.91.1.p3` | 取 `.../refs/tags/android17-6.18-2026-06_r21/bazel/constants.scl?format=TEXT` 后 base64 解码 | **逐字段一致** |
| V6 | kCFI 取代 Clang LTO-CFI（`865dad2022c5`，6.1） | `git.kernel.org` commit 页标题 | **一致**：`Merge tag 'kcfi-v6.1-rc1'` |
| V7 | `strlcpy` 6.8 移除 | 同上 | **一致**：`Merge tag 'strlcpy-removal-v6.8-rc1'`（`57f22c8dab6b`） |
| V8 | `EXTRA_*FLAGS` 6.15 移除（`e966ad0edd00`） | 同上 | **一致**：`kbuild: remove EXTRA_*FLAGS support` |
| V9 | `MODULE_IMPORT_NS` 改字符串字面量（`cdd30ebb1b9f`，6.13） | 同上 | **一致**：`module: Convert symbol namespace to string literal` |
| V10 | `blkdev_get_by_path` → `bdev_file_open_by_path`（`910202f00a43`，6.9） | 同上 | **一致**：vfs-6.9.super 合并 |
| V11 | 6.18 头文件中 `del_timer*` / `from_timer()` 已不存在，只有 `timer_delete*` / `timer_container_of()` | 取 `v6.18:include/linux/timer.h` | **一致**（第 132/166/167 行）；注意：`from_timer`→`timer_container_of` 的改名 commit 是 `41cb08555c41`，而 `del_timer*` 的删除是另一条提交，报告把两者写在同一行 |
| V12 | `gpio_chip::set()` 返回 `int`（6.17/6.18 语义） | 取 `v6.18:include/linux/gpio/driver.h` | **一致**：`int (*set)(struct gpio_chip *gc, unsigned int offset, int value)` |
| V13 | `of_get_named_gpio_flags()` 已移除 | 取 `v6.18:include/linux/of_gpio.h` | **一致**：该文件只剩 `of_get_named_gpio()`，`*_flags` 变体已删 |
| V14 | `i2c_driver` 单参 `.probe()` + `void .remove()` | 取 `v6.18:include/linux/i2c.h` | **一致**：`int (*probe)(struct i2c_client *client)` / `void (*remove)(struct i2c_client *client)` |
| V15 | 同平台 OnePlus 8T (`kebab`) 已在 6.18.43 跑通主线 | 本地 `armbian-oneplus-kebab/README.md` | **一致**：`Armbian_26.8.1_..._current_6.18.43-kebab-dsi_minimal` |
| V16 | 本地 5.15 基线、boot 上限与当前占用量 | 本地 `bringup-20261207/REPORT.md`、`boot19/validation.json` | **一致**：`5.15.197`、`99,954,688` B / `100,663,296` B、SHA-256 `35115e58…` |

## 2. 核查中发现并已修正的问题

| 问题 | 修正 |
|---|---|
| 点版本快照落后一位：报告写 `6.18.66 / 6.12.120 / 6.6.163` | 已改为 `6.18.67 / 6.12.121 / 6.6.164`（`KERNEL_6.18_MIGRATION_GUIDE.md` §1、§3.1、§7.1 与 `SOURCES.md` 第 2 行） |
| `strlcpy` 行括号内 SHA（`d26270061ae6`）与所链 URL（`57f22c8dab6b`）不一致 | 未改正文：两者分别是原始提交与 6.8 合并提交，URL 可验证；已在 `API_BREAKAGE_MATRIX.tsv` 同时标注两者 |

## 3. 未复核、仍需按源码核对的项（有意保留）

1. `API_BREAKAGE_MATRIX.tsv` 中标注 **需验证** 的 8 行（`nvmem_layout`、GenPD `syscore`、`drm_atomic` 多轮重构、`spi_driver.remove` 精确版本等）—— 需在 6.18 头文件/编译期确认，报告已如实标注。
2. 部分行使用二手来源（buildroot 邮件列表、askubuntu、openwall）作为旁证；结论本身与 v6.18 头文件相符（V11–V14），但"首次版本"字段可能存在 ±1 个 release 的偏差。
3. Qualcomm 6.18 downstream BSP 的"未找到公开证据"属于**阴性结论**：本次核查未独立复现 CLO 全量检索，沿用报告的标注（§10.1 第 1 条）。
4. 路线 A/B 的**人周估算**属工程判断，未独立复核；量级结论（A ≫ B，C 最小）与本地既有经验一致。

## 4. 协调者结论

- 报告最关键的三个决策输入均已独立复算成立：**6.18 是 LTS 且仍在维护**、**5.15 已于 2026-12-01 上游 EOL**、**`android17-6.18` ACK 分支真实存在且 KMI=5 / Clang r584948c**。
- 因此"保留原厂 ColorOS 走路线 A 不划算、纯 Linux 走路线 B 可行但有功能损失、当前最优是路线 C"的裁决，其事实底座是可靠的。
- 交付物可以入档；执行前仍应按 §3 的清单在真实 6.18 源码上复核对 `需验证` 行。

---

*本核查仅覆盖可在本机复算的公开事实；未接触设备、未编译内核。*

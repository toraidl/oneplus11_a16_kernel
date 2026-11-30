# Phase2 ICC/SS R2 离线构建报告

日期：2026-11-30  
任务目录：`/home/bruce/kernel_build/fx3_device_analysis/phase2-icc-r2-20261130/`  
性质：**纯离线构建/审计**。未执行 adb、fastboot、su、刷写或启动，未读写设备分区，未做 git 提交。

## 0. 结论

R2 离线构建成功，38/38 静态与 ABI 检查通过。

| 项 | 结果 |
|---|---|
| 镜像 | `candidate/phase2-icc-r2.img` |
| SHA256 | `356faeb7297b68c9a83a8bd354ec0822ff537038808aad5dd34d90e26996be62` |
| 大小 | 77,656,064 B |
| 模块 | 41 = S2/ADB R2 的 39 + `qnoc-qos.ko` + `qnoc-kona.ko` |
| ABI | 2039 versioned imports；0 mismatch；0 untracked；`module_layout 0x0222dd63` 41/41 |
| DTB | `49a1b51a2cb2b21579fb9fc1d310aef8ec51d82a7b36d77c04d8e60344dc2fef`，573,583 B |
| 可复现 | audit 内执行第二次构建，镜像/cpio/gz/init 哈希一致 |

## 1. 为什么需要 R2：首候选 dafa7e69 的真实失败点

首候选并非 qnoc 完全失败：运行日志里五个 provider 均已 `Registered ICC provider`。真正断链是 DTBO phandle 现场：

1. 首候选把 apps bcm_voter 和 5 个 provider 放在 base DTB 最大 phandle 之后（0x705–0x70a），把 base max 从 0x704 抬高。
2. bootloader 合并 stock DTBO 时，overlay 节点的重编号随之上移；实测首候选中 smb5 live phandle 从 S2/ADB R2 的 `0x7ad` 变为 `0x7b3`。
3. pdphy 的 `io-channels` 仍引用 `0x7ad`；S2 继承下来的运行时 gate 正确拒绝：`PDPHY-IIO-GATE result=FAIL code=3`。
4. 因而 `USBPD-PDPHY SKIPPED`、pdphy 不绑定，`SSPHY-LOAD skipped reason=pdphy_not_bound`，`a600000.ssusb` 因 supplier pdphy not ready 保持 deferred，最终 DWC3 不绑定、`GADGET result=FAIL`。

R2 的修复不是绕过该 gate，而是消除输入变量：新增 phandle 全部使用 d1e 既有空洞 `0x666..0x66b`，base 最大 phandle 仍为 `0x704`。这样 DTBO 合并后的编号基准与 S2/ADB R2 相同；静态审计显式检查 `max_phandle_still_704`。

## 2. R2 相对 S2/M4 的改动

### DT

结构 diff 只新增、无删除、无改值：

- 新增 5 个 qnoc provider：`aggre1_noc`、`system_noc`、`gem_noc`、`config_noc`、`mc_virt`，均带 `qcom,skip-qos`；
- apps `bcm_voter` 增加 phandle `0x666`；
- `ssusb@a600000` 增加三条 interconnect：
  - `usb-ddr`: aggre1 `MASTER_USB3_0=46` → mc_virt `EBI=512`
  - `usb-ipa`: aggre1 `46` → config_noc `IPA_CFG=529`
  - `ddr-usb`: gem_noc `APPSS_PROC=2` → config_noc `USB3_0=547`
- `ssusb` 增加与驱动内置表一致的 NOM/SVS bandwidth values；
- `apps-smmu@15000000` 增加现代 ICC path：system_noc `MASTER_GEM_NOC_SNOC=53` → config_noc `SLAVE_IMEM_CFG=528`，并加 `qcom,active-only`；
- 保留：`qcom,skip-init`、`ssusb iommus=<0x47 0 0>`、`dr_mode=otg`、`maximum-speed=super-speed`、SCM/SSPHY/GDSC/CMA 等全部原字节。

### init / 模块

- 基座采用已实机通过的 Phase2 ADB R2 init（本身从 S2 派生），因此保留 f_fs ADB、ACM fallback、真实 pullup、S2 DT 探针与 kexec 取证链。
- 在 `icc-rpmh.ko` 后、`pinctrl` 与 `dwc3-msm.ko` 前加载 `qnoc-qos.ko`、`qnoc-kona.ko`。
- 新增观察标记：`FX3P2: icc_providers_bound=N of=5 ... apps_smmu_bound=N`；ADB gadget bound 后打印 `FX3P2: udc_speed current=... maximum=... state=...`。
- 未引入 D1/D0 的 `apps_smmu_not_bound` / `DWC3-CHAIN skipped` 分支；DWC3 加载和等待路径仍是无条件执行。
- 保持 early arm_smmu 位于 `gcc-sm8250` 前；`arm_smmu.ko` 字节仍为 pin 住的 `92618390…` skip-init/breadcrumb 模块。

## 3. 审计结果

`candidate/evidence/static-checks.json`：38/38 通过。覆盖：

- boot header v2、page 4096、kernel/ramdisk/dtb 三段 SHA256 回读一致；
- kernel 与 S2 Arm-B 完全一致，cmdline 与 S2 完全一致；
- DT 结构 diff 全绿，三条 ssusb ICC path 和 apps-smmu ICC path 解码正确；
- 41 个模块存在，qnoc 两个模块 hash 与 pin 一致，无 `dwc3-no-pullup.ko`；
- ABI：2039 imports，0 mismatch，0 untracked，`0x222dd63` 41/41；
- init 顺序：early arm_smmu < gcc < icc-rpmh < qnoc-qos < qnoc-kona < dwc3-msm；
- f_fs ADB、ACM fallback、真实 pullup、UDC speed marker 均在；
- 第二次构建哈希不变。

## 4. SS 基线

DT/驱动静态条件未堵死 SS：`maximum-speed=super-speed` 保留，SSPHY/供电/时钟/复位契约与 S2 相同。但历史 S2 与 ADB R2 主机观测均在 `usb:5-1`/Bus 005 的 HS 拓扑，不能作为 SS 证伪。R2 只把 UDC speed 变为可观察量；SS 结论必须在确认的 USB3 主机端口和线缆上读取 `current_speed` 与主机 `lsusb -t` 后闭环。

## 5. 设备运行观察点（不在本任务执行）

按顺序观察：

1. 五条 `qnoc-kona ... Registered ICC provider`；
2. `FX3P2: icc_providers_bound=5 of=5 qnoc_driver=1 apps_smmu_bound=1`；
3. **不再出现** `msm-dwc3 a600000.ssusb: No interconnects found.`；
4. 不应出现 `of_icc_get_by_index` / `invalid path` / `error finding src/dst node`；
5. `PDPHY-IIO-GATE result=PASS code=0`，smb5 live phandle 应回到与 S2 一致的 `0x7ad`；
6. `SSPHY-WAIT result=BOUND`；
7. `dwc3 a600000.ssusb: Adding to iommu group 0`，随后 `DWC3-PROBE ... ssusb_driver_symlink=BOUND ... udc=PRESENT`；
8. `FX3ADB: step=write_UDC rc=13`、`verify_UDC rc=0`、`gadget result=BOUND`；若 f_fs 失败，应看到 ACM fallback；
9. 主机侧 ADB `18d1:4ee7` 或 ACM fallback `1d6b:0104`；记录 `1d6b`/ADB 是否按预期出现；
10. `FX3P2: udc_speed current=super-speed maximum=super-speed` 才是 SS 链路训练成功；若主机确为 SS 口但 current=high-speed，SS 仍未达成；
11. 全程搜索 `arm-smmu` context fault、IOMMU fault、RPMh `could not find address`、reset/oops；
12. `capture_ok=1`、`diagnostic_chain_ok=1`、正常回 stock。

## 6. 回退阶梯

任何 reset/oops/RPMh 错误/DWC3 不绑定/主机不枚举即停止，不自动重试：

1. 首选回退 S2/M4：`s2-iommus.img` `3aacacb2c6323a596da96300d505ba1e3ad4520a82ed44ca138782eade901a6d`；
2. ADB 验证基线：Phase2 ADB R2 `b182e2fb8a4b798352c171f8058daa02032883edcf4d204729291ea1a3caedbf`；
3. M5c ACM 数据面基线：`4863389271b18f4e8813741b79cde790088a458c50e28ad2ad398885e0cb66d3`；
4. 最后回 stock。

## 7. 最大风险

最高风险是 apps-smmu 新增 ICC 后把 SMMU probe 推迟到 qnoc provider 注册之后，若 deferred re-probe 时序或 `icc_set_bw(0,1000)` 触发 RPMh/TCU 状态问题，DWC3 会继续 deferred；其次是低空洞 phandle 虽保持 base max 不变，但 bootloader/libufdt 对 overlay 引用的真实合并细节仍只能靠运行锚点最终确认。

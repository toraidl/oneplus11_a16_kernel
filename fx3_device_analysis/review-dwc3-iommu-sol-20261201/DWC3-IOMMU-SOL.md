# Find X3 SM8250 Linux 5.15：r37 USB 与 ODM VINTF 复核

**建议 r38 只恢复 Find X3 双卡配置的 `/proc/oplusVersion/manifest` 入口。** r37 的 DWC3 child-domain 告警只跳过私有 fault handler。当前捕获里更靠前的 Android 阻塞是 `late-fs → vdc cryptfs mountFstab → vold 等待 keystore2 注册`。修复 ODM VINTF 路径可验证它是否卡住 keystore2 的依赖，并保留原生 ADB 启动路径。对 DWC3 告警定性为高置信度，对 ODM 悬空链接的解释为中高置信度，对修复后直接获得 ADB 为中低置信度。

## r37 时间线

| 启动时间 | 已观察到的事件 | 日志文本行号 |
|---|---|---|
| 0.870–1.060 s | strict ABI 启用，`iommu-logger`、`qcom_iommu_util`、`arm_smmu` 已加载，apps-SMMU 探测返回 0。 | L622、700–709、1008 |
| 1.277–1.760 s | 开始加载 `dwc3-msm.ko`，`a600000.ssusb` 加入 group 0，glue probe 成功，模块加载完成。 | L2404、2411–2435 |
| 1.764–1.824 s | DWC3 core 选择 gadget，随后 glue 查询 child IOMMU domain 为空。 | L2450、2516 |
| 1.825–3.334 s | `/odm` ext4 尝试失败后以 EROFS 挂载成功，configfs superblock 初始化。2.114 s `usb_config` 打印 `mtp,adb`，USB rc 与 adbd APEX rc 随后解析。 | L2525–2528、2716–2718、2976、3091、3828 |
| 3.549–4.419 s | strict ABI 拒载所见的三个音频模块。Device VINTF 首次报 ODM fragment ENOENT 并返回空 manifest。QTI USB debug 脚本因 `setexeccon(...)=EINVAL` 失败，init 回收后仍继续。 | L3871–3880、4081–4082、4149–4154、4211 |
| 9.623–10.559 s | init 进入 late-init 和 late-fs，拉起 keystore2 PID 399。随后 `vdc cryptfs mountFstab` 进入 vold 的 metadata FBE 解密，vold 等待尚未注册的 `IKeystoreService/default`。 | L4673、5662–5669、5799–5829 |
| 77.610 / 120.874 s | 文本尾记录到 77.610 s，T1 在 ppoll，nD=0。独立 marker 记录了 120.874 s 的 `hb done c=1 n=235`。 | 日志末尾，marker page |

[同次 reserve5 日志](../e4f-r37-dwc3-on-20261201/run-20261201T083845Z/tail-parse/reserve5-log.txt) · [解析报告](../e4f-r37-dwc3-on-20261201/run-20261201T083845Z/tail-parse/reserve5-parse-report.json) · [marker page](../e4f-r37-dwc3-on-20261201/run-20261201T083845Z/raw/marker-page.bin)

解析器标记 `valid=false`：header 宣称已写 511 块和 5525 条，实际验证了 510 个同 boot magic 的块、连续 5524 条记录。77.610 s 之后只有单独的 marker 支持系统存活；因此这里用“捕获中未见”描述 UDC 枚举、adbd 启动和 `post-fs-data` / `boot`。内核 kmsg 序号另有大跨度，例如 L3828 附近。rc 文本的解析与触发分开核验。

## DWC3 与 IOMMU

- **DT 已确认。** 从 r37 boot v2 镜像按页对齐读回的 DTB 与 QoS DTB 相同，SHA-256 为 `f7686af17a972b6d91ce7e6ef84457fe879d3985b72184067c2c1f7e4ef05786`。用本地内核 `scripts/dtc/dtc -q -I dtb -O dts` 得到的 DTS L11476–11503 显示 apps-SMMU phandle `0x47`、`#iommu-cells = <2>`、ANOC1 TBU 以 SID 0 开始。L17225–17235 的 `ssusb@a600000` 指定 `iommus = <0x47 0 0>`（SID 0、mask 0）和 `qcom,iommu-dma = "atomic"`。L17260–17274 的 `dwc3@a600000` 带 `linux,sysdev_is_parent`、`dr_mode="otg"`，无独立 `iommus`。此处读取的是 boot 镜像内置 DTB，未读回运行时应用 DTBO 后的完整树；r37 实际加组设备名与 DT 拓扑一致。 [QoS DTB](../phase2-ufs-qos-20261130/candidate/dtb-v3e-qos.dtb)
- **查错对象与返回路径已确认。** `iommu_get_domain_for_dev(dev)` 只读传入设备的 group，找不到直接返回 NULL。MSM glue 的 `dwc3_msm_iommu_get_domain()` 查的是 child，NULL 分支仅 `dev_err`；该函数返回 void，调用点已将 DRD 置为 IDLE，之后仍走 runtime-PM 与 ID/B_SESS_VLD 分支。core 的 event buffer、gadget EP0/TRB 和 USB request DMA 通过 `dwc->sysdev`，由 DT 属性选为 parent。把 fault handler 改挂到 parent 可能影响现有 handler 或上下文生命周期，也不能替代真实 DMA/枚举验证。 [IOMMU 查询](../review-selinux-opus-20261201/kernel/drivers/iommu/iommu.c#L2304) · [glue 查询与调用](../dwc3-probe-breadcrumb-20261129/patch/work/dwc3-msm-core.breadcrumb.c#L6960) · [core DMA 设备](../review-selinux-opus-20261201/kernel/drivers/usb/dwc3/core.c#L1397) · [gadget DMA 映射](../review-selinux-opus-20261201/kernel/drivers/usb/dwc3/gadget.c#L1583)
- **UDC 强推断。** glue 需先完成 `dwc3_msm_core_init()` 才能到达该告警。core 已选 gadget，`dwc3_core_init_mode()` 调 `dwc3_gadget_init()`，该分支会经 `usb_add_gadget()` 注册 UDC，失败向上传递。故 r37 很可能已有 UDC class 设备，但仍需要同 boot 的 `/sys/class/udc/a600000.dwc3` 和 driver link 作为直接证据。注册、configfs bind、pull-up、主机枚举是四个独立里程碑。 [glue 初始化](../dwc3-probe-breadcrumb-20261129/patch/work/dwc3-msm-core.breadcrumb.c#L5562) · [core mode](../review-selinux-opus-20261201/kernel/drivers/usb/dwc3/core.c#L1296) · [gadget 注册](../review-selinux-opus-20261201/kernel/drivers/usb/dwc3/gadget.c#L4585) · [configfs UDC 写入](../review-selinux-opus-20261201/kernel/drivers/usb/gadget/configfs.c#L292)
- **供应者与加载次序降级。** SMMU probe 成功早于 DWC3 申请，parent 加组早于 glue probe。所见 strict ABI 拒载只有 `q6_pdr_dlkm`、`snd_event_dlkm`、`pinctrl_wcd_dlkm`，896 对 960。内核配置将 DWC3 core、gadget、configfs 和 FunctionFS 编入。父设备的实际 DMA ops、默认域映射和 S2CR 在 r37 没有现场读回，parent group 只证明它已通过成组。S2 用相同 parent/child 拓扑并打印相同告警，仍确认 UDC PRESENT、成功写入 UDC、USB CONFIGURED 和 4 MiB FunctionFS 传输。S2 是反例，不能证明 r37 的链路已可用。 [内核配置](../review-selinux-opus-20261201/kernel/.config#L4602) · [strict ABI 补丁](../review-vendor-stage-neon-20261201/r36-mod-strict-abi-ufs.patch) · [S2 运行审计](../s2-runtime-audit-20261130/report.md) · [S2 捕获验证](../exp-boot1/device-logs/usbfix-msm-dwc3-s2-iommus-20261130/ffs-validation-attempt-1.txt#L18)

## Android 启动与候选排序

1. **修复 ODM VINTF 引用。** r37 已挂载 ODM 且能读其 rc，ENOENT 对应单个 manifest 路径。离线 port 树中该条目是 `/odm/etc/vintf/manifest/manifest_telephony_nfc.xml → /proc/oplusVersion/manifest`，而 `/vendor/odm → /odm`，双卡文件 `/odm/etc/vintf/manifest_dsds.xml` 存在。旧 qcom Oplus 代码根据 `simcardnum.doublesim` 选择 ssss/dsds，GKI 参考代码的对应实现受 `LINUX_VERSION_CODE < 5.15` 约束。r37 运行 cmdline L111 有 `simcardnum.doublesim=1`。最可能是 proc 入口未注册或最终目标不可达。正式候选前应从与 r37 使用的 super 匹配的 EROFS 读回 symlink 和 XML，核对目标可读、DSDS HAL 声明及当前内核和模块不会重复注册。当前 port 树只是参考，未与设备上 super 哈希绑定。 [qcom 旧实现](../reserve5-writer-offline/source/provider-reference/oplus_project-qcom.c#L430) · [GKI 版本条件](../reserve5-writer-offline/source/provider-reference/oplus_project-gki.c#L372) · [ODM 链接所在目录](/home/bruce/coloros_port/build/portrom/images/odm/etc/vintf/manifest) · [DSDS XML](/home/bruce/coloros_port/build/portrom/images/odm/etc/vintf/manifest_dsds.xml)
2. **独立准备 ADB-only 的早期 FunctionFS 路径。** 若修复 VINTF 后 vold 仍等 keystore2，这条方案可以在 APEX adbd 服务定义就绪后、late-fs 前准备 FFS、显式启动 adbd、等待真实 descriptors/endpoints，再以一个可报告 errno 的动作绑定 UDC。直接 setprop 或沿用 `mtp,adb` 可能仍受 init 事件队列、MTP 实现和 property gate 阻塞。现有 vendor rc 的 `on boot` 才建 g1、挂 FunctionFS 并设置 `sys.usb.config`，其本地文件与现有 port 树逐字节一致，L46 与 r37 的 init action 匹配。系统参考 rc 把 `late-fs` 排在 `post-fs-data` 与 `boot` 前。现有 configfs rc 的 adb 路径要求 `sys.usb.configfs=1`，再等待 `sys.usb.ffs.ready=1` 写 UDC。没有已验证的 r37 boot-only rc 注入点，提前抢占 gadget 还会影响正常 boot 的 rc 所有权，因此本轮优先用内核兼容入口验证上游阻塞。 [vendor USB rc](../vendor_meta/init.qcom.usb.rc#L58) · [系统启动顺序参考](/home/bruce/coloros_port/build/portrom/images/system/system/etc/init/hw/init.rc:1153) · [ADB configfs 属性链参考](/home/bruce/coloros_port/build/portrom/images/system/system/etc/init/hw/init.usb.configfs.rc:37)
3. **核验 USB role、bind 和 SELinux。** `dr_mode forced to gadget` 是模式归一化日志。继续观察实际 peripheral 角色、Type-C/VBUS/B_SESS_VLD、IRQ、EP0 与 configfs UDC write errno。Permissive AVC 本身不足以解释失败，但 `setexeccon=EINVAL` 表明 domain/context 合法性检查仍可能独立失败。r37 这条错误属于 vendor debug 脚本，init 已继续进入 late-fs。若 adbd 自身也发生 exec/context 错误，按实际服务与返回码单独定位，保留认证。 [r37 USB debug rc 失败](../e4f-r37-dwc3-on-20261201/run-20261201T083845Z/tail-parse/reserve5-log.txt#L4149) · [DRD 输入分支](../dwc3-probe-breadcrumb-20261129/patch/work/dwc3-msm-core.breadcrumb.c#L7030)
4. **SMMU/DT、加载顺序、strict ABI 范围暂不改。** 没有证据支持把同一物理 SID 再分配给 child、清除 parent 的 IOMMU、切 bypass、延后 glue 或绕过音频 ABI gate。只有同 boot 抓到实际 parent DMA domain 缺失、SID 0 fault、映射失败或 attach 错误时，才应重新抬高这条路径。

`keystore2` 的进程已拉起，缺的是 Binder 注册。Device VINTF 丢失可影响 AIDL HAL 声明和 discovery，vold 等待 keystore2 也是真实可见的。两者之间还缺 keystore2/KeyMint 的注册或等待证据。r37 的 HIDL keymaster 4.1 进程已启动，同样需要确认服务注册和实际可调用。adbd rc 解析在 3.334 s，早于这条阻塞。现有证据支持“启动阶段间接拖住 USB 配置”这一机制，未建立 adbd 对 NFC、VINTF 或 keystore2 的直接依赖。 [keystore2 进程启动](../e4f-r37-dwc3-on-20261201/run-20261201T083845Z/tail-parse/reserve5-log.txt#L5666) · [vold 的 FBE 等待](../e4f-r37-dwc3-on-20261201/run-20261201T083845Z/tail-parse/reserve5-log.txt#L5799)

## 单变量 r38 与离线构建配方

审查目标限定为已核实 DSDS XML 的这台 Find X3。只在 r37 内核的 `fs/proc/root.c` 中加入下列启动门控，放在 `proc_root_init()` 之前。函数调用放在 `proc_symlink("mounts", NULL, "self/mounts");` 后。启用时只创建 ODM fragment 已引用的 proc symlink，保留 XML 内容及类型。使用直接 `/odm` 路径，避免再依赖 `/vendor/odm` 中转。

```c
static bool fx3_odm_manifest_dsds __initdata;

static int __init fx3_odm_manifest_dsds_setup(char *value)
{
	fx3_odm_manifest_dsds = value[0] == '1' && value[1] == '\0';
	return 1;
}
__setup("fx3.odm_manifest_dsds=", fx3_odm_manifest_dsds_setup);

static void __init fx3_add_odm_manifest_link(void)
{
	struct proc_dir_entry *dir;

	if (!fx3_odm_manifest_dsds)
		return;

	dir = proc_mkdir("oplusVersion", NULL);
	if (!dir || !proc_symlink("manifest", dir,
				  "/odm/etc/vintf/manifest_dsds.xml")) {
		pr_warn("FX3VINTF: DSDS proc symlink creation failed\n");
		return;
	}

	pr_info("FX3VINTF: DSDS proc symlink created\n");
}
```

`proc_root_init()` 内新增 `fx3_add_odm_manifest_link();`。成功日志只说明创建链接，最终 XML 在 first-stage mount 之后才可访问。若同基线已有 `oplusVersion` provider，应在现有实现补入口，先停止此补丁方案，防止重复目录。命令行仅附加 `fx3.odm_manifest_dsds=1`。不采用空 fragment、假造 NFC HAL 声明、解除 FBE 或绕过 ADB 身份验证。

以下是审核后的复现配方。当前已在工作目录内的临时副本验证 **r35→r36** 补丁链可按零 fuzz 应用，验证 r37 可完全相同地重打包。以下命令从本报告提取上述代码并写入私有副本。旧目录只有 r36 产物和补丁，使用 r33 源码树依次重放 r35、r36；直接叠 r36 会在 UFS hunk 失败。先重建未改动的 r36 树检查 release、配置、模块符号 CRC；若无法解释相对 r36 的差异，保留该次复现结果，暂停候选交付。此报告未执行完整内核构建或候选打包。

```bash
set -euo pipefail
root=/home/bruce/kernel_build
d="$root/fx3_device_analysis"
out="$d/review-dwc3-iommu-sol-20261201/r38-build"
base="$d/review-selinux-opus-20261201/kernel"
r35="$d/review-dwc3-ufs-avb-neon-20261201/r35-selinux-ufs-hb.patch"
r36="$d/review-vendor-stage-neon-20261201/r36-mod-strict-abi-ufs.patch"
ramdisk="${r36%/*}/candidate/initramfs-stock-e4f-r36.cpio.gz"
dtb="$d/phase2-ufs-qos-20261130/candidate/dtb-v3e-qos.dtb"
r37="$d/e4f-r37-dwc3-on-20261201/candidate"
pack="$d/phase2-ufs-e4-20261130/tools/pack_boot.py"
sha256sum -c <<EOF_HASH
2fd02f997518680e6bb585bb2f04d22d438e38e14a8dda4abfac7b2225d01a1a  $base/.config
95d95496650e6473a53517cae8b5904963b929b39ee144f88aa74712042ffecb  $r35
3b04cf32dd74d2f9f4393f9942974b67959e86490f1a33d951b13ca4219bc148  $r36
306d0bab959bef31f4a3ae187bec2b23b9284c5d72552aac02b490e168d2eff3  ${r36%/*}/candidate/Image-r36
a4c14ad76de59011c85508b6d0f5fa5072277799bf90504eda353e08fb3afeb6  $ramdisk
f7686af17a972b6d91ce7e6ef84457fe879d3985b72184067c2c1f7e4ef05786  $dtb
97aba566d3174a32a45e58e4d5db127d359407b5dc6e3ca7f9845058181e7b9a  $pack
c20dc29ecfb5437449e8159f40422ee98452d03de78d1636a1926020c856b72c  $r37/cmdline.txt
b1a21bd384da8e46cb992dea3bf249e4dd192556f106b04e6b836d69f02ce4f1  $r37/phase2-ufs-e4f-r37.img
EOF_HASH
mkdir "$out"
cp -a --reflink=auto "$base" "$out/kernel"
for patch_file in "$r35" "$r36"; do
    patch --batch --fuzz=0 -p1 -d "$out/kernel" -i "$patch_file"
done
export PATH="$root/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PATH"
export ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu-
export KBUILD_BUILD_TIMESTAMP='Tue Dec 1 16:21:32 CST 2026'
export KBUILD_BUILD_VERSION=5 KBUILD_BUILD_USER=bruce KBUILD_BUILD_HOST=bruce-GEM12
make -C "$out/kernel" -j12 Image 2>&1 | tee "$out/baseline-build.log"
cp "$out/kernel/arch/arm64/boot/Image" "$out/Image-baseline"
cp "$out/kernel/vmlinux.symvers" "$out/baseline-vmlinux.symvers"
cmp "$out/Image-baseline" "${r36%/*}/candidate/Image-r36"
python3 - "${out%/*}/DWC3-IOMMU-SOL.md" "$out/kernel/fs/proc/root.c" <<'PY_PATCH'
from pathlib import Path
import sys

report, source = map(Path, sys.argv[1:])
code = report.read_text().split("```c\n", 1)[1].split("\n```", 1)[0]
text = source.read_text()
definition = "void __init proc_root_init(void)\n"
mounts = '\tproc_symlink("mounts", NULL, "self/mounts");\n'
assert text.count(definition) == text.count(mounts) == 1
assert "fx3_add_odm_manifest_link" not in text
text = text.replace(definition, code + "\n\n" + definition, 1)
source.write_text(text.replace(mounts, mounts + "\tfx3_add_odm_manifest_link();\n", 1))
PY_PATCH
make -C "$out/kernel" -j12 Image 2>&1 | tee "$out/r38-build.log"
cmp "$out/baseline-vmlinux.symvers" "$out/kernel/vmlinux.symvers"
printf '%s fx3.odm_manifest_dsds=1\n' "$(cat "$r37/cmdline.txt")" > "$out/cmdline.txt"
python3 "$pack" "$out/r38.img" "$out/kernel/arch/arm64/boot/Image" \
    "$ramdisk" "$dtb" "$(cat "$out/cmdline.txt")"
python3 - "$out/r38.img" "$out/kernel/arch/arm64/boot/Image" "$ramdisk" "$dtb" "$out/cmdline.txt" <<'PY_VERIFY'
from pathlib import Path
import struct
import sys

image, kernel, ramdisk, dtb, cmdline = map(Path, sys.argv[1:])
data = image.read_bytes()
assert data[:8] == b"ANDROID!"
assert struct.unpack_from("<II", data, 36) == (4096, 2)
kernel_size, ramdisk_size = struct.unpack_from("<I4xI", data, 8)
dtb_size, = struct.unpack_from("<I", data, 1648)
header_cmdline = (data[64:576] + data[608:1632]).split(b"\0", 1)[0]
assert header_cmdline == cmdline.read_bytes().rstrip(b"\n")
offset = 4096
for path, size in ((kernel, kernel_size), (ramdisk, ramdisk_size), (dtb, dtb_size)):
    assert data[offset:offset + size] == path.read_bytes(), path
    offset += (size + 4095) & ~4095
assert offset == len(data)
PY_VERIFY
sha256sum "$out/r38.img" "$out/kernel/arch/arm64/boot/Image" "$out/cmdline.txt"
```

命令读回 boot v2 header、kernel、CPIO 和 DTB，并核对 cmdline、各段内容及长度。原有 `fx3.mod_strict_abi=1`、`fx3.ufs_no_pm=1`、SELinux 诊断配置、USB controller 和 DWC3 PM 参数按 r37 保持。r37 已验证的镜像是回退基线。一次审查运行的正式回退仍依现有授权路径回 stock #155，保留 pre/post capture 和 STOP 条件。风险包括 EROFS 目标内容漂移、重复 proc 注册、VINTF 恢复后暴露另一条 HAL/TEE 依赖、证据尾区未写完，以及首次 USB gadget bind 进入此前出现过的 pull-up/PM 挂点。

## 一次 r38 应记录的判别里程碑

| 顺序 | 观测 | 缺失时的归因 |
|---|---|---|
| 1 | `FX3VINTF: DSDS proc symlink created`，ODM EROFS 挂载后 fragment 与 DSDS XML 真正可读，servicemanager 不再报该路径 ENOENT，device manifest 可解析。 | 同一 ENOENT 说明需查 symlink 链、目标和挂载。出现新的解析错误说明已越过原来的路径失败。 |
| 2 | keystore2 进程启动并注册 `android.system.keystore2.IKeystoreService/default`，记录 KeyMint/Keymaster 服务状态、`vdc cryptfs mountFstab` 返回、`/data` 挂载、`post-fs-data` 和 `boot` 动作。 | VINTF 恢复后仍等待 keystore2，则原链条存在其他依赖。按服务日志定位，独立考虑早期 ADB-only。 |
| 3 | apps-SMMU probe 成功、ssusb parent 加组，直接读到 `/sys/class/udc/a600000.dwc3` 及 driver link。可记录 parent domain type 与是否有 SMMU fault。 | UDC class 缺失先查 core/gadget 注册返回与 PHY/PM 阶段。只有 parent DMA 域或 SID 0 错误的新增证据才支持 IOMMU 阻塞。 |
| 4 | vendor USB `on boot` 运行，g1 与 configfs mount 可见，记录 `sys.usb.controller`、`sys.usb.configfs`、`sys.usb.config`、`init.svc.adbd`、FFS `ep0`、data endpoints 与 `sys.usb.ffs.ready`。 | 未启动 adbd 查 init action 条件或 exec 错误。进程在跑却无 FFS ready 查挂载、节点、描述符写入。MTP 失败后可单独验证纯 ADB composition。 |
| 5 | `ffs.adb` 链入 config，写 UDC 成功并读回 `a600000.dwc3`，跟踪 UDC state、cable/VBUS/role、EP0、主机 VID/PID 与 ADB interface，最终确认认证过的 transport。 | bind 未返回查 PM、gadget start/IRQ 与 pull-up；bind 成功但未连接查 VBUS/role/PHY；出现 ADB interface 后再区分 daemon transport、unauthorized 与已授权会话。单看 `sys.usb.state` 不足以证明 bind 成功。 |

**证伪标准。** 若 r38 保留 child NULL 告警却出现同次 UDC bind、主机枚举和 ADB transport，可直接排除该告警是 r37 所见 ADB 缺失的必要条件。若在 ADB 描述符/UDC bind 之后稳定重现 parent domain 缺失、SID 0 translation fault 或 DMA mapping failure，则应重新验证 r37 兼容路径的 IOMMU 假设。若有正常 parent domain 和无 fault 的枚举，但 vold 仍卡住，USB 与 Android 数据挂载应分别判定。r38 恢复 XML 读取后仍无 keystore2 注册，将否定「此一处 VINTF 修复足以恢复原生 ADB 启动」的预测。

仅进行了离线文件、源码、DTB、补丁顺序及 r37 重打包验证。无设备操作、候选构建或提交。

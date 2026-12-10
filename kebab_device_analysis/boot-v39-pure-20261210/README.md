# boot-kebab-v39-pure — USB/ADB 自动上线（Enforcing、纯 stock /init、零手工干预）

2026-12-10 17:03 起实测，`fastboot boot`，**零分区写入**（`boot_a` 仍为 v25）。

| 项 | 值 |
|---|---|
| 镜像 | `out/kebab/boot-kebab-v39-pure.img` |
| SHA-256 | `2cda7d833e82069eba26156d9a41c4ef148c740be71dc620ae68256a65f83ed4` |
| 大小 | `86,065,152` B |
| 内核 | `6f1c834c…`（未变） |
| DTB | `a416c8da…`（R11：`qcom,msm-probe-core-init`） |
| 覆盖模块 | `usbpd.ko` `5ff73f83…`、`dwc3-msm.ko` `7098ebad…`、`oplus_kmsg_wb.ko` |
| 模式 | `Enforcing`（`fx3sel.permissive=0`）、纯 stock `/init`、无 wrapper |

## 结果

```text
+75 s   adb devices -> 50a390b0   device
adb shell: uname -r = 5.15.197-o-g5f6c469e916c-dirty
           getenforce = Enforcing
           init.svc.surfaceflinger = running
```

没有 wrapper、没有 Permissive、没有任何 `/sys/.../mode` 手工写入 —— 开机即 ADB。

## 三处改动的分工

| 改动 | 位置 | 作用 |
|---|---|---|
| R11 `qcom,msm-probe-core-init` | DTB（`dt_migrate.py`，`kernel_sm8250_5.15@e723ac231`） | 让 `dwc3_msm_probe()` 启动 OTG 状态机，从而 `of_platform_populate()` 出 `dwc3@a600000` 并注册 UDC |
| `usbpd` IIO 容错 | `patches/usbpd-tolerate-missing-iio-channels.patch` | 4.19 DTBO 没有 pdphy 的 `io-channels`；容错后 `qpnp-pdphy` 能绑定，`extcon` 才存在（否则 dwc3 glue 因 `-EPROBE_DEFER` 不 probe） |
| `dwc3-msm` 外设态 | `patches/dwc3-msm-peripheral-attach.patch` | 有 extcon 时 VBUS 永远不上报（`present=1` 但 `online=0`）；probe 时按 `mode=peripheral` 的语义置 `vbus_active/ID_FLOAT`，状态机直接进 `DRD_STATE_PERIPHERAL` 拉起 D+ |

`dwc3-msm.ko` 重编后已过你给的 `cohort-reconcile.py` 门禁：
`VERDICT PASS`，`imports 181`（cohort 13 + kernel 168）、`exports 10` 零漂移（`reconcile.json`）。

## 复现

```sh
# 1) DTB（R11）
OPLUS_TARGET=kebab ./build.sh dt-migrate

# 2) 两个 vendor 模块（oneplus11_a16/kernel_platform/msm-kernel）
patch -p1 < patches/usbpd-tolerate-missing-iio-channels.patch
patch -p1 < patches/dwc3-msm-peripheral-attach.patch
make O=../out/kona-thinlto/msm-kernel ARCH=arm64 LLVM=1 LLVM_IAS=1 \
     M=drivers/usb/pd modules
make O=../out/kona-thinlto/msm-kernel ARCH=arm64 LLVM=1 LLVM_IAS=1 \
     M=drivers/usb/dwc3 modules
cp .../drivers/usb/pd/usbpd.ko .../drivers/usb/dwc3/dwc3-msm.ko out/shared-ko/

# 3) 打包
python3 tools/sm8250/pack_boot.py --board kebab \
  --stock-boot /home/bruce/coloros_port/devices/OnePlus8T/boot_ksu.img \
  --donor-boot out/kebab/boot-kebab-v38-diag.img \
  --dtb out/kebab/dtb/kona-5.15-kebab.dtb \
  --override-dir out/shared-ko --enforcing yes \
  --out out/kebab/boot-kebab-v39-pure.img \
  --report out/kebab/boot-kebab-v39-pure.validation.json
```

## 已知遗留

1. **显示仍卡在 bootanim**：`sys.boot_completed` 不置位。17:05 的 live 采样：

   ```text
   init.svc.surfaceflinger                          = running
   init.svc.qti_display_boot                        = stopped     ← 该 oneshot 没跑起来
   init.svc.display-color-hal-1-0 / displaypanelfeature-1-0 = running
   logcat: Waited one second for SurfaceFlingerAIDL（每 1 s 重复）
           Unable to set property "ctl.interface_start" to
           "aidl/SurfaceFlingerAIDL": PROP_ERROR_HANDLE_CONTROL_MESSAGE (0x20)
   ```

   SF 进程在，但从未注册 AIDL 服务；结合 v26/v27 里同一条拒绝
   `avc: denied { getattr } … path="/product/bin/init.qti.display.sh"
   scontext=u:r:init:s0 tcontext=u:object_r:vendor_sys_qti_display_exec:s0`
   （导致 `start vendor_sys_qti_display` 直接失败），下一轮应优先核对
   **FX3SEL lazy-label 补丁是否把 `/product` 下的文件标错**，而不是继续查 SDM/HWC。

   USB 与显示已确认互不影响。
2. **插拔自动化仍是补丁级**：`usbpd` 在 IIO 缺失时不会根据 `present/online` 触发
   `EXTCON_USB`，所以拔插后重新枚举仍可能不完整。长期方案见
   `../boot-v37-diag-20261210/FINDINGS.md` 的路线 A（补 pdphy `io-channels`）。
3. `IRQ hs_phy_irq not found` 等 4.19/5.15 IRQ 命名差异仍在（不影响本次枚举）。

## 显示排查（2026-12-10 17:10 live，Enforcing）

```text
ps: surfaceflinger pid 944 (S<) , vendor.qti.hardware.display.composer-service pid 779 , zygote 698/699
init.svc.surfaceflinger = running ; init.svc.qti_display_boot = stopped ; vendor_sys_qti_display = (空)

ls -Zd /product/bin/init.qti.display.sh -> Permission denied
avc: denied { getattr } for comm="ls" path="/product/bin/init.qti.display.sh"
     scontext=u:r:shell:s0 tcontext=u:object_r:vendor_sys_qti_display_exec:s0
```

结论：**文件 label 是对的**（`u:object_r:vendor_sys_qti_display_exec:s0`），所以不是
FX3SEL 标错文件；是 `init`/`shell` 对该 type 没有 `getattr` 授权（策略侧），
`vendor_sys_qti_display` 因此起不来、`qti_display_boot` 随之 stopped。
但这不一定是 SF 卡住的直接原因 —— SF(944) 与 composer(779) 都在运行，SF 只是从未注册
`SurfaceFlingerAIDL`，logcat 里每 1 s 重复 `Waited one second for SurfaceFlingerAIDL`。

要拿到 SF 的用户态栈，shell 权限不够（`/proc/944/stack` 被拒、`debuggerd` 需 root）；
下一步仍是 diag wrapper（kernel-domain root, Permissive）里执行
`debuggerd -b 944` + `/proc/944/task/*/stack` + composer(779) 同样内容，
以区分“卡在 binder 等 composer”还是“卡在 drm/gralloc ioctl”。

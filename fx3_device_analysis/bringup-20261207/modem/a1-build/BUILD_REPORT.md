# SDX55M Milestone A1 — `qcom_esoc.ko` + `fx3_esoc_subsys_shim.ko` build report

Date: 2026-12-07. Host-only build. No adb, no device access, no MHI/WiFi file touched.
Target: OPPO Find X3 (PEDM00, SM8250), `5.15.197-o-g5f6c469e916c-dirty`, strict Clang CFI
(`CONFIG_CFI_CLANG=y`, not permissive), ThinLTO, MODVERSIONS, TRIM_UNUSED_KSYMS.

A1 scope: ESOC control link + 4.19 SSR userspace ABI only. The goal is for stock `pm-service`/`mdm_helper`
to power on the SDX55M so we can check RC2 enumeration of `17cb:0306`. **No MHI**: no `mhi.ko`,
`cnss2`, `qrtr-mhi` or `q6_dlkm` change, and no `mhi` dependency.

## 1. Deliverables

| module | path | SHA256 | depends |
|---|---|---|---|
| `qcom_esoc.ko` | `out/qcom_esoc.ko` | `06f3676919cde32cfa2da12edd2261c196abf10fcdc47509d0c45f84ce9546e4` | `qcom_ipc_logging,qcom_sysmon` (both in ramdisk) |
| `fx3_esoc_subsys_shim.ko` | `out/fx3_esoc_subsys_shim.ko` | `07980c42516a10e9dcdb391eed5fdecd0f3e6e1fbfda85e4723bd4490e227483` | none (vmlinux only) |

Load order: `qcom_esoc.ko` → `fx3_esoc_subsys_shim.ko`. The shim has no link-time dependency on
`qcom_esoc`. It looks up `esoc0` at `open()` time through `rproc_get_by_phandle()`.

Module parameters:

* `qcom_esoc allow_panic=N` (bool, 0444, so it can be set only at insmod). The default N removes every
  ESOC `panic()` path.
* `fx3_esoc_subsys_shim allow_boot=Y` (bool, 0644). This is the runtime kill switch: with N, `open()`
  returns `-EAGAIN` and leaves the modem untouched. `mdm_compatible="qcom,ext-sdx55m"`.

Tree layout:

* `qcom_esoc/`: patched sources and `Kbuild`.
* `upstream-msm/`: pristine msm copies with `SOURCES.sha256`.
* `patches/0001-fx3-a1-qcom_esoc-safety.patch`: the full diff, +254/−86.
* `fx3_esoc_subsys_shim/`, `abi-crc-probe/`, `build.sh`, `validate_modules.py`, `logs/`.

Source: msm-kernel `8b939bbf6d3011c609584555ff690bd1f53af696`
`drivers/remoteproc/esoc{_bus,_dev,_client,-mdm-pon,-mdm-4x,-mdm-drv}.c`. This is the same set as
`CONFIG_QCOM_ESOC=m` with `_DEV/_CLIENT/_MDM_4X/_MDM_DRV=y` and `DBG_ENG` off.

Vendored headers (msm, unmodified):

* `linux/esoc_client.h`
* `uapi/linux/esoc_ctrl.h`: the ioctl ABI is **identical to 4.19** (diff is SPDX/comments only).
* `linux/ipc_logging.h`
* `linux/input/qpnp-power-on.h`
* `dt-bindings/input/qcom,qpnp-power-on.h`

`qcom_esoc/qcom_common.h` is a minimal subset: it contains `struct reg_info` plus the five sysmon
prototypes, copied verbatim.

## 2. Mandatory safety patches (patch file has every hunk)

### Panic removal (audit 0/R4)

| # | location | stock | A1 |
|---|---|---|---|
| S1 | `esoc_bus.c` `esoc_clink_request_ssr()` | `panic()` on any MDM err-fatal (`recovery_disabled=true`) | The panic only happens when `allow_panic=Y`. Otherwise the driver logs and calls `rproc_report_crash()`. Recovery stays disabled, so the crashed SDX sits in `RPROC_CRASHED` with no restart loop. |
| S2 | `esoc-mdm-drv.c` `BOOT_FAIL_ACTION_DEF` | `PANIC` | `NOP` |
| S3 | `mdm_handle_boot_fail()`, the "max boot trials reached" branch | forced `BOOT_FAIL_ACTION_PANIC`, even after userspace had set NOP | Forces `NOP` unless `allow_panic=Y` |
| S4 | `case BOOT_FAIL_ACTION_PANIC` | `panic()` | Gated by `allow_panic`. Otherwise it is logged and falls through to NOP. `mdm_helper` can still send `ESOC_SET_BOOT_FAIL_ACT=PANIC` (`persist.vendor.mdm_helper.fail_action`); the value is accepted and logged, but it acts as NOP. |
| S5 | `case BOOT_FAIL_ACTION_NOP` | Set `mode=PWR_OFF` but left IRQ masks and completions stale, so the next power-up consumed a stale `pon_done` and failed at once | Runs `mdm_subsys_retry_powerup_cleanup(…, 0)`. This does not power off or reset the modem; it only makes repeat live attempts clean. |

`grep -n 'panic(' qcom_esoc/*.c` → only the two `allow_panic`-gated sites.

### Hang and kill-ability

| # | change |
|---|---|
| S6 | `mdm_rproc_powerup()` waits for req-engine registration and for `pon_done` with killable waits instead of uninterruptible ones. If the opener is killed, the waits clean up and return `-EINTR`. This also avoids hung-task reports while `pm-service` blocks in `open(/dev/subsys_esoc0)` waiting for `mdm_helper`. |

### PMX55 warm-reset provider

| # | change |
|---|---|
| S7 | `qpnp_pon_modem_pwr_off()` is **not exported by any module in the verified symvers set**. Its provider is the late-loaded `/data/local/tmp/fx3mods/20-qpnp-power-on.ko`, whose export table could not be verified offline. It is therefore resolved at run time with `__symbol_get()` instead of being linked. The pointer and module reference are cached until module exit (`__symbol_put()`), so the panic/reboot notifiers never perform a lookup. If the provider is missing, the module still loads and logs `qpnp_pon_modem_pwr_off unavailable; SPMI warm reset skipped`. The one indirect call is made from a `__nocfi` helper. The prototype is CRC-verified (§3.3), but this guarantees that a CFI type-id mismatch cannot panic the AP. |

### Memory-safety / teardown fixes (needed so `rmmod` during the live test is safe)

| # | change |
|---|---|
| S8 | `esoc_clink_release()` called `kfree()` on the devm-allocated `esoc_clink`, a double free on unbind. It also freed the IDA twice on several paths. Now the release callback frees only the id, exactly once, and the IDA error paths are fixed. |
| S9 | `mdm_remove()` left both GPIO IRQs requested and the GPIOs claimed. An SDX edge after `rmmod` would have jumped into freed module text, causing an oops and, with `PANIC_ON_OOPS=y`, a reboot. It now unregisters the clink, frees the IRQs (and drops their wake), cancels the delayed work, destroys the workqueue and frees the GPIOs. |
| S10 | IRQ enable/disable/free skip IRQ 0. SDX55 has no PBLRDY, and stock called `enable_irq(0)`/`disable_irq_nosync(0)`. |
| S11 | `mdm_configure_ipc()` fatal path: it returned `ret`, which is **0 on this DT** because `qcom,ramdump-delay-ms` is present, and destroyed the workqueue that the caller destroyed again (NULL deref). It now returns `-EIO` and only the caller destroys the workqueue. |
| S12 | `esoc_ssr_probe()`: all state (completions, work, drvdata, mode) is initialised **before** the cmd engine and rproc become reachable. `esoc_ssr_remove()` deletes the rproc **before** clearing drvdata, because `rproc_del()` may call `->stop()`. The workqueue-failure path now returns `-ENOMEM` (stock returned 0). |
| S13 | `esoc_driver_register()` sets `driver.owner`. Without it, `rproc_get_by_phandle()` (shim) could not pin `qcom_esoc.ko`, which was a use-after-free risk on `rmmod`. |
| S14 | Init unwinding: `esoc_bus_init()` (stock `//TODO: add cleanup path`), `mdm_register()` and `esoc_dev_init()` (which returned 0 on chrdev failure) now unwind fully. The static `esoc_bus` device has a release callback. |
| S15 | `esoc_clink_register_rproc()`: `kzalloc` failure returned 0; the name leaked; `rproc` leaked on sysmon/add failure. All fixed. |
| S16 | `mdm_get_restart_reason()` printed an uninitialised 100-byte stack buffer and ignored the return code. Fixed. |
| S17 | The `esoc_dev` ioctls check `get_user`/`put_user`. Return values are otherwise **byte-identical to 4.19**, including `ESOC_WAIT_FOR_REQ` returning 4. No compat ioctl is added, matching 4.19; `mdm_helper` and `pm-service` are aarch64. |

### 5.15 API / strict CFI

The msm sources already target 5.15. The unpatched baseline compiled with **0 warnings**.

* Every callback assignment (`rproc_ops.{start,stop,panic,load}`, `file_operations`,
  `DEVICE_ATTR_*`, bus `match/probe/remove`, `bus_find_device` matchers, notifier, IRQ handlers,
  workqueue functions) has the exact prototype. There are no function-pointer casts apart from the
  S7 symbol pointer.
* `llvm-nm` shows typed `.cfi_jt` entries for all of them (§3.2).
* No `proc_ops` are involved: the ESOC uses chrdev, sysfs and debugfs only, and `DBG_ENG` is off.

## 3. Verification

### 3.1 Build

`./build.sh`:

* `make -C e5-src O=/tmp/e5d9-v8-kernel-out ARCH=arm64 LLVM=1 LLVM_IAS=1`, with
  `KBUILD_EXTRA_SYMBOLS=all-exports.symvers`, using clang r450784e (`logs/compiler-version.txt`).
* The build fails on any compiler or modpost warning.
* `logs/build-qcom_esoc.log` and `logs/build-shim.log` contain 0 warnings and 0 errors.
* `O/vmlinux.symvers` is byte-identical to `out-ksu/vmlinux.symvers`. Input hashes are in
  `logs/inputs.sha256`.

### 3.2 modversions / CFI / vermagic

`validate_modules.py` → `logs/modvalidation.txt`. References: `vmlinux.symvers`, `all-exports.symvers`
and `qcom_esoc/Module.symvers`.

```
qcom_esoc.ko: ok=137 mism=0 miss=0 cfi_check=yes cfi_jt_entries=68 module_layout=0x0222dd63:yes vermagic_ok=True depends=qcom_ipc_logging,qcom_sysmon
  providers: lib/modules/5.15/qcom_ipc_logging=3, lib/modules/5.15/qcom_sysmon=4, vmlinux=130
fx3_esoc_subsys_shim.ko: ok=37 mism=0 miss=0 cfi_check=yes cfi_jt_entries=15 module_layout=0x0222dd63:yes vermagic_ok=True depends=-
  providers: vmlinux=37
RESULT: PASS
```

The validator also enforces:

* No import of `qpnp_pon_modem_pwr_off`; it stays soft-resolved.
* No `mhi`/`cnss2`/`q6_dlkm`/`qrtr-mhi` dependency.

`qcom_esoc.ko` exports `devm_register_esoc_client`, `devm_unregister_esoc_client`,
`esoc_register_client_notifier`, `notify_esoc_clients`, `esoc_register_client_hook`,
`esoc_unregister_client_hook`, `esoc_dev_init` and `esoc_dev_exit`. Their CRCs are in
`qcom_esoc/Module.symvers` and are needed by a future A2 `mhi_cntrl_qcom`.

### 3.3 ABI CRC probe (stronger than a symvers lookup) — `logs/abi-crc-probe.txt`: PASS

`modprobe --dump-modversions` only proves that modpost read the right symvers. The real question is
whether *this build's view* of each imported prototype matches the provider's. To test that, genksyms
is run over compile-only stubs that are never loaded (`abi-crc-probe/`).

* **vmlinux control.** The stubs use the include set of `remoteproc_core.c`. They reproduce
  `rproc_alloc` 0x126d8eed, `rproc_boot` 0xe4a5b329, `rproc_report_crash` 0x6db814e3 and
  `rproc_get_by_phandle` 0xf668cd44 exactly. This validates the method and shows that `struct rproc`
  and `rproc_ops` are identical.
* **qcom_ipc_logging.** All 3 imports match.
* **qcom_sysmon.** All 5 exports match. For this one the msm `qcom_sysmon.c` itself was compiled
  against the e5 O tree, which reproduces deployed `qcom_add_sysmon_subdev` 0xd8b7406a.
* **qpnp_pon_modem_pwr_off.** The probe gives 0x1d143659, which equals the export of the
  `qpnp-power-on.ko` build lineage (`2c38be88…`). The deployed `20-qpnp-power-on.ko` remains
  unverified, so the run-time check is §5 step P4.
* **No panic path in sysmon.** The deployed ramdisk `qcom_sysmon.ko`
  (`/tmp/opencode/wifi18/rd/lib/modules/5.15/qcom_sysmon.ko`, `f637cd47…`, CRCs equal to symvers)
  imports `__warn_printk` but **not** `panic`. `CONFIG_QCOM_PANIC_ON_NOTIF_TIMEOUT` was therefore off,
  and an SSCTL notification timeout during `rproc_boot`/`rproc_shutdown` only WARNs.

## 4. Shim ABI (`fx3_esoc_subsys_shim.ko`, 332 lines, GPL)

| 4.19 ABI | shim |
|---|---|
| bus `msm_subsys` | `bus_register("msm_subsys")` |
| `/sys/bus/msm_subsys/devices/subsys0/name` = `esoc0` | The `subsys0` device is parented to `soc:qcom,mdm0` (`of_find_device_by_node`), giving `/sys/devices/platform/soc/soc:qcom,mdm0/subsys0/name`. That path matches the existing genfscon label `vendor_sysfs_ssr`. |
| other attributes | `state`: ONLINE when the rproc is RUNNING, otherwise OFFLINE. `crash_count`: `rproc->crash_cnt`. `restart_level`: RELATED/SYSTEM; SYSTEM is recorded but **never** escalates. `firmware_name` and `system_debug`: accepted, no-op. |
| class `subsys`, `/dev/subsys_esoc0` | `alloc_chrdev_region` + `cdev`, with `device_create(parent = soc:qcom,mdm0)` |
| `open()` = `subsystem_get` | `rproc_get_by_phandle(mdm0)` then `rproc_boot()`. This is refcounted in the remoteproc core and blocks until `mdm_helper` completes PON or fails. A failure returns the errno and the vote is not held. |
| `release()` = `subsystem_put` | `rproc_shutdown()` then `rproc_put()` |

While a vote is held, `qcom_esoc` is pinned (S13) and the shim is pinned by `cdev.owner`.

## 5. Safe live-test procedure for tomorrow's USB session (NOT executed)

Rules for this procedure:

* It loads modules into the running boot-18 system. No flashing, no image change, no WiFi/MHI module
  change.
* Every step is reversible by `rmmod` or a reboot to the same image.
* Capture each step's output before moving to the next.
* Paths assume the modules are pushed to `/data/local/tmp/a1/`.

```sh
# P0 push + verify hashes
adb push out/qcom_esoc.ko out/fx3_esoc_subsys_shim.ko out/SHA256SUMS /data/local/tmp/a1/
adb shell 'cd /data/local/tmp/a1 && sha256sum -c SHA256SUMS'

# P1 read-only pre-checks (all must pass before P2)
adb shell su -c 'uname -r; cat /proc/sys/kernel/panic_on_warn'          # expect ...o-g5f6c469e916c-dirty, 0
adb shell su -c 'lsmod | grep -E "^(qcom_sysmon|qcom_ipc_logging|mhi|qrtr_mhi|cnss2|pci_msm)"'
adb shell su -c 'lsmod | grep -i mhi_pci_generic || echo no-mhi_pci_generic'   # must be absent (it would bind 0306)
adb shell su -c 'ls -d /sys/bus/platform/devices/soc:qcom,mdm0 && cat /proc/device-tree/soc/qcom,mdm0/compatible'
adb shell su -c 'ls -l /vendor/firmware_mnt/image/sdx55m/sbl1.mbn'    # rproc_boot request_firmware()s it
adb shell su -c 'ls /sys/bus/pci/devices; ls /sys/bus | grep -E "esoc|msm_subsys" || echo none'
adb shell su -c 'getprop persist.vendor.mdm_helper.fail_action; getprop init.svc.vendor.per_mgr; getprop init.svc.vendor.mdm_helper'
adb shell su -c 'ip -br addr show wlan0'                              # WiFi baseline

# P2 load ESOC only (cannot power the modem: auto_boot=false, no shim yet)
adb shell su -c 'insmod /data/local/tmp/a1/qcom_esoc.ko; echo rc=$?; dmesg | tail -30'
adb shell su -c 'cat /sys/bus/esoc/devices/esoc0/esoc_name /sys/bus/esoc/devices/esoc0/esoc_link_info; ls -l /dev/esoc-0'
#   expect SDX55M / 0306_02.01.00 / char dev
adb shell su -c 'for r in /sys/class/remoteproc/*; do echo $r $(cat $r/name) $(cat $r/state); done'
#   expect one "esoc0 offline"
adb shell su -c 'cat /sys/module/qcom_esoc/parameters/allow_panic'    # expect N

# P3 load the shim with the kill switch OFF and check the ABI and labels
adb shell su -c 'insmod /data/local/tmp/a1/fx3_esoc_subsys_shim.ko allow_boot=0; echo rc=$?'
adb shell su -c 'cat /sys/bus/msm_subsys/devices/subsys0/name; readlink -f /sys/bus/msm_subsys/devices/subsys0'
#   expect esoc0 and /sys/devices/platform/soc/soc:qcom,mdm0/subsys0
adb shell su -c 'ls -lZ /dev/subsys_esoc0 /dev/esoc-0 /sys/devices/platform/soc/soc:qcom,mdm0/subsys0/name'
#   expect vendor_ssr_device, vendor_esoc_device, vendor_sysfs_ssr
adb shell su -c 'dmesg | grep -E "subsys_esoc0|allow_boot|avc:.*(esoc|subsys)" | tail'

# P4 the PMX55 warm-reset provider must be resolvable (else power-on skips the SPMI reset)
adb shell su -c 'grep -w qpnp_pon_modem_pwr_off /proc/kallsyms || echo MISSING-PON-EXPORT'

# P5 power-on (the real A1 step).  Watch dmesg continuously in a 2nd terminal:
#   adb shell su -c 'dmesg -w' | grep -E "esoc|mdm|subsys|pci-msm|0002:01|17cb|qpnp|rproc"
adb shell su -c 'echo 1 > /sys/module/fx3_esoc_subsys_shim/parameters/allow_boot'
#   (a) let stock pm-service vote (it may do so on its own once /dev/subsys_esoc0 exists):
adb shell su -c 'setprop ctl.restart vendor.per_mgr'
#   (b) or vote by hand, holding the fd for 180 s in the background:
adb shell su -c '(sleep 180 < /dev/subsys_esoc0) >/dev/null 2>&1 &'
# expected: "powering up esoc0"; esoc ipc log "Warm reset done using SPMI" / "Setting AP2MDM_STATUS = 1" /
#           "Queueing the request: ESOC_REQ_IMG"; then pci-msm RC2 link up and pci 0002:01:00.0 [17cb:0306]
adb shell su -c 'cat /sys/kernel/debug/ipc_logging/esoc-mdm/log_cont 2>/dev/null | tail -40'
adb shell su -c 'ls /sys/bus/pci/devices; cat /sys/bus/pci/devices/0002:01:00.0/{vendor,device} 2>/dev/null'
#   if the link stays down after ~10 s (WAKE# on GPIO87 not delivered, audit R6):
adb shell su -c 'echo 1 > /sys/bus/platform/devices/1c10000.qcom,pcie/enumerate; sleep 2; ls /sys/bus/pci/devices'
# Without MHI, mdm_helper cannot open /dev/mhi_0306_02.01.00_pipe_2 (SAHARA). It reports
# IMG_XFER_FAIL/BOOT_FAIL, the driver takes the NOP path ("boot failed; AP panic suppressed"
# if PANIC was requested), rproc_boot returns -EIO and open() fails. That is the EXPECTED A1 end
# state. Pass criterion: 17cb:0306 enumerated, no oops/panic, WiFi still up.

# P6 abort / kill switch at any time
adb shell su -c 'echo 0 > /sys/module/fx3_esoc_subsys_shim/parameters/allow_boot; pkill -f "sleep 180"'
adb shell su -c 'for r in /sys/class/remoteproc/*; do [ "$(cat $r/name)" = esoc0 ] && cat $r/state; done'
#   if "running": echo stop > that /sys/class/remoteproc/remoteprocN/state

# P7 evidence and regression
adb shell su -c 'dmesg > /data/local/tmp/a1/dmesg-a1.txt; cp /sys/kernel/debug/ipc_logging/esoc-mdm/log_cont /data/local/tmp/a1/esoc-ipc.txt'
adb pull /data/local/tmp/a1/ ./run-a1/
adb shell su -c 'ip -br addr show wlan0; ping -c3 -W2 $(ip route | awk "/default/{print \$3;exit}")'

# P8 unload (optional; stop holders first; rmmod returns EBUSY while /dev/esoc-0 or a vote is open)
adb shell su -c 'stop vendor.mdm_helper; stop vendor.per_mgr; rmmod fx3_esoc_subsys_shim; rmmod qcom_esoc; start vendor.mdm_helper; start vendor.per_mgr'
```

## 6. Residual risks / notes

* **R-A1-1 `20-qpnp-power-on.ko` export unverified.** It is not in `all-exports.symvers`. P4 decides
  the outcome. If the export is missing, power-on proceeds without the PMX55 SPMI warm reset; this is
  logged, the module is unaffected, and the modem may simply not boot.
* **R-A1-2 `pm-service` with only `subsys0=esoc0`.** Whether it stops exiting with 255 is unproven.
  Path P5(b) does not depend on `pm-service`.
* **R-A1-3 SELinux.** The labels exist in vendor policy, but the class-device sysfs path
  (`.../soc:qcom,mdm0/subsys/subsys_esoc0`) and any denials must be checked in P3.
* **R-A1-4 WAKE#/MSI.** With MHI absent, only enumeration is in scope. The R5 (MSI) and R6 (WAKE#)
  audit items still apply in A2.
* **R-A1-5 `mdm_rproc_panic` on an unrelated kernel panic.** If `esoc0` is RUNNING at that moment,
  the panic notifier sets `AP2MDM_ERRFATAL` and busy-waits up to 3 s for status low. This is the same
  as stock 4.19 and is harmless; the cached PON pointer is used, with no lookup.
* **R-A1-6 `rproc_boot` firmware lookup.** It does `request_firmware("sdx55m/sbl1.mbn")` first, so a
  missing file makes `open()` fail with `-ENOENT` before anything is powered (P1 checks this).

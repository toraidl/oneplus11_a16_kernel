# GENI I2C `error turning SE resources:-13` root-cause research

Date: 2026-12-08. Scope: source/evidence analysis only. No device writes, no flash, no reboot, no suspend trigger, no module operations.

Pinned kernel source referenced below as `$K=/home/bruce/kernel_build/fx3_device_analysis/review-ksu-20261205/build-v3.2.2/e5-src`.

## Verdict

**SOURCE_VERIFIED, high confidence:** the observed `-13` is the runtime-PM core's own `-EACCES` for calling `pm_runtime_get_sync()` while runtime PM is disabled for `888000.i2c` during the system-suspend late/early window. It is **not** evidence that the GENI SE clock, interconnect, pinctrl, regulator or power-domain resource operation itself returned `-EACCES`.

The decisive chain is:

1. `geni_i2c_xfer()` calls `pm_runtime_get_sync(gi2c->se.dev)` and prints the negative return verbatim:
   `$K/drivers/i2c/busses/i2c-qcom-geni.c:470-476`
   ```c
   ret = pm_runtime_get_sync(gi2c->se.dev);
   if (ret < 0) {
       dev_err(gi2c->se.dev, "error turning SE resources:%d\n", ret);
       pm_runtime_put_noidle(gi2c->se.dev);
       pm_runtime_set_suspended(gi2c->se.dev);
       return ret;
   }
   ```
2. `__pm_runtime_resume()` directly returns `rpm_resume()`:
   `$K/drivers/base/power/runtime.c:1127-1142`.
3. `rpm_resume()` returns raw `-EACCES` before invoking any device callback when runtime PM is disabled:
   `$K/drivers/base/power/runtime.c:773-781`
   ```c
   if (dev->power.runtime_error)
       retval = -EINVAL;
   else if (dev->power.disable_depth == 1 && dev->power.is_suspended
       && dev->power.runtime_status == RPM_ACTIVE)
       retval = 1;
   else if (dev->power.disable_depth > 0)
       retval = -EACCES;
   if (retval)
       goto out;
   ```
4. Runtime PM is disabled for each device at the start of its late-suspend callback:
   `$K/drivers/base/power/main.c:1391-1403`
   ```c
   /* Runtime PM is disabled for @dev while this function is being executed. */
   ...
   __pm_runtime_disable(dev, false);
   ```
   and re-enabled only in early resume:
   `$K/drivers/base/power/main.c:771-824`, especially `pm_runtime_enable(dev)` at line 824.
5. `geni_i2c` does not close the adapter until **noirq** suspend:
   `$K/drivers/i2c/busses/i2c-qcom-geni.c:762-773`
   ```c
   i2c_mark_adapter_suspended(&gi2c->adap);
   if (!gi2c->suspended) {
       geni_i2c_runtime_suspend(dev);
       pm_runtime_disable(dev);
       pm_runtime_set_suspended(dev);
       pm_runtime_enable(dev);
   }
   ```
   Therefore there is a suspend-side window from late-suspend runtime-PM disable until noirq adapter closure. There is also a resume-side window in the reverse ordering: `geni_i2c_resume_noirq()` marks the adapter resumed in noirq, while runtime PM is not re-enabled until the controller's early-resume callback. In either window a non-frozen issuer can still enter `geni_i2c_xfer()` and receive exact `-EACCES`.
6. After noirq the core rejects transfers before `master_xfer` with `-ESHUTDOWN`, not `-EACCES`:
   `$K/drivers/i2c/i2c-core.h:52-58` and `$K/drivers/i2c/i2c-core-base.c:2091-2093`.
   ```c
   if (test_bit(I2C_ALF_IS_SUSPENDED, &adap->locked_flags)) {
       ...
       return -ESHUTDOWN;
   }
   ```

### Why this cannot be a resource callback `-EACCES` on this exact tree

`rpm_callback()` deliberately rewrites a callback's `-EACCES` to `-EIO` before returning it to the caller:

`$K/drivers/base/power/runtime.c:513-537`
```c
retval = __rpm_callback(cb, dev);
...
dev->power.runtime_error = retval;
return retval != -EACCES ? retval : -EIO;
```

Consequently, even if `geni_i2c_runtime_resume()` propagated `-EACCES` from `geni_icc_enable()` or `geni_se_resources_on()`, `pm_runtime_get_sync()` would report `-5`, not `-13`. The logged exact `-13` must come from the pre-check at `runtime.c:779-780` (or from a path outside the runtime-resume callback, which is not present here). This corrects the working assumption in the brief: the failure is in the `pm_runtime_get_sync()` admission path, not inside the SE resource-enable callback chain.

## Exhaustive reachable `-EACCES` enumeration

Reachable runtime-resume chain:

```text
geni_i2c_xfer
  -> pm_runtime_get_sync(888000.i2c)
     -> __pm_runtime_resume -> rpm_resume
        -> geni_i2c_runtime_resume              [only if admission succeeds]
           -> geni_icc_enable                   [i2c-qcom-geni.c:749]
              -> icc_enable -> __icc_enable -> icc_set_bw
                 -> apply_constraints -> provider->set == qcom_icc_set
           -> geni_se_resources_on               [i2c-qcom-geni.c:753]
              -> geni_se_clks_on                 [qcom-geni-se.c:557]
                 -> clk_bulk_prepare_enable(wrapper m/s AHB)
                 -> clk_prepare_enable(se->clk)
              -> pinctrl_pm_select_default_state [qcom-geni-se.c:561]
```

| Path | Exact `-EACCES` producer? | Evidence / plausibility in suspend |
|---|---:|---|
| runtime-PM admission for `888000.i2c` | **YES** | **SOURCE_VERIFIED.** `$K/drivers/base/power/runtime.c:779-780` returns `-EACCES` when `dev->power.disable_depth > 0`, except for the narrow active/system-suspended case at 776-778. This is the observed value and exactly matches suspend timing. |
| runtime-PM suspend-side admission | no for this log | **SOURCE_VERIFIED.** `runtime.c:263-266` also returns `-EACCES` in `rpm_check_suspend_allowed()`, but that is suspend/idle admission, not a `pm_runtime_get_sync()` resume return. Not reachable as the logged xfer error. |
| `geni_i2c_runtime_resume()` itself | no exact producer | **SOURCE_VERIFIED.** It only returns errors from `geni_icc_enable()` or `geni_se_resources_on()` (`i2c-qcom-geni.c:749-755`). Even if one were `-EACCES`, `rpm_callback()` rewrites it to `-EIO` (`runtime.c:537`). |
| `geni_icc_enable()` / `icc_enable()` | no | **SOURCE_VERIFIED.** `geni_icc_enable()` loops paths and propagates `icc_enable()` errors (`qcom-geni-se.c:851-867`). `icc_enable()` reaches `icc_set_bw()` (`interconnect/core.c:679-708`). There is no `EACCES` anywhere under `$K/drivers/interconnect` (verified by recursive search: count 0). |
| QCOM RPMh interconnect / BCM vote denied | no exact producer; errors are discarded anyway | **SOURCE_VERIFIED.** `qcom_icc_set()` calls `qcom_icc_bcm_voter_commit(qp->voter);` and then unconditionally `return 0` (`interconnect/qcom/icc-rpmh.c:85-100`). Thus even an RPMh write failure cannot propagate through ICC. `bcm-voter.c:281-332` can return RPMH write errors and prints `Error sending ... RPMH requests`, but no `EACCES` exists in the RPMh/ICC files searched. A BCM vote denial therefore cannot synthesise this log's `-13` through this chain. |
| clock framework core | no | **SOURCE_VERIFIED.** No `EACCES` anywhere under `$K/drivers/clk` (recursive count 0). `clk_prepare()` can propagate provider/runtime-PM errors (`clk.c:985-1031`) and `clk_enable()` propagates parent/provider errors (`clk.c:1123-1156`), but no clock-core rule manufactures `-EACCES`. |
| QCOM branch clock / secure or TCSR-protected branch | no exact producer | **SOURCE_VERIFIED / INFERRED.** `clk_branch_toggle()` propagates `clk_enable_regmap()` errors and otherwise returns halt-timeout `-EBUSY` (`clk/qcom/clk-branch.c:66-113`); timeout warns and returns `-EBUSY` at 91-93. The protected-clock mechanism in `clk/qcom/common.c:209-287` removes protected clocks from registration; it does not return `-EACCES` at enable time. A secure register write failure might hang, warn, or become a bus/access error, but this tree contains no protected-branch `-EACCES` rule. |
| clock provider runtime PM | possible as a nested mechanism, but cannot yield logged `-13` | **SOURCE_VERIFIED.** `clk_pm_runtime_get()` calls `pm_runtime_get_sync(core->dev)` when the provider is RPM-enabled (`clk/clk.c:116-128`). During system suspend that could itself hit the same runtime-core `-EACCES`. But it would be returned by `geni_i2c_runtime_resume()` and then rewritten to `-EIO` at `runtime.c:537`; hence it cannot explain the exact log. |
| `geni_se_clks_on()` / `clk_bulk_prepare_enable()` | no exact producer | **SOURCE_VERIFIED.** `$K/drivers/soc/qcom/qcom-geni-se.c:526-541` propagates clock errors. Since `drivers/clk` has no `EACCES`, direct `-EACCES` is impossible in this tree. |
| `pinctrl_pm_select_default_state()` | no exact producer | **SOURCE_VERIFIED.** `geni_se_resources_on()` calls it at `qcom-geni-se.c:561`; it reaches `pinctrl_select_default_state()` and `pinctrl_select_state()` (`pinctrl/core.c:1581-1599`). `pinctrl_select_state()` propagates pinmux/pinconf errors or uses `-EINVAL` (`core.c:1269-1341`). No `EACCES` exists under `$K/drivers/pinctrl` (recursive count 0). |
| GDSC / genpd (`pm_genpd`) | no exact producer in chain | **SOURCE_VERIFIED / UNVERIFIED boundary.** No `EACCES` occurs in `drivers/base/power/domain.c`, `drivers/soc/qcom/rpmhpd.c`, or `drivers/soc/qcom/rpmpd.c` on this tree. Also `geni_se_resources_on()` performs no explicit regulator/genpd call. Any domain interaction is an implementation detail of clock/interconnect/provider runtime PM and, again, callback `-EACCES` would be rewritten to `-EIO`. |
| regulator | no exact producer and not directly in chain | **SOURCE_VERIFIED.** `drivers/regulator` has only two device-specific `-EACCES` instances (`pfuze100-regulator.c:154`, `da9121-regulator.c:186`), neither a Qualcomm GENI supplier path. Regulator core uses `-EPERM` for disallowed operations, not `-EACCES` (examples `core.c:500,565,599,2882`). `geni_se_resources_on()` invokes no regulator API. |
| secure-world / BCM vote denial | **UNVERIFIED as a hardware behaviour; SOURCE_VERIFIED as not encoded here** | No Linux `-EACCES` mapping exists in the RPMh/BCM path. If firmware denies a vote, the in-tree observable path is an RPMh write error printed by `bcm-voter.c`, and `qcom_icc_set()` drops it by returning 0. It cannot be this exact log. |

## Trigger-side analysis

Attribution caveat: the reserve5 slot does not identify the boot or vendor image that emitted the burst. The actor analysis below is therefore **INFERRED** from the current byte-equivalent kernel plus the reviewed SMB5/gauge implementation, not proof that the historical boot ran exactly those module bytes. The discriminating capture exists precisely to close that gap.

### What is ruled out or narrowed by the actual implementation

The stopgap gauge owner is not itself a periodic poller. In the reviewed KSU implementation
`/home/bruce/kernel_build/fx3_device_analysis/review-charging-20261205/impl/gauge-ksu/fx3-bq28z610-bms.c`:

- `fx3_bq_read_word()` performs one synchronous two-message `i2c_transfer()` at lines 186-202;
- `fx3_bms_refresh_locked()` performs ten such word reads (SOC, voltage, current, temperature, RM, FCC, cycle count, TTF, TTE and flags) at lines 239-300;
- every power-supply property read goes through `fx3_bms_read_channel()` / `fx3_bms_psy_get_property()` at lines 303-371 and 389-436;
- its only driver-owned delayed work is the bounded boot-time bind scan (`scan pass < 8`, lines 579-633), not a 1400 s telemetry loop.

The live FDT captured for boot-45 shows the SMB5 node's `io-channel-names` contains only `mid_voltage`, `usb_in_current`, `sbux_res`, `vph_voltage`, `chg_temp`, `usb_temp_adc` and `usb_supplementary_temp_adc`; it has none of the QG names (`capacity`, `real_capacity`, `cc_soc`, ...). Therefore the PATH1 fallback in `smb5-bms-fallback.diff` is the relevant implementation: `smblib_get_prop_from_bms()` falls back to the external `bms` power supply (`smb5-lib.c:1050-1125`).

This also eliminates two initially plausible SMB5 workers as primary burst sources under the current fallback:

- `smblib_eval_chg_termination()` and `smblib_chg_termination_work()` first request unsupported `SMB5_QG_REAL_CAPACITY`; the fallback map has no real-capacity property and returns `-ENODATA` before any gauge I2C transfer (`smb5-lib.c:5264-5268`, `7722-7728`, mapping at `1050-1071`).
- `jeita_update_work()` first requests unsupported `SMB5_QG_RESISTANCE_ID` and likewise cannot reach the gauge through this fallback (`smb5-lib.c:7898-7906`). It also returns early when the QG IIO list is absent.

### The surviving kworker mechanism: power-supply LED status evaluation

There is a much stronger kernel-side path that exactly matches a kworker burst:

1. Multiple SMB5 IRQ/event paths call `power_supply_changed(chg->batt_psy)`; examples include charge-state and battery-power-supply-change IRQ handlers at `smb5-lib.c:5296-5318` and `5342-5349`.
2. `power_supply_changed()` sets the changed flag, calls `pm_stay_awake()`, and uses plain `schedule_work(&psy->changed_work)` (`drivers/power/supply/power_supply_core.c:121-132`). This is the system workqueue, not a freezable workqueue.
3. `power_supply_changed_work()` calls `power_supply_update_leds(psy)` before notifier/uevent fanout (`power_supply_core.c:83-107`).
4. `CONFIG_LEDS_TRIGGERS=y` in the pinned build, and `battery` is registered as `POWER_SUPPLY_TYPE_BATTERY` (`qpnp-smb5.c:1369-1377`). Consequently `power_supply_update_leds()` calls `power_supply_get_property(psy, POWER_SUPPLY_PROP_STATUS, ...)` (`power_supply_leds.c:21-28`).
5. SMB5's battery STATUS handler is `smblib_get_prop_batt_status()` (`qpnp-smb5.c:1226-1229`). After its health check it unconditionally requests `SMB5_QG_CAPACITY` at `smb5-lib.c:2165-2168`.
6. CAPACITY is one of the properties the external fallback does support (`smb5-lib.c:1053-1054`), so it calls the `bms` power supply (`smb5-lib.c:1090-1124`).
7. The stopgap `bms` CAPACITY read enters `fx3_bms_read_channel()`, whose first action is a full ten-register refresh (`fx3-bq28z610-bms.c:303-311`, `239-300`). Each register is a separate `i2c_transfer()`.

Thus one `power_supply_changed_work` execution overlapping the runtime-PM-disabled window can produce about ten `error turning SE resources:-13` lines, with additional reads possible on over-voltage or zero-capacity branches. Ninety-two lines is therefore consistent with roughly nine such serialized work executions or a smaller number of partially completed/expanded bursts. This is an amplification artifact of the stopgap's full-refresh-per-property design combined with the LED status update path, not ninety-two independent hardware failures.

This mechanism also explains why the lines can appear in a kworker during system suspend even after userspace is frozen. `power_supply_changed()` attempts to stay awake, but that is not a retroactive ordering guarantee once the system suspend has already committed or the work is already queued/running. Because the work is not freezable and SMB5/PMIC events can arrive around the suspend edge, the worker can enter the I2C transfer in either vulnerable window: after late-suspend runtime-PM disable but before noirq adapter closure, or after noirq adapter reopening but before early-resume runtime-PM re-enable.

**UNVERIFIED exact initiator:** the evidence does not establish which SMB5 IRQ/event or other power-supply-change call queued each historical work item. It also does not exclude a synchronous userspace/healthd read caught at the freeze boundary. The capture below distinguishes those cases directly by workqueue function, RPM trace and i2c trace correlation.

## Defect classification

**Benign retry storm with an integration hygiene defect; not a GENI resource-access failure and not evidence of persistent transfer starvation.**

Reasoning:

- The controller is healthy outside the window: same-boot capture shows it bound, IRQ 116 advancing 257,564 -> 263,054, runtime PM active, and zero errors in the current boot.
- `-EACCES` is correct backpressure for a transfer attempted while runtime PM is administratively disabled during system suspend.
- The failing transfer does not partially program the SE: the error returns before clock configuration and before any message loop (`i2c-qcom-geni.c:470-480`).
- It can cause short-lived telemetry read failures during suspend entry/resume, but it does not itself prove dead telemetry after resume. Persistent capacity `ENODATA` still needs separate evidence.
- The avoidable integration issue is that the generic non-freezable power-supply changed worker can synchronously evaluate battery LED status across system suspend, and the stopgap gauge amplifies one logical status/capacity query into ten separate gauge transfers. That is a client/power-supply integration issue, not a clock/ICC/pinctrl defect.

## Discriminating experiment (bounded, non-persistent)

Goal: prove temporal overlap and actor identity in one natural or coordinator-triggered suspend cycle. Record boot ID, uptime, runtime-PM status/accounting, PM callback trace, runtime-PM trace, workqueue execution names, and i2c transfer results.

Recommended trace events, in order:

1. baseline identity/read-only counters:
   `/proc/sys/kernel/random/boot_id`, `/proc/uptime`,
   `/sys/bus/platform/devices/888000.i2c/power/{runtime_status,runtime_active_time,runtime_suspended_time}`,
   `/sys/bus/platform/devices/888000.i2c/power/control`, and `/proc/interrupts` (IRQ 116 can be extracted on the host).
2. enable only these tracepoints when present:
   `power/suspend_resume`, `power/device_pm_callback_start`, `power/device_pm_callback_end`,
   `rpm/rpm_resume`, `rpm/rpm_return_int`, `rpm/rpm_status`,
   `workqueue/workqueue_execute_start`, `workqueue/workqueue_execute_end`, and
   `i2c/i2c_write`, `i2c/i2c_read`, `i2c/i2c_reply`, `i2c/i2c_result`.
   The RPM events are particularly valuable because `rpm_resume` prints the device's `disable_depth` in the event payload and `rpm_return_int` prints the exact return value.
3. capture `dmesg -w` directly on the host over adb; no `/data` temporary files are needed.
4. suspend once, wake, run for 20 s, copy `/sys/kernel/debug/tracing/trace` to host, then disable the events.

The reviewed helper is committed next to this report as `capture-geni-pm-once.sh`. **The single coordinator command** is therefore, from the repository root:

```sh
fx3_device_analysis/geni-se-resources-eacces-20261208/capture-geni-pm-once.sh 7f95dee9 fx3_device_analysis/geni-se-resources-eacces-20261208/coordinator-run-01
```

It was **not** executed by this research agent.

**Perturbation disclosure:** this is a control-plane experiment, not a purely passive read. It performs volatile tracefs control writes, enables a bounded set of tracepoints for less than a minute, writes an RTC wakealarm, writes `freeze` to `/sys/power/state` exactly once, and sends one best-effort `KEYCODE_WAKEUP` input event as a fallback. It triggers one suspend/resume cycle and can perturb timing, especially because workqueue tracing is enabled. It writes captured output only on the host. It does not write partitions, `/data`, persistent configuration, registers, modules, or reserve5. If `rtc0/wakealarm` is absent or cannot be programmed, the helper comments instruct the coordinator to press the power key after roughly ten seconds; do not script repeated wakeups.

Outcomes:

- **Runtime-PM-disable hypothesis confirmed:** errors fall after `device_pm_callback_start` for late suspend/runtime-PM disable and before/around noirq marking; `rpm_return_int` for `888000.i2c` is `-13`; no clock/ICC/pinctrl error lines appear. Workqueue execute names identify the issuer.
- **Resource hypothesis revived:** `rpm_return_int` is not `-13`, or the first error appears outside the late/early runtime-PM-disabled interval while `disable_depth` cannot explain it. Then collect the exact additional error (`ICC enable failed`, clock WARN, pinctrl error) because callback `-EACCES` should appear as `-EIO` at the xfer site.
- **Power-supply/LED actor confirmed:** workqueue events show `power_supply_changed_work` executing on the failing CPU/thread immediately before the burst, and the i2c events show adapter `i2c-3` address `0x55` result `-13`. This is the source-supported primary hypothesis.
- **Alternative SMB5 worker confirmed instead:** if the overlapping work is an SMB5 worker rather than `power_supply_changed_work`, correlate whether the fallback actually used an IIO QG list in that boot. Under the reviewed fallback, charge-termination and JEITA workers should stop on unsupported channels before gauge I2C.
- **Synchronous userspace actor confirmed:** no relevant workqueue execution overlaps, but a healthd/PowerSupply read path is active; then the issuer is direct property polling already in flight rather than a kernel work item.

## Patch proposal

**No patch is proposed against the pinned kernel tree.** A patch to log suppression, log level, retries, or making `geni_i2c` ignore runtime-PM disable would hide correct backpressure and is explicitly out of scope. Moving adapter closure earlier in the pinned controller is not justified as a defect fix: closing at normal/late suspend can break legitimate client suspend-time I2C transactions, while the current noirq ordering is an intentional upstream tradeoff.

The defensible future fix belongs outside the pinned GENI driver. Candidates requiring separate owner review are: add a system-suspend gate to the stopgap gauge bridge so it returns a clean temporary error without touching the bus; reduce the stopgap's full-refresh amplification with a short cache/coalesced refresh; or explicitly suspend/quiesce the power-supply LED/status consumer path. A blind core power-supply or GENI patch is not justified because both are implementing intentional upstream ordering and correct runtime-PM backpressure.

## Falsification

The conclusion is falsified if a same-cycle trace shows `error turning SE resources:-13` while `/sys/bus/platform/devices/888000.i2c/power/runtime_status` transition evidence and rpm traces prove runtime PM was enabled (`disable_depth == 0`) for `888000.i2c`, or if the error occurs fully outside the late-suspend/early-resume window with no concurrent system suspend. A second independent falsifier would be a clock/ICC/pinctrl diagnostic immediately preceding the burst plus an xfer error other than `-EIO`/`EACCES` mapping consistent with a callback error.

## Live-device note

A read-only opportunistic check was attempted. The device currently enumerates as `recovery`, boot ID `73ccf0b6-faed-4856-9295-37b16387bf07`, uptime ~153 s; `/sys/bus/platform/devices/888000.i2c/power/runtime_status` read `suspended`, `runtime_active_time=10540`, `runtime_suspended_time=141560`. This is a different boot/state from the analyzed boot and is not used as evidence for or against the burst.

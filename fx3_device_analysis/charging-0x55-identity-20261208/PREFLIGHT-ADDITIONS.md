# Preflight additions for the 0x55 identity window

These checks are written so they can be folded into
`fx3_device_analysis/charging-s2idle-20261208/preflight.sh`. They are read-only
and must run immediately before the coordinated window. `note`/`bad` and the
existing `get`/`rootget` helpers are assumed.

```sh
# Normal Android boot, not charger/EFI/factory/recovery.  The exact property
# is absent on this build, so use the kernel command line as the boot-mode fact.
cmdline=$(get 'cat /proc/cmdline')
case "$cmdline" in
    *androidboot.mode=normal*) note boot_mode normal ;;
    *) bad boot_mode "not androidboot.mode=normal" ;;
esac

# Exclusive coordinated observation window.  Do not clear another agent's
# trace buffer; refuse to spend this window while it is active.
tracing=$(rootget 'cat /sys/kernel/debug/tracing/tracing_on')
events_enable=$(rootget 'cat /sys/kernel/debug/tracing/events/enable')
enabled_events=$(rootget 'grep -l ^1$ /sys/kernel/debug/tracing/events/*/*/enable 2>/dev/null | wc -l')
if [ "$tracing" = 0 ] && [ "$events_enable" = 0 ] && [ "${enabled_events:-1}" = 0 ]; then
    note trace_window free
else
    bad trace_window "tracing_on=${tracing:-?} events_enable=${events_enable:-?} enabled=${enabled_events:-?}"
fi

# Root execution context must be the already-authorized KSU root context.  A
# denial or a different label is a NO-GO, never a reason to change policy.
rootctx=$(rootget 'id')
case "$rootctx" in
    *uid=0*context=u:r:ksu:s0*) note root_context u:r:ksu:s0 ;;
    *) bad root_context "${rootctx:-missing}" ;;
esac

# Gauge client and sole-owner boundary.
cname=$(rootget 'cat /sys/bus/i2c/devices/3-0055/name')
if [ "$cname" = bq27541-battery ]; then note gauge_client "$cname"; else bad gauge_client "${cname:-missing}"; fi

driver=$(rootget 'readlink /sys/bus/i2c/devices/3-0055/driver')
if [ "$driver" = ../../../../../../bus/i2c/drivers/fx3-bq28z610-bms ]; then
    note gauge_owner fx3-bq28z610-bms
else
    bad gauge_owner "${driver:-missing}"
fi

ofnode=$(rootget 'readlink /sys/bus/i2c/devices/3-0055/of_node')
if [ "$ofnode" = ../../../../../../firmware/devicetree/base/soc/i2c@888000/bq27541-battery@55 ]; then
    note gauge_of_node bq27541-battery@55
else
    bad gauge_of_node "${ofnode:-missing}"
fi

selector=$(rootget 'test -e /sys/firmware/devicetree/base/soc/i2c@888000/bq27541-battery@55/qcom,batt_bq28z610 && echo present || echo absent')
if [ "$selector" = present ]; then note dt_bq28z610 present; else bad dt_bq28z610 absent; fi

pm=$(rootget 'cat /sys/bus/platform/devices/888000.i2c/power/runtime_status')
if [ "$pm" = active ]; then note geni888_runtime active; else bad geni888_runtime "${pm:-missing}"; fi

# Required passive supply interface.  Identity is not inferred from these
# values here; the probe validates their freshness and units itself.
for f in capacity voltage_now current_now temp charge_counter charge_full present; do
    if rootget "test -r /sys/class/power_supply/bms/$f" >/dev/null 2>&1; then
        note "bms_$f" readable
    else
        bad "bms_$f" missing
    fi
done

# Stage B only: the running shim must already contain the reviewed read-only
# snapshot interface.  Never load or replace a module inside this preflight.
if [ "${IDENTITY_STAGE:-a}" = b ]; then
    snap=$(rootget 'test -r /sys/bus/i2c/devices/3-0055/identity_snapshot && echo present || echo absent')
    if [ "$snap" = present ]; then note identity_snapshot present; else bad identity_snapshot absent; fi
fi
```

Additional host-side requirement: keep at least 20 MB free in the selected
output filesystem. The capture is small text, but preserving the first result
is more important than restarting into the same directory.

Do **not** add checks that probe other I2C addresses, open `/dev/i2c-3`, write
tracefs, write module parameters, unbind/rebind the shim, or alter SELinux.

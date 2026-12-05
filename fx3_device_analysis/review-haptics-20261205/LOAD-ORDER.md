# qti-haptics pack/load-order note

Scope: offline note only; nothing here was booted or inserted on-device.

## Target ramdisk placement

Install the module as a flattened first-stage ramdisk member:

```text
lib/modules/5.15/qti-haptics.ko
```

The retained base ramdisk evidence already contains the SPMI provider stack in
this order:

```text
2  regmap-spmi.ko
3  spmi-pmic-arb.ko
4  qti-regmap-debugfs.ko
5  qcom-spmi-pmic.ko
```

`qti-haptics.ko` has no ELF module dependencies (`modinfo depends` is empty).
Its OF/platform dependencies are the already-loaded SPMI controller/MFD stack,
plus the fixed `vdd_hap_boost` regulator.  That regulator is GPIO/pinctrl
backed, so the deterministic placement is immediately after the Kona TLMM
provider:

```diff
 pinctrl-msm.ko
 pinctrl-kona.ko
+qti-haptics.ko
 phy-msm-snps-hs.ko
```

Appending `qti-haptics.ko` at the end of `modules.load` is also dependency-safe
because all symbol providers are built into vmlinux and the OF suppliers are
already earlier in the base list.  Do not rely on OF modalias autoload: the
stock driver does not call `MODULE_DEVICE_TABLE(of, ...)`, so this module emits
no OF aliases.

Add this flattened `modules.dep` row:

```text
qti-haptics.ko:
```

No `modules.softdep` or module options are required.

## Optional fallback SPMI provider bundle

The directory `optional-spmi-deps/src/` contains reference builds of:

```text
regmap-spmi.ko
spmi-pmic-arb.ko
qcom-spmi-pmic.ko
qti-haptics.ko   # already delivered at the top level; not in this directory
```

If, and only if, a different target ramdisk lacks the SPMI provider stack, the
provider ordering would be:

```text
regmap-spmi.ko
spmi-pmic-arb.ko
qcom-spmi-pmic.ko
qti-haptics.ko
```

These fallback providers are **not** the preferred payload for the retained
Find X3 base: that base already ships same-named modules, and its vendor
`qcom-spmi-pmic.ko` has an extra `qti-regmap-debugfs.ko` dependency/behavior.
Do not replace the base providers with these reference builds as part of the
haptics-only change.

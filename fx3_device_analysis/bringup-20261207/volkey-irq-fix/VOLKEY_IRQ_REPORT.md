# OPPO Find X3 (PEDM00 / SM8250) Volume-Key IRQ Fix Report

Date: 2026-12-07
Target: `5.15.197-o-g5f6c469e916c-dirty` (`boot-integrated-27-enforcing.img`)
Exclusive Write Area: `/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/volkey-irq-fix/`
Mode: 100% offline (no `adb`, no `fastboot`, no device access)

---

## 1. Executive Summary

Physical Volume Up (PM8150 GPIO6, IRQ 402) and Volume Down (PM8150 GPIO7, IRQ 403) interrupts never fire on `boot-27-enforcing` despite both GPIOs physically toggling `high <-> low` in `PMIC_MPP_REG_RT_STS` (`0x10`) and `spmi-pmic-arb` delivering PON Power-key interrupts cleanly (IRQ 354, count=8).

**Root cause:** The stock 4.19 DTB and stock DTBO fragments retain legacy 4.19 `interrupts = <...>` properties on all four SPMI PMIC `pinctrl@c000` nodes (`pm8150@0`, `pm8150b@2`, `pm8150l@4`, `pm8009@a`). When `qcom-spmi-pmic` populates child platform devices via `devm_of_platform_populate()`, `of_device_alloc()` calls `of_irq_to_resource_table()` and pre-maps every listed PMIC GPIO peripheral (`0xc5` = GPIO6, `0xc6` = GPIO7, etc.) directly into `pmic_arb->domain->revmap_tree` as **orphaned, unrequested, disabled `handle_level_irq` virqs**. Later, when `gpio_keys` calls `gpiod_to_irq()` on the 5.15 hierarchical `spmi-gpio` IRQ domain, `irq_domain_insert_irq()` calls `radix_tree_insert(&pmic_arb->domain->revmap_tree, hwirq, parent_data_402)` — which silently returns `-EEXIST` without overwriting the orphaned entry (`kernel/irq/irqdomain.c:548`). On the first physical button press, `periph_interrupt()` resolves `irq_find_mapping()` to the orphaned virq instead of IRQ 402/403; `handle_level_irq()` on the unrequested orphan executes `mask_ack_irq()` (`QPNPINT_REG_EN_CLR`) and silently drops the interrupt forever.

**Fix:** Patch `pinctrl-spmi-gpio.c` (`pmic_gpio_probe()`) to dispose of any legacy `IORESOURCE_IRQ` mappings owned by `parent_domain` (`pmic_arb->domain`) via `irq_dispose_mapping()` before calling `gpiochip_add_data()`. This removes the stale `revmap_tree` entries for all four SPMI PMICs (`pm8150`, `pm8150b`, `pm8150l`, `pm8009`) — even where stock DTBO fragments re-inject `interrupts` — without requiring DTB or DTBO edits. Rebuilt `pinctrl-spmi-gpio.ko` with the pinned `Clang r450784e` toolchain (CFI + ThinLTO) matching exact running kernel vermagic `5.15.197-o-g5f6c469e916c-dirty`.

---

## 2. Root-Cause Evidence Chain

### 2.1 Live Baseline Facts (`enforcing-full/live/`)
- `vendor-v3-volume-gpio.txt`:
  - `354: 8 ... pmic_arb 8388621 Edge pon_kpdpwr_status` (`0x0080000d`: `sid=0, per=0x08, irq=0, apid=13`) — proves `spmi-pmic-arb` chained GIC IRQ and `pmic_arb_chained_irq()` work.
  - `402: 0 ... spmi-gpio 5 Edge volume_up` (GPIO6, 0-indexed pin 5)
  - `403: 0 ... spmi-gpio 6 Edge volume_down` (GPIO7, 0-indexed pin 6)
  - Both IRQs report `count 0`, `unhandled 0`, `Edge`.
- `vendor-v3-volume-press-samples.txt`:
  - `gpio6` and `gpio7` cleanly transition `high -> low -> high` during physical presses.
  - `pmic_gpio_config_dbg_show()` reads `PMIC_MPP_REG_RT_STS` (`0x10`) bit 0, proving the PM8150 GPIO6/7 electrical path, pull-up (`vin-1 pull-up 30uA`), `EN_CTL` master enable, and digital input buffer are all functional.

### 2.2 DTB & Stock DTBO Inspection
- `boot-27` base DTB (`/soc/qcom,spmi@c440000/qcom,pm8150@0/pinctrl@c000`):
  ```dts
  pinctrl@c000 {
      #gpio-cells = <0x02>;
      compatible = "qcom,spmi-gpio";
      gpio-controller;
      interrupt-names = "pm8150_gpio1\0pm8150_gpio3\0pm8150_gpio6\0pm8150_gpio7\0pm8150_gpio9\0pm8150_gpio10";
      interrupts = <0x00 0xc0 0x00 0x00 0x00 0xc2 0x00 0x00 0x00 0xc5 0x00 0x00
                    0x00 0xc6 0x00 0x00 0x00 0xc8 0x00 0x00 0x00 0xc9 0x00 0x00>;
      qcom,gpios-disallowed = <0x02 0x04 0x05 0x08>;
      reg = <0xc000 0xa00>;
  };
  ```
- The other three SPMI PMICs (`pm8150b@2`, `pm8150l@4`, `pm8009@a`) carry the same legacy 4.19 `interrupts` property in both base DTB and stock DTBO fragments (`dtbo-fragments/fragment-02.dts`, `fragment-04.dts`, `fragment-06.dts`).
- Upstream 5.15 `pm8150.dtsi` removed `interrupts`/`interrupt-names` from `pm8150_gpios` when `pinctrl-spmi-gpio.c` migrated from legacy `platform_get_irq()` to a hierarchical `gpio_irq_chip` domain.
- `gpio_keys` DT (`vol_up`: `gpios = <&pm8150_gpios 6 1>`, `vol_down`: `gpios = <&pm8150_gpios 7 1>`) maps cleanly to `child_hwirq = 5/6` -> `parent_hwirq = 0xc5/0xc6` (no off-by-one).

### 2.3 Exact Kernel Failure Mechanism
1. `of_device_alloc()` (`drivers/of/platform.c:137`) calls `of_irq_to_resource_table()` on `pinctrl@c000`, allocating 6 standalone virqs in `pmic_arb->domain` (`irq_domain_add_tree`, `revmap_size == 0`) and inserting `(spec_to_hwirq(0, 0xc5, 0, apid_c5) -> orphan_virq_c5)` and `(spec_to_hwirq(0, 0xc6, 0, apid_c6) -> orphan_virq_c6)` into `pmic_arb->domain->revmap_tree`.
2. `pmic_gpio_probe()` registers a hierarchical `spmi-gpio` IRQ domain on top of `pmic_arb->domain` without touching `pdev->resource[]`.
3. `gpio_keys` calls `gpiod_to_irq()` -> `gpiochip_hierarchy_irq_domain_alloc()` -> allocates new virqs `402` and `403` whose `parent_data->hwirq` equals the **same** `spec_to_hwirq(0, 0xc5/0xc6, 0, apid)`.
4. `irq_domain_insert_irq()` (`kernel/irq/irqdomain.c:1182`) calls `irq_domain_set_mapping()` (`kernel/irq/irqdomain.c:548`):
   ```c
   radix_tree_insert(&domain->revmap_tree, hwirq, irq_data);
   ```
   Because `hwirq` already exists in `revmap_tree` (pointing to the orphaned virq), `radix_tree_insert()` returns `-EEXIST` without replacing it, and `irq_domain_set_mapping()` ignores the return value.
5. `devm_request_any_context_irq(402/403)` activates, sets `IRQ_TYPE_EDGE_BOTH`, and unmasks the PM8150 GPIO6/7 hardware interrupt.
6. On the first physical press, `periph_interrupt()` (`drivers/spmi/spmi-pmic-arb.c:548`) calls `irq_find_mapping(pmic_arb->domain, hwirq)` -> receives the **orphaned virq** -> `generic_handle_irq(orphan_virq)` -> `handle_level_irq()` (`kernel/irq/chip.c:648-665`) executes `mask_ack_irq()` (writing `QPNPINT_REG_EN_CLR`, masking the hardware IRQ) and exits because `!desc->action || irqd_irq_disabled`. IRQs 402 and 403 remain at count `0` with zero dmesg errors.

---

## 3. Fix Implemented

In `pinctrl-spmi-gpio.c` (`pmic_gpio_probe()`), immediately after resolving `parent_domain` and before calling `gpiochip_add_data(&state->chip, state)`:
- Iterate `pdev->resource[0 .. pdev->num_resources - 1]`.
- For each enabled `IORESOURCE_IRQ` whose `irq_get_irq_data(r->start)->domain == parent_domain`:
  - Call `irq_dispose_mapping(r->start)` (which invokes `irq_domain_free_irqs()` -> `radix_tree_delete(&pmic_arb->domain->revmap_tree, hwirq)` and frees the orphaned `irq_desc`).
  - Clear `r->start = 0; r->end = 0; r->flags |= IORESOURCE_DISABLED;` for idempotency across `-EPROBE_DEFER` or reload.
- Log `dev_info(dev, "disposed %u legacy pre-mapped parent IRQ(s)\n", disposed)`.

Why driver-level instead of base-DTB-only:
- Stock DTBO fragments (`fragment-02.dts`, `fragment-04.dts`, `fragment-06.dts`) also carry `interrupts` on `pm8150b`, `pm8150l`, and `pm8009` `pinctrl@c000`. Disposing in `pmic_gpio_probe()` fixes **all four SPMI PMICs** cleanly regardless of DTB/DTBO state, and requires zero DTB/DTBO repacking.
- Also upgrades `pinctrl-spmi-gpio.ko` from stale `5.15.197-g8b939bbf6d30-dirty` vermagic to exact `5.15.197-o-g5f6c469e916c-dirty`.

---

## 4. Offline Verification Results

Built with `/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/volkey-irq-fix/build.sh` (`Clang r450784e`, `ARCH=arm64 LLVM=1 LLVM_IAS=1`, `CONFIG_CFI_CLANG=y`, `CONFIG_LTO_CLANG_THIN=y`, `O=.kernel-sources/e5d9-v8-kernel-out`) and verified via `verify.py` (`validation.json`):

| Check | Result |
|---|---|
| Artifact | `out/pinctrl-spmi-gpio.ko` (64,272 bytes) |
| SHA256 | `23b18b4cfcbae406b994b5092840ceb7fe394178fbbf8d82f642c051e34136a9` |
| Vermagic | `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64` (PASS) |
| `__cfi_check` | Present (PASS) |
| `of:N*T*Cqcom,spmi-gpio` modalias | Present (PASS) |
| `irq_dispose_mapping` & `irq_get_irq_data` | Imported & CRC-matched in `__versions` (PASS) |
| Unresolved symbols | `0` (41/41 undefined symbols resolved in `Module.symvers`) (PASS) |
| CRC mismatches | `0` (42/42 `__versions` CRCs match `Module.symvers`) (PASS) |

---

## 5. Artifacts in `volkey-irq-fix/`

- `out/pinctrl-spmi-gpio.ko` — compiled, debug-stripped module ready to replace `lib/modules/5.15/pinctrl-spmi-gpio.ko` in `boot.img` ramdisk and `/vendor/lib/modules/pinctrl-spmi-gpio.ko`
- `pinctrl-spmi-gpio-irq-dispose.patch` — minimal delta patch against the `boot-27` (`v15`) `pinctrl-spmi-gpio.c`
- `pinctrl-spmi-gpio.patch` — full patch against upstream `oneplus11_a16/kernel_platform/msm-kernel/drivers/pinctrl/qcom/pinctrl-spmi-gpio.c` (generic `qcom,spmi-gpio` match + legacy IRQ disposal)
- `build.sh` — reproducible build script
- `verify.py` — offline ABI/CFI/CRC/vermagic validator
- `validation.json` — machine-readable verification output
- `SHA256SUMS` — digests of all deliverables
- `VOLKEY_IRQ_REPORT.md` — this report

---

## 6. Live Test Commands (for Coordinator once `7f95dee9` is free)

1. Replace `lib/modules/5.15/pinctrl-spmi-gpio.ko` in `boot-27-enforcing` ramdisk (and `/vendor/lib/modules/pinctrl-spmi-gpio.ko` if mirrored there) with `volkey-irq-fix/out/pinctrl-spmi-gpio.ko`.
2. Boot and verify in `dmesg`:
   ```bash
   adb -s 7f95dee9 shell "dmesg | grep -E 'disposed .* legacy pre-mapped|PMIC_GPIO_GENERIC|gpio-keys'"
   ```
   Expected:
   - `disposed 6 legacy pre-mapped parent IRQ(s)` for `pm8150@0:pinctrl@c000`
   - `disposed 9 legacy pre-mapped parent IRQ(s)` for `pm8150b@2:pinctrl@c000` and `pm8150l@4:pinctrl@c000`
   - `disposed 4 legacy pre-mapped parent IRQ(s)` for `pm8009@a:pinctrl@c000`
3. Press Volume Up and Volume Down and verify IRQs + input events:
   ```bash
   adb -s 7f95dee9 shell "grep -E 'volume_up|volume_down|pon_kpdpwr' /proc/interrupts"
   adb -s 7f95dee9 shell "timeout 10 getevent -lt /dev/input/event0"
   ```
   Expected: IRQ counts for `volume_up` and `volume_down` increment on every press & release, and `getevent` emits `EV_KEY KEY_VOLUMEUP DOWN/UP` and `EV_KEY KEY_VOLUMEDOWN DOWN/UP`.

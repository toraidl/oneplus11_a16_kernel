# Frozen Image / gpiolib / Kona mask audit

## Result

The checked-in source path has the expected `gpio-reserved-ranges` flow, and the frozen Kona diagnostic modules plus their actual packed ELF files have matching hashes and clean ABI CRCs. However, the workspace does not contain the `vmlinux` or a core-source snapshot that can be tied byte-for-byte to frozen v30h `kernel.Image` SHA256 `0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d`. The current output `dist/Image` is SHA256 `19ce86bd01e8376da1d1f3f18fec27d2e8701ec4ac8508985242d647efb470f4`, so it is not that frozen Image. Therefore this is a source-supported static explanation, not proof of the exact built-in gpiolib implementation inside the frozen Image. **Device readiness remains blocked pending that exact binding and the main-thread review.**

## Frozen package and module evidence

- v30h `kernel.Image`: `0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d`.
- The v30h diagnostic build manifest records `CONFIG` SHA256 `1be9c51b559fc69d0110954d4debfc6e0996b2ea74f973a3754538c4d16212ec1`, clang 14.0.7, and the pinned kernel/peer `Module.symvers` hashes. The saved module-build `.config` and current `.config` match that config digest. The config enables `CONFIG_GPIOLIB=y` and `CONFIG_OF_GPIO=y`.
- Exact source hashes for the original `pinctrl-msm.c` and `pinctrl-kona.c` match the v30h module provenance (`a7ed3780…e5c21` and `1bb7fd32…d04a`). The two *packed* diagnostic ELF files match the frozen module manifest: `pinctrl-msm.ko` `a0b157d5…fe7f20`; `pinctrl-kona.ko` `a81e5720…06f9e1`. Both are preserved and re-hashed under `candidate/arm-a-tlmm-reserved-ranges/packed-module-evidence/`.
- The audit extracts modules from the candidate's actual compressed CPIO and checks them against the frozen kernel/peer symbol-version tables: 24 modules, 1,057 imports, zero CRC mismatch, zero untracked imports, and all modules contain `module_layout`.
- These checks bind the two loadable pinctrl ELFs and their import CRCs to the recorded v30h build inputs. They do not bind built-in `gpiolib.c` / `gpiolib-of.c` to the frozen raw Image.

## Source flow checked in this workspace

The exact checked source copies and their hashes are in `source/input/`; source line numbers below refer to those copies and the corresponding workspace files.

1. `drivers/gpio/gpiolib-of.c:122-133` returns true when `gpio-reserved-ranges` has a positive, even number of u32 cells.
2. `drivers/gpio/gpiolib.c:447-455` allocates `gc->valid_mask` when the OF property or a driver's `init_valid_mask` requires it. `gpiolib-of.c:954-973` clears each well-formed, in-range reserved interval from that bitmap.
3. `gpiolib.c:743-762` calls `of_gpiochip_add(gc)` before `gpiochip_init_valid_mask(gc)`, then enters the direction-registration loop. The callback is invoked only when `get_direction` exists **and** `gpiochip_line_is_valid(gc, i)` is true. `gpiochip_line_is_valid()` at `gpiolib.c:483-490` checks the bitmap, or returns true for a null mask.
4. The effective provider path is `/soc/pinctrl@f000000`, the exact node assigned to `chip->of_node` by `pinctrl-msm.c:1600-1614`. The Kona SoC table at `pinctrl-kona.c:1782-1794` sets `.ngpios = 181`; it does not set `.reserved_gpios`, so the zero-initialized field is null.
5. `msm_gpio_needs_valid_mask()` at `pinctrl-msm.c:1578-1591` only installs `msm_gpio_init_valid_mask()` when the SoC has `reserved_gpios`, the TLMM has `qcom,gpios-reserved`, or the device has an ACPI-style `gpios` property. The merged candidate DT has neither latter property and Kona supplies no static list. Thus in this source, the MSM callback is **not registered**; the core's OF-cleared bitmap is not reset. If the callback were registered, its implementation at `pinctrl-msm.c:776-835` could refill/replace the mask, which is why the property and SoC-data checks matter.

The source therefore predicts that an exact build of these sources/configuration would allocate the mask, clear offsets 28–31 and 40–43, retain it through gpiochip registration, and invoke the diagnostic `get_direction` only for the other 173 offsets. The exact-image linkage gap above prevents promoting that prediction to a frozen-ELF fact.

## Other limits

- A same-SoC source precedent is present at `sm8250-mtp.dts:628`; the OnePlus kebab DTS has the same property at `:774`. This is a standard binding precedent, not evidence that Find X3 firmware securely owns these eight lines.
- The final applied tree confirms that the stock DTBO preserves the mask. No enabled GPIO, interrupt, or pinctrl consumer references the target eight offsets in this tree. Disabled QUP I3C/I2C/SPI configurations still describe GPIO28–31 and 40–43; this is recorded in the effective-tree audit and remains relevant if those nodes are enabled later.
- No 5.15 failure trace exists. A future capture could show only whether this mask is sufficient to restore the v30h diagnostic boot path. It cannot prove secure ownership, all GPIO functions, or USB/UDC acceptance. A no-capture result would show only that this mask was insufficient for that boot chain.


## Main-thread follow-up: exact core binding resolved (2026-11-29)

The earlier statement that no matching vmlinux exists is superseded by main-core-binding/MAIN_REVIEW.md. common/vmlinux reproduces the actual packed frozen kernel byte-for-byte with objcopy; its disassembly directly confirms property parsing, bitmap clearing and valid-bit-gated direction calls. The different dist/Image is not the source of this candidate. The implementation identity blocker is closed; runtime173reads/probe/capture remain untested. No device was booted during this follow-up.

# charging-neon4-ksu offline report

Date: 2026-12-06. Offline only: no device access, adb/fastboot execution, partition write, service action, git commit, kernel rebuild, charging-policy write, USB/PD change, RK826/SVOOC/high-power activity, firmware/MCU/adapter programming, or reserve5 raw write.

## Candidate

- Image: `fx3_device_analysis/review-charging-20261205/impl/boot-charging-neon4-ksu.img`
- SHA-256: `a72708fe5547831a3192fdf5f92a92664ff31a96dbe2005bbc4c9ab02f462fc3`
- Size: `98975744` bytes
- Boot only, never flash:
  ```sh
  fastboot boot /home/bruce/kernel_build/fx3_device_analysis/review-charging-20261205/impl/boot-charging-neon4-ksu.img
  ```

## Required upstream KernelSU + KGSL provenance

This is rebuilt from the proven base `/home/bruce/kernel_build/fx3_device_analysis/review-launcher-20261205/kgsl-fix/boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix.img`, SHA-256 `31bff422c55f3921ff2448d2560fef0159e3ad678aadc776780f53584d0318e2`.

- embedded kernel SHA-256: `6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5` — byte-identical to the reviewed original upstream KernelSU v3.2.2 build kernel, not BakaSU;
- pinned `msm_kgsl.ko` SHA-256 `a688a05500fd431da5f3591917ac2cdc2e6fcbb6166a3d37f716e1afc476bf1b` — present byte-identical;
- final-kernel `vmlinux.symvers` SHA-256 `88cb4810380895c5a796989f415fb3b92b47ffbbcd042e1326de07ea73d351c3`; it is byte-identical to the reviewed KSU symbol baseline;
- the base ramdisk contains no separate KSU-named userspace member. All unrelated ramdisk members are byte-identical. Only the documented charging instrumentation members `init`, `fx3-stage4-probe`, and `fx3-persist.sh` are changed, for synthetic-capacity removal and camera/watchdog hygiene.

## Charging delta

- narrow DTB repair retained: remove only `dmas` and `dma-names` from `/soc/i2c@888000`; DTB `de0d422e9a84b0b000255ac236f45ced117f4ef65b3d412a8c19a87373944ab0`;
- PATH1 SMB5 module `6ad0610185fc3608f72d973cbbec5dbbca5fed8c54bbc4c029dca9cb89ed0f74` retained;
- diagnostic read-only gauge module `7d0f432ef19d1ee1e371b310f1231420902a1a8ab2935fda20375c218364f10a` added at `modules.load` line 44, immediately before SMB5 line 45;
- synthetic capacity writers remain absent; watchdog cancellation retained; camera service left running; no second `battery` power supply and no charging policy/calibration/unseal/configuration/firmware writes.

## Probe diagnosis carried in this build

The runtime evidence did not actually prove that driver-core matching never invoked probe. A failed probe removes the driver symlink, and early probe messages can be missing from the retained kmsg segment. Static analysis shows the module has correct OF and legacy I2C aliases, correct `struct i2c_driver` layout, correct probe/remove pointers under ThinLTO+CFI, and the client has triple-redundant matches (`oplus,bq27541-battery`, suffix `bq27541-battery`, and legacy ID `bq27541-battery`). There is no persistent negative-match cache in driver core.

The new module therefore logs `i2c_add_driver` registration and scans the I2C bus. For each matching client it logs bus-agnostic device name, client name/address, OF node, current driver, OF match, I2C-ID match, and `device_attach()` result. It retries bounded scan passes 1..8. One boot now distinguishes no client, no match, probe failure, busy/in-progress, deferral, and successful bind; it can also recover a transient first-probe failure without synthesizing data.

## Offline validation

Strict final-kernel boot-load cohort gate: **PASS**.

- final KSU `vmlinux`: 8,638 exported symbols; final kernel release/vermagic `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`
- 126 `modules.load` entries/providers, 8,338 `__versions` entries
- zero CRC mismatches, zero unresolved CRC records, zero unresolved undefined symbols
- zero dependency-closure errors, zero load-order errors, zero export/owner collisions
- zero `this_module`/vermagic-flag mismatches and zero unknown module options
- cohort archive SHA-256 `db183d4d1a3eabd6545fb8295187d3b7620d3630e06dc8cb625062df625b173f`
- the only excluded files are the inherited inactive duplicate `i2c-qcom-geni.ko` and two inactive `/data`-dependent `fx3_override` touch loader ELFs; they remain byte-carried in the image but outside the boot-load closure, exactly as previously documented.

Pack readback: **PASS**. Kernel is byte-identical to upstream-KSU `6f1c834c`; pinned KGSL is byte-identical; footer `87929f6a` is unchanged; CPIO order is preserved; the only added member is the gauge module, and only the six intended existing members changed.

## Early runtime checklist (bus-number agnostic)

Capture kmsg continuously from before module load through at least 150 s:

1. `fx3_bq28z610_bms: registering i2c driver` and `i2c_add_driver rc=0`.
2. `scan dev=*-0055 name=bq27541-battery` with OF and I2C matches; do not hardcode bus 3 or 4.
3. `fx3 read-only gauge probe start` and `gcc qup2 se2 status ... (running)`.
4. `device_attach *-0055 rc=1` or, on a later pass, driver changing from `<none>` to `fx3-bq28z610-bms`.
5. `read-only external gauge online` and `read-only bms bridge registered`.
6. `/sys/class/power_supply/bms` exists; `battery` capacity/voltage/current/temp are real stock-like values, not fake 80.
7. repeated SMB5 `rc=-517` capacity/current errors stop; no ~122 s battery-protection shutdown.
8. `/system/bin/su -c id` still returns `uid=0 ... context=u:r:ksu:s0` on the rooted KSU boot.
9. touch, audio, display/UI, watchdog cancellation, camera service, and KGSL behavior show no regression; no multi-element stock `GPU_COMMAND` aggregate-list errno-14 failures.

Machine evidence is in `validation.json`, `work/neon4-ksu/pack-validation.json`, and `work/neon4-ksu/offline-gate-bootload.log`.

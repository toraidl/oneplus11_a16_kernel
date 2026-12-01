# E5d: E5c + the one-line MDP GCC clock fix

E5c's display probe stopped at `msm_drm` / `sde_power_resource_init` with
`'gcc_iface' is not available`. The E5c DT patch had shifted the MDP
GCC clock indices down by one. This build reverts only that mapping.

**Image:** `E5d-display-dt.img`
`b23741e632a3cf223041b2f23959836e7183ef3487506bc6eb69ecf375fb13f0`
(78,974,976 B) — same size as E5c.

## Delta from E5c

Only the MDP `clocks` specifier changes:

```diff
- clocks = <0x16 0x17 0x16 0x18 0x16 0x19 ...>;  /* E5c */
+ clocks = <0x16 0x18 0x16 0x18 0x16 0x19 ...>;  /* E5d */
  clock-names = "gcc_iface", "gcc_bus", "gcc_nrt_bus", ...;
```

- `gcc_iface` 0x18 = `GCC_DISP_HF_AXI_CLK` (24), registered;
- `gcc_bus` 0x18 = the same HF AXI clock, registered (refcounted twice);
- `gcc_nrt_bus` 0x19 = `GCC_DISP_SF_AXI_CLK` (25), registered.

The 5.15 `gcc-sm8250` table has no clock at 23 (`GCC_DISP_AHB_CLK`)
and no entry for 26 (`GCC_DISP_XO_CLK`); the gcc driver keeps the AHB/XO
branches always-on through its MISC registers, so they can never be
`devm_clk_get()` targets. The E5c patch's 0x17 was therefore fatal;
the gate that accepted `gcc:None` was too permissive and is now
tightened to require a registered clock.

Everything else is E5c: r47m `Image` `e1b813fd…`, Stage B 69-module
initramfs with `msm_drm.ko` `0a608d6c…`, the E5c base-DTB edits
(dispcc/gpucc parents, RSC 5.15 layout, mmss_noc, MDP paths, GPU clock
numbers), and the r38 cmdline.

## Offline gates (all PASS)

- Payload readback: kernel/ramdisk/DTB byte-identical, zero padding;
  total `b23741e6…`.
- DT gate: 19/19 reviewed edits; stock DTBO merges without overriding
  any edit; `gcc_iface`/`gcc_bus` → `gcc_disp_hf_axi_clk`,
  `gcc_nrt_bus` → `gcc_disp_sf_axi_clk`, all dispcc MDP clocks resolve;
  RSC layout and mmss_noc/interconnect paths unchanged.
- ABI gate: 69 modules, 4766 versions, 0 CRC/unresolved/load-order.
- TEE stack (`qcom-scm`, `qseecom`, `sg`) and the `qcom_scm` node
  unchanged.

## Expected probe after E5d

The MDP probe should get past the first `msm_dss_clk_set_rate` call.
The next stop, if any, is later in `sde_power_resource_init`, the SDE
hardware catalog/UBWC setup, the DSI display resource parse, or the
panel bind. The E5c evidence already shows dispcc, both DSI PLLs, both
DSI PHYs, the RSC, and the `dvt_id07` panel argument are good.

## Status

Built and gated offline. **Not run yet**: the 8T host dropped off its
WiFi address (`192.168.144.228`) right before the image push; the only
adb device found on that subnet was an unrelated `PJZ110`. The run
resumes when the 8T is reachable.

## Evidence

- [BUILD.md](BUILD.md), [verification.txt](verification.txt), [SHA256SUMS](SHA256SUMS)
- `patches/`, `tools/`, `logs/`, `dt/effective-e5d.dts`
- Run script: [run-e5d-8t.sh](run-e5d-8t.sh)

# SS-PHY USB0 clock/reset contract repair candidate (offline build)

Date: 2026-11-29. Scope: private offline DTB+init repair/build only. No ADB,
fastboot, ARTEMIS, device operation, prepare command, module load, or boot was
performed. This task did not modify shared source, Kbuild output, prior
candidates/reports, or `PROGRESS.md`. The prior 9073883 candidate remains
unbooted and is not validated by this report.

## 1. Final artifacts

| item | SHA-256 / value |
|---|---|
| boot-v2 image `candidate/usb-cascade-repair.img` | `3ff6adc85c7c3d86b0e09b71e4d7f8033f6e2f3cdc35f0805ea1530e7123ec49` |
| repaired packed base DTB `candidate/dtb-v3e.dtb` | `7c933af0301b44917d9aaf7fcd0249415e967a19c0901226008969a9857db3ee` |
| merged base+stock-DTBO evidence DTB | `50595baed562bf75931ed6fbc3cf4d92280d32fc64fd536813e7ab3307cf0bd7` |
| candidate CPIO | `c9cfe328111b3ac48df353cf560f6984c36a601b6ce342049529877649639f5a` |
| gzip ramdisk in image | `d6d1595c912973b2f7e3493d992ae2d7f738881ca27b95bf3b377630723a279d` |
| frozen kernel Image | `0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d` (unchanged) |
| cmdline | SHA-256 `91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27` (unchanged) |
| SS-PHY module | `a7c0f5db289182e1af1a77619aafe0b9708571c52b240029497bdddd597ded0d` (unchanged) |
| stock DTBO entry 0 | `568bfdda1182c544dff3c6b3d5f1aeed0c75210b4c59b5435527c967792c1cf6` (unchanged) |

Deterministic rebuild check: two consecutive executions of the rebuild command
produced the same image hash. Rebuild command:

```sh
python3 /home/bruce/kernel_build/fx3_device_analysis/ssphy-clock-contract-repair-20261129/builder/build_candidate.py
```

## 2. Exact DT contract changes

The baseline decompile/recompile roundtrip was byte-identical before patching
(`fbbc3359587697fd572097014290f5f5a0efc0f30e8c3fd0902de136cc332aca`), so the
semantic diff below is not a whitespace/compiler artifact. The complete
base-DTB semantic delta is exactly:

1. Added `/soc/clocks/usb3-phy-wrapper-gcc-usb30-pipe-clk`:
   `compatible="fixed-clock"`, `clock-frequency=<1000>`,
   `clock-output-names="usb3_phy_wrapper_gcc_usb30_pipe_clk"`,
   `#clock-cells=<0>`, `phandle=<0x703>`.
   The 1000 Hz value is copied from the local 5.15 `kona.dtsi` fixed-clock
   placeholder contract (around line 979), **not** a claim that the physical
   PIPE clock is 1 kHz; no 125/250 MHz value was guessed.
2. `/soc/qcom,gcc@100000`: corrected malformed `sleep_clk` input from missing
   its required one-cell argument to `<sleep 0>`, preserved `bi_tcxo`=RPMh 0
   and `bi_tcxo_ao`=RPMh 1, and appended only the necessary PRIM pipe input
   `usb3_phy_wrapper_gcc_usb30_pipe_clk` (zero-cell fixed clock). No secondary
   USB pipe input, PCIe input, EUD/SCM node, DWC3 change, redriver, IOMMU, or
   UFS node was added.
3. `/soc/ssphy@88e8000` clocks only:
   `194→185`, `197→188`, `198→189`, `196→187`, and `<&gcc 1>` replaced by the
   fixed-clock phandle. RPMh `ref_clk_src` 0 and resets 36/38 are unchanged.
4. `/soc/ssphy@88eb000`: added `status="disabled"` only. USB1/secondary clock
   IDs were not repaired and USB1 was not enabled.
5. `/soc/ssusb@a600000` clocks only:
   `182→173`, `15→14`, `8→7`, `184→175`, `187→178`, `199→190`. Reset 34 is
   unchanged. This is a data-contract correction only; the controller driver
   remains absent and untested.
6. PDPHY `io-channels` forward references were rewritten from the old merged
   SMB5 assumption `0x7ab` to the newly measured merged SMB5 phandle `0x7ac`.

Correspondence to the actual packed GCC ELF objects/register evidence:

| consumer | old | new | actual intended object / register |
|---|---:|---:|---|
| ssusb core_clk | 182 | 173 | `gcc_usb30_prim_master_clk`, `0xf010` |
| ssusb iface_clk | 15 | 14 | `gcc_cfg_noc_usb3_prim_axi_clk`, `0xf07c` |
| ssusb bus_aggr_clk | 8 | 7 | `gcc_aggre_usb3_prim_axi_clk`, `0xf080` |
| ssusb utmi_clk | 184 | 175 | `gcc_usb30_prim_mock_utmi_clk`, `0xf01c` |
| ssusb sleep_clk | 187 | 178 | `gcc_usb30_prim_sleep_clk`, `0xf018` |
| ssusb xo | 199 | 190 | `gcc_usb3_sec_clkref_en`, `0x8c010` |
| ssphy aux_clk | 194 | 185 | `gcc_usb3_prim_phy_aux_clk`, `0xf054` |
| ssphy pipe_clk | 197 | 188 | `gcc_usb3_prim_phy_pipe_clk`, `0xf05c` |
| ssphy pipe_clk_mux | 198 | 189 | `gcc_usb3_prim_phy_pipe_clk_src`, `0xf060` |
| ssphy com_aux_clk | 196 | 187 | `gcc_usb3_prim_phy_com_aux_clk`, `0xf058` |
| ssphy pipe_clk_ext_src | GCC 1 | fixed clock | `usb3_phy_wrapper_gcc_usb30_pipe_clk` fixed-clock node |

Unchanged reset evidence: USB0 reset 34=`GCC_USB30_PRIM_BCR`/`0xf000`;
SSPHY0 resets 36=`GCC_USB3_DP_PHY_PRIM_BCR`/`0x50008` and
38=`GCC_USB3_PHY_PRIM_BCR`/`0x50000`.

## 3. Phandle rebasing and stock DTBO validation

Adding fixed-clock phandle `0x703` raised the base maximum phandle from
`0x702` to `0x703`. The old hardcoded merged SMB5 value `0x7ab` was therefore
not reused blindly. The build performed this sequence:

1. compile repaired base with temporary old IIO refs;
2. merge with frozen stock DTBO entry 0;
3. measure effective SMB5 phandle: **`0x7ac`** (changed from `0x7ab`);
4. rewrite all 14 base PDPHY `io-channels` entries to `0x7ac`;
5. compile/merge again and verify a stable fixed point.

Final merged validation parsed specifiers by each provider's actual cell count
(not fixed two-cell assumptions). Results in
`evidence/dt-contract-validation.json` include:

- all 14 IIO names and IDs in original order resolve to effective SMB5
  `0x7ac` with `#io-channel-cells=1`;
- GCC inputs parse as RPMh0, RPMh1, sleep-clk argument 0, fixed-clock zero-arg;
- SSPHY0 parses as GCC185, GCC188, GCC189, fixed-clock zero-arg, RPMh0,
  GCC187;
- resets parse as GCC36/GCC38; USB0 reset 34 remains intact;
- fixed-clock metadata is exact in both base and effective trees;
- all phandles are unique in base and merged effective trees;
- SSPHY vdd/core, PDPHY vdd/vbus/vconn, and GCC supply phandles resolve;
- `gpio-reserved-ranges` remains `<28 4 40 4>` and memory-region references
  resolve;
- effective `/soc/ssphy@88eb000/status` is `disabled` after overlay merge.

The frozen overlay was not modified. Its USB-relevant fixups only add extcon
references to usb0/usb_qmp_dp_phy/usb1 and do not write SSPHY clock, reset, or
status properties. Offline merge confirms it does not reopen SSPHY1.

## 4. Runtime read-only gate repair

`source/ssphy_dt_gate_core.h` and `source/ssphy_runtime.c.inc` replace the old
unsafe metadata loop. The live gate now fail-closes before loading SSPHY unless
all of the following are true:

- SSPHY0 compatible/reg/extcon/status are correct;
- provider phandles are read live from the actual GCC/RPMh/fixed/sleep nodes
  and matched dynamically (no hardcoded phandle acceptance);
- six clock names are exact, NUL-terminated, complete, and in order;
- the clock property is fully consumed using provider-specific variable
  `#clock-cells` widths, including the zero-argument fixed clock;
- exact clock IDs/providers are 185/188/189/fixed/RPMh0/187;
- two reset names and GCC IDs 36/38 are exact;
- GCC parent inputs and their variable-length arguments are exact;
- fixed-clock compatible/frequency/output-name/#clock-cells metadata is exact;
- `/soc/ssphy@88eb000` is explicitly `disabled`.

Truncation, extra tuples, non-NUL names, wrong provider, wrong clock/reset,
wrong status, malformed metadata, or an unreadable property cause
`SSPHY-LOAD skipped=1 reason=runtime_dt_mismatch`; the rest of the baseline
capture path continues. Parsed provider kind/phandle/argument metadata is
logged separately from raw hex. No manual clock, regulator, reset, or PHY init
is performed by the loader.

Baseline preservation audit is PASS: the original 14-channel IIO gate, PDPHY
seven-IRQ raw observer, TLMM real-direction observer, 173 real-direction
module parameters (no force/skip), PDC ordering, capture path, and module load
policy are unchanged. The incorrect old `88eb000.ssphy` target diagnostic was
again replaced by dynamic `/soc/ssphy@88e8000` matching.

## 5. Host-only fixtures

`builder/selfcheck.py` compiles the exact shared C parser as a host shared
object. 23/23 fixtures PASS, covering:

- valid repaired variable-length contract;
- old aux clock 194 rejection;
- fixed-clock zero-argument alignment;
- old `<&gcc 1>` provider-shape rejection;
- truncated/non-cell-aligned tuple rejection;
- extra tuple rejection;
- dynamic post-rebase phandle acceptance and stale pre-rebase rejection;
- wrong reset ID rejection;
- malformed original GCC input missing the sleep argument;
- wrong/missing/extra/non-NUL names;
- secondary status `okay`/`ok`/empty rejection and `disabled` acceptance.

These are pure host parser fixtures, not UI tests; ARTEMIS was not used.

## 6. Package checks

- boot-v2 header/page readback PASS; kernel/ramdisk/DTB/cmdline offsets and
  zero padding verified;
- frozen kernel Image and cmdline unchanged;
- CPIO compared to completed 907 CPIO: only `init` differs logically;
  `modules.dep` and all 32 module payloads are byte-identical;
- strict 32-module ABI audit PASS: 1,487 imports, zero CRC mismatches, zero
  untracked imports, `module_layout` present;
- peer dependency closure independently recomputed from the packed 32 modules;
- baseline image pin `49a2b1f4a5d7a650cfe7975209da6f6863aef2e33f7cd662c576c8b31199c5af` verified;
- wrapper hash pin is the new image, not 907.

## 7. Normal probe side effect and non-claims

The SS-PHY driver binary/source are unchanged. Its probe still calls
`clk_set_rate(aux_clk, clk_round_rate(aux_clk, ULONG_MAX))`. With the repaired
contract that request is directed at PRIM AUX clock 185 rather than SEC pipe
clock 194, and SSPHY1 is disabled so the known USB1/UFS-card wrong-clock path
is not probed by this module. Nevertheless, this offline build does **not**
prove that the write occurs, succeeds, fails, or is safe on hardware, and does
not prove binding. Normal probe resource acquisition/mapping and provider
registration remain driver side effects.

No PHY bind, PHY initialization, link training, USB data, UDC, gadget, PD
negotiation, controller test, or hardware register-write result is claimed.
The USB0 controller clock repair is static data-contract repair only; the
controller driver is not loaded. The vermagic discrepancy noted in prior
review was not re-investigated and no old loader question is reopened.

## 8. Static gaps and runtime unknowns

- Only HS PHY has prior live-FDT runtime evidence. SSPHY0/SSUSB0 actual device
  FDT application of this new base+DTBO combination is unproven until a future
  reviewed boot.
- Bootloader behavior is inferred from the frozen DTBO entry and offline merge;
  runtime application remains unknown.
- Whether the clock provider accepts or propagates the probe-time rate request
  is unknown.
- Whether SSPHY0 supplies/power domains resolve at runtime remains unknown.
- Whether SSPHY1 absence from platform probing exactly as intended is unknown
  until runtime; the DT contract disables it.
- The 1000 Hz fixed-clock value is a source-tree placeholder contract, not a
  measured physical frequency.
- The prior capture's 14 IIO/PDPHY/TLMM/RTC/ADC/SMB5/PDC results are baseline
  evidence only, not new runtime evidence for this candidate.

## 9. Source snapshots

Private read-only source snapshots are retained under `source/reference/`:
`kernel/gcc-sm8250.c`, `devicetree/kona.dtsi`,
`devicetree/kona-usb.dtsi`, the per-resource clock/reset audit table, and the
GCC ELF clock/reset relocation tables used for the object/register mapping.
Their hashes are included in `SHA256SUMS.txt`; copying them does not modify
the shared source tree.

## 10. Future device commands (not executed)

See `DEVICE_COMMANDS.txt`. The exact commands are repeated in
`REVIEW_BEFORE_BOOT.md`; neither prepare nor boot was run. Only wrapper
`--help` was executed offline.

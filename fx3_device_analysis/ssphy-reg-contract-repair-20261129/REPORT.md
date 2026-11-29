# SSPHY0 5.15 register-contract repair candidate (offline)

Date: 2026-11-29. Scope: private offline analysis, minimal DT repair, read-only
init gate repair, and reproducible boot-image build only. No ADB, fastboot,
ARTEMIS, device prepare/boot operation, register access, module load, SCM/EUD,
DWC3, redriver, IOMMU, UFS, or manual PHY/clock/regulator/reset control was
performed. Shared source, Kbuild output, older candidates/reports and
`PROGRESS.md` were not modified. Everything newly written is under
`fx3_device_analysis/ssphy-reg-contract-repair-20261129/`.

## 1. Input runtime fact being repaired

The main-thread-reviewed boot of image
`3ff6adc85c7c3d86b0e09b71e4d7f8033f6e2f3cdc35f0805ea1530e7123ec49` established
that the previous clock/reset contract was correct at runtime: the 14 IIO gate,
PDPHY seven IRQ rows, TLMM GPIO173 real-read baseline, original PDC ordering,
dynamic SSPHY clock/metadata gate, and disabled secondary SSPHY all passed.
The unmodified `phy-msm-ssusb-qmp.ko` then failed with `invalid reg offset
count` and probe `-EINVAL`/`-22`; it did not bind. Stock #155 was restored and
`boot_completed=1` was observed. This candidate does not reinterpret that as a
clock problem and does not change the tested clock contract.

## 2. Final artifacts

| artifact | SHA-256 / result |
|---|---|
| boot-v2 `candidate/usb-cascade-repair.img` | `7216c140777dc936578ae273212bfad5446f17611a01990081eeaf2134084db9` |
| packed base DTB `candidate/dtb-v3e.dtb` | `2800295f7065db99cca0e1f5daa044bdaab60b0fc126105b3987c6040111381f` |
| merged base + pinned stock DTBO evidence | `9b5596ee794a7323aac4f3b09cdeb2441d0f71625174f4d7457da7394e512c27` |
| candidate CPIO | `3276fd813f7f994b142b7d4142555b5cab6153483c4ef4afcc0bf0f5399b2c4e` |
| gzip ramdisk in image | `0e373442597289fc2fabd96bbc06bd54d6081134ca3af4c49109346cd790df98` |
| kernel Image | `0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d` (unchanged) |
| cmdline | `91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27` (unchanged) |
| SSPHY module | `a7c0f5db289182e1af1a77619aafe0b9708571c52b240029497bdddd597ded0d` (unchanged) |
| stock DTBO entry 0 | `568bfdda1182c544dff3c6b3d5f1aeed0c75210b4c59b5435527c967792c1cf6` (unchanged) |

Two consecutive offline rebuilds produced the same image hash. Rebuild command:

```sh
python3 /home/bruce/kernel_build/fx3_device_analysis/ssphy-reg-contract-repair-20261129/builder/build_candidate.py
```

## 3. Exact DT delta relative to the tested 3ff6 baseline

`evidence/semantic-diff-vs-3ff6.json` compares both the packed base DTB and the
base+stock-DTBO effective tree against the tested 3ff6 artifacts. In both
cases the complete semantic delta is exactly one node:

- `/soc/ssphy@88e8000`
  - `qcom,qmp-phy-reg-offset`
  - `qcom,qmp-phy-init-seq`

No node or phandle was added. GCC clock IDs, reset IDs, the fixed-clock node,
USB0 controller clock data, secondary-disabled state, PDC/TLMM/IIO/PDPHY data,
stock DTBO bytes, kernel Image, cmdline, and all 32 module payloads are
unchanged. The effective stock-DTBO merge still resolves all 14 PDPHY IIO
references to SMB5 phandle `0x7ac` in original order and keeps
`/soc/ssphy@88eb000` `status="disabled"`.

## 4. Why the 15-entry register table is wrong, and why this is not blind truncation

The actual 5.15 driver defines `enum qmp_phy_rev_reg` with 14 slots
(`USB3_PHY_REG_MAX=14`, `PHY_REG_SIZE=56`). Probe allocates 56 bytes with
`devm_kzalloc`, computes `reg_offset_cnt = property_bytes / 4`, and rejects
only `reg_offset_cnt > 14`. The old target property has 15 entries, so the
driver fails before consuming any offsets.

The old target table exactly matches the local 4.19 Kona reference shape:

```text
1c14 1f08 1f14 1c40 1c00 1c44 ffff
2a18 0008 0004 001c 0000 0010 000c 1c8c
```

The 4.19 driver is useful only as provenance for the two legacy slots. It has
an 18-entry enum and a three-u32 init tuple (`offset,value,delay`); it is not
treated as the target 5.15 BSP or as evidence of the 5.15 runtime shape.

For the 5.15 enum, the two extra legacy entries are:

- old index 7 `0x2a18`, documented in 4.19 as `USB3_DP_DP_PHY_PD_CTL`; this
  enum member and consumer do not exist in the 5.15 driver;
- old index 13 `0x000c`, `USB3_DP_COM_SWI_CTRL`; this enum member and consumer
  likewise do not exist in the 5.15 driver.

Deleting exactly those two semantic slots yields the 13-entry local 5.15
`kona-usb.dtsi` table:

```text
1c14 1f08 1f14 1c40 1c00 1c44 ffff
0008 0004 001c 0000 0010 1c8c
```

This is not `15 -> 14` or “take the first 13”. Every remaining entry keeps the
same physical register/value and is moved only because the two absent legacy
enum positions are removed. `evidence/register-semantics.tsv` is the required
slot-by-slot table: old property index/value, physical macro/offset, 5.15 enum
index, consumer branch, and delete/reorder evidence.

The final optional slot `USB3_DP_COM_TYPEC_STATUS` was not added. The matching
5.15 Kona reference supplies only 13 entries. Because the driver allocates all
14 slots with `devm_kzalloc`, missing index 13 is zero; its only consumer is
guarded by `if (phy->phy_reg[USB3_DP_COM_TYPEC_STATUS])`. No offset was
invented merely to make the count exactly 14.

Index 6 remains `0xffff`. This is a positional optional placeholder, not an
MMIO address. The only 5.15 use of `USB3_PHY_PCS_MISC_TYPEC_CTRL` is in the
`USB3_OR_DP` branch; the target compatible `qcom,usb-ssphy-qmp-dp-combo`
selects `USB3_AND_DP`, so this path is not reached for the target. The runtime
gate checks the target compatible before accepting the contract.

## 5. Init and override sequence contract

The 5.15 `struct qmp_reg_val` is exactly two u32 fields: `offset` and `value`.
`configure_phy_regs()` iterates `init_seq_len` and writes every pair; unlike
4.19, it has no delay field and no `offset != -1` sentinel stop.

The target property had 145 pairs: the first 144 pairs are byte-identical to
the local 5.15 Kona reference, followed by `0xffffffff 0xffffffff`. In 5.15
that final pair would be treated as a write to offset `0xffffffff`, far beyond
the mapped `0x3000` window, if PHY init were ever reached. The repair removes
only that terminal pair and preserves all 144 valid offset/value pairs in
order:

- repaired init property: 288 u32 words / 1152 bytes / 144 pairs;
- SHA-256 of big-endian DT bytes:
  `bffa50c4ee7f9c74a0234fcbf65a805d6eefb90170af9e529588d2d1ef9564cd`;
- every offset is 4-byte aligned and below `0x3000`;
- final pair is now `0x1f38 0x07`;
- no `0xffffffff` word remains in the property.

`qcom,qmp-phy-override-seq` is absent in the target and remains absent. The
5.15 probe initializes `size1=0`, so absence is valid. No USB tuning values
were added or changed.

## 6. Runtime read-only gate

The previous clock gate is preserved byte-for-byte. Independent comparison of
the generated init source confirms that `ssphy_target_dt_ready()`,
`ssphy_check_clocks()`, `ssphy_check_resets()`, and
`ssphy_check_gcc_inputs()` are verbatim identical to the tested 3ff6 init.
`evidence/init-diff-vs-3ff6.patch` shows that the remaining init delta is only
the added validators/expected byte array, the extra read-only gate call and skip
branch, and the phase-string rename.

A new fail-closed gate runs before module load and reads only flattened DT
sysfs attributes. It checks:

- exact 13-entry register-table length and full semantic order;
- no count over the 5.15 driver's 14-slot bound;
- aligned/in-window register offsets except the proven unreachable slot-6
  `0xffff` placeholder;
- exact candidate shape: optional TYPEC_STATUS tail absent, because the
  matching Kona 5.15 reference omits it;
- init property length divisible by 8, exactly 144 pairs, byte-exact equality
  with the repaired target sequence, no sentinel, no unaligned/out-of-range
  offsets;
- override sequence absent for this candidate; if one appears, its bounded
  two-u32 shape is diagnosed and the module load is skipped rather than
  silently accepting hidden tuning;
- raw register-table hex, init length/pair count/FNV, first byte difference,
  boundary raw hex, override state, and explicit numeric rejection codes.

A mismatch logs `SSPHY-LOAD skipped=1 reason=runtime_regcontract_mismatch`;
baseline capture continues. The gate performs no MMIO access and no manual
resource control.

## 7. Host-only fixtures

`builder/selfcheck.py` compiles the exact shared C validator as a host shared
object. Result: 46/46 PASS. Coverage includes the prior clock-contract cases
plus:

- old 15-entry BSP-shaped table rejection;
- blind first-13 truncation/misordered table rejection;
- deletion of only one legacy slot rejection;
- unaligned and out-of-range register offsets;
- valid new 13-entry table;
- optional TYPEC_STATUS tail semantics (generic valid `0x24` versus exact
  candidate rejection; invalid `0xffff` tail rejection);
- truncated table;
- exact legal init table;
- terminal sentinel pair;
- truncated/non-pair init length;
- out-of-range/unaligned init offsets;
- sentinel-valued data;
- one-byte tuning mutation;
- absent, valid-shaped, sentinel, unaligned, and out-of-range override cases.

These are pure host fixtures. ARTEMIS was not used.

## 8. Package validation

- boot-v2 header, page size, payload offsets, padding, kernel/ramdisk/DTB and
  cmdline readback: PASS;
- kernel Image and cmdline hashes unchanged;
- actual CPIO comparison against tested 3ff6 CPIO: logical changed paths are
  exactly `[init]`; `modules.dep` and all 32 module payloads byte-identical;
- strict 32-module ABI audit: PASS, 1487 imports, zero CRC mismatches, zero
  untracked imports;
- peer dependency closure independently recomputed from the packed 32 modules:
  PASS;
- stock DTBO entry pinned and unmodified; merged readback validates clock,
  reset, secondary-disabled, supply, memory-region, GPIO reservation, and all
  14 IIO forward references;
- baseline preservation audit: PASS for 14-channel IIO gate, PDPHY IRQ raw
  observer, TLMM real-direction observer, 173 module parameters, PDC ordering,
  no forced input/override, and no DWC3/EUD/redriver/IOMMU/UFS/manual PHY init;
- final offline consistency check: PASS (`evidence/final-static-check.json`),
  including checksum-manifest verification, image/wrapper pins, init-only CPIO
  diff, ABI closure, DT evidence, host fixture count, and kernel/cmdline pins.

## 9. Static repair versus runtime unknowns

Statically established:

- probe's `invalid reg offset count` cause is removed without modifying the
  driver, weakening its count check, forcing success, or expanding the MMIO
  window;
- the 13-entry table is exactly the matching local 5.15 Kona reference and all
  offsets derive from same-hardware macro definitions;
- all init writes are bounded inside the existing `0x3000` mapping;
- the sentinel that 5.15 would treat as an address is removed;
- no optional sentinel is retained on any path proven reachable for this
  target.

Not established offline:

- whether probe binds on hardware;
- whether the normal probe-time AUX rate request succeeds or is safe;
- whether PHY initialization, link training, UDC, data transfer, Type-C/PD
  behavior, suspend/resume, or DP interaction works;
- whether any downstream runtime contract not present in static DT evidence
  fails.

The only intentional runtime side effect remains the unchanged driver's normal
probe resource acquisition and its AUX clock rate request. No manual clock,
regulator, reset, or PHY init control was added.

## 10. Future execution status

`DEVICE_COMMANDS.txt` records the single future command. It was not executed.
Only `reviewed_run.py --help` was run to validate argparse. Main-thread review
must complete before any separately authorized execution agent uses it.

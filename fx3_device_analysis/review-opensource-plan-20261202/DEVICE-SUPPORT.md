# SM8250 target matrix and release naming

The first 5.15 bring-up target is Find X3 PEDM00. The project targets a shared SM8250 Android kernel for the OnePlus 8 family, Find X3 and additional SM8250-family boards as their support is verified. The original 4.19 tree provides a concrete multi-device reference. Source reuse, a successful build and a verified installation are separate support milestones.

The target order and release naming are locked in DECISIONS.md D5: Find X3 first, OnePlus 8T the first additional target, OnePlus 8/8 Pro/9R independent candidates, 9/9 Pro (SM8350) out of scope.

## What the 4.19 source shows

The original `android_kernel_oneplus_sm8250` checkout at `8e94f0df0ba0f1f08748d3c5d4a02fcdf2475cf4` reports 4.19.325. Its `op8.sh` selects `vendor/kona-perf_defconfig`, applies Oplus and OnePlus camera-feature settings, and lets target selection determine DTB/DTBO lists and installer aliases. The `op8` target covers the 8, 8 Pro, 8T and 9R, with overlays from vendor projects 19821, 19855, 19811, 19805, 20809 and 20828. The script also offers a separate `op9r` profile with only project 20828 (`lemonades`). Its comment records that Kona overlays can share a Qualcomm board ID and rely on Oplus project metadata for selection. `arch/arm64/boot/dts/vendor/Makefile` includes project 20061, whose DTS directory has Find X3-class display data. The `op8` package manifest does not select project 20061. Audit project/model associations against board source and accepted boot artifacts before creating each 5.15 target manifest. [Original build script](../../../android_kernel_oneplus_sm8250/op8.sh) · [Vendor DT project list](../../../android_kernel_oneplus_sm8250/arch/arm64/boot/dts/vendor/Makefile)

Reuse the shared config, explicit target lists and installer/template separation as design references. Review DT, drivers and firmware contracts independently. Pull camera, power, display or other per-board configuration from verified inputs. The stock 4.19 and Lineage userspace paths inform compatibility checks. Import code only after file-level license, origin and 5.15 interface review.

## Planned targets and recorded status

| Device | Public board slug | Evidence and 5.15 status |
|---|---|---|
| OPPO Find X3 | `findx3`, initial target `findx3-pedm00` | Source and historical bring-up records in this workspace. First planned 5.15 reference target. Normal-boot/release acceptance remains open. The slug is a project convention; verify official DT compatible strings and Android aliases separately. |
| OnePlus 8 | `instantnoodle` | Original 4.19 package explicitly lists the device. 5.15 onboarding candidate, with firmware and SKU pairing pending. |
| OnePlus 8 Pro | `instantnoodlep` | Original 4.19 package explicitly lists the device. 5.15 onboarding candidate. [LineageOS device metadata](https://raw.githubusercontent.com/LineageOS/lineage_wiki/main/_data/devices/instantnoodlep.yml) |
| OnePlus 8T | `kebab`, proposed initial target `kebab-kb2000` | Original 4.19 package explicitly lists the device. Proposed first additional 5.15 target if a verified and authorized device cohort is available. Roles as lab host/donor and prior 4.19 results do not count as 5.15 boot acceptance. |
| OnePlus 9R | `lemonades` | Original 4.19 provides a dedicated 20828 profile. Track as a separate SM8250-family candidate with its own clock/power and install baseline. [LineageOS device metadata](https://raw.githubusercontent.com/LineageOS/lineage_wiki/main/_data/devices/lemonades.yml) |
| Additional SM8250-family boards, regional/carrier and panel variants | OEM/device slug assigned at onboarding | Candidate once a maintainer identifies the hardware, baseline, provenance and validation path. Every marketed SKU in a release allowlist needs verified equivalence or separate evidence. |

Use the status progression **candidate → build verified → boot verified → release qualified**. Track features, accepted variant(s), exact source and component SHA-256s, firmware family, stock/Android userspace pairing, packaging and tested recovery in each row. Publish claims at the corresponding level. Record `instantnoodlet`, `kebabt` and other reported aliases in candidate metadata until their mapping and compatibility are validated.

## Names and identifiers

| Layer | Convention and examples |
|---|---|
| Project and repo | Display name **Kona Android Kernel 5.15**. Source repository **`android_kernel_sm8250`**, following the established Android repository form and covering other OEMs. Use SM8250 in paths and metadata, with kona where it names the Qualcomm platform or existing ABI. |
| Branch, tag and kernel release | Main maintenance branch `sm8250/5.15`. Signed project tags `v1.0.0-rc.1`, `v1.0.0`. Publish the exact Kbuild kernel release (for example `5.15.197-sm8250`) and separate source commit and ABI cohort hash in the manifest. An unchanged kernel release string across targets does not imply compatible modules. |
| Board and target | Stable lowercase board slug and explicit variant/profile when it changes boot inputs. Examples `findx3-pedm00`, `kebab-kb2000`. Store model codes, OEM project IDs, stock builds, overlay selectors and installer aliases as typed fields in target metadata. Reject unrecognized or ambiguous matches. |
| Source and binary files | `android-kernel-sm8250-v1.0.0-source.tar.xz`; `sm8250-kernel-v1.0.0-findx3-pedm00-release.zip`; `sm8250-kernel-v1.0.0-kebab-kb2000-release.zip`. These are naming examples, contingent on qualification. Use `debug` profile suffix for an approved specialist package. If distinct qualified Android/vendor pairings need separate packages for the same target, include a stable compatibility-profile slug before the build profile. Put timestamps and exact firmware/hash metadata in the manifest. |
| Device tree and configs | `arch/arm64/boot/dts/qcom/sm8250-<oem>-<board>.dts` follows relevant kernel naming conventions for newly curated board source. Preserve existing binding and compatible strings where required. Use common SM8250 config plus target fragments only where necessary. Release/debug settings are separate from board identity. |

## Target onboarding and release

1. Register a target with an owner and map model/project identifiers, board revision, display and camera variants, base DT and overlay ordering, firmware baseline, boot header/partition layout and recovery method. Record provenance and distribution rights for each input. Keep unit serials private.
2. Add a board profile under `build/sm8250/targets/` with exact config fragments, module load policy, DT/artifact expectations and accepted installer detection criteria. Keep shared driver code and audited common DTSI data in their natural subsystem paths. Make a separate provider/ABI cohort only where source or config differences require it.
3. Generate target-specific packages. Check independent pack/readback against the target manifest and test the selector for allowed and rejected models/projects. Use the overlapping Qualcomm IDs in the 4.19 reference as a negative test case. Prove overlay, module closure and installer behavior for every target. Consider a combined package only after unambiguous selection and independent recovery have been demonstrated for every included variant.
4. Require separate hardware authorization for each board. Record normal boot, physical display/touch, storage/TEE, GPU, USB, suspend/resume, recovery and any feature limitations on the exact target cohort. Promote binary assets target by target. A first tag can include only the qualified devices and list remaining candidates in the roadmap.

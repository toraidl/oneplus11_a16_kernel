# Source tree and release layout

## What to import

Use one standalone `android_kernel_sm8250` Git repository based on the rights-reviewed `msm-kernel` 5.15 tree that matches the accepted build. Bring in necessary common-tree changes and vendor source components as separate, attributable import commits. Preserve relevant licensed public ancestry where it can be verified and audited, and retain exact upstream identities if a subtree is imported under a new path. Normalize the layout only after reproducing the accepted cohort. The release tarball must be self-contained for covered sources.

The tree-model decision is locked: standalone `android_kernel_sm8250` with a pinned manifest as provenance only (DECISIONS.md D1). The original `kernel_manifest`/`kernel_platform` layout remains a private/vendor reference and is not the public build entry point.

| Source project in private checkout | Observed revision | Release mapping |
|---|---|---|
| `oneplus11_a16/kernel_platform/msm-kernel` | `8b939bbf6d3011c609584555ff690bd1f53af696` | Primary candidate baseline. Audit the modified `arch/arm64/configs/vendor/kona_GKI.config`, `modules.list.msm.kona`, `drivers/soc/qcom/minidump_log.c` and `include/linux/input/qpnp-power-on.h` individually. Preserve only attributable accepted diffs. |
| `oneplus11_a16/kernel_platform/common` | `5f6c469e916c0443b3336eb8108554c2414e9a31` | Reference or proven dependency per actual compile graph. Inspect local `drivers/of/kexec.c`, `kernel/module.c`, `mm/cont_pte_hugepage.c` deltas and the untracked item privately before any import. |
| `oneplus11_a16` root | `46a66233a2ce0cf4a9fc61e24ccd158cecfd711f` | Root tracks build glue and vendor driver/DT source. Inspect `kernel_platform/qcom/proprietary/devicetree/Makefile` delta and `vendor/{qcom,oplus,st}` per file. Build objects in Oplus directories and `kernel_platform/out/` are excluded. |
| `kernel_manifest_sm8550` | `9429a78` | `oneplus_11_b.xml` assembles separate `common`, `msm-kernel`, root modules/DT, prebuilt and external projects. README selects `oplus_build_kernel.sh kalama gki`. Pin every actual input for FX3 separately, including any modifications, and document why the product entry point differs. |
| Original `android_kernel_oneplus_sm8250` | `8e94f0df0ba0f1f08748d3c5d4a02fcdf2475cf4` | 4.19.325 multi-device reference. `op8.sh` shares a kona config and selects OEM project DTB/DTBO and installer aliases. Preserve origin for copied changes and keep output target selection explicit. |
| `lineage_sm8250_sparse`, `oneplus-8-mainline`, `armbian-oneplus-kebab` | `98a7970`, `0327e16`, `84bc6f0` | Preserve reference URL and commit in an origin ledger wherever used. Verify full ancestry for the shallow Lineage checkout. Use the OnePlus packages and kebab DTS/panel work as independent references with separate licenses and board assumptions. |

All revisions above are observed checkout anchors. The r38 archive, the eventual booted image and the public tag each need their own complete locks. Capture projects via pinned URLs, commit and optional tree digest, the patch series (including separate origin for copied files), exact config, actual compile input paths and digests. Make the inventory identify which corresponding-source paths produce each output. Avoid importing `.repo/`, dirty worktrees, review copies, generated builds or complete vendor trees based on directory name.

## Proposed layout

```text
android_kernel_sm8250/
  arch/arm64/boot/dts/qcom/
    sm8250-oppo-findx3.dts             # planned Find X3 board source
    sm8250-oneplus-kebab.dts           # planned OnePlus 8T board source
    sm8250-<oem>-<board>*.dtsi         # reviewed board and shared includes
  arch/arm64/configs/
    sm8250_defconfig                   # shared baseline
    vendor/sm8250-debug.config         # opt-in diagnostic fragments
  Documentation/devicetree/bindings/  # device/provider YAML reviewed with DTS
  Documentation/ABI/testing/          # intentional externally consumed interfaces
  drivers/                            # generic and subsystem-owned changes
  vendor/qcom/opensource/
    display-drivers/
    graphics-kernel/
    securemsm-kernel/                  # if actual covered source is needed
  vendor/                             # only audited source cohorts and origin notices
  build/sm8250/
    inputs.lock.json                  # source and tools
    profiles/{release,debug}/          # packaging and policy per build profile
    targets/<target-id>/
      target.json                     # model/project, board DT, stock and installer constraints
      board.config                    # only target-specific deviations
      modules.load
      modules.options
      firmware-inputs.json            # identifiers/hashes, no payload
  tools/sm8250/
    build/                            # deterministic build, pack/readback, module ABI
    diagnostics/                      # reviewed opt-in tools, synthetic fixtures
  docs/                                # guides, architecture and release notes
  .github/                             # workflows, issue/PR templates, CODEOWNERS
  COPYING
  LICENSES/
  NOTICE
  MAINTAINERS
  README.md
  CONTRIBUTING.md
  SECURITY.md
```

Use a shared defconfig and resolve only necessary target and debug fragments in a fixed order. Keep the ground truth for each target’s permitted DTB/DTBO, modules and install policy in its reviewed manifest. Use Kconfig dependencies plus `merge_config.sh` if multiple fragments are genuinely needed, and store a generated config hash in the artifact manifest. Put public DT bindings and sources in canonical kernel paths. Keep downstream vendors where they can be built with few edits and where their licenses, owners and build relationships are visible. Build all external modules from this tree in a deterministic, topologically declared orchestrator, or move them in-tree with a reviewed Kbuild integration when equivalence is demonstrated. Store output elsewhere.

Unsupported legacy DTBO fields must have an explicit ownership table. When approved source exists, express board topology through named clock IDs and normal macros in human-editable sources with complete provenance. Preserve locally needed stock overlay ordering and select it by board/variant where a cleared equivalent is unavailable. Keep stock-derived build inputs under a user-chosen external cache ignored by Git. Source package and public CI inputs come entirely from approved inputs.

## Branches, tags and alternatives

- `vendor/oneplus-5.15.197` is the protected, curated import anchor, with per-component import tags or lock entries.
- `sm8250/5.15` is the maintained default, with subsystem review by ownership. `staging/sm8250-rc` is integration before signed annotated `v1.0.0-rc.N` and `v1.0.0`. Use fix-forward tags, revoke compromised assets and publish an advisory rather than changing an existing release tag.
- `private/bringup/<target-id>` belongs in the private evidence or development repository. A public debug profile contains only reviewed and independently safe functionality with its own artifact labels.
- Use short-lived subsystem topic branches and a separate `upstream/<subsystem>` based on the target maintainer tree. Release branch backports carry original commit references and DCO.
- **Pinned SM8250 repo manifest alternative.** This preserves original multi-project vendor paths and original history, useful if packaging depends on the OnePlus build graph. It requires a new SM8250 product manifest, public access to every covered revision, source snapshot service and dependency pin validation. Maintain alongside the standalone release only if a verified vendor workflow requires it.
- **Submodules alternative.** They preserve external upstream project identity but complicate recursive access, license review and release archive completeness. A dependency disappearing would break auditability. Prefer explicit subtree/import commits and complete tarballs.
- **Patch-series-only alternative.** Useful for review and upstream B4/send-email workflows. For public binary corresponding source, supply a complete source tarball with the generated-from-lock correspondence; a patch queue alone depends on base availability and matching vendor trees.
